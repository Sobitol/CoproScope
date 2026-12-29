from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from ._controle_gouvernance_source import (
    EXIGENCE_AUCUN_SEUIL,
    EXIGENCE_SEUIL_RATTACHE,
    appliquer_filtres,
)

SOURCE_PIECES = "pieces"
SOURCE_OUTIL = "outil"

CONSTATS: tuple[dict[str, Any], ...] = (
    {"cle": "acte_sans_fondement", "ton": "warn", "source": SOURCE_OUTIL,
     "titre": "décisions du conseil syndical sans délégation rattachée dans CoproScope",
     "aide": "Une décision déléguée suppose une délégation en vigueur à sa date. Elle peut exister : CoproScope "
             "ne sait pas encore retrouver ce lien.",
     "intention": "Chercher la délégation et sa date de vote dans les procès-verbaux.",
     "filtre": {"constat": "ACTE_SANS_FONDEMENT"}},
    {"cle": "urgence_jamais_portee", "ton": "warn", "source": SOURCE_OUTIL,
     "titre": "dépenses d'urgence sans ratification rattachée dans CoproScope",
     "aide": "L'avis du conseil et la mise en concurrence n'y sont pas exigés. L'assemblée de ratification, si. "
             "Elle a pu la voter : CoproScope ne sait pas encore retrouver ce lien.",
     "intention": "Chercher la ratification dans les procès-verbaux des assemblées qui ont suivi les travaux.",
     "filtre": {"constat": "URGENCE_JAMAIS_PORTEE"}},
    {"cle": "issue_non_enoncee", "ton": "warn", "source": SOURCE_OUTIL,
     "titre": "résolutions dont les voix sont comptées et l'issue non lue dans le procès-verbal",
     "aide": "CoproScope a lu les voix et n'a pas lu l'issue. Elle a pu être écrite "
             "autrement : rien n'est établi sur la résolution.",
     "intention": "Ouvrir le procès-verbal et y lire l'issue ; tant qu'elle n'est pas lue, "
                  "ne rien conclure sur l'adoption.",
     "filtre": {"constat": "ISSUE_NON_ENONCEE"}},
    {"cle": "plafond_depasse", "ton": "danger", "source": SOURCE_PIECES,
     "titre": "délégations dont le plafond voté est franchi en cumul",
     "aide": "Ce contrôle se fait en cumul sur la période : aucune décision prise isolément ne le montre.",
     "intention": "Porter le dépassement à l'ordre du jour de la prochaine assemblée.",
     "filtre": {"constat": "PLAFOND_DEPASSE"}},
    {"cle": "delegation_expiree", "ton": "danger", "source": SOURCE_PIECES,
     "titre": "décisions prises après l'expiration de la délégation",
     "aide": "Une délégation vaut deux ans au plus, article 21-3.",
     "intention": "Vérifier ce qui a été engagé après la date d'expiration.",
     "filtre": {"constat": "DELEGATION_EXPIREE"}},
    {"cle": "obligation_non_tenue", "ton": "warn", "source": SOURCE_OUTIL,
     "titre": "obligations nées après la décision, sans pièce rattachée dans CoproScope",
     "aide": "Compte rendu devant l'assemblée qui approuve les comptes, ratification d'une urgence : leur échéance est "
             "datée. Rien n'est rattaché dans CoproScope, et la pièce peut exister.",
     "intention": "Chercher la ratification ou le rapport attendu dans les procès-verbaux, à partir de l'échéance nommée.",
     "filtre": {"constat": "OBLIGATION_NON_TENUE"}},
    {"cle": "montant_divergent", "ton": "danger", "source": SOURCE_PIECES,
     "titre": "décisions payées autrement qu'elles n'ont été votées",
     "aide": "Le montant payé et le montant voté ne coïncident pas.",
     "intention": "Demander le détail des factures, et ce qui explique l'écart.",
     "filtre": {"constat": "MONTANT_DIVERGENT"}},
    {"cle": "majorite_non_enoncee", "ton": "warn", "source": SOURCE_OUTIL,
     "titre": "résolutions dont la majorité n'a pas été lue dans le procès-verbal",
     "aide": "CoproScope n'a pas lu de majorité. Elle a pu être écrite autrement (« art. 25 », "
             "« majorité absolue », par exemple) : il ne peut pas comparer les voix à la règle.",
     "intention": "Ouvrir le procès-verbal et y lire la majorité appliquée.",
     "filtre": {"constat": "MAJORITE_NON_ENONCEE"}},
    {"cle": "acte_sans_execution", "ton": "warn", "source": SOURCE_OUTIL,
     "titre": "décisions votées auxquelles aucune dépense n'est rattachée",
     "aide": "Ce n'est pas une preuve que rien n'a été payé : le lien entre un acte et un euro "
             "n'existe pas encore dans l'outil.",
     "intention": "Vérifier dans les comptes ce qui a été engagé sur ces objets.",
     "filtre": {"constat": "ACTE_SANS_EXECUTION"}},
    {"cle": "avis_manquant", "ton": "warn", "source": SOURCE_OUTIL,
     "titre": "décisions dont aucun avis du conseil syndical n'est rattaché dans l'outil",
     "aide": "Aucun code n'écrit encore ce lien pour une résolution d'assemblée : la cellule est "
             "vide parce que l'outil ne la remplit pas, pas parce qu'un avis manquerait. Et sur un "
             "type non reconnu, l'exigibilité elle-même n'est pas établie.",
     "intention": "Lire les comptes rendus du conseil syndical de la période, sans en déduire un manquement.",
     "filtre": {"avis": "manquante", "exigence_avis": EXIGENCE_SEUIL_RATTACHE}},
    {"cle": "avis_sans_exigence", "ton": "info", "source": SOURCE_OUTIL,
     "titre": "décisions sans avis du conseil syndical, pour lesquelles l'outil n'a établi aucun seuil applicable",
     "aide": "L'outil n'a établi aucun seuil de consultation applicable à la date de ces décisions. "
             "Il ne conclut ni à un manquement ni à une conformité.",
     "intention": "Ne rien réclamer à ce stade. Les compter parmi les pièces à demander "
                  "noierait celles qui comptent.",
     "filtre": {"avis": "manquante", "exigence_avis": EXIGENCE_AUCUN_SEUIL}},
    {"cle": "type_non_reconnu", "ton": "warn", "source": SOURCE_OUTIL,
     "titre": "décisions dont l'outil n'a pas reconnu le type",
     "aide": "Les sept contrôles leur restent appliqués : sur ces lignes, certains peuvent ne pas "
             "avoir d'objet. Relisez la résolution.",
     "intention": "Relire le corps de ces résolutions : c'est le typage qui manque, pas une pièce.",
     "filtre": {"type": "ORDINAIRE"}},
    {"cle": "issue_non_lue_a_relire", "ton": "warn", "source": SOURCE_OUTIL,
     "titre": "résolutions dont le procès-verbal conclut, sans que le logiciel ait lu sa conclusion",
     "aide": "Le procès-verbal énonce bien une issue : c'est notre lecture qui a échoué, "
             "pas le document qui se tait. Rien ici ne se reproche à la copropriété.",
     "intention": "Relire ces résolutions au procès-verbal et y inscrire l'issue : "
                  "tant qu'elle n'est pas lue, ces lignes n'autorisent rien.",
     "filtre": {"constat": "ISSUE_NON_LUE_A_RELIRE"}},
    {"cle": "rejetee", "ton": "warn", "source": SOURCE_PIECES,
     "titre": "résolutions rejetées : l'assemblée n'a pas autorisé ces objets",
     "aide": "Le refus est un acte, énoncé par le document. Ce n'est pas une irrégularité, et une "
             "dépense peut avoir un autre fondement.",
     "intention": "Rapprocher ces objets des dépenses, sans en déduire un manquement.",
     "filtre": {"issue": "REJETEE"}},
    {"cle": "pas_de_vote", "ton": "warn", "source": SOURCE_PIECES,
     "titre": "résolutions que l'assemblée n'a pas votées",
     "aide": "Rien n'autorise et rien n'interdit : l'acte n'existe pas.",
     "intention": "Vérifier ce qui a suivi, notamment les appels de fonds.",
     "filtre": {"issue": "PAS_DE_VOTE"}},
    {"cle": "adoptee", "ton": "ok", "source": SOURCE_PIECES,
     "titre": "décisions adoptées que rien ne contredit dans les pièces lues",
     "aide": "Les pièces établissent l'adoption, pas l'absence de défaut.",
     "intention": "Rien à signaler par l'outil. Elles sont là pour que le reste ait une échelle.",
     "filtre": {"issue": "ADOPTEE", "fonde": "disponible"}},
)

