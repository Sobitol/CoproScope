from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from ..core.reconnaissance_des_mots import SEUIL_DE_R0, SeuilDeDebut
from .declarations import JOURNAL
from .vues import FAMILLES, Vue

__all__ = [
    "BORNES", "SECTION", "SEUIL_DES_LISTES", "SEUIL_DES_VUES_PLAFONNEES", "Reglage", "lire_le_reglage", "seuil_de_la_vue",
]

BORNES = (1, 3)
SECTION = "recherche"
SEUIL_DES_LISTES = SeuilDeDebut(1, 1)
SEUIL_DES_VUES_PLAFONNEES = SEUIL_DE_R0


@dataclass(frozen=True)
class Reglage:

    texte: int | None = None
    chiffre: int | None = None
    par_famille: Mapping[str, tuple[int | None, int | None]] = field(default_factory=lambda: MappingProxyType({}))

    def pour(self, famille: str) -> tuple[int | None, int | None]:
        texte, chiffre = self.par_famille.get(famille, (None, None))
        return (self.texte if texte is None else texte), (self.chiffre if chiffre is None else chiffre)


def _un_seuil(valeur: Any, ou: str, anomalies: list[str]) -> int | None:
    if valeur is None:
        return None
    if isinstance(valeur, bool) or not isinstance(valeur, int) or not BORNES[0] <= valeur <= BORNES[1]:
        anomalies.append(f"{ou} : un seuil est un entier de {BORNES[0]} à {BORNES[1]}")
        return None
    return valeur


def _une_paire(brut: Any, ou: str, anomalies: list[str]) -> tuple[int | None, int | None]:
    if not isinstance(brut, Mapping):
        anomalies.append(f"{ou} : un objet est attendu (seuil_texte, seuil_chiffre)")
        return None, None
    texte = _un_seuil(brut.get("seuil_texte"), f"{ou}.seuil_texte", anomalies)
    chiffre = _un_seuil(brut.get("seuil_chiffre"), f"{ou}.seuil_chiffre", anomalies)
    if texte is not None and chiffre is not None and chiffre > texte:
        anomalies.append(f"{ou} : le seuil d'un mot qui porte un chiffre ({chiffre}) ne dépasse pas celui d'un texte ({texte})")
        chiffre = None
    return texte, chiffre


def lire_le_reglage(section: Any) -> tuple[Reglage, tuple[str, ...]]:
    anomalies: list[str] = []
    if section is None:
        return Reglage(), ()
    if not isinstance(section, Mapping):
        return Reglage(), (f"{SECTION} : un objet est attendu",)
    texte, chiffre = _une_paire(section, SECTION, anomalies)
    par_famille: dict[str, tuple[int | None, int | None]] = {}
    familles = section.get("par_famille") or {}
    if not isinstance(familles, Mapping):
        anomalies.append(f"{SECTION}.par_famille : un objet est attendu")
        familles = {}
    for nom, brut in familles.items():
        if nom not in FAMILLES:
            anomalies.append(f"{SECTION}.par_famille.{nom} : famille inconnue (connues : {', '.join(FAMILLES)})")
            continue
        par_famille[nom] = _une_paire(brut, f"{SECTION}.par_famille.{nom}", anomalies)
    return Reglage(texte, chiffre, MappingProxyType(par_famille)), tuple(anomalies)


_RETENU: list[tuple[Any, Reglage]] = []


def _reglage_garde(gardes: Any) -> Reglage:
    if _RETENU and _RETENU[0][0] is gardes:
        return _RETENU[0][1]
    if not gardes.gardee:
        JOURNAL.info("réglage de la recherche : valeurs par défaut. %s", gardes.raison)
    elif gardes.raison:
        JOURNAL.warning("réglage de la recherche : valeurs par défaut. %s", gardes.raison)
    reglage, anomalies = lire_le_reglage(gardes.section)
    for anomalie in anomalies:
        JOURNAL.warning("réglage de la recherche ignoré, valeur par défaut : %s", anomalie)
    _RETENU[:] = [(gardes, reglage)]
    _RAPPELEES.clear()
    return reglage


_RAPPELEES: set[tuple[int, str]] = set()


def _rappeler_le_plancher(gardes: Any, vue: Vue, plancher: SeuilDeDebut) -> None:
    cle = (id(gardes), vue.nom)
    if cle not in _RAPPELEES:
        _RAPPELEES.add(cle)
        JOURNAL.info("réglage de la recherche : la vue « %s » est plafonnée, son seuil ne descend pas sous %d lettres (%d avec un chiffre)",
                     vue.nom, plancher.lettres, plancher.avec_chiffre)


def seuil_de_la_vue(vue: Vue, instance: Any, *, gardes: Any = None) -> SeuilDeDebut:
    if vue.seuil_de_frappe is not None and vue.seuil_avec_chiffre is not None:
        return SeuilDeDebut(vue.seuil_de_frappe, vue.seuil_avec_chiffre)
    defaut = SEUIL_DES_LISTES if vue.liste_entiere else SEUIL_DES_VUES_PLAFONNEES
    if gardes is None:
        from ..web import disposition_store

        gardes = disposition_store.lire_seuils(instance)
    texte, chiffre = _reglage_garde(gardes).pour(vue.famille)
    lettres = defaut.lettres if texte is None else texte
    avec_chiffre = defaut.avec_chiffre if chiffre is None else chiffre
    if not vue.liste_entiere:
        plancher = SEUIL_DES_VUES_PLAFONNEES
        if lettres < plancher.lettres or avec_chiffre < plancher.avec_chiffre:
            _rappeler_le_plancher(gardes, vue, plancher)
        lettres, avec_chiffre = max(lettres, plancher.lettres), max(avec_chiffre, plancher.avec_chiffre)
    return SeuilDeDebut(lettres, min(avec_chiffre, lettres))
