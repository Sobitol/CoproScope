from __future__ import annotations

import re

from pathlib import Path

from ._resolutions_calibrage import _blocs, _marqueurs
from .ancres.libelle import REPLI_DOC_ENTIER, ag_id_libelle
from ._resolutions_cloture import CLOTURE_LARGE_RE, ancres, issues_muettes
from ._resolutions_extraction import Resolution, parse_resolutions, sequence_gaps
from ._resolutions_qualification import fenetre_validite
from ._resolutions_seuils import SEUILS_SUIVIS, seuils_en_vigueur
from .lisibilite import texte_utile
from ._resolutions_motifs import (
    ETAT_CONSTATEE,
    TETE_DOCUMENT,
    TITRE_PV_RE,
    ETAT_PROJETEE,
    ISSUE_ENONCEE_NON_LUE,
    ISSUE_NON_RECONNUE,
    MINIMUM_SERIE,
    ORIGINE_EXTRAIT,
    RESULTAT_PROJET,
    PAS_DE_VOTE,
    REPORTEE,
    RESOLUTION_FIELDS,
    SANS_ISSUE,
    SANS_OBJET,
    VOTE_SANS_FORMULE,
)

def coherence(text: str, resolutions: list[Resolution]) -> dict[str, object]:
    marques = _marqueurs(text)
    positions = [pos for _, pos in marques]
    clotures = len(ancres(text)[0])
    non_lues = sum(1 for r in resolutions if r.resultat == ISSUE_ENONCEE_NON_LUE)
    if not positions:
        return {
            "clotures_dans_le_texte": clotures,
            "clotures_perdues": clotures,
            "segments_fusionnes": 0,
            "issues_enoncees_non_lues": non_lues,
            "extraction_complete": clotures == 0,
        }
    perdues = len(ancres(text[: positions[0]])[0])
    fusionnes = sum(
        1 for bloc in _blocs(text, positions) if len(CLOTURE_LARGE_RE.findall(bloc)) > 1
    )
    return {
        "clotures_dans_le_texte": clotures,
        "clotures_perdues": perdues,
        "segments_fusionnes": fusionnes,
        "issues_enoncees_non_lues": non_lues,
        "extraction_complete": perdues == 0 and fusionnes == 0 and non_lues == 0,
    }


def summarize(resolutions: list[Resolution]) -> dict[str, object]:
    return {
        "total": len(resolutions),
        "adoptees": sum(1 for r in resolutions if r.resultat == "ADOPTEE"),
        "rejetees": sum(1 for r in resolutions if r.resultat == "REJETEE"),
        "sans_objet": sum(1 for r in resolutions if r.resultat == SANS_OBJET),
        "reportees": sum(1 for r in resolutions if r.resultat == REPORTEE),
        "pas_de_vote": sum(1 for r in resolutions if r.resultat == PAS_DE_VOTE),
        "vote_sans_formule": sum(1 for r in resolutions if r.resultat == VOTE_SANS_FORMULE),
        "sans_issue": sum(1 for r in resolutions if r.resultat == SANS_ISSUE),
        "issue_enoncee_non_lue": sum(
            1 for r in resolutions if r.resultat == ISSUE_ENONCEE_NON_LUE
        ),
        "issue_non_reconnue": sum(
            1 for r in resolutions if r.resultat == ISSUE_NON_RECONNUE
        ),
        "passerelle_citee": sum(1 for r in resolutions if r.passerelle_citee),
        "passerelle_utilisee": sum(1 for r in resolutions if r.passerelle_utilisee),
        "trous_sequence": sequence_gaps(resolutions),
        "confiance_faible": sum(1 for r in resolutions if r.confiance == "faible"),
    }


def resolution_id(ag_id: str, numero: int, sous_numero: str = "") -> str:
    return f"{ag_id}-R{numero:03d}" + (f".{int(sous_numero):02d}" if sous_numero else "")


