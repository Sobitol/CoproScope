from __future__ import annotations

import re

from . import _marqueur_page
from ._comptes_extraction_lexique import est_date, marqueur_de

_PAGE = _marqueur_page.MARQUEUR_RE
_EXERCICE = re.compile(r"EXERCICE\s+DU", re.IGNORECASE)
_TITRE = re.compile(r"ETAT\s+DES\s+DEPENSES", re.IGNORECASE)
_COMPTE_ET_LIBELLE = re.compile(r"^\s*(\d{3,8})\s{2,}(\S.*)$")
_CODE_SEUL = re.compile(r"^\s*([A-Z]?\d{2,4})\s*$")
_PARTS = re.compile(r"(?:en|sur)\s+([\d  ']+)\s*parts", re.IGNORECASE)
_PIED = re.compile(r"^\s*(Edit|Page\s*:|\d+\s*/\s*\d+\s*$)", re.IGNORECASE)


_ENTETES = {
    "MONTANT A REPARTIR": "montant_a_repartir",
    "CHARGES LOCATIVES": "charges_locatives",
    "LOCATIVES": "charges_locatives",
    "TAUX TVA": "taux_taxe",
    "TAUX": "taux_taxe",
    "TVA": "taux_taxe",
    "MONTANT TVA": "montant_taxe",
    "T.V.A.": "montant_taxe",
    "MONTANT": "montant_a_repartir",
    "NATURE DES CHARGES": "libelle",
}


_MOT_TOTAL = re.compile(r"TOTAL|T\s+O\s+T\s+A\s+L", re.IGNORECASE)

_SANS_BLANC = re.compile(r"\s+")
_TOTAL_GENERAL = "TOTALGENERAL"
_TOTAL_COURANTES = "TOTALCHARGESCOURANTES"
_TOTAL_TRAVAUX = "TOTALCHARGESTRAVAUX"


def _compacte(libelle: str) -> str:
    return _SANS_BLANC.sub("", libelle).upper()


def _est_bruit(brut: str) -> bool:
    nu = brut.strip()
    if not nu:
        return True
    if _PAGE.match(nu) or _PIED.match(nu) or _TITRE.search(nu) or _EXERCICE.search(nu):
        return True
    majuscule = nu.upper().strip(". ")
    return majuscule in _ENTETES or majuscule in {"COPROPRIETE:", "COPROPRIÉTÉ:", "AU", "DU"}


def _colonnes_annoncees(lignes: list[str]) -> tuple[str, ...]:
    trouvees: list[str] = []
    for brut in lignes[:60]:
        majuscule = brut.strip().upper().strip(". ")
        nom = _ENTETES.get(majuscule)
        if nom and nom not in trouvees:
            trouvees.append(nom)
    return tuple(trouvees)


def _exercice(lignes: list[str]) -> tuple[str, str]:
    dates: list[str] = []
    apres = False
    for brut in lignes[:80]:
        nu = brut.strip()
        if _EXERCICE.search(nu):
            apres = True
            dates.extend(re.findall(r"\d{2}/\d{2}/\d{2,4}", nu))
            continue
        if apres and re.fullmatch(r"\d{2}/\d{2}/\d{2,4}", nu):
            dates.append(nu)
        if len(dates) >= 2:
            break
    if len(dates) >= 2:
        return dates[0], dates[1]
    return "", ""


_REFERENCE = re.compile(r"^[A-Z]{0,4}[\d][\w\-/]{2,}$")


def _est_reference(nu: str) -> bool:
    return bool(_REFERENCE.match(nu)) and not est_date(nu) and " " not in nu


def _marqueur_de_ligne(bruts: list[str]) -> str:
    for brut in bruts:
        marqueur = marqueur_de(brut)
        if marqueur:
            return marqueur
    return ""


def _libelle_de_total(libelle: str) -> str:
    nettoye = libelle.strip().strip("*").strip("-").strip()
    nettoye = re.sub(r"[. ]{4,}.*$", "", nettoye).strip()
    return re.sub(r"\s+", " ", nettoye)
