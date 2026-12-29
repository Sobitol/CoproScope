# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import secrets
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from ...vault import gouvernance_store
from . import releve_schema as s

CONSERVATION = "aussi longtemps que l'instance, sans effacement automatique"
MAX_JOINTS = 20
MAX_JOINT = 200


class ReleveIndisponible(RuntimeError):
    pass


class ConversationInconnue(ReleveIndisponible):
    pass


def heure() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def nouvel_identifiant() -> str:
    return secrets.token_hex(8)


def _chemin_du_magasin(instance: Any) -> Path:
    from ...modules.zone_synchronisee import raison_de_refus

    try:
        chemin = gouvernance_store.store_path(instance)
    except gouvernance_store.GouvernanceStoreIndisponible:
        raise ReleveIndisponible("Le coffre local n'est pas déclaré dans cette instance.") from None
    if raison_de_refus(chemin.parent):
        raise ReleveIndisponible("Le coffre local de cette instance est dans un dossier synchronisé.")
    return chemin


@contextmanager
def _magasin(instance: Any) -> Iterator[sqlite3.Connection]:
    _chemin_du_magasin(instance)
    try:
        with gouvernance_store.connexion(instance) as cx:
            s.assurer_tables(cx)
            yield cx
    except (sqlite3.Error, OSError):
        raise ReleveIndisponible("Le relevé n'a pas pu être écrit sur ce poste.") from None


def joints_propres(joints: object) -> list[str]:
    if not isinstance(joints, list):
        return []
    return [j[:MAX_JOINT] for j in joints[:MAX_JOINTS] if isinstance(j, str) and j.strip()]


def ecrire_le_depart(
    instance: Any, *, conversation: str | None, envoi: str, corps: str, joints: list[str], consigne: str,
    modele: str, effort: str, au_dessus: bool,
) -> str:
    with _magasin(instance) as cx:
        try:
            cx.execute("BEGIN IMMEDIATE")
            if conversation is None:
                conversation = nouvel_identifiant()
                cx.execute('INSERT INTO "ia_conversations" ("conversation", "ouverte_le") VALUES (?, ?)', (conversation, heure()))
            elif cx.execute('SELECT 1 FROM "ia_conversations" WHERE "conversation" = ?', (conversation,)).fetchone() is None:
                cx.rollback()
                raise ConversationInconnue("Cette conversation n'existe pas.")
            cx.execute(
                'INSERT INTO "ia_releve" ("envoi", "genre", "conversation", "ecrit_le", "corps", "joints", "consigne", "modele", '
                '"effort", "au_dessus", "issue", "code", "reponse", "jetons_lus", "jetons_ecrits", "cout_usd") '
                "VALUES (?, 'depart', ?, ?, ?, ?, ?, ?, ?, ?, '', '', '', '', '', '')",
                (envoi, conversation, heure(), corps, json.dumps(joints, ensure_ascii=False), consigne, modele, effort,
                 "1" if au_dessus else "0"))
            cx.commit()
        except sqlite3.Error:
            cx.rollback()
            raise ReleveIndisponible("Le relevé n'a pas pu être écrit sur ce poste.") from None
    return conversation


def ecrire_l_issue(
    instance: Any, *, conversation: str, envoi: str, issue: str, code: str, reponse: str, jetons_lus: int,
    jetons_ecrits: int, cout_usd: float | None,
) -> None:
    with _magasin(instance) as cx:
        try:
            cx.execute("BEGIN IMMEDIATE")
            cx.execute(
                'INSERT INTO "ia_releve" ("envoi", "genre", "conversation", "ecrit_le", "corps", "joints", "consigne", "modele", '
                '"effort", "au_dessus", "issue", "code", "reponse", "jetons_lus", "jetons_ecrits", "cout_usd") '
                "VALUES (?, 'issue', ?, ?, '', '', '', '', '', '', ?, ?, ?, ?, ?, ?)",
                (envoi, conversation, heure(), issue, code, reponse, str(jetons_lus), str(jetons_ecrits),
                 "" if cout_usd is None else repr(cout_usd)))
            cx.commit()
        except sqlite3.Error:
            cx.rollback()
            raise ReleveIndisponible("Le relevé n'a pas pu être écrit sur ce poste.") from None


