# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass, field
from html import unescape
from typing import Callable
from urllib.parse import parse_qsl, urlencode, urlsplit

HREF = re.compile(r"""href\s*=\s*(["'])(.*?)\1""", re.IGNORECASE | re.DOTALL)

HOTES_INTERNES = frozenset({"testserver", "127.0.0.1", "localhost"})

Obtenir = Callable[[str], "tuple[int, str, str]"]


@dataclass
class Parcours:
    pages: dict[str, int] = field(default_factory=dict)
    liens_morts: list[tuple[str, str, int]] = field(default_factory=list)
    plafond_atteint: bool = False
    origines: dict[str, str] = field(default_factory=dict)


def lien_interne(href: str) -> str | None:
    valeur = unescape(href).strip()
    if not valeur or valeur.startswith(("#", "mailto:", "tel:", "javascript:", "data:")):
        return None
    morceaux = urlsplit(valeur)
    if morceaux.scheme or morceaux.netloc:
        if morceaux.scheme not in {"http", "https"} or morceaux.hostname not in HOTES_INTERNES:
            return None
    elif not valeur.startswith("/") or valeur.startswith("//"):
        return None
    chemin = morceaux.path or "/"
    if chemin.startswith("/static/"):
        return None
    requete = [(cle, val) for cle, val in parse_qsl(morceaux.query, keep_blank_values=True) if cle != "token"]
    return chemin + ("?" + urlencode(requete) if requete else "")


def liens_de(texte: str) -> list[str]:
    vus: list[str] = []
    for _, href in HREF.findall(texte):
        interne = lien_interne(href)
        if interne is not None and interne not in vus:
            vus.append(interne)
    return vus


def parcourir(obtenir: Obtenir, depart: str = "/", plafond: int = 3000) -> Parcours:
    resultat = Parcours()
    file: deque[tuple[str, str]] = deque([(depart, "")])
    while file:
        chemin, origine = file.popleft()
        if chemin in resultat.pages:
            continue
        if len(resultat.pages) >= plafond:
            resultat.plafond_atteint = True
            break
        statut, type_contenu, texte = obtenir(chemin)
        resultat.pages[chemin] = statut
        resultat.origines.setdefault(chemin, origine)
        if statut >= 400:
            resultat.liens_morts.append((chemin, origine, statut))
            continue
        if "html" not in (type_contenu or "").lower():
            continue
        for lien in liens_de(texte):
            if lien not in resultat.pages:
                file.append((lien, chemin))
    return resultat
