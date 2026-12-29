from __future__ import annotations

from typing import Any

from . import _controle_gouvernance_constats as C
from ._controle_gouvernance_source import appliquer_filtres

ALERTE_PAR_TON: dict[str, str] = {"danger": "forte", "warn": "oui", "info": "non", "ok": "non"}
RANG_ALERTE: dict[str, int] = {"forte": 0, "oui": 1, "non": 2}

GESTE_PAR_ALERTE: dict[str, str] = {
    "forte": "à instruire d'abord", "oui": "à examiner", "non": "rien à signaler par l'outil",
}

TITRE_COURT: dict[str, str] = {
    "acte_sans_fondement": "Délégation non rattachée dans CoproScope",
    "urgence_jamais_portee": "Ratification non rattachée dans CoproScope",
    "issue_non_enoncee": "Issue du vote non lue dans le procès-verbal",
    "plafond_depasse": "Plafond de délégation franchi",
    "delegation_expiree": "Délégation expirée",
    "obligation_non_tenue": "Suite de la décision non rattachée dans CoproScope",
    "montant_divergent": "Payé autrement que voté",
    "majorite_non_enoncee": "Majorité non lue dans le procès-verbal",
    "acte_sans_execution": "Aucune dépense rattachée",
    "avis_manquant": "Avis du conseil non rattaché",
    "avis_sans_exigence": "Avis du conseil : aucun seuil établi",
    "type_non_reconnu": "Nature de la décision non reconnue",
    "issue_non_lue_a_relire": "Issue non lue par l'outil",
    "rejetee": "Résolution rejetée",
    "pas_de_vote": "Résolution non votée",
    "adoptee": "Adoptée, rien ne la contredit",
}
GESTE: dict[str, str] = {
    "acte_sans_fondement": "à chercher dans les procès-verbaux",
    "urgence_jamais_portee": "à chercher dans les procès-verbaux",
    "issue_non_enoncee": "à lire dans le procès-verbal",
    "plafond_depasse": "à porter en assemblée",
    "delegation_expiree": "à vérifier dans les comptes",
    "obligation_non_tenue": "à chercher dans les procès-verbaux",
    "montant_divergent": "à réclamer au syndic",
    "majorite_non_enoncee": "à lire dans le procès-verbal",
    "acte_sans_execution": "à vérifier dans les comptes",
    "avis_manquant": "à relire par vous",
    "avis_sans_exigence": "rien à réclamer à ce stade",
    "type_non_reconnu": "à relire par vous",
    "issue_non_lue_a_relire": "à relire par vous",
    "rejetee": "à rapprocher des dépenses",
    "pas_de_vote": "à vérifier dans les comptes",
    "adoptee": "rien à signaler par l'outil",
}


def alerte_de(constat: dict[str, Any]) -> str:
    return ALERTE_PAR_TON.get(str(constat.get("ton") or ""), "non")


def signe_de(constat: dict[str, Any]) -> str:
    if alerte_de(constat) == "non":
        return ""
    return "!" if constat.get("source") == C.SOURCE_PIECES else "?"


def _habiller(constat: dict[str, Any]) -> dict[str, str]:
    alerte = alerte_de(constat)
    return {
        "cle": constat["cle"],
        "titre": TITRE_COURT.get(constat["cle"], constat["titre"]),
        "etabli": str(constat.get("source") or ""),
        "alerte": alerte,
        "signe": signe_de(constat),
        "geste": GESTE.get(constat["cle"], GESTE_PAR_ALERTE[alerte]),
    }


def poser_signaux(lignes: list[dict[str, Any]]) -> None:
    for ligne in lignes:
        ligne["signaux"] = []
    par_id = {ligne["id"]: ligne for ligne in lignes}
    for constat in C.CONSTATS:
        habit = _habiller(constat)
        for retenue in appliquer_filtres(lignes, constat["filtre"]):
            par_id[retenue["id"]]["signaux"].append(habit)
    for ligne in lignes:
        ligne["signaux"].sort(key=lambda s: (RANG_ALERTE[s["alerte"]], s["etabli"] != C.SOURCE_PIECES))


def habiller_pastilles(
    mesures: list[dict[str, Any]], constat_actif: str, filtres: dict[str, str]
) -> list[dict[str, Any]]:
    rang = {constat["cle"]: i for i, constat in enumerate(C.CONSTATS)}
    for mesure in mesures:
        mesure.update(_habiller(mesure["constat"]))
        mesure["actif"] = (mesure["constat"]["cle"] == constat_actif
                           and dict(filtres) == dict(mesure["constat"]["filtre"]))
    return sorted(mesures, key=lambda m: (RANG_ALERTE[m["alerte"]], rang[m["constat"]["cle"]]))
