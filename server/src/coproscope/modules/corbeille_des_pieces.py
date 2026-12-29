# -*- coding: utf-8 -*-
from __future__ import annotations

import datetime as dt
import secrets
import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator

from ..vault import gouvernance_store
from . import _ajout_seul as aj
from .corbeille_lecture import MOUVEMENT_MISE, TABLE, etat_en_vigueur, pieces_a_la_corbeille
from .tickets.schema import AUTEUR_PAR_DEFAUT

COLONNES = ("mouvement_id", "doc_id", "mouvement", "raison", "origine", "auteur", "regle", "ecrit_a")
CLES = ("mouvement_id",)

REGLE = "corbeille-v1"
ORIGINE_HUMAINE = "CORRIGE_HUMAIN"
MOUVEMENT_REMISE = "remise"
MOUVEMENTS = (MOUVEMENT_MISE, MOUVEMENT_REMISE)
RAISON_MAX = 300
MENTION_CITATION = "à la corbeille"

LISTES_FERMEES = (("mouvement", MOUVEMENTS), ("origine", (ORIGINE_HUMAINE,)))


class CorbeilleRefusee(ValueError):
    pass


def declencheurs() -> dict[str, str]:
    return aj.declencheurs(TABLE, CLES, LISTES_FERMEES)


def assurer_tables(cx: sqlite3.Connection) -> None:
    gouvernance_store.ensure_schema(cx, COLONNES, table=TABLE, cles=CLES)
    cx.execute(f'CREATE INDEX IF NOT EXISTS idx_{TABLE}_doc ON "{TABLE}"("doc_id")')
    aj.poser_les_refus(cx, declencheurs())


@contextmanager
def _ouvrir(instance: Any, *, ecrire: bool) -> Iterator[sqlite3.Connection | None]:
    try:
        chemin = gouvernance_store.store_path(instance)
    except gouvernance_store.GouvernanceStoreIndisponible:
        if ecrire:
            raise CorbeilleRefusee("le coffre local n'est pas déclaré : la corbeille ne peut pas s'écrire") from None
        yield None
        return
    if not ecrire and not chemin.exists():
        yield None
        return
    with gouvernance_store.connexion(instance) as cx:
        if ecrire:
            assurer_tables(cx)
        elif not cx.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (TABLE,)).fetchone():
            yield None
            return
        yield cx


def est_a_la_corbeille(instance: Any, doc_id: str) -> bool:
    return (doc_id or "").strip() in pieces_a_la_corbeille(instance)


def historique(instance: Any, doc_id: str) -> list[dict[str, str]]:
    with _ouvrir(instance, ecrire=False) as cx:
        if cx is None:
            return []
        rows = cx.execute(f'SELECT * FROM "{TABLE}" WHERE doc_id=? ORDER BY rowid DESC', ((doc_id or "").strip(),))
        return [aj.ligne(r) for r in rows]


def _ecrire(instance: Any, doc_id: str, mouvement: str, raison: str, auteur: str) -> dict[str, str]:
    doc_id = (doc_id or "").strip()
    raison = (raison or "").strip()
    if not doc_id:
        raise CorbeilleRefusee("Aucune pièce désignée : sans identifiant, rien n'est mis à la corbeille.")
    if len(raison) > RAISON_MAX:
        raise CorbeilleRefusee(f"Raison de {len(raison)} caractères, maximum {RAISON_MAX} : refusée, jamais tronquée.")
    with _ouvrir(instance, ecrire=True) as cx, aj.transaction(cx):
        courante = etat_en_vigueur(cx).get(doc_id)
        a_la_corbeille = bool(courante) and courante["mouvement"] == MOUVEMENT_MISE
        if mouvement == MOUVEMENT_MISE and a_la_corbeille:
            raise CorbeilleRefusee("Cette pièce est déjà à la corbeille.")
        if mouvement == MOUVEMENT_REMISE and not a_la_corbeille:
            raise CorbeilleRefusee("Cette pièce n'est pas à la corbeille : rien à remettre.")
        ligne = {
            "mouvement_id": "CBL-%s" % secrets.token_hex(6).upper(),
            "doc_id": doc_id, "mouvement": mouvement, "raison": raison, "origine": ORIGINE_HUMAINE,
            "auteur": (auteur or "").strip() or AUTEUR_PAR_DEFAUT, "regle": REGLE,
            "ecrit_a": dt.datetime.now().astimezone().isoformat(timespec="microseconds"),
        }
        cx.execute(f'INSERT INTO "{TABLE}" ({", ".join(COLONNES)}) VALUES ({", ".join("?" * len(COLONNES))})',
                   tuple(ligne[c] for c in COLONNES))
        return ligne


def mettre_a_la_corbeille(instance: Any, doc_id: str, *, raison: str = "", auteur: str = "") -> dict[str, str]:
    return _ecrire(instance, doc_id, MOUVEMENT_MISE, raison, auteur)


def remettre(instance: Any, doc_id: str, *, raison: str = "", auteur: str = "") -> dict[str, str]:
    return _ecrire(instance, doc_id, MOUVEMENT_REMISE, raison, auteur)
