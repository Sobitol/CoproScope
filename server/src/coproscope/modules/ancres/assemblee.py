# -*- coding: utf-8 -*-
from __future__ import annotations

import datetime as dt
import re
import sqlite3
from dataclasses import dataclass, field
from typing import Iterable, Sequence

from . import magasin as m
from . import schema as s
from . import vocabulaire as v

ROLE_CONVOCATION = "convocation"
ROLE_PROCES_VERBAL = "proces_verbal"
ROLES = (ROLE_CONVOCATION, ROLE_PROCES_VERBAL)
LIGNE_SEANCE = "seance"


def date_de_seance(valeur: object) -> tuple[str, str]:
    texte = str(valeur or "").strip()
    if not texte:
        return "", "date_non_lue"
    try:
        return dt.date.fromisoformat(texte[:10]).isoformat(), ""
    except ValueError:
        return "", "date_incomplete"


@dataclass(frozen=True)
class DocumentAssemblee:

    doc_id: str
    role: str
    date: str = ""
    heure: str = ""
    nature: str = ""
    numeros: tuple[str, ...] = ()
    syndicat: str = ""


@dataclass(frozen=True)
class Existant:

    ancre: str
    date: str
    syndicat: str
    documents: tuple[DocumentAssemblee, ...]


@dataclass(frozen=True)
class Decision:
    issue: str
    raison: str
    vers: str = ""
    groupe: str = ""
    preuve: str = ""


@dataclass(frozen=True)
class Rattachement:
    doc_id: str
    ancre: str
    issue: str
    raison: str
    preuve: str = ""
    deja_ecrit: bool = False
    divergence: str = ""


def _valeur(texte: object) -> str:
    return re.sub(r"[;=]", " ", str(texte or "")).strip()


def ecrire_preuve(doc: DocumentAssemblee, date: str, **plus: str) -> str:
    champs = {
        "role": doc.role, "date": date, "heure": doc.heure or "non_lue", "nature": doc.nature or "non_lue",
        "numeros": ",".join(doc.numeros) or "non_lus", "syndicat": doc.syndicat or "non_lu",
    }
    champs.update(plus)
    return ";".join(f"{cle}={_valeur(valeur)}" for cle, valeur in champs.items())


def lire_preuve(preuve: str) -> dict[str, str]:
    return dict(element.split("=", 1) for element in (preuve or "").split(";") if "=" in element)


def _document_depuis_preuve(doc_id: str, preuve: str) -> DocumentAssemblee:
    p = lire_preuve(preuve)
    non = {"non_lue", "non_lus", "non_lu"}
    return DocumentAssemblee(
        doc_id=doc_id, role=p.get("role", ""), date=p.get("date", ""),
        heure="" if p.get("heure", "") in non else p.get("heure", ""),
        nature="" if p.get("nature", "") in non else p.get("nature", ""),
        numeros=tuple(n for n in p.get("numeros", "").split(",") if n and n not in non),
        syndicat="" if p.get("syndicat", "") in non else p.get("syndicat", ""),
    )


ORDRE_DES_RAISONS = ("role_deja_present", "heure_differente", "nature_differente", "numero_vote_hors_ordre_du_jour")


def _contradiction(a: DocumentAssemblee, b: DocumentAssemblee) -> str:
    if a.role == b.role:
        return "role_deja_present"
    if a.heure and b.heure and a.heure != b.heure:
        return "heure_differente"
    if a.nature and b.nature and a.nature != b.nature:
        return "nature_differente"
    convocation = a if a.role == ROLE_CONVOCATION else b
    proces_verbal = b if convocation is a else a
    if convocation.numeros and proces_verbal.numeros:
        if any(numero not in convocation.numeros for numero in proces_verbal.numeros):
            return "numero_vote_hors_ordre_du_jour"
    return ""


def _conflits(pool: Sequence[DocumentAssemblee], nouveaux: set[str]) -> dict[str, str]:
    trouvees: dict[str, list[str]] = {}
    for i, a in enumerate(pool):
        for b in pool[i + 1:]:
            if a.doc_id not in nouveaux and b.doc_id not in nouveaux:
                continue
            raison = _contradiction(a, b)
            if raison:
                for doc in (a, b):
                    if doc.doc_id in nouveaux:
                        trouvees.setdefault(doc.doc_id, []).append(raison)
    return {doc_id: min(raisons, key=ORDRE_DES_RAISONS.index) for doc_id, raisons in trouvees.items()}


