from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Sequence


MOTIF_QUANTITE = re.compile(
    r"^[\s(\[]*[-−+]?\s*\d{1,3}(?:[\s  .,]?\d{3})*(?:[,.]\d{1,4})?\s*\)?\s*(?:%|€|EUR|EUROS)?[\s.]*$",
    flags=re.IGNORECASE,
)

MOTIF_CELLULES = re.compile(r"\s*\|\s*|\t+|(?<=\S) {2,}(?=\S)")

CELLULE_NOM = "N"
CELLULE_QUANTITE = "Q"
CELLULE_AUTRE = "."

MINIMUM_RANGS = 4

PERIODES = (1, 2, 3, 4)

INTERRUPTION_MAX = 2

CARACTERE_HORS_NOM = re.compile(r"[/+()\[\]{}:;,&_=*%@#<>\"!?\\|~^$]")

DISTINCTS_MINIMUM = 3


@dataclass(frozen=True)
class ColonneNominative:

    valeurs: tuple[str, ...]
    lecture: str
    periode: int
    rangs: int

    @property
    def motif(self) -> str:
        return f"colonne_nominative:{self.lecture}"


def _cellules(ligne: str) -> list[str]:
    return [cellule.strip() for cellule in MOTIF_CELLULES.split(ligne) if cellule.strip()]


def _classe(cellule: str, est_nom: Callable[[str], bool]) -> str:
    if MOTIF_QUANTITE.match(cellule):
        return CELLULE_QUANTITE
    if _forme_de_nom(cellule) and est_nom(cellule):
        return CELLULE_NOM
    return CELLULE_AUTRE


def _forme_de_nom(cellule: str) -> bool:

    if not cellule or CARACTERE_HORS_NOM.search(cellule):
        return False
    return cellule[0].isalpha() and cellule[-1].isalpha()


def _rangs(texte: str, est_nom: Callable[[str], bool]) -> list[tuple[str, list[str]]]:

    lus: list[tuple[str, list[str]]] = []
    for ligne in texte.splitlines():
        if not ligne.strip():
            continue
        cellules = _cellules(ligne)
        if not cellules:
            continue
        silhouette = "".join(_classe(cellule, est_nom) for cellule in cellules)
        lus.append((silhouette, cellules))
    return lus


def _assez_distinctes(valeurs: Sequence[str]) -> bool:

    if not valeurs:
        return False
    return len({valeur.upper() for valeur in valeurs}) >= min(DISTINCTS_MINIMUM, len(valeurs))


def _mixte(silhouette: str) -> bool:
    return CELLULE_NOM in silhouette and CELLULE_QUANTITE in silhouette


def _noms_du_rang(silhouette: str, cellules: Sequence[str]) -> list[str]:
    return [cellule for classe, cellule in zip(silhouette, cellules) if classe == CELLULE_NOM]


def _lecture_periodique(
    lus: list[tuple[str, list[str]]], periode: int, minimum: int
) -> list[ColonneNominative]:

    trouvees: list[ColonneNominative] = []
    depart = 0
    while depart + periode * minimum <= len(lus):
        gabarit = tuple(silhouette for silhouette, _ in lus[depart : depart + periode])
        if not _mixte("".join(gabarit)):
            depart += 1
            continue
        rangs: list[int] = []
        curseur = depart
        while curseur + periode <= len(lus):
            if tuple(s for s, _ in lus[curseur : curseur + periode]) == gabarit:
                rangs.append(curseur)
                curseur += periode
                continue
            saut = _saut_jusqu_au_gabarit(lus, curseur, periode, gabarit)
            if saut is None:
                break
            curseur = saut
        if len(rangs) >= minimum:
            valeurs: list[str] = []
            for debut_rang in rangs:
                for silhouette, cellules in lus[debut_rang : debut_rang + periode]:
                    valeurs.extend(_noms_du_rang(silhouette, cellules))
            if _assez_distinctes(valeurs):
                trouvees.append(
                    ColonneNominative(tuple(valeurs), "rang", periode, len(rangs))
                )
            depart = curseur
            continue
        depart += 1
    return trouvees


def _saut_jusqu_au_gabarit(
    lus: list[tuple[str, list[str]]],
    curseur: int,
    periode: int,
    gabarit: tuple[str, ...],
) -> int | None:

    for ecart in range(1, INTERRUPTION_MAX + 1):
        reprise = curseur + ecart
        if reprise + periode > len(lus):
            return None
        if tuple(s for s, _ in lus[reprise : reprise + periode]) == gabarit:
            return reprise
    return None


def _blocs(lus: list[tuple[str, list[str]]], classe: str, minimum: int) -> list[tuple[int, int]]:

    suites: list[tuple[int, int]] = []
    debut: int | None = None
    for index, (silhouette, _) in enumerate(lus):
        if silhouette == classe:
            debut = index if debut is None else debut
            continue
        if debut is not None and index - debut >= minimum:
            suites.append((debut, index))
        debut = None
    if debut is not None and len(lus) - debut >= minimum:
        suites.append((debut, len(lus)))
    return suites


def _lecture_par_colonne(
    lus: list[tuple[str, list[str]]], minimum: int
) -> list[ColonneNominative]:

    noms = _blocs(lus, CELLULE_NOM, minimum)
    quantites = _blocs(lus, CELLULE_QUANTITE, minimum)
    trouvees: list[ColonneNominative] = []
    for debut, fin in noms:
        hauteur = fin - debut
        for autre_debut, autre_fin in quantites:
            if autre_debut < fin:
                continue
            if autre_fin - autre_debut != hauteur:
                continue
            if autre_debut - fin > hauteur:
                continue
            valeurs = [cellules[0] for _, cellules in lus[debut:fin]]
            if _assez_distinctes(valeurs):
                trouvees.append(ColonneNominative(tuple(valeurs), "colonne", 1, hauteur))
            break
    return trouvees


def colonnes_nominatives(
    texte: str,
    est_nom: Callable[[str], bool],
    *,
    minimum: int = MINIMUM_RANGS,
) -> list[ColonneNominative]:

    lus = _rangs(texte, est_nom)
    if len(lus) < minimum:
        return []
    trouvees: list[ColonneNominative] = []
    for periode in PERIODES:
        trouvees.extend(_lecture_periodique(lus, periode, minimum))
    trouvees.extend(_lecture_par_colonne(lus, minimum))
    return trouvees


def noms_en_colonne(
    texte: str,
    est_nom: Callable[[str], bool],
    *,
    minimum: int = MINIMUM_RANGS,
) -> list[str]:

    vus: dict[str, None] = {}
    for colonne in colonnes_nominatives(texte, est_nom, minimum=minimum):
        for valeur in colonne.valeurs:
            vus.setdefault(valeur, None)
    return list(vus)