CONSTAT_PAR_CLE = {constat["cle"]: constat for constat in CONSTATS}


def url_vue(
    base: str, vue: str, filtres: dict[str, str], *, constat: str = "", attendu: int | None = None,
    ligne: str = "", token: str = "",
) -> str:
    params: list[tuple[str, str]] = [("vue", vue)]
    for cle in sorted(filtres or {}):
        valeur = filtres[cle]
        if valeur and valeur != "toutes":
            params.append(("f_" + cle, valeur))
    if constat:
        params.append(("constat", constat))
    if attendu is not None:
        params.append(("n", str(attendu)))
    if ligne:
        params.append(("ligne", ligne))
    if token:
        params.append(("token", token))
    return base + "?" + urlencode(params)


def url_sans_filtre(
    base: str, filtres: dict[str, str], cle: str, *, constat: str = "", token: str = "",
    vue: str = "tableau",
) -> str:
    reste = {k: v for k, v in (filtres or {}).items() if k != cle}
    return url_vue(base, vue, reste, constat=constat if reste else "", token=token)


def mesurer(lignes: list[dict[str, Any]], constat: dict[str, Any]) -> dict[str, Any]:
    selection = appliquer_filtres(lignes, constat["filtre"])
    conclus = sum(1 for l in selection if l["conclusion"] != "a_instruire")
    return {"constat": constat, "n": len(selection), "conclus": conclus}


def arithmetique(lignes: list[dict[str, Any]]) -> dict[str, int]:
    marques: dict[str, int] = {}
    total = 0
    for constat in CONSTATS:
        if constat["ton"] == "ok" or constat["source"] != SOURCE_PIECES:
            continue
        selection = appliquer_filtres(lignes, constat["filtre"])
        total += len(selection)
        for ligne in selection:
            marques[ligne["id"]] = marques.get(ligne["id"], 0) + 1
    return {
        "marques": total,
        "lignes": len(marques),
        "doubles": sum(1 for n in marques.values() if n > 1),
    }


def lignes_marquees(
    lignes: list[dict[str, Any]], *, source: str | None = None
) -> set[str]:
    marquees: set[str] = set()
    for constat in CONSTATS:
        if constat["ton"] == "ok":
            continue
        if source is not None and constat["source"] != source:
            continue
        for ligne in appliquer_filtres(lignes, constat["filtre"]):
            marquees.add(ligne["id"])
    return marquees
