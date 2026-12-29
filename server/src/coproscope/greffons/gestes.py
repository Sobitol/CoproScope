from __future__ import annotations

import sqlite3
from collections.abc import Callable, Collection
from dataclasses import dataclass
from typing import Any

from coproscope.core.common import now_iso
from coproscope.vault import gouvernance_store as magasin

from .chargeur import GreffonLu
from .empreinte import est_une_empreinte
from .fiche import (
    FORME_D_UN_IDENTIFIANT,
    FORME_D_UNE_VERSION,
    IDENTIFIANT_MAX,
    PREFIXE_DE_L_IDENTIFIANT,
    controler_un_texte_libre,
    controler_une_forme,
)
from .refus import Refus
from .revocation import lire_les_revoques

TABLE = "greffons_gestes"
GESTE_ACTIVE = "active"
GESTE_DESACTIVE = "desactive"
GESTES = (GESTE_ACTIVE, GESTE_DESACTIVE)
COLONNES = ("rang", "plugin_id", "version", "empreinte", "geste", "auteur", "date", "raison")
DECLENCHEURS = (
    f"{TABLE}_sans_modification",
    f"{TABLE}_sans_suppression",
    f"{TABLE}_sans_remplacement",
    f"{TABLE}_rang_continu",
)
RAISON_MAX = 200

_GESTES_SQL = ", ".join(f"'{g}'" for g in GESTES)
SCHEMA = f"""
CREATE TABLE IF NOT EXISTS {TABLE} (
    rang INTEGER PRIMARY KEY AUTOINCREMENT,
    plugin_id TEXT NOT NULL,
    version TEXT NOT NULL,
    empreinte TEXT NOT NULL,
    geste TEXT NOT NULL CHECK (geste IN ({_GESTES_SQL})),
    auteur TEXT NOT NULL,
    date TEXT NOT NULL,
    raison TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_{TABLE}_plugin ON {TABLE}(plugin_id, rang);
CREATE TRIGGER IF NOT EXISTS {DECLENCHEURS[0]} BEFORE UPDATE ON {TABLE}
BEGIN SELECT RAISE(ABORT, 'gestes de greffon : un geste ne se modifie pas'); END;
CREATE TRIGGER IF NOT EXISTS {DECLENCHEURS[1]} BEFORE DELETE ON {TABLE}
BEGIN SELECT RAISE(ABORT, 'gestes de greffon : un geste ne s''efface pas'); END;
CREATE TRIGGER IF NOT EXISTS {DECLENCHEURS[2]} BEFORE INSERT ON {TABLE}
WHEN EXISTS (SELECT 1 FROM {TABLE} WHERE rang = NEW.rang)
BEGIN SELECT RAISE(ABORT, 'gestes de greffon : un geste ne remplace pas un autre'); END;
CREATE TRIGGER IF NOT EXISTS {DECLENCHEURS[3]} AFTER INSERT ON {TABLE}
WHEN (SELECT COUNT(*) FROM {TABLE}) <> NEW.rang
BEGIN SELECT RAISE(ABORT, 'gestes de greffon : le rang d''un geste est celui qui suit le dernier'); END;
"""

AUTEUR_LOCAL = "utilisateur-local"
AUTEURS_DES_GESTES = (AUTEUR_LOCAL,)


class GesteRefuse(ValueError):

    def __init__(self, refus: tuple[Refus, ...]) -> None:
        self.refus = refus
        super().__init__("; ".join(f"{r.champ} : {r.code}" for r in refus))


@dataclass(frozen=True)
class Geste:

    rang: int
    plugin_id: str
    version: str
    empreinte: str
    geste: str
    auteur: str
    date: str
    raison: str


def _ouvrir(connexion: sqlite3.Connection) -> None:
    connexion.executescript(SCHEMA)
    reelles = tuple(ligne["name"] for ligne in connexion.execute(f'PRAGMA table_info("{TABLE}")'))
    if reelles != COLONNES:
        raise magasin.SchemaDeGouvernanceDivergent(
            f"table '{TABLE}' : la base porte les colonnes {reelles}, le code déclare {COLONNES}. Une table de gestes "
            "dont le schéma a dérivé ne s'écrit pas : l'historique d'activation est une donnée primaire.")


def _controler(plugin_id: object, version: object, empreinte: object, geste: object, auteur: object,
               raison: object) -> list[Refus]:
    refus: list[Refus] = []
    if isinstance(plugin_id, str) and plugin_id.startswith(PREFIXE_DE_L_IDENTIFIANT):
        refus += [Refus("plugin_id", r.code) for r in controler_une_forme(
            "plugin_id", plugin_id[len(PREFIXE_DE_L_IDENTIFIANT):], FORME_D_UN_IDENTIFIANT, IDENTIFIANT_MAX,
            "identifiant_mal_forme")]
    else:
        refus.append(Refus("plugin_id", "identifiant_mal_forme" if isinstance(plugin_id, str) else "type_incorrect"))
    refus += controler_une_forme("version", version, FORME_D_UNE_VERSION, 14, "version_mal_formee")
    if not est_une_empreinte(empreinte):
        refus.append(Refus("empreinte", "empreinte_mal_formee" if isinstance(empreinte, str) else "type_incorrect"))
    if geste not in GESTES:
        refus.append(Refus("geste", "valeur_hors_liste" if isinstance(geste, str) else "type_incorrect"))
    if not isinstance(auteur, str):
        refus.append(Refus("auteur", "type_incorrect"))
    elif auteur not in AUTEURS_DES_GESTES:
        refus.append(Refus("auteur", "valeur_hors_liste"))
    if raison != "":
        refus += controler_un_texte_libre("raison", raison, RAISON_MAX)
    return refus


