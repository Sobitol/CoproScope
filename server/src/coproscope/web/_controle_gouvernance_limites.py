from __future__ import annotations

from typing import Any
from ..core.common import InstanceConfig
from ..modules import actes_autorisation as A
from ._controle_gouvernance_etat import PRET
from ._controle_gouvernance_source import CONSTATS_HORS_ECRAN, euros

def _hors_ecran(instance: InstanceConfig, diagnostic: dict[str, Any]) -> list[dict[str, Any]]:
    if diagnostic["etat"] != PRET:
        return []
    compte: dict[str, int] = {}
    for constat in A.constats(instance):
        if constat.get("sujet_kind") == "acte":
            continue
        code = str(constat.get("code"))
        if code in CONSTATS_HORS_ECRAN:
            compte[code] = compte.get(code, 0) + 1
    return [
        {"n": compte[code], "libelle": CONSTATS_HORS_ECRAN[code]}
        for code in sorted(compte, key=lambda c: -compte[c])
    ]


def _a_valider_seuil(confiance: str) -> str:
    if confiance == A.CONFIANCE_FORTE:
        return ""
    if confiance in A.CONFIANCES:
        return (
            f"Le montant a été lu avec une confiance {confiance} : relisez la résolution et "
            "confirmez-le. Tant qu'il n'est pas confirmé, le seuil est une hypothèse."
        )
    return (
        "L'outil n'a pas noté avec quelle assurance ce montant a été lu. Relisez la "
        "résolution avant de vous appuyer sur ce seuil."
    )


def _seuils_en_vigueur(instance: InstanceConfig, diagnostic: dict[str, Any]) -> list[dict[str, Any]]:
    if diagnostic["etat"] != PRET:
        return []
    lignes = A.lire_vue(instance, "v_actes", [("portee", "eq", "SEUIL")], ordre="date_effet DESC")
    seuils = []
    for row in lignes:
        montant = str(row.get("montant_autorise") or "")
        confiance = str(row.get("confiance") or "")
        seuils.append({
            "nom": str(row.get("objet") or "Seuil arrêté par l'assemblée"),
            "valeur": euros(montant) if montant else "montant non lu",
            "incertain": confiance != A.CONFIANCE_FORTE,
            "resolution": (
                f"Résolution {row.get('numero') or '?'} de l'assemblée du {row.get('date_effet')}"
                if row.get("date_effet") else "Résolution dont la date d'assemblée n'a pas été lue"
            ),
            "adoption": "" if str(row.get("resultat") or "") == "ADOPTEE" else "adoption non établie",
            "butoir": str(row.get("valide_au") or "") or "non applicable",
            "legifrance": "Loi 65-557, article 21 alinéa 2",
            "a_valider": _a_valider_seuil(confiance),
        })
    return seuils


def _delegations(instance: InstanceConfig, diagnostic: dict[str, Any]) -> list[dict[str, Any]]:
    if diagnostic["etat"] != PRET:
        return []
    sorties = []
    for row in A.cumul_delegations(instance):
        plafond = row.get("plafond")
        cumul = float(row.get("cumul") or 0.0)
        if plafond in (None, ""):
            sorties.append({
                "objet": str(row.get("delegation_objet") or "Délégation au conseil syndical"),
                "plafond": "", "cumul": euros(cumul), "part": 0, "depasse": False,
                "phrase": "Aucun montant maximum n'a été lu sur cette délégation. "
                          "L'article 21-2 en exige un : son absence est une question, pas un blanc.",
            })
            continue
        plafond = float(plafond)
        sorties.append({
            "objet": str(row.get("delegation_objet") or "Délégation au conseil syndical"),
            "plafond": euros(plafond),
            "cumul": euros(cumul),
            "part": min(100, int(cumul / plafond * 100)) if plafond else 0,
            "depasse": cumul > plafond,
            "phrase": (
                f"{int(row.get('depenses_cumulees') or 0)} dépenses cumulées sur la période du "
                f"{row.get('valide_du') or '?'} au {row.get('valide_au') or '?'}. "
                + ("Le plafond voté est franchi. Ce contrôle se fait en cumul : aucune décision "
                   "prise isolément ne le montre." if cumul > plafond
                   else "Le plafond n'est pas atteint.")
            ),
        })
    return sorties


def _limites(diagnostic: dict[str, Any], lignes: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    total = len(lignes)
    sans_montant = sum(1 for l in lignes if l["montant"]["etat"] == "absent")
    sans_execution = sum(1 for l in lignes if any(b.get("etat_de_l_outil") for b in l["execution"]))
    sans_date = sum(1 for l in lignes if not l["date_effet"])
    non_reconnu = sum(1 for l in lignes if l["portee"] == "ORDINAIRE")

    def phrase(*fragments: Any) -> list[dict[str, Any]]:
        return [
            {"texte": str(f[1]), "gras": True} if isinstance(f, tuple)
            else {"texte": str(f), "gras": False}
            for f in fragments
        ]

    limites = [
        phrase(
            ("n", diagnostic["resolutions"]),
            " résolutions sont lues au registre, et ",
            ("n", total),
            " actes sont versés dans le modèle relationnel qui porte les contrôles. Quand ces "
            "deux nombres diffèrent, c'est le versement entre les deux qui est incomplet, pas "
            "la copropriété qui est en défaut.",
        ),
        phrase(
            ("n", sans_montant), " décisions sur ", ("n", total),
            " n'énoncent aucun montant. Aucun contrôle de seuil ne leur a été appliqué, et "
            "cette absence n'est pas une conformité.",
        ),
        phrase(
            ("n", sans_execution),
            " décisions n'ont aucune dépense rattachée. Le lien entre un acte et un euro n'est "
            "posé par aucun code aujourd'hui : c'est un état de l'outil, pas un constat sur la "
            "copropriété.",
        ),
    ]
    if non_reconnu:
        limites.append(phrase(
            ("n", non_reconnu),
            " décisions n'ont aucun type reconnu. Tous les contrôles leur restent appliqués : "
            "c'est le seul cas où l'écran a le droit de se tromper, et il doit le dire.",
        ))
    if sans_date:
        limites.append(phrase(
            ("n", sans_date),
            " actes sont rattachés à une assemblée dont la date n'a pas été lue. Le titre "
            "affiché le dit ; il ne le remplace jamais par un identifiant de fichier.",
        ))
    copies = sum(1 for l in lignes if l["copies"])
    if copies:
        rangs = len({l["copies"]["rang"] for l in lignes if l["copies"]})
        limites.append(phrase(
            ("n", copies),
            " décisions se partagent ", ("n", rangs),
            " numéros de résolution avec au moins une assemblée dont la date n'a pas été lue. "
            "Il peut s'agir du même procès-verbal lu plusieurs fois, ou d'assemblées "
            "différentes : rien dans les pièces ne permet de trancher, et CoproScope n'élit "
            "aucune copie. Chaque ligne concernée le dit sous son titre.",
        ))
    limites.append(phrase(
        "Le franchissement d'un seuil est calculé quand les deux montants sont lisibles : "
        "celui de la décision et celui arrêté par l'assemblée. Quand l'un des deux manque, "
        "la ligne dit qu'elle ne sait pas — ce n'est pas un « non ». Un montant illisible lu "
        "comme « sous le seuil » affirmerait qu'aucune obligation ne s'applique.",
    ))
    return limites
