from __future__ import annotations

import re
from dataclasses import dataclass
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from ..core.common import load_structured_file
from ..core.reconnaissance_des_mots import plier

NIVEAUX_DE_SENSIBILITE = ("restricted", "internal", "diffusable")
NIVEAUX_DE_PERIMETRE = ("restricted", "internal", "coproprietaires")

PERIMETRE_PAR_DEFAUT = "internal"
SENSIBILITE_LA_PLUS_OUVERTE_PAR_DEFAUT = "internal"

CLES_DU_FICHIER: dict[str, tuple[str, ...]] = {
    "version": ("version",),
    "commentaire": ("commentaire", "comment"),
    "sensibilite_par_defaut": ("sensibilite_par_defaut", "default_sensitivity"),
    "regles": ("regles", "rules"),
}
CLES_D_UNE_REGLE: dict[str, tuple[str, ...]] = {
    "commentaire": ("commentaire", "comment"),
    "mots_cles_chemin": ("mots_cles_chemin", "path_keywords"),
    "sensibilite": ("sensibilite", "sensitivity"),
    "perimetre": ("perimetre", "scope"),
}
CLES_QUI_DISENT_QUELQUE_CHOSE = ("sensibilite_par_defaut", "regles")
CLES_REQUISES_D_UNE_REGLE = ("mots_cles_chemin", "sensibilite", "perimetre")


class ReglesDeSensibiliteRefusees(ValueError):
    pass


_SEPARATEURS_DE_CHEMIN = re.compile(r"[\\/]+")


def dossiers_du_chemin(chemin: str) -> frozenset[str]:
    segments = _SEPARATEURS_DE_CHEMIN.split(chemin)
    return frozenset(plie for plie in (plier(segment).strip() for segment in segments[:-1]) if plie)


def ouvre_par_rapport_au_defaut(sensibilite: str, perimetre: str, defaut_de_sensibilite: str) -> bool:
    return (
        NIVEAUX_DE_SENSIBILITE.index(sensibilite) > NIVEAUX_DE_SENSIBILITE.index(defaut_de_sensibilite)
        or NIVEAUX_DE_PERIMETRE.index(perimetre) > NIVEAUX_DE_PERIMETRE.index(PERIMETRE_PAR_DEFAUT)
    )


@dataclass(frozen=True)
class Regle:
    mots: tuple[str, ...]
    sensibilite: str
    perimetre: str
    ouvre: bool

    def rang(self) -> tuple[int, int]:
        return (NIVEAUX_DE_PERIMETRE.index(self.perimetre), NIVEAUX_DE_SENSIBILITE.index(self.sensibilite))

    def correspond(self, chemin_plie: str, dossiers: frozenset[str]) -> bool:
        if self.ouvre:
            return any(mot in dossiers for mot in self.mots)
        return any(mot in chemin_plie for mot in self.mots)


@dataclass(frozen=True)
class ReglesDeSensibilite:
    sensibilite_par_defaut: str
    regles: tuple[Regle, ...]

    def _classer_un(self, chemin: str) -> tuple[tuple[int, int], tuple[str, str]]:
        plie = plier(chemin)
        dossiers = dossiers_du_chemin(chemin)
        retenues = [regle for regle in self.regles if regle.correspond(plie, dossiers)]
        if not retenues:
            resultat = (self.sensibilite_par_defaut, PERIMETRE_PAR_DEFAUT)
            rang = (NIVEAUX_DE_PERIMETRE.index(PERIMETRE_PAR_DEFAUT), NIVEAUX_DE_SENSIBILITE.index(resultat[0]))
            return rang, resultat
        plus_fermee = min(retenues, key=Regle.rang)
        return plus_fermee.rang(), (plus_fermee.sensibilite, plus_fermee.perimetre)

    def classer(self, *chemins: str) -> tuple[str, str]:
        return min((self._classer_un(chemin) for chemin in chemins), key=lambda lu: lu[0])[1]


def la_plus_fermee(anciennes: Iterable[str | None], nouvelle: str, niveaux: tuple[str, ...]) -> str:
    anciennes_presentes = {marque for marque in anciennes if marque}
    connues = [marque for marque in anciennes_presentes if marque in niveaux]
    inconnues = sorted(marque for marque in anciennes_presentes if marque not in niveaux)
    plus_fermee = min([nouvelle, *connues], key=niveaux.index)
    if plus_fermee == niveaux[0] or not inconnues:
        return plus_fermee
    return inconnues[0]


def marques_a_ecrire(
    par_chemin: Mapping[str, str] | None, du_meme_contenu: Sequence[Mapping[str, str]], sensibilite: str, perimetre: str
) -> tuple[str, str]:
    if par_chemin:
        return par_chemin.get("sensitivity") or sensibilite, par_chemin.get("scope") or perimetre
    return (
        la_plus_fermee((ligne.get("sensitivity") for ligne in du_meme_contenu), sensibilite, NIVEAUX_DE_SENSIBILITE),
        la_plus_fermee((ligne.get("scope") for ligne in du_meme_contenu), perimetre, NIVEAUX_DE_PERIMETRE),
    )


def lignes_du_meme_contenu(lignes: Iterable[Mapping[str, str]]) -> dict[str, list[Mapping[str, str]]]:
    par_empreinte: dict[str, list[Mapping[str, str]]] = {}
    for ligne in lignes:
        if ligne.get("sha256"):
            par_empreinte.setdefault(ligne["sha256"], []).append(ligne)
    return par_empreinte


