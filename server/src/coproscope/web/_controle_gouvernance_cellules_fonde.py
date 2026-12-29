from __future__ import annotations

from typing import Any
from ..modules._actes_dates import DateNonOrdonnable, date_iso
from ..modules._pont_actes_lignes import ancre_lisible
from ..modules._actes_seuils_normes import NORME_CONCURRENCE, NORME_CONSULTATION_CS, NORME_NON_ATTRIBUEE, NORMES_SEUIL
from ..modules._actes_typologie import CTRL_AVIS_CS, CTRL_RAPPORT_CS, CTRL_SEUIL, controle_applicable
from ..modules._actes_vocabulaire import REL_AVIS_CS, REL_RAPPORT_CS
from ._controle_gouvernance_franchissement import franchissement, phrase_de_franchissement
from ._controle_gouvernance_acces_piece import chemin_de_piece, date_lisible
from ._controle_gouvernance_pointage import bulle_annexe, bulle_devis
from ._controle_gouvernance_vocabulaire import FORCE_VERS_STATUT, NATURES, RESULTATS, _cellule, reponse_de


_L_RESOLUTION = {
    "nom": "Texte de la décision",
    "court": {"disponible": "texte lu", "confirmer": "issue non lue", "manquante": "aucun acte trouvé"},
    "disponible": "Le procès-verbal énonce ce qui s'est passé, y compris quand ce qui s'est passé est qu'il n'y a pas eu de vote.",
    "confirmer": "Des voix sont comptées et l'issue n'a pas été lue dans le procès-verbal. Elle a pu être écrite "
                 "autrement : il faut ouvrir la pièce, et rien n'autorise à conclure à l'adoption tant qu'elle n'est pas lue.",
    "manquante": "Aucun acte d'autorisation trouvé pour cet objet.",
}
_ISSUE_PAR_RESULTAT = {
    "VOTE_SANS_FORMULE": (_L_RESOLUTION["court"]["confirmer"], _L_RESOLUTION["confirmer"]),
    "SANS_ISSUE_TRACEE": ("ni voix ni issue lues", "CoproScope n'a lu ni voix ni issue pour cette résolution dans le procès-verbal. "
                          "Elles ont pu être écrites autrement : il faut ouvrir la pièce."),
    "ISSUE_NON_LUE": ("", "Une issue est écrite au procès-verbal et CoproScope n'a pas su la lire. Il faut ouvrir la pièce : "
                          "ne rien conclure sur l'adoption tant qu'elle n'est pas lue."),
}
_L_AVIS = {
    "nom": "Avis du conseil syndical",
    "court": {"disponible": "avis rattaché", "confirmer": "avis à confirmer", "manquante": "aucun avis rattaché"},
    "disponible": "Compte rendu fourni, rattaché à cette décision.",
    "confirmer": "Avis déclaré, sans pièce à l'appui.",
    "manquante": "Aucun avis rattaché dans CoproScope. Cela ne dit pas que la consultation de l'article 21 alinéa 2 n'a pas eu lieu.",
}
_L_RAPPORT = {
    "nom": "Rapport annuel du conseil syndical",
    "court": {"disponible": "rapport rattaché", "confirmer": "rapport à confirmer", "manquante": "aucun rapport rattaché"},
    "disponible": "Le rapport annuel est rattaché.",
    "confirmer": "Rapport déclaré, sans pièce à l'appui.",
    "manquante": "Aucun rapport rattaché. Il est notifié avec l'ordre du jour.",
    "non_recherchee": "CoproScope ne cherche pas encore les rapports du conseil syndical. Il ne sait donc pas si la décision en a un, ni s'il est au dossier.",
}
_L_SEUIL_CONSULTATION_CS = {
    "nom": "Seuil de consultation du conseil syndical",
    "court": {"disponible": "seuil rattaché", "confirmer": "seuil à confirmer", "manquante": "aucun seuil rattaché",
              "non_tranche": "seuil non tranché"},
    "disponible": "Le montant à partir duquel la consultation du conseil syndical est obligatoire est rattaché à cet acte.",
    "confirmer": "Seuil de consultation déclaré, sans pièce à l'appui.",
    "manquante": "Aucun montant déclenchant la consultation du conseil syndical n'est rattaché à cet acte.",
}
_L_SEUIL_CONCURRENCE = {
    "nom": "Seuil de mise en concurrence",
    "court": {"disponible": "seuil rattaché", "confirmer": "seuil à confirmer", "manquante": "aucun seuil rattaché",
              "non_tranche": "seuil non tranché"},
    "disponible": "Le montant à partir duquel la mise en concurrence est obligatoire est rattaché à cet acte.",
    "confirmer": "Seuil de mise en concurrence déclaré, sans pièce à l'appui.",
    "manquante": "Aucun montant déclenchant la mise en concurrence n'est rattaché à cet acte.",
}
_L_SEUIL_NON_ATTRIBUE = {
    "nom": "Seuil rattaché, norme non attribuée",
    "court": {"disponible": "seuil rattaché, norme non attribuée", "confirmer": "seuil déclaré, norme non attribuée",
              "manquante": "aucun seuil rattaché", "non_tranche": "seuil non tranché"},
    "disponible": "Un montant de seuil est rattaché à cet acte, sans que l'obligation qu'il déclenche ait été identifiée.",
    "confirmer": "Un montant de seuil est déclaré sans pièce, et sans que l'obligation qu'il déclenche ait été identifiée.",
    "manquante": "Aucun montant de seuil n'est rattaché à cet acte.",
}
_PHRASES_PAR_NORME: dict[str, dict[str, str]] = {}

