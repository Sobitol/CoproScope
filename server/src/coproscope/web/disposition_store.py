# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from ..vault import gouvernance_store

FICHIER = "disposition_ecrans.sqlite3"
TABLE = "disposition_ecran"
UTILISATEUR_LOCAL = "utilisateur_local"

AVANCEE, SIMPLIFIEE = "avancee", "simplifiee"
INTERFACES: tuple[str, ...] = (AVANCEE, SIMPLIFIEE)
INTERFACE_PAR_DEFAUT = INTERFACES[0]

NON_DECLARE = ("La disposition et le choix de l'interface ne sont pas gardés : le coffre local de cette copropriété "
               "n'est pas déclaré dans sa configuration.")
ILLISIBLE = "La disposition gardée ne se lit pas : l'ordre d'origine est affiché."
NON_ECRIT = "La disposition n'a pas pu être enregistrée : le coffre local refuse l'écriture."
COURTES: dict[str, tuple[str, str]] = {
    NON_DECLARE: ("Disposition non gardée", "Interface non gardée"),
    ILLISIBLE: ("Disposition non lue", "Interface non lue"),
}
SEUILS_NON_DECLARES = ("Le réglage de la recherche n'est pas lu : le coffre local de cette copropriété n'est pas déclaré "
                       "dans sa configuration.")
SEUILS_ILLISIBLES = "Le réglage de la recherche gardé ne se lit pas."

ECRAN_RECHERCHE = "recherche"
COLONNES_AJOUTEES = ("tri", "colonnes", "seuils")


class DispositionNonGardee(Exception):
    pass


class OrdreRefuse(ValueError):
    pass


@dataclass(frozen=True)
class Disposition:
    interface: str
    ordre: tuple[str, ...]
    ordre_garde: bool
    gardee: bool
    raison: str = ""

    def court(self, interface: str) -> str:
        couple = COURTES.get(self.raison)
        return couple[0 if interface == AVANCEE else 1] if couple else ""


def chemin(instance: Any) -> Path:
    try:
        return gouvernance_store.store_path(instance).parent / FICHIER
    except gouvernance_store.GouvernanceStoreIndisponible:
        raise DispositionNonGardee(NON_DECLARE) from None


def _ordre_effectif(garde: Sequence[str], espaces: Sequence[str]) -> tuple[str, ...]:
    connus = [e for e in dict.fromkeys(garde) if e in espaces]
    return tuple(connus + [e for e in espaces if e not in connus])


def lire(instance: Any, ecran: str, espaces: Sequence[str], *, utilisateur: str = UTILISATEUR_LOCAL) -> Disposition:
    origine = tuple(espaces)
    try:
        fichier = chemin(instance)
    except DispositionNonGardee as refus:
        return Disposition(INTERFACE_PAR_DEFAUT, origine, False, False, str(refus))
    if not fichier.is_file():
        return Disposition(INTERFACE_PAR_DEFAUT, origine, False, True)
    try:
        with closing(sqlite3.connect("%s?mode=ro" % fichier.resolve().as_uri(), uri=True)) as connexion:
            ligne = connexion.execute(
                'SELECT interface, ordre FROM "%s" WHERE utilisateur = ? AND ecran = ?' % TABLE,
                (utilisateur, ecran)).fetchone()
        garde = json.loads(ligne[1]) if ligne and ligne[1] else None
    except (sqlite3.Error, OSError, ValueError):
        return Disposition(INTERFACE_PAR_DEFAUT, origine, False, True, ILLISIBLE)
    interface = ligne[0] if ligne and ligne[0] in INTERFACES else INTERFACE_PAR_DEFAUT
    if not isinstance(garde, list) or not all(isinstance(e, str) for e in garde):
        return Disposition(interface, origine, False, True)
    return Disposition(interface, _ordre_effectif(garde, origine), True, True)


def _ecrire(instance: Any, ecran: str, utilisateur: str, champs: dict[str, Any], maintenant: datetime | None) -> None:
    fichier = chemin(instance)
    horodatage = (maintenant or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    try:
        fichier.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(str(fichier))) as connexion, connexion:
            connexion.execute(
                'CREATE TABLE IF NOT EXISTS "%s" (utilisateur TEXT NOT NULL, ecran TEXT NOT NULL, interface TEXT, '
                'ordre TEXT, modifie_le TEXT NOT NULL, tri TEXT, colonnes TEXT, seuils TEXT, PRIMARY KEY (utilisateur, ecran))' % TABLE)
            colonnes = {ligne[1] for ligne in connexion.execute('PRAGMA table_info("%s")' % TABLE)}
            for colonne in COLONNES_AJOUTEES:
                if colonne not in colonnes:
                    connexion.execute('ALTER TABLE "%s" ADD COLUMN "%s" TEXT' % (TABLE, colonne))
            connexion.execute(
                'INSERT INTO "%s" (utilisateur, ecran, modifie_le) VALUES (?, ?, ?) '
                'ON CONFLICT (utilisateur, ecran) DO UPDATE SET modifie_le = excluded.modifie_le' % TABLE,
                (utilisateur, ecran, horodatage))
            for colonne, valeur in champs.items():
                connexion.execute('UPDATE "%s" SET "%s" = ? WHERE utilisateur = ? AND ecran = ?' % (TABLE, colonne),
                                  (valeur, utilisateur, ecran))
    except (sqlite3.Error, OSError):
        raise DispositionNonGardee(NON_ECRIT) from None
    _SEUILS_LUS.clear()


