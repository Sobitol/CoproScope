# -*- coding: utf-8 -*-

from __future__ import annotations

import re


GABARIT = "===== PAGE {index} ====="


def ecrire(index: int) -> str:
    return GABARIT.format(index=index)


MARQUEUR_RE = re.compile(r"(?m)^=+[ \t]*PAGE[ \t]+\d+[ \t]*=+[ \t]*$")


def sans_marqueurs(texte: str) -> str:
    return MARQUEUR_RE.sub("", texte or "")


def contenu_utile(texte: str) -> int:
    return sum(1 for c in sans_marqueurs(texte) if c.isalnum())


def porte_du_contenu(texte: str) -> bool:
    return contenu_utile(texte) > 0