_L_SEUIL_RETIRE = {
    "nom": "Seuils de l'article 21 alinéa 2",
    "disponible": "",
    "confirmer": "",
    "manquante": "",
}

_PHRASES_PAR_NORME.update({
    NORME_CONSULTATION_CS.prefixe: _L_SEUIL_CONSULTATION_CS,
    NORME_CONCURRENCE.prefixe: _L_SEUIL_CONCURRENCE,
    NORME_NON_ATTRIBUEE.prefixe: _L_SEUIL_NON_ATTRIBUE,
})


def _phrases(norme) -> dict[str, str]:
    ecrites = _PHRASES_PAR_NORME.get(norme.prefixe)
    if ecrites:
        return ecrites
    return {
        "nom": norme.libelle,
        "court": {"disponible": "montant rattaché", "confirmer": "montant à confirmer", "manquante": "aucun montant rattaché",
                  "non_tranche": "montant non tranché"},
        "disponible": "Un montant arrêté par l'assemblée pour cette obligation "
                      "est rattaché à cet acte.",
        "confirmer": "Montant déclaré pour cette obligation, sans pièce à l'appui.",
        "manquante": "Aucun montant n'est rattaché à cet acte pour cette obligation.",
    }


def citation(ligne: dict[str, Any], prefixe: str) -> dict[str, Any] | None:
    try:
        concurrentes = int(ligne.get(f"nb_{prefixe}") or 0)
    except (TypeError, ValueError):
        concurrentes = 0
    if concurrentes < 1:
        return None
    page = str(ligne.get(f"src_{prefixe}_page") or "").strip()
    ancre = str(ligne.get(f"src_{prefixe}_ancre") or "").strip()
    doc_id = str(ligne.get(f"src_{prefixe}_doc_id") or "").strip()
    return {
        "doc_id": doc_id,
        "situe": ", ".join(x for x in (f"page {page}" if page else "", ancre) if x),
        "situe_lisible": ", ".join(x for x in (f"page {page}" if page else "", ancre_lisible(ancre)) if x),
        "concurrentes": concurrentes,
        "href": chemin_de_piece(doc_id, page),
    }


