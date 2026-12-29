# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Iterable

from . import magasin as m
from . import resolution as res
from . import vocabulaire as v

DECISION_CONSEIL = "conseil"
DECISION_URGENCE = "urgence"
DECISIONS = (DECISION_CONSEIL, DECISION_URGENCE)

RAISON_SANS_RESOLUTION = "resolution_sans_ancre"
RAISON_DISPUTEE = "resolution_disputee"
RAISON_NUMERO = "numero_non_lu"


@dataclass(frozen=True)
class LigneActe:

    acte_id: str
    etat: str
    origine: str
    doc_id: str
    numero: str
    sous_numero: str = ""


def ligne_de_source(etat: str, origine: str) -> str:
    return f"{etat}|{origine}"


def ancrer(cx: sqlite3.Connection, lignes: Iterable[LigneActe]) -> dict[str, object]:
    neufs = rattaches = 0
    non_etablis: dict[str, int] = {}
    correspondances = 0
    total = 0
    for ligne in lignes:
        total += 1
        numero = (ligne.numero or "").strip()
        if not numero.isdigit():
            non_etablis[RAISON_NUMERO] = non_etablis.get(RAISON_NUMERO, 0) + 1
            continue
        ancres = res.ancres_du_numero(cx, ligne.doc_id, int(numero), (ligne.sous_numero or "").strip())
        if len(ancres) != 1:
            raison = RAISON_SANS_RESOLUTION if not ancres else RAISON_DISPUTEE
            non_etablis[raison] = non_etablis.get(raison, 0) + 1
            continue
        existe = bool(m.objet_de_la_cle(cx, v.GENRE_ACTE, ancres[0]))
        ecrit = m.donner_ancre(
            cx, genre_source=v.GENRE_SOURCE_ANCRE, source=ancres[0], ligne_source=ligne_de_source(ligne.etat, ligne.origine),
            genre_objet=v.GENRE_ACTE, cle=ancres[0], provenance=v.PROVENANCE_RATTACHEE if existe else v.PROVENANCE_LUE,
            issue=v.ISSUE_RATTACHEE if existe else v.ISSUE_NEUVE,
            raison="concordance" if existe else "premiere_lecture")
        if ecrit.objet_neuf:
            neufs += 1
        elif ecrit.source_ecrite:
            rattaches += 1
        if m.declarer_correspondance(cx, v.ANCIEN_ACTE_ID, ligne.acte_id, ecrit.ancre):
            correspondances += 1
    return {"lignes_lues": total, "actes_neufs": neufs, "lignes_rattachees": rattaches,
            "correspondances_declarees": correspondances, "non_etablis": dict(sorted(non_etablis.items()))}


def ancre_de_decision(cx: sqlite3.Connection, genre: str, doc_id: str, rang: int, *, empreinte: str = "") -> m.Ancre:
    if genre not in DECISIONS:
        raise ValueError("genre de décision inconnu : il se déclare dans DECISIONS")
    ligne = f"{genre}|{int(rang)}"
    return m.donner_ancre(
        cx, genre_source=v.GENRE_SOURCE_DOCUMENT, source=doc_id, ligne_source=ligne, genre_objet=v.GENRE_ACTE,
        cle=f"{doc_id}|{ligne}", empreinte=empreinte, provenance=v.PROVENANCE_LUE, issue=v.ISSUE_NEUVE,
        raison="premiere_lecture")