def to_rows(
    resolutions: list[Resolution],
    *,
    ag_id: str,
    doc_id: str,
    date_ag: str = "",
    etat: str = ETAT_CONSTATEE,
    origine: str = ORIGINE_EXTRAIT,
) -> list[dict[str, str]]:
    projet = etat == ETAT_PROJETEE
    rows: list[dict[str, str]] = []
    for res in resolutions:
        if date_ag and res.qualifications:
            res.valide_du, res.valide_au = fenetre_validite(date_ag, res.duree_mois)
        rows.append(
            {
                "resolution_id": resolution_id(ag_id, res.numero, res.sous_numero),
                "ag_id": ag_id,
                "doc_id": doc_id,
                "numero": str(res.numero),
                "sous_numero": res.sous_numero,
                "objet": res.objet,
                "majorite_annoncee": res.majorite_annoncee,
                "passerelle_citee": "oui" if res.passerelle_citee else "non",
                "passerelle_utilisee": "oui" if res.passerelle_utilisee else "non",
                "majorite_appliquee": res.majorite_appliquee,
                "resultat": RESULTAT_PROJET if projet else res.resultat,
                "voix_relevees": "" if projet else ";".join(res.voix_relevees),
                "voix_pour": "" if projet else res.voix_pour,
                "voix_contre": "" if projet else res.voix_contre,
                "voix_abstention": "" if projet else res.voix_abstention,
                "base_voix": "" if projet else res.base_voix,
                "position": str(res.position),
                "numerotation": res.numerotation,
                "decision_actee": res.decision_actee,
                "qualifications": ";".join(res.qualifications),
                "duree_mois": "" if res.duree_mois is None else str(res.duree_mois),
                "montant_seuil": res.montant_seuil,
                "montant_intitule": res.montant_intitule,
                "duree_intitule": "" if res.duree_intitule is None else str(res.duree_intitule),
                "divergences": " | ".join(res.divergences),
                "valide_du": res.valide_du,
                "valide_au": res.valide_au,
                "etat": etat,
                "origine": origine,
                "confiance": res.confiance,
            }
        )
    return rows


def parse_file(path: Path) -> list[Resolution]:
    return parse_resolutions(Path(path).read_text(encoding="utf-8", errors="replace"))


def _text_of(instance, row: dict[str, str]) -> str:
    text_path = row.get("text_path")
    if not text_path:
        return ""
    path = instance.root("workspace") / text_path
    if not path.exists():
        return ""
    return texte_utile(path.read_text(encoding="utf-8", errors="ignore"))


def _ag_id(row: dict[str, str]) -> str:
    date = (row.get("suspected_date") or "").strip()
    return ag_id_libelle(date, row.get("doc_id", "INCONNU"), repli=REPLI_DOC_ENTIER)


NATURE_PV = "PV_AG"
NATURE_CONVOCATION = "CONVOCATION"
NATURE_DEMANDE = "DEMANDE_INSCRIPTION"
NATURE_AUTRE = "AUTRE"

NATURE_PV_ISSUES_NON_LUES = "PV_AG_ISSUES_NON_LUES"

MINIMUM_ANCRES = MINIMUM_SERIE


DEMANDE_INSCRIPTION_RE = re.compile(
    r"(?i)(?:demande|demandent?|sollicite|notification)[^.\n]{0,80}"
    r"inscription[^.\n]{0,80}ordre\s+du\s+jour"
    r"|inscription\s+(?:de\s+|des\s+)?(?:questions?|r[ée]solutions?|points?)"
    r"[^.\n]{0,60}ordre\s+du\s+jour"
)


def nature_assemblee(text: str) -> str:
    if "solution" not in text and "SOLUTION" not in text:
        return NATURE_AUTRE
    tete = text[:TETE_DOCUMENT]
    if DEMANDE_INSCRIPTION_RE.search(tete) and not TITRE_PV_RE.search(tete):
        return NATURE_DEMANDE
    if len(ancres(text)[0]) >= MINIMUM_ANCRES:
        return NATURE_PV
    marques = _marqueurs(text)
    if issues_muettes(text, marques, [r.resultat for r in parse_resolutions(text)])["muet"]:
        return NATURE_PV_ISSUES_NON_LUES
    if len(marques) >= MINIMUM_ANCRES:
        return NATURE_CONVOCATION
    return NATURE_AUTRE


CLES_RESOLUTIONS = ("resolution_id", "etat", "origine")


def collisions_de_cle(
    lignes: list[dict[str, str]],
    cles: tuple[str, ...] = CLES_RESOLUTIONS,
) -> dict[tuple[str, ...], int]:
    vues: dict[tuple[str, ...], int] = {}
    for ligne in lignes:
        cle = tuple(str(ligne.get(nom, "") or "") for nom in cles)
        vues[cle] = vues.get(cle, 0) + 1
    return {cle: n for cle, n in vues.items() if n > 1}