def citation_acte(ligne: dict[str, Any]) -> dict[str, Any] | None:
    page = str(ligne.get("src_acte_page") or "").strip()
    ancre = str(ligne.get("src_acte_ancre") or "").strip()
    doc_id = str(ligne.get("doc_id") or "").strip()
    if not (page or ancre or doc_id):
        return None
    return {
        "doc_id": doc_id,
        "situe": ", ".join(x for x in (f"page {page}" if page else "", ancre) if x),
        "situe_lisible": ", ".join(x for x in (f"page {page}" if page else "", ancre_lisible(ancre)) if x),
        "concurrentes": 1,
        "href": chemin_de_piece(doc_id, page),
    }


def _fonde(ligne: dict[str, Any], portee: str) -> list[dict[str, Any]]:
    resolution = _cellule(ligne["cel_resolution"], portee, "", _L_RESOLUTION)
    resultat = str(ligne.get("resultat") or "")
    if resultat in RESULTATS:
        resolution["texte"] = _titre_acte(ligne) + ", " + RESULTATS[resultat].lower()
        if resolution["statut"] not in ("manquante", "non_applicable"):
            reponse, detail = _ISSUE_PAR_RESULTAT.get(resultat, ("", ""))
            resolution["reponse"] = reponse or RESULTATS[resultat].lower()
            resolution["detail"] = detail or resolution["detail"]
    if resolution["statut"] not in ("manquante", "non_applicable"):
        resolution["citation"] = citation_acte(ligne)
    resolution["sous"] = [bulle_annexe(ligne, portee, citation)]
    resolution["partie"] = "resolution"
    resolution["sous"][0]["partie"] = "annexe"

    bulles = [resolution]
    for valeur, controle, relation, libelles, article, prefixe in (
        (ligne["cel_avis_cs"], CTRL_AVIS_CS, REL_AVIS_CS, _L_AVIS,
         "Loi 65-557, article 21 alinéa 2", "avis_cs"),
        (ligne["cel_rapport_cs"], CTRL_RAPPORT_CS, REL_RAPPORT_CS, _L_RAPPORT,
         "Décret 67-223, article 22 alinéa 2", "rapport_cs"),
    ):
        if controle == CTRL_RAPPORT_CS and not controle_applicable(portee, controle):
            continue
        bulle = _cellule(valeur, portee, controle, libelles, legifrance=article,
                         citation=citation(ligne, prefixe), relation=relation)
        bulle["partie"] = "avis" if prefixe == "avis_cs" else "rapport"
        bulles.append(bulle)
    devis = bulle_devis(ligne, portee, citation)
    devis["partie"] = "devis"
    bulles.append(devis)
    return bulles


def _seuil(ligne: dict[str, Any], portee: str) -> list[dict[str, Any]]:
    if FORCE_VERS_STATUT.get(ligne["cel_seuil"]) == "non_applicable":
        bulle = _cellule(
            ligne["cel_seuil"], portee, CTRL_SEUIL, _L_SEUIL_RETIRE,
            legifrance="Loi 65-557, article 21 alinéa 2",
        )
        bulle["norme"] = ""
        return [bulle]

    bulles = [
        _bulle_seuil(ligne, portee, norme.prefixe, _phrases(norme))
        for norme in NORMES_SEUIL
    ]
    if int(_nombre(ligne.get(f"nb_{NORME_NON_ATTRIBUEE.prefixe}")) or 0) >= 1:
        bulles.append(
            _bulle_seuil(ligne, portee, NORME_NON_ATTRIBUEE.prefixe,
                         _phrases(NORME_NON_ATTRIBUEE))
        )
    return bulles


