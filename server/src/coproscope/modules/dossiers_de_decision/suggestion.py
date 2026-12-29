# -*- coding: utf-8 -*-
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Sequence

from . import declaration as d
from . import vocabulaire as v


@dataclass(frozen=True)
class Candidat:

    doc_id: str
    nature: str = ""
    envoyee: bool | None = None
    signee: bool | None = None
    date: str = ""


@dataclass(frozen=True)
class Suggestion:

    doc_id: str
    raison: str

    @property
    def phrase(self) -> str:
        return v.RAISONS_DE_SUGGESTION[self.raison]


def _jour(texte: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat((texte or "").strip())
    except ValueError:
        return None


def _seul(candidats: Sequence[Candidat]) -> Candidat | None:
    return candidats[0] if len(candidats) == 1 else None


def suggerer(piece: d.PieceAttendue, candidats: Sequence[Candidat]) -> Suggestion | None:
    if not candidats:
        return None
    if piece.nature:
        de_la_nature = [c for c in candidats if c.nature == piece.nature]
        if not de_la_nature:
            return None
    else:
        de_la_nature = list(candidats)
    envoyee = _seul([c for c in de_la_nature if c.envoyee is True])
    if envoyee is not None:
        return Suggestion(envoyee.doc_id, v.RAISON_VERSION_ENVOYEE)
    signee = _seul([c for c in de_la_nature if c.signee is True])
    if signee is not None:
        return Suggestion(signee.doc_id, v.RAISON_SEULE_SIGNEE)
    if len(de_la_nature) > 1:
        jours = [(_jour(c.date), c) for c in de_la_nature]
        if all(jour is not None for jour, _ in jours):
            plus_recent = max(jour for jour, _ in jours)
            derniers = [c for jour, c in jours if jour == plus_recent]
            if len(derniers) == 1:
                return Suggestion(derniers[0].doc_id, v.RAISON_PLUS_RECENTE)
        return None
    if piece.nature:
        return Suggestion(de_la_nature[0].doc_id, v.RAISON_NATURE)
    return None