def _comparaison_de_l_ordre_du_jour(pool: Iterable[DocumentAssemblee]) -> str:
    pool = list(pool)
    convocations = [d for d in pool if d.role == ROLE_CONVOCATION]
    votes = [d for d in pool if d.role == ROLE_PROCES_VERBAL]
    if not convocations or not votes:
        return "sans_objet"
    return "comparee" if any(c.numeros for c in convocations) and any(p.numeros for p in votes) else "impossible"


def _candidats(existants: Sequence[Existant], syndicat: str, date: str) -> list[Existant]:
    return [e for e in existants if e.date == date and e.syndicat == syndicat]


def decider(nouveaux: Sequence[DocumentAssemblee], existants: Sequence[Existant] = ()) -> dict[str, Decision]:
    decisions: dict[str, Decision] = {}
    groupes: dict[tuple[str, str], list[DocumentAssemblee]] = {}
    for doc in nouveaux:
        date, raison = date_de_seance(doc.date)
        if not date:
            decisions[doc.doc_id] = Decision(v.ISSUE_NEUVE, raison, preuve=ecrire_preuve(doc, "non_lue" if raison == "date_non_lue" else _valeur(doc.date)))
            continue
        groupes.setdefault((doc.syndicat, date), []).append(doc)
    for (syndicat, date), docs in sorted(groupes.items()):
        docs = sorted(docs, key=lambda d: d.doc_id)
        candidates = _candidats(existants, syndicat, date)
        pool = [d for e in candidates for d in e.documents] if len(candidates) == 1 else []
        pool = pool + docs
        ids = {d.doc_id for d in docs}
        conflits = _conflits(pool, ids) if len(candidates) <= 1 else {}
        ordre_du_jour = _comparaison_de_l_ordre_du_jour(pool)
        if len(candidates) >= 2 or conflits:
            for doc in docs:
                raison = "deux_candidats" if len(candidates) >= 2 else conflits.get(doc.doc_id, "conflit_dans_le_groupe")
                decisions[doc.doc_id] = Decision(v.ISSUE_REFUSEE, raison, preuve=ecrire_preuve(doc, date, ordre_du_jour=ordre_du_jour))
        elif len(candidates) == 1:
            for doc in docs:
                decisions[doc.doc_id] = Decision(v.ISSUE_RATTACHEE, "concordance", vers=candidates[0].ancre,
                                                 preuve=ecrire_preuve(doc, date, ordre_du_jour=ordre_du_jour))
        else:
            groupe = f"{syndicat}|{date}"
            for rang, doc in enumerate(docs):
                issue, raison = (v.ISSUE_NEUVE, "premiere_lecture") if rang == 0 else (v.ISSUE_RATTACHEE, "concordance")
                decisions[doc.doc_id] = Decision(issue, raison, groupe=groupe,
                                                 preuve=ecrire_preuve(doc, date, ordre_du_jour=ordre_du_jour))
    return decisions


def ancre_du_document(cx: sqlite3.Connection | None, doc_id: str) -> dict[str, str]:
    if cx is None or not doc_id:
        return {}
    return m.lire_source(cx, v.GENRE_SOURCE_DOCUMENT, doc_id, LIGNE_SEANCE, v.GENRE_ASSEMBLEE)


def assemblees_par_date(cx: sqlite3.Connection | None) -> dict[str, tuple[str, ...]]:
    if cx is None:
        return {}
    rangees: dict[str, list[str]] = {}
    for ancre, attribut in cx.execute(
            f'SELECT ancre, attribut FROM "{s.TABLE_ANCRES}" WHERE genre_objet=? ORDER BY ancre', (v.GENRE_ASSEMBLEE,)):
        date, _ = date_de_seance(attribut)
        if date:
            rangees.setdefault(date, []).append(ancre)
    return {date: tuple(ancres) for date, ancres in rangees.items()}


