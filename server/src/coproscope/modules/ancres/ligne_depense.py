# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from typing import Callable, Iterable, Mapping

from . import magasin as m
from . import vocabulaire as v


@dataclass(frozen=True)
class LigneDeDepense:

    rang: int
    date: str = ""
    compte: str = ""
    reference: str = ""
    libelle: str = ""
    montant: str = ""

    def contenu(self) -> str:
        return "\x1f".join(" ".join(str(champ).split()) for champ in
                           (self.date, self.compte, self.reference, self.libelle, self.montant))

    def empreinte(self) -> str:
        return hashlib.sha256(self.contenu().encode("utf-8")).hexdigest()[:24]


def ligne_depuis_csv(rang: int, row: Mapping[str, str]) -> LigneDeDepense:
    return LigneDeDepense(
        rang=int(rang), date=row.get("date", ""), compte=row.get("account", ""), reference=row.get("reference", ""),
        libelle=row.get("label", ""), montant=row.get("amount", ""))


def cle_de_ligne(doc_id: str, rang: int) -> str:
    return f"{doc_id}|{int(rang)}"


def ancrer_la_ligne(cx: sqlite3.Connection, doc_id: str, ligne: LigneDeDepense) -> m.Ancre:
    return m.donner_ancre(
        cx, genre_source=v.GENRE_SOURCE_DOCUMENT, source=doc_id, ligne_source=str(int(ligne.rang)),
        genre_objet=v.GENRE_LIGNE_DEPENSE, cle=cle_de_ligne(doc_id, ligne.rang), empreinte=ligne.empreinte(),
        provenance=v.PROVENANCE_LUE)


def ancrer_la_piece(cx: sqlite3.Connection, doc_id: str, lignes: Iterable[LigneDeDepense]) -> dict[str, int]:
    neuves = relues = derivees = total = 0
    for ligne in lignes:
        total += 1
        ecrit = ancrer_la_ligne(cx, doc_id, ligne)
        if ecrit.objet_neuf:
            neuves += 1
        else:
            relues += 1
        if ecrit.derive:
            derivees += 1
    return {"lignes": total, "neuves": neuves, "relues": relues, "derivees": derivees}


def _lignes_de_la_piece(cx: sqlite3.Connection, doc_id: str) -> list[sqlite3.Row | tuple]:
    return cx.execute(
        'SELECT ancre, ligne_source, empreinte FROM "ancres_sources" WHERE genre_source=? AND source=? AND genre_objet=? '
        "ORDER BY rowid", (v.GENRE_SOURCE_DOCUMENT, doc_id, v.GENRE_LIGNE_DEPENSE)).fetchall()


def relier_les_versions(cx: sqlite3.Connection, piece_a: str, piece_b: str) -> dict[str, int]:
    a, b = sorted((piece_a, piece_b))
    par_empreinte: dict[str, tuple[list[str], list[str]]] = {}
    for position, piece in enumerate((a, b)):
        for ancre, _, empreinte in _lignes_de_la_piece(cx, piece):
            if empreinte:
                par_empreinte.setdefault(empreinte, ([], []))[position].append(ancre)
    liens = ambigues = sans_pendant = 0
    for empreinte, (cote_a, cote_b) in sorted(par_empreinte.items()):
        if not cote_a or not cote_b:
            sans_pendant += len(cote_a) + len(cote_b)
        elif len(cote_a) > 1 or len(cote_b) > 1:
            ambigues += 1
        elif m.declarer_lien(cx, cote_a[0], v.RELATION_MEME_LIGNE, cote_b[0], preuve=f"empreinte={empreinte}"):
            liens += 1
    return {"liens": liens, "ambigues": ambigues, "sans_pendant": sans_pendant}


def donneur(cx: sqlite3.Connection) -> Callable[[str, int, str, Mapping[str, str]], str]:
    def donner(piece: str, rang: int, statement_line_id: str, row: Mapping[str, str]) -> str:
        ecrit = ancrer_la_ligne(cx, piece, ligne_depuis_csv(rang, row))
        m.declarer_correspondance(cx, v.ANCIEN_STATEMENT_LINE_ID, statement_line_id, ecrit.ancre)
        return ecrit.ancre

    return donner