def regles_de_l_instance(instance) -> ReglesDeSensibilite:
    return lire_les_regles(instance.sensitivity_rules_path())


def marques_de_la_piece(
    regles: ReglesDeSensibilite,
    chemins: Sequence[str],
    par_chemin: Mapping[str, str] | None,
    du_meme_contenu: Sequence[Mapping[str, str]],
) -> tuple[str, str]:
    sensibilite, perimetre = regles.classer(*chemins)
    return marques_a_ecrire(par_chemin, du_meme_contenu, sensibilite, perimetre)


def _refuser(fichier: Path, detail: str) -> ReglesDeSensibiliteRefusees:
    return ReglesDeSensibiliteRefusees(f"fichier des regles de sensibilite « {fichier.name} » refuse: {detail}")


def _lire_les_cles(
    contenu: Any, table: dict[str, tuple[str, ...]], fichier: Path, ou: str
) -> dict[str, Any]:
    if not isinstance(contenu, dict):
        raise _refuser(fichier, f"{ou} doit etre un dictionnaire, il est de type {type(contenu).__name__}.")
    canonique_par_nom = {plier(nom): canonique for canonique, noms in table.items() for nom in noms}
    lues: dict[str, Any] = {}
    ecrites_comme: dict[str, str] = {}
    for nom, valeur in contenu.items():
        canonique = canonique_par_nom.get(plier(str(nom)))
        if canonique is None:
            attendues = sorted({nom_attendu for noms in table.values() for nom_attendu in noms})
            raise _refuser(fichier, f"{ou}: la cle « {nom} » n'est lue par personne. Attendu l'une de {attendues}.")
        if canonique in lues:
            raise _refuser(
                fichier,
                f"{ou}: la cle est ecrite deux fois, « {ecrites_comme[canonique]} » et « {nom} ». Laquelle compte ?",
            )
        lues[canonique] = valeur
        ecrites_comme[canonique] = str(nom)
    return lues


def _niveau(valeur: Any, niveaux: tuple[str, ...], fichier: Path, ou: str) -> str:
    if not isinstance(valeur, str) or valeur not in niveaux:
        raise _refuser(fichier, f"{ou}: le niveau « {valeur} » est inconnu. Attendu l'un de {list(niveaux)}.")
    return valeur


def _mots_d_une_regle(valeur: Any, fichier: Path, ou: str) -> tuple[str, ...]:
    if not isinstance(valeur, list) or not valeur:
        raise _refuser(fichier, f"{ou}: les mots du chemin doivent former une liste non vide.")
    plies = []
    for mot in valeur:
        pli = plier(mot).strip() if isinstance(mot, str) else ""
        if not any(caractere.isalnum() for caractere in pli):
            raise _refuser(fichier, f"{ou}: le mot « {mot} » ne designe aucun chemin (il n'a ni lettre ni chiffre).")
        plies.append(pli)
    return tuple(plies)


def lire_les_regles(fichier: Path) -> ReglesDeSensibilite:
    contenu = load_structured_file(fichier)
    lues = _lire_les_cles(contenu, CLES_DU_FICHIER, fichier, "le fichier")
    if not any(cle in lues for cle in CLES_QUI_DISENT_QUELQUE_CHOSE):
        attendues = [nom for cle in CLES_QUI_DISENT_QUELQUE_CHOSE for nom in CLES_DU_FICHIER[cle]]
        raise _refuser(fichier, f"aucune des cles attendues n'y est ecrite. Attendu l'une de {attendues}.")
    defaut = _niveau(
        lues.get("sensibilite_par_defaut", "internal"), NIVEAUX_DE_SENSIBILITE, fichier, "sensibilite par defaut"
    )
    if NIVEAUX_DE_SENSIBILITE.index(defaut) > NIVEAUX_DE_SENSIBILITE.index(SENSIBILITE_LA_PLUS_OUVERTE_PAR_DEFAUT):
        raise _refuser(
            fichier,
            f"sensibilite par defaut: « {defaut} » ouvrirait toute piece que rien ne designe. "
            f"Le defaut ne peut pas etre plus ouvert que « {SENSIBILITE_LA_PLUS_OUVERTE_PAR_DEFAUT} ».",
        )
    liste = lues.get("regles", [])
    if not isinstance(liste, list):
        raise _refuser(fichier, "les regles doivent former une liste.")
    regles = []
    for numero, brute in enumerate(liste, start=1):
        ou = f"regle n°{numero}"
        cles = _lire_les_cles(brute, CLES_D_UNE_REGLE, fichier, ou)
        manquantes = [CLES_D_UNE_REGLE[cle][0] for cle in CLES_REQUISES_D_UNE_REGLE if cle not in cles]
        if manquantes:
            raise _refuser(fichier, f"{ou}: cles requises absentes {manquantes}. Une regle sans elles ne conclut pas.")
        mots = _mots_d_une_regle(cles["mots_cles_chemin"], fichier, ou)
        sensibilite = _niveau(cles["sensibilite"], NIVEAUX_DE_SENSIBILITE, fichier, ou)
        perimetre = _niveau(cles["perimetre"], NIVEAUX_DE_PERIMETRE, fichier, ou)
        regles.append(
            Regle(
                mots=mots,
                sensibilite=sensibilite,
                perimetre=perimetre,
                ouvre=ouvre_par_rapport_au_defaut(sensibilite, perimetre, defaut),
            )
        )
    return ReglesDeSensibilite(sensibilite_par_defaut=defaut, regles=tuple(regles))