def choisir_interface(instance: Any, ecran: str, interface: str, *, utilisateur: str = UTILISATEUR_LOCAL,
                      maintenant: datetime | None = None) -> str:
    if interface not in INTERFACES:
        raise ValueError("interface inconnue")
    _ecrire(instance, ecran, utilisateur, {"interface": interface}, maintenant)
    return interface


def ranger(instance: Any, ecran: str, ordre: Sequence[Any], espaces: Sequence[str], *,
           utilisateur: str = UTILISATEUR_LOCAL, maintenant: datetime | None = None) -> tuple[str, ...]:
    if (not isinstance(ordre, (list, tuple)) or not all(isinstance(e, str) for e in ordre)
            or len(ordre) != len(espaces) or set(ordre) != set(espaces)):
        raise OrdreRefuse("l'ordre ne range pas exactement les espaces de la page")
    _ecrire(instance, ecran, utilisateur, {"ordre": json.dumps(list(ordre))}, maintenant)
    return tuple(ordre)


def retablir(instance: Any, ecran: str, *, utilisateur: str = UTILISATEUR_LOCAL,
             maintenant: datetime | None = None, colonnes: bool = False) -> None:
    _ecrire(instance, ecran, utilisateur, {"ordre": None, **({"colonnes": None} if colonnes else {})}, maintenant)


@dataclass(frozen=True)
class TriGarde:
    tri: dict[str, str] | None
    gardee: bool
    raison: str = ""


def lire_tri(instance: Any, ecran: str, *, utilisateur: str = UTILISATEUR_LOCAL) -> TriGarde:
    try:
        fichier = chemin(instance)
    except DispositionNonGardee as refus:
        return TriGarde(None, False, str(refus))
    if not fichier.is_file():
        return TriGarde(None, True)
    try:
        with closing(sqlite3.connect("%s?mode=ro" % fichier.resolve().as_uri(), uri=True)) as connexion:
            if "tri" not in {ligne[1] for ligne in connexion.execute('PRAGMA table_info("%s")' % TABLE)}:
                return TriGarde(None, True)
            ligne = connexion.execute('SELECT tri FROM "%s" WHERE utilisateur = ? AND ecran = ?' % TABLE,
                                      (utilisateur, ecran)).fetchone()
        garde = json.loads(ligne[0]) if ligne and ligne[0] else None
    except (sqlite3.Error, OSError, ValueError):
        return TriGarde(None, True, ILLISIBLE)
    if not isinstance(garde, dict) or not all(isinstance(garde.get(k), str) for k in ("colonne", "sens")):
        return TriGarde(None, True)
    return TriGarde({"colonne": garde["colonne"], "sens": garde["sens"]}, True)


def garder_tri(instance: Any, ecran: str, colonne: str, sens: str, *, utilisateur: str = UTILISATEUR_LOCAL,
               maintenant: datetime | None = None) -> None:
    _ecrire(instance, ecran, utilisateur, {"tri": json.dumps({"colonne": colonne, "sens": sens})}, maintenant)


@dataclass(frozen=True)
class SeuilsGardes:
    section: Any
    gardee: bool
    raison: str = ""


_SEUILS_SANS_COFFRE = SeuilsGardes(None, False, SEUILS_NON_DECLARES)
_SEUILS_RIEN_GARDE = SeuilsGardes(None, True)
_SEUILS_LUS: dict[tuple[str, str], tuple[tuple[int, int], SeuilsGardes]] = {}


def lire_seuils(instance: Any, *, utilisateur: str = UTILISATEUR_LOCAL) -> SeuilsGardes:
    try:
        fichier = chemin(instance)
    except (DispositionNonGardee, AttributeError):
        return _SEUILS_SANS_COFFRE
    try:
        etat_du_fichier = fichier.stat()
    except OSError:
        return _SEUILS_RIEN_GARDE
    empreinte, cle = (etat_du_fichier.st_mtime_ns, etat_du_fichier.st_size), (str(fichier), utilisateur)
    memorise = _SEUILS_LUS.get(cle)
    if memorise is not None and memorise[0] == empreinte:
        return memorise[1]
    lus = _lire_les_seuils(fichier, utilisateur)
    _SEUILS_LUS[cle] = (empreinte, lus)
    return lus


