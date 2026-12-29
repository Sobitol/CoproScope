# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from typing import Iterator, Mapping

from . import contenu
from .contenu import GesteRefuse

GENRES_A_SIGNE = ("personne", "lot", "cle")

GENRES_DE_REPERE = ("etape", "demande", "interlocuteur", "document", "ticket") + GENRES_A_SIGNE

_CROCHETS = re.compile(r"\[\[([^\[\]\n]*)\]\]")


def _lire_un(interieur: str) -> tuple[str, str]:
    genre, deux_points, cle = interieur.partition(":")
    if not deux_points or genre not in GENRES_DE_REPERE:
        raise GesteRefuse("note : un repère est d'un genre inconnu ou illisible")
    if not contenu.identifiant_valide(cle):
        raise GesteRefuse("note : un repère n'a pas la forme d'une clé")
    return genre, cle


def repere(genre: str, cle: str) -> str:
    return "[[%s:%s]]" % (genre, cle)


def lire(texte: str) -> Iterator[tuple[str, str]]:
    for trouve in _CROCHETS.finditer(texte):
        yield _lire_un(trouve.group(1))


def decouper(texte: str) -> Iterator[tuple[str, tuple[str, str] | None]]:
    debut = 0
    for trouve in _CROCHETS.finditer(texte):
        try:
            repere = _lire_un(trouve.group(1))
        except GesteRefuse:
            continue
        if trouve.start() > debut:
            yield texte[debut:trouve.start()], None
        yield "", repere
        debut = trouve.end()
    if debut < len(texte):
        yield texte[debut:], None


def reecrire(texte: str, definitifs: Mapping[tuple[str, str], str]) -> str:
    def remplacer(trouve: re.Match[str]) -> str:
        paire = _lire_un(trouve.group(1))
        if paire not in definitifs:
            raise GesteRefuse("note : un repère cite un objet que la note ne déclare pas")
        return repere(paire[0], definitifs[paire])

    return _CROCHETS.sub(remplacer, texte)