def _bulle_seuil(
    ligne: dict[str, Any], portee: str, prefixe: str, libelles: dict[str, str]
) -> dict[str, Any]:
    bulle = _cellule(
        ligne[f"cel_{prefixe}"], portee, CTRL_SEUIL, libelles,
        legifrance="Loi 65-557, article 21 alinéa 2",
        citation=citation(ligne, prefixe),
    )
    bulle["norme"] = prefixe
    rattaches = int(_nombre(ligne.get(f"nb_{prefixe}")) or 0)
    if rattaches >= 1:
        avant = bulle["texte"]
        bulle["texte"], bulle["statut"], bulle["detail"] = _verdict_seuil(
            rattaches,
            _nombre(ligne.get(f"nb_{prefixe}_ex_aequo")),
            _date_de_deliberation(ligne.get(f"cle_{prefixe}")),
            bulle["texte"],
            bulle["statut"],
        )
        if bulle["texte"] != avant:
            bulle["reponse"] = libelles["court"]["non_tranche"]
        else:
            bulle["reponse"] = reponse_de(bulle["statut"], libelles)
    etat, motif = franchissement(
        ligne.get("montant_autorise"), ligne.get(f"montant_{prefixe}")
    )
    bulle["franchissement"] = etat
    bulle["detail"] += phrase_de_franchissement(etat, motif)
    return bulle


def _date_de_deliberation(valeur: Any) -> str:
    try:
        return date_iso(str(valeur or "").strip())
    except DateNonOrdonnable:
        return ""


def _verdict_seuil(
    rattaches: int,
    a_egalite: float | None,
    votee_le: str,
    texte: str,
    statut: str,
) -> tuple[str, str, str]:
    tranche = rattaches == 1 or (a_egalite is not None and int(a_egalite) == 1)
    if tranche and votee_le:
        rang = (
            f", la plus récente des {rattaches} rattachées à cet acte"
            if rattaches > 1 else ", seule rattachée à cet acte"
        )
        return (
            texte, statut,
            f"Seuil arrêté par la délibération du {votee_le}{rang} : c'est le "
            "dernier vote qui fixe le seuil applicable."
        )
    if tranche:
        return (
            texte, statut,
            "Un seul montant de seuil est rattaché à cet acte. La date de la "
            "délibération qui l'a arrêté n'a pas été lue : il est retenu parce "
            "qu'il est seul, et non parce qu'il serait le plus récent."
        )
    combien = int(a_egalite) if a_egalite is not None else rattaches
    if votee_le:
        cause = (
            f"{combien} montants de seuil ont été arrêtés le même jour, le "
            f"{votee_le}. Le seuil applicable est le dernier voté : deux "
            "délibérations du même jour ne se départagent pas."
        )
    else:
        cause = (
            f"{rattaches} montants de seuil sont rattachés à cet acte, et la "
            "date de la délibération qui les a arrêtés n'a pas été lue. Le "
            "seuil applicable est le dernier voté : sans date, ce classement "
            "ne peut pas être fait."
        )
    return (
        texte + " : non tranché",
        "confirmer",
        cause + " Lequel s'applique n'est donc pas tranché, et l'outil ne "
        "choisit pas à la place de l'assemblée. La source citée ci-dessous "
        "est celle de l'une d'elles.",
    )


def _nombre(valeur: Any) -> float | None:
    if valeur in (None, ""):
        return None
    try:
        return float(valeur)
    except (TypeError, ValueError):
        return None


def _numero_acte(ligne: dict[str, Any]) -> str:
    numero, sous = str(ligne.get("numero") or ""), str(ligne.get("sous_numero") or "")
    return f"{numero}.{sous}" if numero and sous else numero


def _titre_acte(ligne: dict[str, Any]) -> str:
    nature = str(ligne.get("nature") or "")
    if nature == "RESOLUTION_AG":
        marque = _numero_acte(ligne)
        return f"Résolution {marque}" if marque else "Résolution sans numéro lu"
    return NATURES.get(nature, "Acte d'autorisation")


def _source_acte(ligne: dict[str, Any]) -> str:
    date = date_lisible(ligne.get("date_effet"))
    nature = str(ligne.get("nature") or "")
    if not date:
        return "Assemblée dont la date n'a pas été lue"
    if nature == "RESOLUTION_AG":
        return f"Assemblée du {date}"
    if nature == "DECISION_CS_DELEGUEE":
        return f"Décision du {date}"
    return f"Dépense engagée le {date}"