def _lire_les_seuils(fichier: Path, utilisateur: str) -> SeuilsGardes:
    try:
        with closing(sqlite3.connect("%s?mode=ro" % fichier.resolve().as_uri(), uri=True)) as connexion:
            if "seuils" not in {ligne[1] for ligne in connexion.execute('PRAGMA table_info("%s")' % TABLE)}:
                return _SEUILS_RIEN_GARDE
            ligne = connexion.execute('SELECT seuils FROM "%s" WHERE utilisateur = ? AND ecran = ?' % TABLE,
                                      (utilisateur, ECRAN_RECHERCHE)).fetchone()
        garde = json.loads(ligne[0]) if ligne and ligne[0] else None
    except (sqlite3.Error, OSError, ValueError):
        return SeuilsGardes(None, True, SEUILS_ILLISIBLES)
    return _SEUILS_RIEN_GARDE if garde is None else SeuilsGardes(garde, True)


VERSION_COLONNES = 1
LARGEUR_MIN, LARGEUR_MAX = 48, 800


class ColonnesRefusees(ValueError):
    pass


@dataclass(frozen=True)
class ColonnesGardees:
    ordre: tuple[str, ...]
    masquees: frozenset[str] = frozenset()
    largeurs: dict[str, int] = field(default_factory=dict)
    sous_titres: dict[str, str] = field(default_factory=dict)
    garde: bool = False
    gardee: bool = True
    raison: str = ""


def lire_colonnes(instance: Any, ecran: str, rendues: Sequence[str], *,
                  utilisateur: str = UTILISATEUR_LOCAL) -> ColonnesGardees:
    origine = ColonnesGardees(tuple(rendues))
    try:
        fichier = chemin(instance)
    except DispositionNonGardee as refus:
        return ColonnesGardees(tuple(rendues), gardee=False, raison=str(refus))
    if not fichier.is_file():
        return origine
    try:
        with closing(sqlite3.connect("%s?mode=ro" % fichier.resolve().as_uri(), uri=True)) as connexion:
            if "colonnes" not in {ligne[1] for ligne in connexion.execute('PRAGMA table_info("%s")' % TABLE)}:
                return origine
            ligne = connexion.execute('SELECT colonnes FROM "%s" WHERE utilisateur = ? AND ecran = ?' % TABLE,
                                      (utilisateur, ecran)).fetchone()
        garde = json.loads(ligne[0]) if ligne and ligne[0] else None
    except (sqlite3.Error, OSError, ValueError):
        return ColonnesGardees(tuple(rendues), raison=ILLISIBLE)
    if garde is None:
        return origine
    if (not isinstance(garde, dict) or garde.get("version") != VERSION_COLONNES
            or not isinstance(garde.get("ordre"), list) or not all(isinstance(c, str) for c in garde["ordre"])):
        return ColonnesGardees(tuple(rendues), raison=ILLISIBLE)
    connues = set(rendues)
    masquees = frozenset(c for c in garde.get("masquees", []) if isinstance(c, str) and c in connues)
    largeurs = {c: v for c, v in (garde.get("largeurs") or {}).items()
                if c in connues and isinstance(v, int) and LARGEUR_MIN <= v <= LARGEUR_MAX}
    sous_titres = {k: c for k, c in (garde.get("sous_titres") or {}).items()
                   if isinstance(k, str) and c in connues}
    return ColonnesGardees(_ordre_effectif(garde["ordre"], rendues), masquees, largeurs, sous_titres, True)


def garder_colonnes(instance: Any, ecran: str, rendues: Sequence[str], ordre: Sequence[Any], *,
                    masquees: Sequence[str] = (), largeurs: dict[str, Any] | None = None,
                    sous_titres: dict[str, str] | None = None, utilisateur: str = UTILISATEUR_LOCAL,
                    maintenant: datetime | None = None) -> ColonnesGardees:
    if (not isinstance(ordre, (list, tuple)) or not all(isinstance(c, str) for c in ordre)
            or len(ordre) != len(rendues) or set(ordre) != set(rendues)):
        raise ColonnesRefusees("l'ordre ne range pas exactement les colonnes du tableau")
    if not all(isinstance(c, str) and c in set(rendues) for c in masquees):
        raise ColonnesRefusees("une colonne masquée n'est pas une colonne du tableau")
    if len(set(masquees)) >= len(rendues):
        raise ColonnesRefusees("un tableau ne masque pas toutes ses colonnes")
    largeurs = dict(largeurs or {})
    if not all(c in set(rendues) and isinstance(v, int) and not isinstance(v, bool)
               and LARGEUR_MIN <= v <= LARGEUR_MAX for c, v in largeurs.items()):
        raise ColonnesRefusees("une largeur ne vise pas une colonne du tableau, ou sort des bornes")
    sous_titres = dict(sous_titres or {})
    if not all(isinstance(k, str) and k and c in set(rendues) for k, c in sous_titres.items()):
        raise ColonnesRefusees("un sous-titre glissé ne vise pas une colonne du tableau")
    choix = {"version": VERSION_COLONNES, "ordre": list(ordre), "masquees": sorted(set(masquees)),
             "largeurs": largeurs, "sous_titres": sous_titres}
    _ecrire(instance, ecran, utilisateur, {"colonnes": json.dumps(choix)}, maintenant)
    return ColonnesGardees(tuple(ordre), frozenset(masquees), largeurs, sous_titres, True)
