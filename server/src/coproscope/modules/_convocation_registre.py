from __future__ import annotations

from pathlib import Path

from ..vault import gouvernance_store
from . import _convocation_cles as cles
from . import _convocation_store as store
from ._convocation_controles import controles
from ._convocation_calibrage import calibrer
from ._convocation_extraction import Convocation, parse_convocation
from ._convocation_nature import ETAT_CONSTATEE, ETAT_ILLISIBLE, nature_du_document
from ._convocation_transmissions import transmissions_emboitees
from ._convocation_motifs import (
    CONVOCATION_FIELDS,
    DECLARATION_FIELDS,
    DEVIS_CITE_FIELDS,
    ORIGINE_CORRIGE,
    ORIGINE_EXTRAIT,
)
from .lisibilite import pages_du_referentiel

TYPE_CONVOCATION = "Convocation_AG"

TYPES_CANDIDATS = frozenset(
    {
        "Convocation_AG",
        "PV_AG",
        "Annexe_AG",
        "A_CLASSER",
    }
)


SEUIL_COUCHE_TEXTE = 50


def _porte_du_texte(pages: list[str]) -> bool:
    return sum(len(page.strip()) for page in pages) >= SEUIL_COUCHE_TEXTE


def pages_du_document(instance, row: dict[str, str]) -> list[str]:
    original = (row.get("original_path") or "").strip()
    if original and original.lower().endswith(".pdf"):
        chemin = Path(original)
        if not chemin.is_absolute():
            chemin = instance.root("workspace") / original
        if chemin.exists():
            pages = _pages_pdf(chemin)
            if _porte_du_texte(pages):
                return pages
    pages = pages_du_referentiel(_texte_extrait(instance, row))
    return pages if _porte_du_texte(pages) else []


def _pages_pdf(chemin: Path) -> list[str]:
    try:
        import fitz
    except ImportError:
        return []
    try:
        document = fitz.open(chemin)
    except Exception:
        return []
    try:
        return [document[index].get_text() for index in range(len(document))]
    finally:
        document.close()


def _texte_extrait(instance, row: dict[str, str]) -> str:
    chemin_relatif = row.get("text_path")
    if not chemin_relatif:
        return ""
    chemin = instance.root("workspace") / chemin_relatif
    if not chemin.exists():
        return ""
    return chemin.read_text(encoding="utf-8", errors="ignore")


def _convocation_id(row: dict[str, str]) -> str:
    return cles.convocation_id(row.get("doc_id", ""))


def lignes_devis(convocation: Convocation, *, convocation_id: str, doc_id: str) -> list[dict[str, str]]:
    return [
        {
            "devis_cite_id": cles.devis_cite_id(convocation_id, devis.numero, devis.sous_numero),
            "convocation_id": convocation_id,
            "doc_id": doc_id,
            "ag_date": convocation.ag_date,
            "numero": str(devis.numero),
            "sous_numero": str(devis.sous_numero),
            "objet": devis.objet,
            "entreprise": devis.entreprise,
            "montant_ttc": devis.montant_ttc,
            "etat_prix": devis.etat_prix,
            "montant_intitule": devis.montant_intitule,
            "discordance_intitule_corps": "oui" if devis.discordance_intitule_corps else "non",
            "majorite_annoncee": devis.majorite_annoncee,
            "cle_repartition": devis.cle_repartition,
            "avis_cs_affirme": "oui" if devis.avis_cs_affirme else "non",
            "analyse_offres_affirmee": "oui" if devis.analyse_offres_affirmee else "non",
            "page": str(devis.page),
            "origine": ORIGINE_EXTRAIT,
        }
        for devis in convocation.devis
    ]


