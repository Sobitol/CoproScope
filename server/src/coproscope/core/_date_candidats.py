# -*- coding: utf-8 -*-

from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable

from ._date_en_lettres import date_en_toutes_lettres

__all__ = [
    "MOIS_DU_CALENDRIER",
    "Candidat",
    "candidats_du_texte",
    "normalise",
    "role_du_candidat",
]

MOIS_DU_CALENDRIER: tuple[str, ...] = (
    "janvier", "fevrier", "mars", "avril", "mai", "juin",
    "juillet", "aout", "septembre", "octobre", "novembre", "decembre",
)

_MOIS_COURTS = {"mai", "juin", "mars", "aout"}

_PREFIXE_MINIMAL = 3

_JOURS_PAR_MOIS = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def normalise(valeur: str) -> str:
    texte = str(valeur or "").replace(chr(0x00A0), " ").replace(chr(0x202F), " ")
    decompose = unicodedata.normalize("NFD", texte)
    sans_accent = "".join(c for c in decompose if not unicodedata.combining(c))
    if len(sans_accent) != len(texte):
        sans_accent = "".join(
            "".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c))[:1] or ch
            for ch in texte
        )
    return sans_accent.lower()


def _mois_depuis_mot(mot: str) -> int:
    mot = mot.strip(". ").lower()
    if len(mot) < _PREFIXE_MINIMAL:
        return 0
    correspondances = [i for i, nom in enumerate(MOIS_DU_CALENDRIER, start=1) if nom.startswith(mot)]
    if len(correspondances) != 1:
        return 0
    nom = MOIS_DU_CALENDRIER[correspondances[0] - 1]
    if nom in _MOIS_COURTS and mot != nom:
        return 0
    return correspondances[0]


def _date_existe(jour: int, mois: int, annee: int) -> bool:
    if not 1 <= mois <= 12:
        return False
    if jour == 0:
        return True
    plafond = _JOURS_PAR_MOIS[mois - 1]
    if mois == 2 and jour == 29:
        return annee % 4 == 0 and (annee % 100 != 0 or annee % 400 == 0)
    return 1 <= jour <= plafond


class Candidat:

    __slots__ = ("debut", "fin", "chaine", "champs", "ordre_possible")

    def __init__(self, debut: int, fin: int, chaine: str, champs: tuple[int, int, int],
                 ordre_possible: str) -> None:
        self.debut = debut
        self.fin = fin
        self.chaine = chaine
        self.champs = champs
        self.ordre_possible = ordre_possible

    @property
    def valeur(self) -> str:
        jour, mois, annee = self.champs
        return "%04d-%02d-%02d" % (annee, mois, jour) if jour else "%04d-%02d" % (annee, mois)

    @property
    def granularite(self) -> str:
        return "jour" if self.champs[0] else "mois"

    def __repr__(self) -> str:
        return "Candidat(%s, %r)" % (self.valeur, self.chaine)


_SEPARATEUR = r"[-/. _]"
_NUMERIQUE = re.compile(
    r"(?<![0-9])(\d{1,4})" + _SEPARATEUR + r"{1,2}(\d{1,2})(?:" + _SEPARATEUR + r"{1,2}(\d{2,4}))?(?![0-9])"
)
_EN_LETTRES = re.compile(
    r"(?<![0-9a-z])(?:(\d{1,2})(?:er)?\s+)?([a-z]{3,10})\.?\s+((?:19|20)\d{2})(?![0-9])"
)


def _annee_pleine(valeur: int) -> int:
    return valeur if 1900 <= valeur <= 2199 else 0