RegleDeGeste = Callable[[Geste | None], Refus | None]


def _ecrire_un_geste(instance: Any, *, plugin_id: str, version: str, empreinte: str, geste: str, auteur: str,
                    raison: str = "", regle: RegleDeGeste | None = None, horloge: Callable[[], str] = now_iso) -> Geste:
    refus = _controler(plugin_id, version, empreinte, geste, auteur, raison)
    if refus:
        raise GesteRefuse(tuple(refus))
    date = horloge()
    with magasin.connexion(instance) as connexion, connexion:
        _ouvrir(connexion)
        if regle is not None:
            connexion.execute("BEGIN IMMEDIATE")
            ligne = connexion.execute(
                f"SELECT {', '.join(COLONNES)} FROM {TABLE} WHERE plugin_id = ? ORDER BY rang DESC LIMIT 1",
                (plugin_id,)).fetchone()
            refuse = regle(None if ligne is None else Geste(*(ligne[nom] for nom in COLONNES)))
            if refuse is not None:
                raise GesteRefuse((refuse,))
        curseur = connexion.execute(
            f"INSERT INTO {TABLE} (plugin_id, version, empreinte, geste, auteur, date, raison) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (plugin_id, version, empreinte, geste, auteur, date, raison))
        rang = int(curseur.lastrowid or 0)
    return Geste(rang, plugin_id, version, empreinte, geste, auteur, date, raison)


def lire_les_gestes(instance: Any) -> tuple[Geste, ...]:
    try:
        chemin = magasin.store_path(instance)
    except magasin.GouvernanceStoreIndisponible:
        return ()
    if not chemin.exists():
        return ()
    with magasin.connexion(instance) as connexion:
        existe = connexion.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (TABLE,)).fetchone()
        if existe is None:
            return ()
        reelles = tuple(ligne["name"] for ligne in connexion.execute(f'PRAGMA table_info("{TABLE}")'))
        if reelles != COLONNES:
            raise magasin.SchemaDeGouvernanceDivergent(
                f"table '{TABLE}' : la base porte les colonnes {reelles}, le code déclare {COLONNES}.")
        lignes = connexion.execute(f"SELECT {', '.join(COLONNES)} FROM {TABLE} ORDER BY rang").fetchall()
    return tuple(Geste(*(ligne[nom] for nom in COLONNES)) for ligne in lignes)


def magasin_disponible(instance: Any) -> bool:
    try:
        magasin.store_path(instance)
    except magasin.GouvernanceStoreIndisponible:
        return False
    return True


def dernier_geste(gestes: tuple[Geste, ...], plugin_id: str) -> Geste | None:
    trouve: Geste | None = None
    for geste in gestes:
        if geste.plugin_id == plugin_id and (trouve is None or geste.rang > trouve.rang):
            trouve = geste
    return trouve


def activer(instance: Any, greffon: GreffonLu, auteur: str, raison: str = "", *,
            horloge: Callable[[], str] = now_iso) -> Geste:
    return _activer(instance, greffon, auteur, raison, revoques=lire_les_revoques(), horloge=horloge)


def _activer(instance: Any, greffon: GreffonLu, auteur: str, raison: str, *, revoques: Collection[str],
             horloge: Callable[[], str]) -> Geste:
    if greffon.plugin_id in revoques:
        raise GesteRefuse((Refus("plugin_id", "greffon_revoque"),))

    def deja_actif(dernier: Geste | None) -> Refus | None:
        if dernier is not None and dernier.geste == GESTE_ACTIVE and dernier.empreinte == greffon.empreinte:
            return Refus("plugin_id", "deja_actif")
        return None

    return _ecrire_un_geste(
        instance, plugin_id=greffon.plugin_id, version=greffon.manifeste.version, empreinte=greffon.empreinte,
        geste=GESTE_ACTIVE, auteur=auteur, raison=raison, regle=deja_actif, horloge=horloge)


def desactiver(instance: Any, plugin_id: str, auteur: str, raison: str = "", *,
               horloge: Callable[[], str] = now_iso) -> Geste:
    derniere_activation = next((g for g in reversed(lire_les_gestes(instance))
                                if g.plugin_id == plugin_id and g.geste == GESTE_ACTIVE), None)
    if derniere_activation is None:
        raise GesteRefuse((Refus("plugin_id", "jamais_active"),))

    def deja_desactive(dernier: Geste | None) -> Refus | None:
        if dernier is not None and dernier.geste == GESTE_DESACTIVE:
            return Refus("plugin_id", "deja_desactive")
        return None

    return _ecrire_un_geste(
        instance, plugin_id=plugin_id, version=derniere_activation.version, empreinte=derniere_activation.empreinte,
        geste=GESTE_DESACTIVE, auteur=auteur, raison=raison, regle=deja_desactive, horloge=horloge)
