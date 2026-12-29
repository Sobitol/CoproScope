from __future__ import annotations

import secrets
from datetime import datetime
from typing import Any

from . import _actes_schema as schema
from . import _actes_store as store
from . import _actes_vocabulaire as vocabulaire
from .tickets import note as note_ticket
from .tickets import reperes
from .tickets.contenu import GesteRefuse
from .tickets.schema import AUTEUR_PAR_DEFAUT

ORIGINE_HUMAINE = "CORRIGE_HUMAIN"
TEXTE_MAX = 2000
GENRES_DE_CASE = ("document",) + reperes.GENRES_A_SIGNE


class NoteRefusee(ValueError):
    pass


def _maintenant() -> datetime:
    return datetime.now().astimezone()


def _verifier_les_reperes(instance: Any, texte: str) -> None:
    try:
        trouves = list(reperes.lire(texte))
    except GesteRefuse as faute:
        raise NoteRefusee(str(faute)) from faute
    for genre, _cle in trouves:
        if genre not in GENRES_DE_CASE:
            raise NoteRefusee(
                "note : un repère d'un genre qui n'agit que dans un ticket n'est pas relié à une case"
            )
    try:
        for doc_id in dict.fromkeys(c for g, c in trouves if g == "document"):
            note_ticket._exiger_document(instance, doc_id)
        for genre in reperes.GENRES_A_SIGNE:
            cibles = tuple(dict.fromkeys(c for g, c in trouves if g == genre))
            if cibles:
                note_ticket._exiger_a_sa_source(instance, genre, cibles)
    except GesteRefuse as faute:
        raise NoteRefusee(str(faute)) from faute


def _derniere(instance: Any, niveau: str, sujet_id: str, controle: str) -> dict[str, str] | None:
    lignes = [
        l for l in store.lire_table(instance, schema.TABLE_NOTES)
        if l.get("sujet_kind") == niveau and l.get("sujet_id") == sujet_id
        and (l.get("controle") or "") == controle
    ]
    return max(lignes, key=lambda l: (l.get("ecrit_a") or l.get("constate_le") or "", l["note_id"]), default=None)


def ecrire_note(
    instance: Any,
    niveau: str,
    sujet_id: str,
    texte: str,
    *,
    controle: str = "",
    par: str = vocabulaire.PAR_PERSONNE,
    auteur: str = "",
    texte_machine: str = "",
    version_regle: str = "",
    maintenant: datetime | None = None,
) -> dict[str, str]:
    niveau = (niveau or "").strip().lower()
    sujet_id = (sujet_id or "").strip()
    texte = (texte or "").strip()
    if niveau not in vocabulaire.NIVEAUX_SUJET:
        raise NoteRefusee(f"Niveau {niveau!r} inconnu. Niveaux déclarés : {', '.join(vocabulaire.NIVEAUX_SUJET)}.")
    if not sujet_id:
        raise NoteRefusee("Aucun sujet désigné : sans clé qui tient, l'objet n'est pas encore rattachable.")
    if par not in vocabulaire.AUTEURS_DE_NOTE:
        raise NoteRefusee(f"Auteur de note {par!r} inconnu. Attendu : {', '.join(vocabulaire.AUTEURS_DE_NOTE)}.")
    if not texte:
        raise NoteRefusee("Une note vide n'est pas écrite : pour la retirer, on la retire.")
    if len(texte) > TEXTE_MAX:
        raise NoteRefusee(f"Texte de {len(texte)} caractères, maximum {TEXTE_MAX} : refusé, jamais tronqué.")
    _verifier_les_reperes(instance, texte)
    controle = (controle or "").strip()
    avant = _derniere(instance, niveau, sujet_id, controle)
    instant = maintenant or _maintenant()
    ligne = {
        "note_id": "NOTE-%s" % secrets.token_hex(5).upper(),
        "sujet_kind": niveau,
        "sujet_id": sujet_id,
        "controle": controle,
        "par": par,
        "auteur": (auteur or "").strip() or (AUTEUR_PAR_DEFAUT if par == vocabulaire.PAR_PERSONNE else ""),
        "texte": texte,
        "texte_machine": (texte_machine or "").strip(),
        "version_regle": (version_regle or "").strip(),
        "remplace": avant["note_id"] if avant and avant["etat"] == vocabulaire.ETAT_NOTE_EN_VIGUEUR else "",
        "etat": vocabulaire.ETAT_NOTE_EN_VIGUEUR,
        "constate_le": instant.date().isoformat(),
        "ecrit_a": instant.isoformat(timespec="microseconds"),
        "doc_id": "",
        "origine": ORIGINE_HUMAINE,
    }
    store.ecrire(instance, schema.TABLE_NOTES, [ligne], [])
    return ligne


def retirer_la_note(
    instance: Any, niveau: str, sujet_id: str, *, controle: str = "", auteur: str = "",
    maintenant: datetime | None = None,
) -> dict[str, str]:
    avant = _derniere(instance, niveau, sujet_id, (controle or "").strip())
    if not avant or avant["etat"] != vocabulaire.ETAT_NOTE_EN_VIGUEUR:
        raise NoteRefusee("Aucune note en vigueur à retirer.")
    instant = maintenant or _maintenant()
    ligne = dict(
        avant, note_id="NOTE-%s" % secrets.token_hex(5).upper(), remplace=avant["note_id"],
        etat=vocabulaire.ETAT_NOTE_RETIREE, par=vocabulaire.PAR_PERSONNE,
        auteur=(auteur or "").strip() or AUTEUR_PAR_DEFAUT,
        constate_le=instant.date().isoformat(), ecrit_a=instant.isoformat(timespec="microseconds"), origine=ORIGINE_HUMAINE,
    )
    store.ecrire(instance, schema.TABLE_NOTES, [ligne], [])
    return ligne


def note_en_vigueur(
    instance: Any, niveau: str, sujet_id: str, controle: str = "", *, texte_machine_actuel: str | None = None
) -> dict[str, Any] | None:
    derniere = _derniere(instance, niveau, sujet_id, (controle or "").strip())
    if not derniere or derniere["etat"] != vocabulaire.ETAT_NOTE_EN_VIGUEUR:
        return None
    changee = (
        texte_machine_actuel is not None
        and bool(derniere["texte_machine"])
        and derniere["texte_machine"] != texte_machine_actuel
    )
    return {**derniere, "machine_a_change": changee}


def historique(instance: Any, niveau: str, sujet_id: str, controle: str = "") -> list[dict[str, str]]:
    return sorted(
        (l for l in store.lire_table(instance, schema.TABLE_NOTES)
         if l.get("sujet_kind") == niveau and l.get("sujet_id") == sujet_id
         and (l.get("controle") or "") == (controle or "")),
        key=lambda l: (l.get("ecrit_a") or l.get("constate_le") or "", l["note_id"]), reverse=True,
    )
