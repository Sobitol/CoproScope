from __future__ import annotations

import re

from ._resolutions_motifs import (
    CLOTURE_RE,
    ISSUE_ENONCEE_NON_LUE,
    MINIMUM_SERIE,
    PARTICIPE_ISSUE_RE,
    SEUIL_SERIE_ISSUES,
    TETE_DOCUMENT,
    TITRE_PV_RE,
)

ANNEAU_STRICT = "stricte"
ANNEAU_LARGE = "large"
ANNEAU_POSITION = "position"
ANNEAU_AUCUN = "aucune"

_DESIGNATION = r"(?:cette|ladite|ledit|la\s+pr[ée]sente|le\s+pr[ée]sent|la|le|ce)\s+"

_OBJET_VOTE = r"(?:r[ée]solution|d[ée]cision|question|motion)"

_NUMERO = r"(?:\s*n\s*[°o]\s*\d{1,3}(?:\s*[.,]\s*\d{1,3})?)?"

_LIAISON = r"\s*(?:est|sera|fut|a\s+[ée]t[ée]|demeure|reste)\s+"

_FENETRE = r"(?P<issue>[a-zéèêA-ZÉÈÊ]+(?:\s+[a-zéèêA-ZÉÈÊ]+){0,2})"

CLOTURE_LARGE_RE = re.compile(
    _DESIGNATION + _OBJET_VOTE + _NUMERO + _LIAISON + _FENETRE,
    re.IGNORECASE,
)


_ISSUE_SINGULIERE = re.compile(
    r"(?i)\b(?:adopt|approuv|rejet|refus|repouss|report|ajourn)[e\u00e9\u00e8\u00ea]{1,2}(?!s)\b")

CLOTURE_POSITION_RE = re.compile(
    r"^[ \t\-*\u2022]*"
    r"(?:[A-Za-z\u00c0-\u00ff']+(?:[ \t]+[A-Za-z\u00c0-\u00ff']+){0,2}[ \t]*[:\-\u2013][ \t]*)?"
    r"(?P<issue>[A-Za-z\u00c0-\u00ff]+(?:[ \t]+[A-Za-z\u00c0-\u00ff]+){0,2})"
    r"[ \t]*[.;]?[ \t]*$",
    re.MULTILINE)


def positions(text: str) -> list[re.Match[str]]:
    return [m for m in CLOTURE_POSITION_RE.finditer(text)
            if _ISSUE_SINGULIERE.search(m.group("issue"))]


def ancres(text: str) -> tuple[list[re.Match[str]], str]:
    strictes = list(CLOTURE_RE.finditer(text))
    if len(strictes) >= MINIMUM_SERIE:
        return strictes, ANNEAU_STRICT
    larges = list(CLOTURE_LARGE_RE.finditer(text))
    if len(larges) >= MINIMUM_SERIE:
        return larges, ANNEAU_LARGE
    posees = positions(text)
    if len(posees) >= MINIMUM_SERIE:
        return posees, ANNEAU_POSITION
    if strictes:
        return strictes, ANNEAU_STRICT
    if larges:
        return larges, ANNEAU_LARGE
    return [], ANNEAU_AUCUN


def hors_des_clotures(
    marques: list[tuple[int, int]], text: str
) -> list[tuple[int, int]]:
    spans = [(m.start(), m.end()) for m in ancres(text)[0]]
    if not spans:
        return marques
    return [
        (numero, position)
        for numero, position in marques
        if not any(debut <= position < fin for debut, fin in spans)
    ]


def locution_de_cloture(segment: str) -> tuple[str, str]:
    stricte = CLOTURE_RE.search(segment)
    if stricte:
        return stricte.group("issue"), ANNEAU_STRICT
    large = CLOTURE_LARGE_RE.search(segment)
    if large:
        return large.group("issue"), ANNEAU_LARGE
    posees = positions(segment)
    if posees:
        return posees[0].group("issue"), ANNEAU_POSITION
    return "", ANNEAU_AUCUN


def porte_un_temoin(segment: str) -> bool:
    return bool(PARTICIPE_ISSUE_RE.search(segment))


def issues_muettes(
    text: str,
    marqueurs: list[tuple[int, int]],
    resultats: list[str],
) -> dict[str, object]:
    ancrages, anneau = ancres(text)
    temoins = len(PARTICIPE_ISSUE_RE.findall(text))
    non_lus = sum(1 for r in resultats if r == ISSUE_ENONCEE_NON_LUE)
    segments = len(marqueurs)
    taux = non_lus / segments if segments else 0.0

    partiel = (
        segments >= MINIMUM_SERIE
        and non_lus >= MINIMUM_SERIE
        and taux >= SEUIL_SERIE_ISSUES
    )
    total = (
        not segments
        and temoins >= MINIMUM_SERIE
        and bool(TITRE_PV_RE.search(text[:TETE_DOCUMENT]))
    )
    muet = partiel or total
    return {
        "mutisme": "total" if total else ("partiel" if partiel else ""),
        "anneau_cloture": anneau,
        "clotures_reconnues": len(ancrages),
        "temoins_d_issue": temoins,
        "segments": segments,
        "segments_issue_non_lue": non_lus,
        "taux_issue_non_lue": round(taux, 3),
        "muet": muet,
        "verdict": _verdict(total, partiel, anneau, segments, non_lus, temoins),
    }


def _verdict(
    total: bool,
    partiel: bool,
    anneau: str,
    segments: int,
    non_lus: int,
    temoins: int,
) -> str:
    if total:
        return (
            f"ce document se declare proces-verbal et enonce {temoins} issues, "
            "et aucune de ses resolutions n'a pu etre delimitee: ni sa "
            "numerotation ni sa formule de cloture ne sont lues. Le registre "
            "n'en portera aucune ligne, et ce zero n'est pas un constat sur "
            "l'assemblee"
        )
    if partiel:
        return (
            f"le document enonce une issue dans {non_lus} de ses {segments} "
            "resolutions sans qu'elle y soit lue: la redaction de ce cabinet "
            "n'est comprise qu'en partie, et les comptages d'adoptees et de "
            "rejetees sont incomplets d'autant"
        )
    if non_lus:
        return (
            f"{non_lus} resolutions sur {segments} enoncent quelque chose qui "
            "n'est pas lu comme une issue: a relire sur la piece"
        )
    if anneau == ANNEAU_LARGE:
        return (
            "les issues ont ete lues par la forme large de la formule de "
            "cloture: le "
            "resultat tient, la lecture demande un controle"
        )
    return ""
