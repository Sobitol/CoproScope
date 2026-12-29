from __future__ import annotations

import csv
import importlib
import json
import logging
import os
import pkgutil
import sqlite3
import time
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

from . import magasins_a_version, mises_a_niveau, verrou_entre_programmes
from .refus_d_ouverture import RefusDOuverture

VERSION_COURANTE = 0
NOM_DE_LA_MARQUE = "version_du_rangement.json"
_CHAMP = "version"
_EN_COURS = "en_cours"
_PATIENCE = 1.0
_FAUTES = (OSError, ValueError, TypeError, LookupError, AttributeError, RuntimeError, sqlite3.Error, csv.Error)


def _fautes_de_lecture_de_la_fiche() -> tuple[type[Exception], ...]:
    try:
        from yaml import YAMLError
    except ImportError:
        return (OSError, ValueError, RuntimeError)
    return (OSError, ValueError, RuntimeError, YAMLError)


class RefusDeRangement(SystemExit, RefusDOuverture):

    def __init__(self, detail: str = "") -> None:
        super().__init__(f"{self.PHRASE} ({detail})" if detail else self.PHRASE)


_PREVENIR = "prévenez la personne qui vous a remis CoproScope"


class RangementPlusRecent(RefusDeRangement):
    PHRASE = ("Cette copropriété a été ouverte avec une version plus récente de CoproScope."
              " Demandez la nouvelle version à la personne qui vous a remis CoproScope, puis rouvrez-la.")


class RangementPlusAncien(RefusDeRangement):
    PHRASE = "Cette copropriété doit être mise à niveau avant de s'ouvrir."


class MarqueIllisible(RefusDeRangement):
    PHRASE = ("CoproScope ne reconnaît pas la façon dont cette copropriété est rangée, et ne l'ouvre pas pour ne rien abîmer."
              f" Ne changez rien dans son dossier et {_PREVENIR}.")


class MarqueTenue(RefusDeRangement):
    PHRASE = ("CoproScope n'arrive pas à lire le dossier de cette copropriété. Un autre programme le tient peut-être :"
              f" patientez un instant, puis relancez CoproScope ; si cela recommence, {_PREVENIR}.")


class CoproprieteIntrouvable(RefusDeRangement):
    PHRASE = "Ce dossier ne contient pas de copropriété que CoproScope sache lire."


class EtapesIncoherentes(RefusDeRangement):
    PHRASE = f"Ce programme CoproScope est incomplet : {_PREVENIR}."


class MiseANiveauOccupee(RefusDeRangement):
    PHRASE = "Cette copropriété est en cours de mise à niveau par un autre CoproScope. Réessayez dans un instant."


class MiseANiveauInachevee(RefusDeRangement):
    PHRASE = f"La mise à niveau de cette copropriété n'a pas abouti. Relancez CoproScope ; si cela recommence, {_PREVENIR}."


def lire_patiemment(chemin: Path, lecteur_de_fichier: Callable[[Path], Any]) -> Any:
    limite = time.monotonic() + _PATIENCE
    while True:
        try:
            return lecteur_de_fichier(chemin)
        except PermissionError:
            if chemin.is_dir():
                raise
            if time.monotonic() >= limite:
                raise MarqueTenue() from None
            time.sleep(0.05)


def lire(instance) -> int:
    try:
        octets = lire_patiemment(instance.instance_root / NOM_DE_LA_MARQUE, Path.read_bytes)
    except FileNotFoundError:
        return 0
    except OSError as faute:
        raise MarqueIllisible(type(faute).__name__) from None
    try:
        contenu = json.loads(octets.decode("utf-8-sig"))
    except ValueError:
        raise MarqueIllisible() from None
    version = contenu.get(_CHAMP) if isinstance(contenu, dict) else None
    if type(version) is not int or version < 0:
        raise MarqueIllisible()
    if version > VERSION_COURANTE or set(contenu) == {_CHAMP}:
        return version
    if set(contenu) == {_CHAMP, _EN_COURS} and contenu[_EN_COURS] is True and version > 0:
        return version - 1
    raise MarqueIllisible()


def _lire_sans_depasser(instance) -> int:
    version = lire(instance)
    if version > VERSION_COURANTE:
        raise RangementPlusRecent()
    return version


def verifier_a_l_ouverture(instance) -> None:
    if _lire_sans_depasser(instance) < VERSION_COURANTE:
        raise RangementPlusAncien()