def _candidats_numeriques(texte: str) -> list[Candidat]:
    trouves: list[Candidat] = []
    for m in _NUMERIQUE.finditer(texte):
        a, b, c = m.group(1), m.group(2), m.group(3)
        if c is None:
            continue
        x, y, z = int(a), int(b), int(c)
        lectures = []
        if len(a) == 4:
            annee = _annee_pleine(x)
            if annee and _date_existe(z, y, annee):
                lectures.append(((z, y, annee), "amj"))
        if len(c) >= 2:
            annee = _annee_pleine(z if len(c) == 4 else 0)
            if annee and _date_existe(x, y, annee):
                lectures.append(((x, y, annee), "jma"))
        if not lectures:
            continue
        if len(lectures) == 1:
            champs, ordre = lectures[0]
        else:
            champs, ordre = lectures[-1], "ambigu"
            champs = lectures[-1][0]
        trouves.append(Candidat(m.start(), m.end(), m.group(0), champs, ordre))
    return trouves


def _candidats_en_lettres(texte: str) -> list[Candidat]:
    trouves: list[Candidat] = []
    for m in _EN_LETTRES.finditer(texte):
        mois = _mois_depuis_mot(m.group(2))
        if not mois:
            continue
        jour = int(m.group(1)) if m.group(1) else 0
        annee = _annee_pleine(int(m.group(3)))
        if annee and _date_existe(jour, mois, annee):
            trouves.append(Candidat(m.start(), m.end(), m.group(0), (jour, mois, annee), "jma"))
    return trouves


def _candidats_en_toutes_lettres(texte: str) -> list[Candidat]:
    trouves = []
    for debut, fin, (jour, mois, annee) in date_en_toutes_lettres(texte):
        if _date_existe(jour, mois, annee):
            trouves.append(Candidat(debut, fin, texte[debut:fin], (jour, mois, annee), "jma"))
    return trouves


def candidats_du_texte(texte_normalise: str) -> list[Candidat]:
    trouves = (_candidats_numeriques(texte_normalise)
               + _candidats_en_lettres(texte_normalise)
               + _candidats_en_toutes_lettres(texte_normalise))
    trouves.sort(key=lambda c: c.debut)
    return trouves


_NUMEROTATION = (
    "n°", "n o", "no ", "num", "numero", "ref", "reference", "facture n", "devis n",
    "bon n", "commande n", "dossier n", "contrat n", "police n", "siret", "siren",
)
_ACTES = (
    "decret", "loi ", "loi n", "arrete", "ordonnance", "circulaire", "article",
    "art.", "art ", "code ", "reglement ce", "directive",
)
_ETIQUETTES_EMISSION = (
    "date", "le ", "fait a", "fait le", "etabli le", "edite le", "emis le",
    "arrete le", "signe le", "l'an ", "ce jour",
)

ROLE_DATE = "date"
ROLE_NUMERO = "numero"
ROLE_ACTE_CITE = "acte_cite"
ROLE_COLLE = "colle_a_des_chiffres"


def role_du_candidat(texte: str, candidat: Candidat, fenetre: int = 40) -> str:
    avant = texte[max(0, candidat.debut - fenetre): candidat.debut]
    apres = texte[candidat.fin: candidat.fin + 8]

    if avant[-1:].isdigit() or apres[:1].isdigit():
        return ROLE_COLLE
    queue = avant[-18:]
    if any(mot in queue for mot in _NUMEROTATION):
        return ROLE_NUMERO
    if avant.rstrip().endswith(" du") or avant.endswith("du "):
        if any(mot in avant for mot in _ACTES):
            return ROLE_ACTE_CITE
    return ROLE_DATE


def annonce_une_emission(texte: str, candidat: Candidat, fenetre: int = 26) -> bool:
    avant = texte[max(0, candidat.debut - fenetre): candidat.debut]
    return any(mot in avant for mot in _ETIQUETTES_EMISSION)


def ordre_du_document(candidats: Iterable[Candidat]) -> str:
    for c in candidats:
        if c.ordre_possible in ("jma", "amj") and c.ordre_possible != "ambigu":
            if c.ordre_possible == "jma" and c.champs[0] > 12:
                return "jma"
            if c.ordre_possible == "amj":
                return "amj"
    return "presume"


def compte_par_role(texte: str, candidats: Iterable[Candidat]) -> dict[str, int]:
    compte: dict[str, int] = {}
    for c in candidats:
        role = role_du_candidat(texte, c)
        compte[role] = compte.get(role, 0) + 1
    return compte