def _existants(cx: sqlite3.Connection) -> list[Existant]:
    liste = []
    for objet in cx.execute(f'SELECT * FROM "{s.TABLE_ANCRES}" WHERE genre_objet=? ORDER BY rowid', (v.GENRE_ASSEMBLEE,)):
        sources = [l for l in m.sources_de(cx, objet["ancre"]) if l["ligne_source"] == LIGNE_SEANCE]
        docs = tuple(_document_depuis_preuve(l["source"], l["preuve"]) for l in sources)
        syndicat = docs[0].syndicat if docs else ""
        liste.append(Existant(objet["ancre"], objet["attribut"] or "", syndicat, docs))
    return liste


def _sans(existants: Sequence[Existant], doc_id: str) -> list[Existant]:
    reste = []
    for e in existants:
        docs = tuple(d for d in e.documents if d.doc_id != doc_id)
        if docs or not any(d.doc_id == doc_id for d in e.documents):
            reste.append(Existant(e.ancre, e.date, e.syndicat, docs))
    return reste


def rattacher(cx: sqlite3.Connection, documents: Sequence[DocumentAssemblee]) -> dict[str, Rattachement]:
    rendus: dict[str, Rattachement] = {}
    uniques = {d.doc_id: d for d in sorted(documents, key=lambda d: d.doc_id) if d.doc_id and d.role in ROLES}
    existants = _existants(cx)
    nouveaux = []
    for doc_id, doc in uniques.items():
        ligne = ancre_du_document(cx, doc_id)
        if not ligne:
            nouveaux.append(doc)
            continue
        divergence = ""
        refait = decider([doc], _sans(existants, doc_id)).get(doc_id)
        if refait and refait.issue == v.ISSUE_RATTACHEE and refait.vers and refait.vers != ligne["ancre"]:
            divergence = f"une relecture rattacherait ce document à {refait.vers}, il reste sur {ligne['ancre']}"
        rendus[doc_id] = Rattachement(doc_id, ligne["ancre"], ligne["issue"], ligne["raison"], ligne["preuve"],
                                      deja_ecrit=True, divergence=divergence)
    decisions = decider(nouveaux, existants)
    ancres_de_groupe: dict[str, str] = {}
    for doc in nouveaux:
        decision = decisions[doc.doc_id]
        date, _ = date_de_seance(doc.date)
        provenance = v.PROVENANCE_RATTACHEE if decision.issue == v.ISSUE_RATTACHEE else v.PROVENANCE_LUE
        cible = decision.vers or (ancres_de_groupe.get(decision.groupe, "") if decision.groupe else "")
        ecrit = m.donner_ancre(
            cx, genre_source=v.GENRE_SOURCE_DOCUMENT, source=doc.doc_id, ligne_source=LIGNE_SEANCE,
            genre_objet=v.GENRE_ASSEMBLEE, attribut=date, provenance=provenance, issue=decision.issue,
            raison=decision.raison, preuve=decision.preuve, rattacher_a=cible)
        if decision.groupe and decision.groupe not in ancres_de_groupe:
            ancres_de_groupe[decision.groupe] = ecrit.ancre
        rendus[doc.doc_id] = Rattachement(doc.doc_id, ecrit.ancre, decision.issue, decision.raison, decision.preuve)
    return rendus


def declarer_libelle(cx: sqlite3.Connection | None, doc_id: str, libelle: str) -> str:
    ligne = ancre_du_document(cx, doc_id)
    if cx is not None and ligne and libelle:
        m.declarer_correspondance(cx, v.ANCIEN_AG_ID, libelle, ligne["ancre"])
    return ligne.get("ancre", "")


def synthese(rattachements: Iterable[Rattachement]) -> dict[str, object]:
    liste = list(rattachements)
    par_raison: dict[str, int] = {}
    for r in liste:
        par_raison[r.raison] = par_raison.get(r.raison, 0) + 1
    return {
        "documents": len(liste),
        "rattaches": sum(1 for r in liste if r.issue == v.ISSUE_RATTACHEE),
        "ancres_neuves": sum(1 for r in liste if r.issue == v.ISSUE_NEUVE),
        "refuses": sum(1 for r in liste if r.issue == v.ISSUE_REFUSEE),
        "par_raison": dict(sorted(par_raison.items())),
        "divergences": sum(1 for r in liste if r.divergence),
    }