def _questions(lignes: list[sqlite3.Row]) -> list[dict[str, Any]]:
    fins = {r["envoi"]: r for r in lignes if r["genre"] == s.GENRE_ISSUE}
    rendu = []
    for r in (r for r in lignes if r["genre"] == s.GENRE_DEPART):
        fin = fins.get(r["envoi"])
        rendu.append({
            "envoi": r["envoi"], "conversation": r["conversation"], "heure": r["ecrit_le"], "corps": r["corps"],
            "joints": json.loads(r["joints"] or "[]"), "consigne": r["consigne"], "modele": r["modele"],
            "effort": r["effort"], "au_dessus_du_defaut": r["au_dessus"] == "1",
            "issue": fin["issue"] if fin else "interrompu", "code": fin["code"] if fin else "",
            "reponse": fin["reponse"] if fin else "",
            "jetons": {"lus": int(fin["jetons_lus"] or 0), "ecrits": int(fin["jetons_ecrits"] or 0)} if fin else None,
            "cout_usd": float(fin["cout_usd"]) if fin and fin["cout_usd"] else None,
        })
    return rendu


def lire(instance: Any, conversation: str) -> list[dict[str, Any]]:
    with _magasin(instance) as cx:
        lignes = cx.execute('SELECT * FROM "ia_releve" WHERE "conversation" = ? ORDER BY rowid', (conversation,)).fetchall()
    return _questions(lignes)


def lister(instance: Any) -> list[dict[str, Any]]:
    with _magasin(instance) as cx:
        return [
            {"conversation": r["conversation"], "ouverte_le": r["ouverte_le"], "questions": r["n"]}
            for r in cx.execute(
                'SELECT c."conversation", c."ouverte_le", (SELECT COUNT(*) FROM "ia_releve" r WHERE r."conversation" = '
                'c."conversation" AND r."genre" = \'depart\') AS n FROM "ia_conversations" c ORDER BY c.rowid DESC').fetchall()]


def compter(instance: Any) -> dict[str, int]:
    with _magasin(instance) as cx:
        un = lambda sql: int(cx.execute(sql).fetchone()[0])
        return {
            "conversations": un('SELECT COUNT(*) FROM "ia_conversations"'),
            "departs": un("SELECT COUNT(*) FROM \"ia_releve\" WHERE genre = 'depart'"),
            "fins": un("SELECT COUNT(*) FROM \"ia_releve\" WHERE genre = 'issue'"),
        }


def effacer_la_conversation(instance: Any, conversation: str) -> int:
    with _magasin(instance) as cx:
        try:
            cx.execute("PRAGMA secure_delete = ON")
            avant = int(cx.execute('SELECT COUNT(*) FROM "ia_releve" WHERE "conversation" = ?', (conversation,)).fetchone()[0])
            cx.execute("BEGIN IMMEDIATE")
            cx.execute('DELETE FROM "ia_conversations" WHERE "conversation" = ?', (conversation,))
            cx.commit()
        except sqlite3.Error:
            cx.rollback()
            raise ReleveIndisponible("L'effacement n'a pas pu être fait sur ce poste.") from None
    return avant


PHRASE_DU_SORT = (
    "Le relevé de l'IA (%(conversations)d conversations, %(lignes)d lignes) est gardé %(conservation)s. "
    "%(sort)s")
SORT_AVEC_L_INSTANCE = "Il sera effacé avec cette instance."
SORT_HORS_DE_L_INSTANCE = "Il reste sur ce poste si l'instance est supprimée : il s'efface par le geste d'effacement d'une conversation."


def sort_du_releve(instance: Any) -> str:
    comptes = compter(instance)
    dossier = gouvernance_store.store_path(instance).parent.resolve()
    try:
        dossier.relative_to(Path(instance.instance_root).resolve())
        sort = SORT_AVEC_L_INSTANCE
    except ValueError:
        sort = SORT_HORS_DE_L_INSTANCE
    return PHRASE_DU_SORT % {"conversations": comptes["conversations"], "lignes": comptes["departs"] + comptes["fins"],
                             "conservation": CONSERVATION, "sort": sort}
