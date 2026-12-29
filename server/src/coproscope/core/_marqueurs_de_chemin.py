# -*- coding: utf-8 -*-

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from .reconnaissance_des_mots import mots, plier

COLLEGE_PLANCHER = "C2_Coproprietaires"

CLES_RETIREES = {
    "public_path_markers": "elle donnait le college public (C0) a une piece, que CoproScope n'ouvre plus a personne",
}

CLES_DU_FICHIER = (
    "version", "commentaire", "default_college", "default_confidence",
    "path_rules", "negation_words", "document_type_rules",
)
CLES_SANS_LECTEUR = ("version", "commentaire")
CLES_QUI_DISENT_QUELQUE_CHOSE = ("default_college", "path_rules", "document_type_rules")
CLES_D_UNE_REGLE = ("raw_max_college", "derivative_max_college", "publication_form", "restriction_reasons", "confidence")
CLES_D_UNE_REGLE_DE_CHEMIN = ("markers", *CLES_D_UNE_REGLE)
CLES_D_UNE_REGLE_DE_TYPE = ("document_types", *CLES_D_UNE_REGLE)


class ReglesDeConfidentialiteRefusees(ValueError):
    pass


class ConfigurationLivree:

    @staticmethod
    def privacy_rules_path() -> Path:
        from .common import resource_path

        return resource_path("configs", "privacy_rules.default.yml")


CONFIGURATION_LIVREE = ConfigurationLivree()


@dataclass(frozen=True)
class Correspondance:

    college: str
    regle: Mapping[str, Any]
    ouvre: bool


def plie(texte: str) -> str:
    return plier(texte).replace("\\", "/")


def lit_les_mots(texte: str) -> tuple[str, ...]:
    return mots(texte)


def marque_dans(marqueur: str, texte: str) -> bool:
    return plie(marqueur) in plie(texte)


def positions(marque: tuple[str, ...], mots_du_champ: tuple[str, ...]) -> list[int]:
    longueur = len(marque)
    return [rang for rang in range(len(mots_du_champ) - longueur + 1) if mots_du_champ[rang:rang + longueur] == marque]


def est_niee(mots_du_champ: tuple[str, ...], composants: tuple[int, ...], debut: int, fin: int,
             negateurs: frozenset[str]) -> bool:
    touches = set(composants[debut:fin])
    return any(
        mot in negateurs for rang, mot in enumerate(mots_du_champ) if composants[rang] in touches and not debut <= rang < fin
    )


def ecrit_tel_quel(marqueur: str, champ: str) -> bool:
    return marqueur.lower() in champ.lower().replace("\\", "/")


def _champ_lu(champ: str) -> tuple[tuple[str, ...], tuple[int, ...]]:
    lus: list[tuple[str, int]] = [
        (mot, rang) for rang, composant in enumerate(re.split(r"[\\/]", champ)) for mot in lit_les_mots(composant)
    ]
    return tuple(mot for mot, _ in lus), tuple(rang for _, rang in lus)


def _marques_lues(marqueurs: Sequence[str], champs: Sequence[str], negateurs: frozenset[str]) -> tuple[set[str], bool]:
    lus = [(*_champ_lu(champ), champ) for champ in champs]
    presents: set[str] = set()
    niee = False
    for marqueur in marqueurs:
        marque = lit_les_mots(marqueur)
        if not marque:
            continue
        for mots_du_champ, composants, champ in lus:
            for debut in positions(marque, mots_du_champ):
                if est_niee(mots_du_champ, composants, debut, debut + len(marque), negateurs):
                    niee = True
                elif ecrit_tel_quel(marqueur, champ):
                    presents.add(marqueur)
    return presents, niee


def _college_exact(valeur: Any, rangs: Mapping[str, int]) -> str | None:
    if not isinstance(valeur, str):
        return None
    return {nom.lower(): nom for nom in rangs}.get(valeur.strip().lower())


def _refuser(fichier: Path, detail: str) -> ReglesDeConfidentialiteRefusees:
    return ReglesDeConfidentialiteRefusees(f"fichier des regles de confidentialite « {fichier.name} » refuse: {detail}")


def _cles_connues(contenu: Mapping[str, Any], connues: Sequence[str], fichier: Path, ou: str) -> None:
    for cle in contenu:
        if cle not in connues:
            retiree = f" Cle retiree: {CLES_RETIREES[cle]}." if cle in CLES_RETIREES else ""
            raise _refuser(fichier, f"{ou}: la cle « {cle} » n'est lue par personne.{retiree} Attendu l'une de {sorted(connues)}.")


def _mots_d_une_liste(valeur: Any, fichier: Path, ou: str, vide_permis: bool = False) -> list[str]:
    if not isinstance(valeur, list) or not (valeur or vide_permis):
        raise _refuser(fichier, f"{ou}: attendu une liste{'' if vide_permis else ' non vide'} de mots.")
    for mot in valeur:
        if not isinstance(mot, str) or not any(caractere.isalnum() for caractere in plie(mot)):
            raise _refuser(fichier, f"{ou}: le mot « {mot} » ne designe aucun chemin (il n'a ni lettre ni chiffre).")
    return valeur


def _commentaire_du_fichier(contenu: Mapping[str, Any], fichier: Path) -> None:
    if "commentaire" not in contenu:
        return
    valeur = contenu["commentaire"]
    if not all(isinstance(texte, str) for texte in (valeur if isinstance(valeur, list) else [valeur])):
        raise _refuser(fichier, "commentaire: attendu un texte, ou une liste de textes. Ce que la cle porte n'est lu par personne: "
                                "des regles ecrites dessous n'agiraient pas.")


