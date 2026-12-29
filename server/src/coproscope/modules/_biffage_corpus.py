from __future__ import annotations

from collections import Counter
from pathlib import Path

from ..core.common import (
    InstanceConfig,
    RunContext,
    now_iso,
    read_csv,
    relative_to,
    sha256_file,
    write_csv,
)
from ._biffage_aides import _load_map, _redaction_map_path, _update_document_row
from ._biffage_ambiguite_lexicale import vocabulaire_bas_de_casse_corpus
from ._biffage_annuaire import (
    RegistrePseudonymes,
    annuaire_path,
    applique_annuaire,
    extrait_entrees_annuaire,
    formes_seules_retenues,
    prepare_annuaire,
    prepare_formes_seules,
)
from ._biffage_bilan import (
    STATUT_DESACTIVE,
    _bilan_sel_absent,
    motifs_de_la_fabrique,
    statut_de_la_fabrique,
)
from ._biffage_file_arbitrage import (
    CORPUS_SUSPECT_FIELDS,
    complete_la_file,
    racine_de_forme,
    suspects_residuels,
)
from ._biffage_identites import _decoupe_nom, applique_alias, detecte_identites
from ._biffage_markdown import (
    CORPUS_COVERAGE_FIELDS,
    _corps_markdown,
    _corpus_coverage_path,
    _corpus_document_text,
    _corpus_markdown_dir,
    _corpus_suspects_path,
    _ecrit_markdown,
    _remplacements_pour,
    corpus_markdown_enabled,
)
from ._biffage_sel import SelAbsent, corpus_salt_fingerprint, load_corpus_salt


def build_person_directory(
    instance: InstanceConfig,
    run: RunContext,
    *,
    textes: dict[str, str] | None = None,
) -> dict[str, object]:

    try:
        salt = load_corpus_salt(instance)
    except SelAbsent:
        return _bilan_sel_absent(instance, run, "corpus_caviarde_annuaire")
    registre = RegistrePseudonymes(instance, salt)
    if textes is None:
        _, documents = read_csv(instance.register("documents"))
        textes = {}
        for row in documents:
            texte, _raison = _corpus_document_text(instance, row)
            if texte.strip():
                textes[row.get("doc_id", "")] = texte
    avant = len(registre.entrees())
    sources: dict[str, int] = {}
    for doc_id, texte in textes.items():
        entrees = extrait_entrees_annuaire(texte)
        if entrees:
            sources[doc_id] = len(entrees)
        for compte, nom_complet in entrees:
            nom, prenom = _decoupe_nom(nom_complet)
            registre.alias_pour(nom, prenom, compte=compte, source_doc_id=doc_id)
    chemin = registre.sauvegarde()
    resultat = {
        "status": "ok",
        "personnes": len(registre.entrees()),
        "nouvelles": len(registre.entrees()) - avant,
        "documents_sources": sources,
        "annuaire": str(annuaire_path(instance)),
    }
    run.log_action(
        "corpus_caviarde_annuaire",
        chemin or annuaire_path(instance),
        f"personnes={resultat['personnes']}; nouvelles={resultat['nouvelles']}",
    )
    return resultat


