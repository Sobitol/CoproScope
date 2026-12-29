from __future__ import annotations

import re
import unicodedata
from typing import Optional


def voix_exprimees(
    voix_pour: Optional[int], voix_contre: Optional[int]
) -> Optional[int]:

    if voix_pour is None or voix_contre is None:
        return None
    return int(voix_pour) + int(voix_contre)


def seuil_majorite_absolue(voix_totales: Optional[int]) -> Optional[int]:

    if voix_totales is None or voix_totales <= 0:
        return None
    return int(voix_totales) // 2 + 1


def seuil_passerelle_25_1(voix_totales: Optional[int]) -> Optional[int]:

    if voix_totales is None or voix_totales <= 0:
        return None
    total = int(voix_totales)
    return -(-total // 3)


def seuil_deux_tiers(voix_totales: Optional[int]) -> Optional[int]:

    if voix_totales is None or voix_totales <= 0:
        return None
    total = int(voix_totales)
    return -(-2 * total // 3)


def passerelle_25_1_ouverte(
    voix_pour: Optional[int], voix_totales: Optional[int]
) -> Optional[bool]:

    seuil = seuil_passerelle_25_1(voix_totales)
    if seuil is None or voix_pour is None:
        return None
    return int(voix_pour) >= seuil


def majorite_25_atteignable(
    voix_presentes: Optional[int], voix_totales: Optional[int]
) -> Optional[bool]:
    """Vérifie si les voix présentes peuvent suffire. La fonction n'a aucun appelant en production.

    La réponse reste indéterminée si la présence ou le total manque.
    Cette fonction n'établit pas le résultat du vote.
    """
    if voix_presentes is None or voix_totales is None or voix_totales <= 0:
        return None
    return int(voix_presentes) * 2 > int(voix_totales)


def constat_hors_atteinte(
    voix_presentes: Optional[int],
    seuil: Optional[int],
    base: Optional[int],
    article: str,
) -> Optional[str]:

    if voix_presentes is None or seuil is None or base is None:
        return None
    if int(voix_presentes) >= int(seuil):
        return None
    return (
        f"la feuille de presence totalise {int(voix_presentes)} voix sur "
        f"{int(base)}: le seuil de {int(seuil)} voix de l'article {article} est "
        "arithmetiquement hors d'atteinte pour toute resolution de cette "
        "assemblee"
    )


def constat_denominateur(
    denominateur_ecrit: Optional[int], base_retenue: Optional[int]
) -> Optional[str]:

    if denominateur_ecrit is None or base_retenue is None:
        return None
    if int(denominateur_ecrit) == int(base_retenue):
        return None
    return (
        f"le proces-verbal imprime le vote sur {int(denominateur_ecrit)}, "
        f"l'assiette imposee par la majorite annoncee est {int(base_retenue)}; "
        "le denominateur imprime est une modalite d'ecriture et ne fonde pas "
        "le pourcentage"
    )


_VOIX_ECRITES_RE = re.compile(r"^[+-]?\d+$")

_ESPACES_DE_MILLIERS = (" ", " ", " ", " ")


CONSTAT_CONTROLE_CROISE_NON_CONDUIT = (
    "le vote a lieu sur une cle speciale: le total des voix est celui de cette "
    "cle, tandis que la feuille de presence porte les tantiemes generaux. Le "
    "rapprochement des deux n'a pas de sens et n'a pas ete conduit"
)


def lire_voix(nom: str, valeur: object) -> tuple[Optional[int], Optional[str]]:

    if valeur is None:
        return None, None

    if isinstance(valeur, bool):
        return None, _motif_illisible(nom, valeur, "un drapeau n'est pas un nombre de voix")

    if isinstance(valeur, int):
        return valeur, None

    if isinstance(valeur, float):
        if valeur.is_integer():
            return int(valeur), None
        return None, _motif_illisible(
            nom, valeur, "un nombre de voix n'a pas de partie decimale"
        )

    if isinstance(valeur, str):
        texte = valeur.strip()
        if not texte:
            return None, None
        for espace in _ESPACES_DE_MILLIERS:
            texte = texte.replace(espace, "")
        if _VOIX_ECRITES_RE.match(texte):
            return int(texte), None
        return None, _motif_illisible(
            nom, valeur, "la valeur lue ne s'ecrit pas en chiffres"
        )

    return None, _motif_illisible(
        nom, valeur, f"le type lu est {type(valeur).__name__}"
    )


def _motif_illisible(nom: str, valeur: object, raison: str) -> str:
    return (
        f"{nom}: la valeur \"{valeur}\" ne peut pas etre lue comme un nombre "
        f"de voix - {raison}. Le controle n'est pas conduit sur cette "
        "resolution; la valeur n'est ni supposee nulle, ni tenue pour absente"
    )


def incoherences(
    voix_pour: Optional[int] = None,
    voix_contre: Optional[int] = None,
    voix_abstention: Optional[int] = None,
    voix_presentes: Optional[int] = None,
    voix_totales: Optional[int] = None,
    cle_speciale: bool = False,
) -> list[str]:

    faits: list[str] = []
    for nom, valeur in (
        ("les voix pour", voix_pour),
        ("les voix contre", voix_contre),
        ("les abstentions", voix_abstention),
        ("la feuille de presence", voix_presentes),
        ("le total des voix du syndicat", voix_totales),
    ):
        if valeur is not None and int(valeur) < 0:
            faits.append(
                f"{nom} valent {int(valeur)}: un nombre de voix ne peut pas "
                "etre negatif, la valeur lue n'est pas un decompte"
            )

    total = None if voix_totales is None else int(voix_totales)
    if total is not None and total > 0:
        if voix_pour is not None and int(voix_pour) > total:
            faits.append(
                f"les voix pour ({int(voix_pour)}) depassent le total des voix "
                f"du syndicat ({total})"
            )
        if (
            not cle_speciale
            and voix_presentes is not None
            and int(voix_presentes) > total
        ):
            faits.append(
                f"la feuille de presence ({int(voix_presentes)}) depasse le "
                f"total des voix du syndicat ({total})"
            )

    if not cle_speciale and voix_presentes is not None and int(voix_presentes) >= 0:
        lues = [v for v in (voix_pour, voix_contre, voix_abstention) if v is not None]
        somme = sum(int(v) for v in lues)
        if lues and somme > int(voix_presentes):
            faits.append(
                f"les voix lues sous cette resolution totalisent {somme} "
                f"(pour, contre et abstentions) alors que la feuille de "
                f"presence en porte {int(voix_presentes)}"
            )
    return faits


ISSUE_ADOPTEE = "ADOPTEE"

ISSUE_REJETEE = "REJETEE"

ISSUE_SANS_VOTE = "SANS_VOTE"

ISSUE_INCONNUE = ""

_PREFIXES_ISSUE: tuple[tuple[str, str], ...] = (
    ("adopt", ISSUE_ADOPTEE),
    ("approuv", ISSUE_ADOPTEE),
    ("rejet", ISSUE_REJETEE),
    ("rejat", ISSUE_REJETEE),
    ("refus", ISSUE_REJETEE),
    ("repouss", ISSUE_REJETEE),
    ("pas de vote", ISSUE_SANS_VOTE),
    ("sans vote", ISSUE_SANS_VOTE),
    ("sans objet", ISSUE_SANS_VOTE),
    ("non soumis", ISSUE_SANS_VOTE),
    ("report", ISSUE_SANS_VOTE),
    ("ajourn", ISSUE_SANS_VOTE),
    ("projet", ISSUE_SANS_VOTE),
)


def _sans_accents(texte: str) -> str:
    decompose = unicodedata.normalize("NFKD", texte)
    return "".join(car for car in decompose if not unicodedata.combining(car))


def issue_proclamee(issue_annoncee: Optional[str]) -> str:

    if issue_annoncee is None:
        return ISSUE_INCONNUE
    texte = _sans_accents(str(issue_annoncee)).lower().replace("_", " ")
    texte = re.sub(r"\s+", " ", texte).strip()
    if not texte:
        return ISSUE_INCONNUE
    for prefixe, issue in _PREFIXES_ISSUE:
        if texte.startswith(prefixe):
            return issue
    return ISSUE_INCONNUE