def build_register(instance, run) -> dict[str, object]:
    import sqlite3

    from ..core.common import read_csv
    from ..vault.gouvernance_store import (
        GouvernanceStoreIndisponible,
        remplacer_pour_documents,
    )

    _, docs = read_csv(instance.register("documents"))
    rows: list[dict[str, str]] = []
    lus = 0
    sans_texte = 0
    sans_resolution = 0
    incomplets: list[tuple[str, int]] = []
    doc_ids: list[str] = []
    convocations = 0
    demandes: list[str] = []
    issues_non_lues: list[str] = []
    verdicts_issues: list[str] = []
    etiquetes_pv = 0
    ecartes_malgre_etiquette: list[str] = []
    for doc in docs:
        text = _text_of(instance, doc)
        etiquette_pv = doc.get("document_type") == "PV_AG"
        etiquetes_pv += 1 if etiquette_pv else 0
        if not text.strip():
            sans_texte += 1 if etiquette_pv else 0
            continue
        nature = nature_assemblee(text)
        if nature == NATURE_CONVOCATION:
            convocations += 1
            continue
        if nature == NATURE_DEMANDE:
            demandes.append(doc.get("doc_id", ""))
            continue
        if nature not in (NATURE_PV, NATURE_PV_ISSUES_NON_LUES):
            if etiquette_pv:
                ecartes_malgre_etiquette.append(doc.get("doc_id", ""))
            continue
        found = parse_resolutions(text)
        diagnostic = issues_muettes(
            text, _marqueurs(text), [r.resultat for r in found]
        )
        if diagnostic["muet"]:
            issues_non_lues.append(doc.get("doc_id", ""))
            verdicts_issues.append(diagnostic["verdict"])
        if not found:
            sans_resolution += 1
            continue
        lus += 1
        doc_ids.append(doc.get("doc_id", ""))
        coh = coherence(text, found)
        if not coh["extraction_complete"]:
            incomplets.append(
                (doc.get("doc_id", ""), coh["clotures_perdues"] + coh["segments_fusionnes"])
            )
        rows.extend(
            to_rows(
                found,
                ag_id=_ag_id(doc),
                doc_id=doc.get("doc_id", ""),
                date_ag=(doc.get("suspected_date") or "")[:10],
            )
        )

    ecrasees = collisions_de_cle(rows)
    try:
        soumises = remplacer_pour_documents(instance, RESOLUTION_FIELDS, rows, doc_ids)
    except GouvernanceStoreIndisponible as exc:
        if run is not None:
            run.log_run("WARN", f"resolutions: {exc}")
        return {"coffre_non_declare": True, "resolutions": 0}
    except sqlite3.OperationalError as exc:
        if run is not None:
            run.log_run("WARN", f"resolutions: ecriture refusee par le coffre - {exc}")
        return {"coffre_refuse_l_ecriture": str(exc), "resolutions": 0}
    resume = {
        "pv_lus": lus,
        "pv_sans_couche_texte": sans_texte,
        "pv_sans_resolution_detectee": sans_resolution,
        "resolutions": soumises - sum(n - 1 for n in ecrasees.values()),
        "resolutions_construites": len(rows),
        "resolutions_ecrasees": sorted(
            f"{cle[0]} ({n} lignes pour une seule cle)" for cle, n in ecrasees.items()
        ),
        "pv_extraction_incomplete": [d for d, _ in incomplets],
        "convocations_ecartees": convocations,
        "demandes_inscription_ecartees": demandes,
        "pv_issues_non_lues": issues_non_lues,
        "verdicts_issues_non_lues": verdicts_issues,
        "etiquetes_pv_ag": etiquetes_pv,
        "etiquetes_pv_sans_resolution": ecartes_malgre_etiquette,
    }
    resume["motifs_alerte"] = _motifs_alerte(resume)
    if run is not None:
        niveau = "WARN" if resume["motifs_alerte"] else "OK"
        cause = " ; ".join(resume["motifs_alerte"])
        entete = f"resolutions ({cause})" if cause else "resolutions"
        run.log_run(niveau, f"{entete}: {resume}")
    return resume


def _motifs_alerte(resume: dict[str, object]) -> list[str]:
    motifs: list[str] = []
    ecrasees = resume.get("resolutions_ecrasees") or []
    if ecrasees:
        motifs.append(f"{len(ecrasees)} cles de resolution ecrasees")
    demandes = resume.get("demandes_inscription_ecartees") or []
    if demandes:
        motifs.append(f"{len(demandes)} demandes d'inscription ecartees")
    muets = resume.get("pv_issues_non_lues") or []
    if muets:
        motifs.append(
            f"{len(muets)} proces-verbaux enoncent des issues que la chaine ne lit pas"
        )
    return motifs
