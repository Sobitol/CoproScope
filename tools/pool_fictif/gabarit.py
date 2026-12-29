# -*- coding: utf-8 -*-
from __future__ import annotations

if __package__ in (None, ""):
    import modele as m
    from formats import date_longue
else:
    from . import modele as m
    from .formats import date_longue

ENTETE = m.COPRO + "\n" + m.ADRESSE + "\nSyndic : " + m.SYNDIC + "\n\n"
MENTION = "\n\nDocument fictif, cree pour la demonstration de CoproScope."


def fait(jour) -> str:
    return m.VILLE + ", le " + date_longue(jour) + "\n\n"