def build_markdown_corpus(
    instance: InstanceConfig,
    run: RunContext,
    *,
    limit: int | None = None,
    doc_ids: list[str] | None = None,
) -> dict[str, object]:

    _, documents = read_csv(instance.register("documents"))
    if doc_ids:
        cible = set(doc_ids)
        documents = [row for row in documents if row.get("doc_id", "") in cible]
    try:
        salt = load_corpus_salt(instance)
    except SelAbsent:
        return _bilan_sel_absent(instance, run, "corpus_caviarde_markdown", documents=len(documents))
    registre = RegistrePseudonymes(instance, salt)
    map_path = _redaction_map_path(instance)
    map_state = _corpus_map_rows(map_path)
    now = now_iso()

    textes: dict[str, str] = {}
    raisons_sans_texte: dict[str, str] = {}
    for row in documents:
        texte, raison = _corpus_document_text(instance, row)
        doc_id = row.get("doc_id", "")
        if raison:
            raisons_sans_texte[doc_id] = raison
        else:
            textes[doc_id] = texte
    build_person_directory(instance, run, textes=textes)
    registre = RegistrePseudonymes(instance, salt)
    entrees_annuaire = registre.entrees()
    bas_de_casse_corpus = vocabulaire_bas_de_casse_corpus(textes)
    formes_preparees = prepare_annuaire(entrees_annuaire)
    seules_preparees = prepare_formes_seules(entrees_annuaire)

    couverture: list[dict[str, str]] = []
    suspects_rows: list[dict[str, str]] = []
    map_change = False
    produits = 0

    for row in documents:
        if limit is not None and produits >= limit:
            break
        doc_id = row.get("doc_id", "")
        extension = Path(row.get("original_path") or row.get("file_name", "")).suffix.lower().lstrip(".")
        base = {
            "doc_id": doc_id,
            "file_name": row.get("file_name", ""),
            "original_path": row.get("original_path", ""),
            "extension": extension,
            "source_sha256": row.get("sha256", ""),
            "genere_le": now,
        }
        if doc_id in raisons_sans_texte:
            couverture.append(
                {**base, "statut": "SANS_DERIVE", "raison": raisons_sans_texte[doc_id], "char_count": "0"}
            )
            _update_document_row(
                instance,
                doc_id,
                {"corpus_md_statut": "SANS_DERIVE", "corpus_md_path": "", "corpus_md_sha256": ""},
            )
            continue
        text = textes.get(doc_id, "")
        try:
            partiel, compteurs_annuaire = applique_annuaire(
                text, entrees_annuaire, bas_de_casse_corpus=bas_de_casse_corpus, preparees=formes_preparees
            )
            ambigus = formes_seules_retenues(
                text, entrees_annuaire, bas_de_casse_corpus=bas_de_casse_corpus, preparees=seules_preparees
            )
            identites = detecte_identites(partiel)
            remplacements, change = _remplacements_pour(
                instance, row, identites, salt, registre, map_state
            )
            map_change = map_change or change
            caviarde, compteurs = applique_alias(partiel, remplacements)
            corps = _corps_markdown(caviarde, extension)
            residuels = suspects_residuels(corps)
            alias_utilises = set(remplacements.values()) | {
                entree.get("alias", "")
                for entree in entrees_annuaire
                if entree.get("alias") and entree.get("alias") in corps
            }
            stats = {
                "genere_le": now,
                "identites_remplacees": sum(compteurs.values()) + sum(compteurs_annuaire.values()),
                "remplacements_annuaire": sum(compteurs_annuaire.values()),
                "alias_distincts": len(alias_utilises),
                "categories": ";".join(sorted({item.categorie for item in identites})),
                "suspects_residuels": len(residuels) + len(ambigus),
            }
            sortie = _ecrit_markdown(instance, row, corps, salt, stats)
        except Exception as exc:
            couverture.append(
                {
                    **base,
                    "statut": "ECHEC_DERIVATION",
                    "raison": f"{type(exc).__name__}: {exc}",
                    "char_count": str(len(text)),
                }
            )
            _update_document_row(
                instance,
                doc_id,
                {"corpus_md_statut": "ECHEC_DERIVATION", "corpus_md_path": "", "corpus_md_sha256": ""},
            )
            run.log_error(f"corpus_caviarde {doc_id}: {exc}")
            continue
        digest = sha256_file(sortie)
        relatif = relative_to(instance.root("workspace"), sortie)
        couverture.append(
            {
                **base,
                "statut": "MARKDOWN_OK",
                "raison": "",
                "markdown_path": relatif,
                "markdown_sha256": digest,
                "char_count": str(len(corps)),
                "identites_remplacees": str(stats["identites_remplacees"]),
                "remplacements_annuaire": str(stats["remplacements_annuaire"]),
                "alias_distincts": str(stats["alias_distincts"]),
                "categories": str(stats["categories"]),
                "suspects_residuels": str(stats["suspects_residuels"]),
            }
        )
        for forme, occurrences in sorted(residuels.items(), key=lambda item: -item[1]):
            suspects_rows.append(
                {
                    "doc_id": doc_id,
                    "genere_le": now,
                    "forme": forme,
                    "occurrences": str(occurrences),
                    "motif": "suspect_non_caviarde",
                    "racine_normalisee": racine_de_forme(forme),
                    "nb_documents": "",
                    "appariement_propose": "",
                }
            )
        for forme, occurrences in sorted(ambigus.items(), key=lambda item: -item[1]):
            suspects_rows.append(
                {
                    "doc_id": doc_id,
                    "genere_le": now,
                    "forme": forme,
                    "occurrences": str(occurrences),
                    "motif": "patronyme_ambigu_lexique",
                    "racine_normalisee": racine_de_forme(forme),
                    "nb_documents": "",
                    "appariement_propose": "",
                }
            )
        _update_document_row(
            instance,
            doc_id,
            {
                "corpus_md_statut": "MARKDOWN_OK",
                "corpus_md_path": relatif,
                "corpus_md_sha256": digest,
            },
        )
        produits += 1

    registre.sauvegarde()
    if map_change:
        write_csv(map_path, map_state[0], map_state[1])
    couverture_path = _corpus_coverage_path(instance)
    write_csv(couverture_path, CORPUS_COVERAGE_FIELDS, couverture)
    if suspects_rows:
        suspects_rows = complete_la_file(suspects_rows, entrees_annuaire)
        write_csv(_corpus_suspects_path(instance), CORPUS_SUSPECT_FIELDS, suspects_rows)
    statuts = Counter(item.get("statut", "") for item in couverture)
    raisons = Counter(item.get("raison", "") for item in couverture if item.get("raison"))
    run.log_action(
        "corpus_caviarde_markdown",
        couverture_path,
        f"documents={len(couverture)}; derives={produits}; sans_derive={statuts.get('SANS_DERIVE', 0)}",
    )
    motifs = motifs_de_la_fabrique(couverture, annuaire_personnes=len(entrees_annuaire))
    return {
        "status": statut_de_la_fabrique(motifs),
        "documents": len(couverture),
        "markdown_count": produits,
        "sans_derive": statuts.get("SANS_DERIVE", 0) + statuts.get("ECHEC_DERIVATION", 0),
        "statuts": dict(statuts),
        "raisons": dict(raisons),
        "couverture": str(couverture_path),
        "corpus_dir": str(_corpus_markdown_dir(instance)),
        "annuaire": str(annuaire_path(instance)),
        "annuaire_personnes": len(entrees_annuaire),
        "sel_empreinte": corpus_salt_fingerprint(salt),
        "identites_remplacees": sum(int(item.get("identites_remplacees") or 0) for item in couverture),
        "remplacements_annuaire": sum(int(item.get("remplacements_annuaire") or 0) for item in couverture),
        "alias_distincts": len({row.get("alias", "") for row in map_state[1] if row.get("alias")}),
        "suspects_residuels": sum(int(item.get("suspects_residuels") or 0) for item in couverture),
        "motifs_alerte": motifs,
    }


def build_markdown_corpus_if_enabled(
    instance: InstanceConfig,
    run: RunContext,
) -> dict[str, object]:

    if not corpus_markdown_enabled(instance):
        return {
            "status": STATUT_DESACTIVE,
            "raison": "settings.corpus_caviarde.enabled absent ou faux",
            "motifs_alerte": [],
        }
    return build_markdown_corpus(instance, run)


def _corpus_map_rows(path: Path) -> tuple[list[str], list[dict[str, str]], dict[tuple[str, str], str]]:
    fields, rows = _load_map(path)
    index = {
        (row.get("category", ""), row.get("original_value", "")): row.get("alias", "")
        for row in rows
    }
    return fields, rows, index