def toutes_les_etapes() -> tuple[ModuleType, ...]:
    par_depart: dict[int, ModuleType] = {}
    for nom in sorted(m.name for m in pkgutil.iter_modules(mises_a_niveau.__path__) if not m.name.startswith("_")):
        etape = importlib.import_module(f"{mises_a_niveau.__name__}.{nom}")
        de, vers = getattr(etape, "DE", None), getattr(etape, "VERS", None)
        if not (type(de) is int and type(vers) is int and callable(getattr(etape, "appliquer", None))
                and callable(getattr(etape, "verifier", None))):
            raise EtapesIncoherentes(f"« {nom} » n'expose pas DE, VERS, appliquer et verifier")
        if vers != de + 1 or not 0 <= de < VERSION_COURANTE:
            raise EtapesIncoherentes(f"« {nom} » va de {de} à {vers}, le programme est en {VERSION_COURANTE}")
        if de in par_depart:
            deja = par_depart[de].__name__.rpartition(".")[2]
            raise EtapesIncoherentes(f"« {deja} » et « {nom} » partent toutes deux de {de}")
        par_depart[de] = etape
    manquants = [str(de) for de in range(VERSION_COURANTE) if de not in par_depart]
    if manquants:
        raise EtapesIncoherentes(f"aucune étape au départ de {', '.join(manquants)}")
    return tuple(par_depart[de] for de in range(VERSION_COURANTE))


def _magasins() -> list[ModuleType]:
    noms = sorted(m.name for m in pkgutil.iter_modules(magasins_a_version.__path__) if not m.name.startswith("_"))
    return [importlib.import_module(f"{magasins_a_version.__name__}.{nom}") for nom in noms]


def magasins_en_retard(instance) -> list[ModuleType]:
    return [magasin for magasin in _magasins() if magasin.en_retard(instance)]


def magasins_coupes(instance) -> list[ModuleType]:
    return [magasin for magasin in _magasins() if magasin.coupe(instance)]


def _mettre_les_magasins_a_niveau(instance) -> None:
    for magasin in magasins_en_retard(instance):
        nom = magasin.__name__.rpartition(".")[2]
        try:
            magasin.mettre_a_niveau(instance)
        except magasins_a_version.Tenu:
            raise MarqueTenue() from None
        except _FAUTES as faute:
            raise MiseANiveauInachevee(f"{nom}, {type(faute).__name__}") from faute
        if magasin.en_retard(instance):
            raise MiseANiveauInachevee(f"{nom}, résultat non vérifié")


def mettre_a_niveau(racine: str | Path, attente: float = 60.0) -> int:
    from coproscope.core import common

    fiche = Path(racine).resolve() / "instance.yml"
    if not fiche.is_file():
        raise CoproprieteIntrouvable()
    try:
        contenu = lire_patiemment(fiche, common.load_structured_file)
    except RefusDOuverture:
        raise
    except _fautes_de_lecture_de_la_fiche() as faute:
        raise CoproprieteIntrouvable(type(faute).__name__) from faute
    if not isinstance(contenu, dict):
        raise CoproprieteIntrouvable()
    instance = common.InstanceConfig(path=fiche, payload=contenu)
    version = _lire_sans_depasser(instance)
    if coupes := magasins_coupes(instance):
        common._refuser_une_instance_synchronisee(instance)
        for magasin in coupes:
            code = magasin.reprendre(instance)
            logging.getLogger("coproscope.rangement").warning("%s : %s", magasin.__name__.rpartition(".")[2], code)
    if version == VERSION_COURANTE and not magasins_en_retard(instance):
        return VERSION_COURANTE
    common._refuser_une_instance_synchronisee(instance)
    etapes = toutes_les_etapes()
    try:
        with verrou_entre_programmes.tenir(str(instance.instance_root / NOM_DE_LA_MARQUE), attente):
            for etape in etapes[_lire_sans_depasser(instance):]:
                passage = f"étape {etape.DE} vers {etape.VERS}"
                _ecrire(instance, {_CHAMP: etape.VERS, _EN_COURS: True})
                try:
                    etape.appliquer(instance)
                    juste = etape.verifier(instance) is True
                except _FAUTES as faute:
                    raise MiseANiveauInachevee(f"{passage}, {type(faute).__name__}") from faute
                if not juste:
                    raise MiseANiveauInachevee(f"{passage}, résultat non vérifié")
                _ecrire(instance, {_CHAMP: etape.VERS})
            _mettre_les_magasins_a_niveau(instance)
    except verrou_entre_programmes.Occupe:
        raise MiseANiveauOccupee() from None
    return VERSION_COURANTE


def _ecrire(instance, contenu: dict[str, object]) -> None:
    marque = instance.instance_root / NOM_DE_LA_MARQUE
    voisin = marque.with_name(marque.name + ".tmp")
    with voisin.open("w", encoding="utf-8") as sortie:
        json.dump(contenu, sortie)
        sortie.flush()
        os.fsync(sortie.fileno())
    os.replace(voisin, marque)