def colleges_fermes(rangs: Mapping[str, int]) -> tuple[str, ...]:
    return tuple(nom for nom, rang in rangs.items() if rang < rangs[COLLEGE_PLANCHER])


def _college_ecrit(valeur: Any, rangs: Mapping[str, int], fichier: Path, ou: str) -> str:
    nom = _college_exact(valeur, rangs)
    if nom is None:
        raise _refuser(fichier, f"{ou}: le college « {valeur} » est inconnu. Attendu l'un de {list(rangs)}.")
    if nom in colleges_fermes(rangs):
        raise _refuser(fichier, f"{ou}: le college « {nom} » est ferme. CoproScope n'est accessible qu'aux coproprietaires: "
                                f"aucune piece n'est ouverte plus large que « {COLLEGE_PLANCHER} ».")
    return nom


def _regles(liste: Any, mots_de_la_regle: str, connues: Sequence[str], rangs: Mapping[str, int], fichier: Path,
            ou: str) -> list[Mapping[str, Any]]:
    if not isinstance(liste, list):
        raise _refuser(fichier, f"{ou} doit former une liste.")
    for numero, regle in enumerate(liste, start=1):
        place = f"{ou}, regle n°{numero}"
        if not isinstance(regle, dict):
            raise _refuser(fichier, f"{place} doit etre un dictionnaire.")
        _cles_connues(regle, connues, fichier, place)
        if mots_de_la_regle not in regle:
            raise _refuser(fichier, f"{place}: la cle « {mots_de_la_regle} » manque. Une regle sans ses mots ne conclut pas.")
        _mots_d_une_liste(regle[mots_de_la_regle], fichier, f"{place}, {mots_de_la_regle}")
        for cle in ("raw_max_college", "derivative_max_college"):
            if cle in regle:
                _college_ecrit(regle[cle], rangs, fichier, f"{place}, {cle}")
    return liste


def lire_le_fichier(contenu: Any, fichier: Path, rangs: Mapping[str, int], defaut_du_produit: str) -> dict[str, Any]:
    if not isinstance(contenu, dict):
        raise _refuser(fichier, f"le fichier doit etre un dictionnaire, il est de type {type(contenu).__name__}.")
    _cles_connues(contenu, CLES_DU_FICHIER, fichier, "le fichier")
    _commentaire_du_fichier(contenu, fichier)
    if not any(cle in contenu for cle in CLES_QUI_DISENT_QUELQUE_CHOSE):
        raise _refuser(fichier, f"aucune des cles attendues n'y est ecrite. Attendu l'une de {list(CLES_QUI_DISENT_QUELQUE_CHOSE)}.")
    defaut = _college_ecrit(contenu.get("default_college", defaut_du_produit), rangs, fichier, "default_college")
    regles = _regles(contenu.get("path_rules", []), "markers", CLES_D_UNE_REGLE_DE_CHEMIN, rangs, fichier, "path_rules")
    _regles(contenu.get("document_type_rules", []), "document_types", CLES_D_UNE_REGLE_DE_TYPE, rangs, fichier,
            "document_type_rules")
    ouvre = any(ouvre_sous(regle, rangs[defaut], rangs, defaut) for regle in regles)
    if ouvre or "negation_words" in contenu:
        _mots_d_une_liste(contenu.get("negation_words"), fichier,
                          "negation_words" + (" (obligatoire: ce fichier ouvre une piece)" if ouvre else ""))
    return contenu


def college_de_la_regle(regle: Mapping[str, Any], rangs: Mapping[str, int], defaut: str) -> str:
    return _college_exact(regle.get("raw_max_college"), rangs) or defaut


def ouvre_sous(regle: Mapping[str, Any], rang_du_defaut: int, rangs: Mapping[str, int], defaut: str) -> bool:
    return rangs[college_de_la_regle(regle, rangs, defaut)] < rang_du_defaut


def correspondances(regles: Mapping[str, Any], champs: Sequence[str], defaut: str,
                    rangs: Mapping[str, int]) -> list[Correspondance]:
    if not regles:
        return []
    rang_du_defaut = rangs[defaut]
    de_chemin = list(regles.get("path_rules", []))
    ouvrantes = [regle for regle in de_chemin if ouvre_sous(regle, rang_du_defaut, rangs, defaut)]
    negateurs = frozenset(mot for entree in regles.get("negation_words", []) for mot in lit_les_mots(entree))
    presents, niee = _marques_lues([m for regle in ouvrantes for m in regle["markers"]], champs, negateurs)
    plies = [plie(champ) for champ in champs]
    trouvees: list[Correspondance] = []
    for regle in de_chemin:
        college = college_de_la_regle(regle, rangs, defaut)
        if ouvre_sous(regle, rang_du_defaut, rangs, defaut):
            if not niee and any(marqueur in presents for marqueur in regle["markers"]):
                trouvees.append(Correspondance(college, regle, True))
        elif any(plie(marqueur) in texte for marqueur in regle["markers"] for texte in plies):
            trouvees.append(Correspondance(college, regle, False))
    return trouvees


def contribue(trouvee: Correspondance, college_final: str, rangs: Mapping[str, int]) -> bool:
    return not trouvee.ouvre or rangs[trouvee.college] >= rangs[college_final]