def lignes_declarations(convocation: Convocation, *, convocation_id: str, doc_id: str) -> list[dict[str, str]]:
    lignes = []
    for rang, declaration in enumerate(convocation.declarations, start=1):
        lignes.append(
            {
                "declaration_id": f"{convocation_id}-DECL{rang:02d}",
                "convocation_id": convocation_id,
                "doc_id": doc_id,
                "nature": declaration.nature,
                "ag_visee": declaration.ag_visee,
                "questions_visees": ";".join(declaration.questions_visees),
                "portee": declaration.portee,
                "page": str(declaration.page),
                "origine": ORIGINE_EXTRAIT,
            }
        )
    return lignes


TEMOIN_DEVIS = ("entreprise", "montant_ttc")


def confronter(
    anciennes: list[dict[str, str]],
    nouvelles: list[dict[str, str]],
    *,
    cle: str,
    temoin: tuple[str, ...],
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    par_cle = {ligne[cle]: ligne for ligne in anciennes if ligne.get(cle)}
    a_ecrire: list[dict[str, str]] = []
    divergences: list[dict[str, str]] = []
    for ligne in nouvelles:
        ancienne = par_cle.get(ligne[cle])
        if ancienne is None:
            a_ecrire.append(ligne)
            continue
        ecarts = {
            champ: (ancienne.get(champ, ""), ligne.get(champ, ""))
            for champ in temoin
            if ancienne.get(champ, "") != ligne.get(champ, "")
        }
        if not ecarts:
            a_ecrire.append(ancienne if ancienne.get("origine") == ORIGINE_CORRIGE else ligne)
            continue
        divergences.append(
            {
                "cle": ligne[cle],
                "origine_conservee": ancienne.get("origine", ORIGINE_EXTRAIT),
                "ecarts": "; ".join(f"{c}: {a!r} -> {n!r}" for c, (a, n) in ecarts.items()),
            }
        )
        a_ecrire.append(ancienne if ancienne.get("origine") == ORIGINE_CORRIGE else ligne)
    disparues = sorted(set(par_cle) - {ligne[cle] for ligne in nouvelles})
    for cle_disparue in disparues:
        divergences.append(
            {
                "cle": cle_disparue,
                "origine_conservee": par_cle[cle_disparue].get("origine", ORIGINE_EXTRAIT),
                "ecarts": "objet absent de la nouvelle lecture",
            }
        )
    return a_ecrire, divergences


def _ce_que_la_cle_jetterait(
    lots: dict[str, list[dict[str, str]]],
) -> tuple[set[str], list[dict[str, object]]]:
    refuses: set[str] = set()
    nommees: list[dict[str, object]] = []
    for table, lignes in lots.items():
        colonnes_cle = store.TABLES[table][0]
        for cle, nombre in gouvernance_store.collisions_de_cle(lignes, colonnes_cle).items():
            documents = sorted(
                {
                    ligne.get("doc_id", "")
                    for ligne in lignes
                    if tuple(str(ligne.get(nom, "") or "") for nom in colonnes_cle) == cle
                }
            )
            refuses.update(documents)
            nommees.append(
                {"table": table, "cle": cle[0], "lignes": nombre, "documents": documents}
            )
    return refuses, nommees


def _motifs_convocations(
    sans_texte, ancrage_degrade, ecartes, divergences, *, refuses=(), passage=None
) -> list[str]:
    motifs: list[str] = []
    if sans_texte:
        motifs.append(
            f"{len(sans_texte)} convocations sans couche texte: rien n'y a ete lu"
        )
    if ancrage_degrade:
        motifs.append(
            f"{len(ancrage_degrade)} ancrages degrades sur page unique: "
            "l'ordre du jour n'est pas situe dans le document"
        )
    if divergences:
        motifs.append(f"{len(divergences)} divergences entre l'intitule et le corps")
    ecartes_total = sum(len(v) if isinstance(v, (list, tuple)) else int(v or 0) for v in (ecartes or {}).values())
    if ecartes_total:
        motifs.append(f"{ecartes_total} documents ecartes par nature")
    if refuses:
        motifs.append(
            f"{len(refuses)} documents non ecrits: leur lecture revendique deux fois "
            "une meme cle, et l'ecriture en aurait garde une en jetant les autres"
        )
    comptes = list((passage or {}).values())
    sans_relecture = sum(compte.get("dont_sans_relecture", 0) for compte in comptes)
    if sans_relecture:
        motifs.append(
            f"{sans_relecture} lignes derivees d'une autre cle jetees sans relecture "
            "de leur document"
        )
    gardees = sum(compte.get("corrections_gardees", 0) for compte in comptes)
    if gardees:
        motifs.append(
            f"{gardees} corrections humaines gardees sous une cle que la formule ne "
            "donne plus: leur nouvelle cle ne se calcule pas, ou une autre l'occupe"
        )
    return motifs


def _motifs_des_envois(projets_absents, ambigus) -> list[str]:
    motifs: list[str] = []
    if projets_absents:
        motifs.append(
            f"{len(projets_absents)} convocations annoncent des sous-points sans projets de "
            "resolution, et sans envoi plus complet au dossier: aucun devis n'y est lu"
        )
    if ambigus:
        motifs.append(
            f"{len(ambigus)} documents ouvrent plusieurs envois qui ne s'emboitent pas: "
            "rattaches a aucun"
        )
    return motifs


def reconstruire(instance, run=None) -> dict[str, object]:
    return build_register(instance, run, reconstruire=True)


def build_register(instance, run=None, *, reconstruire: bool = False) -> dict[str, object]:
    from ..core.common import read_csv

    try:
        store.store_path(instance)
    except store.GouvernanceStoreIndisponible as absence:
        if run is not None:
            run.log_run("WARN", f"convocation: coffre de gouvernance indisponible - {absence}")
        return {"coffre_non_declare": True, "convocations_lues": 0, "devis_cites": 0}

    _, documents = read_csv(instance.register("documents"))
    candidats, doc_ids_ambigus = cles.une_ligne_par_document(
        row for row in documents if row.get("document_type") in TYPES_CANDIDATS
    )
    lignes_conv: list[dict[str, str]] = []
    devis: list[dict[str, str]] = []
    declarations: list[dict[str, str]] = []
    doc_ids: list[str] = []
    sans_texte: list[str] = []
    ancrage_degrade: list[str] = []
    resume_controles: dict[str, object] = {}
    textes: dict[str, str] = {}
    sans_projets: dict[str, int] = {}

    ecartes: dict[str, list[str]] = {}
    for row in candidats:
        pages = pages_du_document(instance, row)
        doc_id = row.get("doc_id", "")
        if not pages:
            sans_texte.append(doc_id)
            continue
        nature = nature_du_document(pages, calibrer(pages))
        if nature.etat in (ETAT_CONSTATEE, ETAT_ILLISIBLE):
            ecartes.setdefault(nature.etat, []).append(doc_id)
            continue
        if len(pages) == 1:
            ancrage_degrade.append(doc_id)
        doc_ids.append(doc_id)
        convocation_id = _convocation_id(row)
        lue = parse_convocation(pages, ag_date=(row.get("suspected_date") or "")[:10])
        textes[doc_id] = "\n".join(pages)
        if not lue.projets_delimites:
            sans_projets[doc_id] = lue.sous_points_ordre_du_jour
        verifs = controles(lue)
        resume_controles[convocation_id] = verifs
        devis.extend(lignes_devis(lue, convocation_id=convocation_id, doc_id=doc_id))
        declarations.extend(lignes_declarations(lue, convocation_id=convocation_id, doc_id=doc_id))
        lignes_conv.append(
            {
                "convocation_id": convocation_id,
                "doc_id": doc_id,
                "ag_date": lue.ag_date,
                "points_ordre_du_jour": str(lue.points_ordre_du_jour),
                "sous_points": str(lue.sous_points_ordre_du_jour),
                "devis_cites": str(len(lue.devis)),
                "devis_quantifies": str(verifs["quantification"]["quantifies"]),
                "annexes_citees": ";".join(str(n) for n in lue.annexes_citees),
                "declarations": str(len(lue.declarations)),
                "extraction_complete": "oui" if verifs["extraction_complete"] else "non",
                "origine": ORIGINE_EXTRAIT,
            }
        )

    partielles, emboitements_ambigus = transmissions_emboitees(textes)
    lignes_conv, devis, declarations = (
        [ligne for ligne in lot if ligne["doc_id"] not in partielles]
        for lot in (lignes_conv, devis, declarations)
    )
    rattachees = {cles.convocation_id(doc_id) for doc_id in partielles}
    resume_controles = {c: v for c, v in resume_controles.items() if c not in rattachees}

    refuses, cles_en_collision = _ce_que_la_cle_jetterait(
        {"convocations": lignes_conv, "devis_cites": devis, "declarations_ag": declarations}
    )
    if refuses:
        lignes_conv = [ligne for ligne in lignes_conv if ligne["doc_id"] not in refuses]
        devis = [ligne for ligne in devis if ligne["doc_id"] not in refuses]
        declarations = [ligne for ligne in declarations if ligne["doc_id"] not in refuses]
        doc_ids = [doc_id for doc_id in doc_ids if doc_id not in refuses]
        refusees = {cles.convocation_id(doc_id) for doc_id in refuses}
        resume_controles = {c: v for c, v in resume_controles.items() if c not in refusees}

    passage = cles.passer_a_la_cle_du_document(instance, relus=doc_ids, tout=reconstruire)

    anciens_devis = [
        ligne for ligne in store.lire(instance, "devis_cites")
        if ligne.get("doc_id", "") not in refuses and ligne.get("doc_id", "") not in partielles
    ]
    devis, divergences = confronter(
        anciens_devis, devis, cle="devis_cite_id", temoin=TEMOIN_DEVIS
    )

    store.remplacer_pour_documents(instance, "convocations", CONVOCATION_FIELDS, lignes_conv, doc_ids)
    store.remplacer_pour_documents(instance, "devis_cites", DEVIS_CITE_FIELDS, devis, doc_ids)
    store.remplacer_pour_documents(
        instance, "declarations_ag", DECLARATION_FIELDS, declarations, doc_ids
    )

    projets_absents = sorted(doc_id for doc_id in sans_projets if doc_id not in partielles)
    sous_points_sans_projets = [d for d in projets_absents if sans_projets[d]]
    resume = {
        "convocations_lues": len(lignes_conv),
        "convocations_sans_couche_texte": sans_texte,
        "ancrage_degrade_page_unique": ancrage_degrade,
        "motifs_alerte": _motifs_convocations(
            sans_texte, ancrage_degrade, ecartes, divergences, refuses=refuses, passage=passage
        ) + _motifs_des_envois(sous_points_sans_projets, emboitements_ambigus),
        "transmissions_partielles": dict(sorted(partielles.items())),
        "emboitements_ambigus": emboitements_ambigus,
        "projets_absents": projets_absents,
        "devis_cites": len(devis),
        "declarations": len(declarations),
        "ecartes_par_nature": ecartes,
        "divergences": divergences,
        "controles": resume_controles,
        "documents_refuses": sorted(refuses),
        "cles_en_collision": cles_en_collision,
        "doc_ids_ambigus": doc_ids_ambigus,
        "passage_a_la_cle_du_document": passage,
    }
    if run is not None:
        motifs = resume["motifs_alerte"]
        run.log_run(
            "WARN" if motifs else "OK",
            f"convocation: {len(lignes_conv)} lue(s), {len(devis)} devis, {len(divergences)} divergence(s)"
            + (f" ; {' ; '.join(motifs)}" if motifs else ""),
        )
    return resume
