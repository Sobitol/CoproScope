# -*- coding: utf-8 -*-

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING

from ..core.reconnaissance_des_mots import Nature

if TYPE_CHECKING:
    from .declarations import Source

PAR_NATURE, PAR_DECLARATION, ET_EXPLICITE, PAS_ENCORE = "nature", "declaration", "operateur_et", ""
FILTRE, COMPARAISON, OPERATEUR = "filtre", "comparaison", "operateur"


@dataclass(frozen=True)
class Signe:
    signe: str
    genre: str
    seul: bool
    lire_par: str
    pourquoi: str = ""
    nature: Nature | None = None
    a_venir: str = ""
    phrase: str = ""


def _table(*signes: Signe) -> Mapping[str, Signe]:
    return MappingProxyType({s.signe: s for s in signes})


SIGNES: Mapping[str, Signe] = _table(
    Signe("#", FILTRE, False, PAR_NATURE, "la référence : le champ de nature « référence » de chaque source", Nature.REFERENCE, phrase="la référence"),
    Signe("?", FILTRE, True, PAR_DECLARATION, "le champ qui déclare ce signe (source des tickets) ; sa phrase est celle que ce champ déclare"),
    Signe("!", FILTRE, True, PAS_ENCORE, "la note d'un ticket l'emploie déjà pour les interventions : l'auditeur UX tranche avant qu'il soit lu"),
    Signe("@", FILTRE, False, PAS_ENCORE, "attend la source des personnes (lot M2) ; la note l'emploie pour une mention"),
    Signe(">", COMPARAISON, False, PAS_ENCORE, "une date partielle attend le lot V, un montant la nature « montant » (E2)"),
    Signe("<", COMPARAISON, False, PAS_ENCORE, "comme « > »"),
    Signe("=", COMPARAISON, False, PAS_ENCORE, "comme « > »"),
    Signe("+", OPERATEUR, False, PAS_ENCORE,
          "« dans la boucle » : le sens que la note d'un ticket lui donne (« Mettre quelqu'un dans la boucle »), et un signe n'a qu'un sens dans tout le "
          "produit. « +x » cherchera ce dont x est dans la boucle, sur le modèle de « @x » ; il arrive avec "
          "la boucle et la source des personnes. D'ici là il se dit et ne se cherche jamais comme un mot",
          a_venir="cherchera qui est dans la boucle"),
)


def lus_pour(sources: Iterable[Source]) -> frozenset[str]:
    sources = tuple(sources)
    lus: set[str] = set()
    for signe, ligne in SIGNES.items():
        if ligne.lire_par == ET_EXPLICITE:
            lus.add(signe)
        elif ligne.lire_par == PAR_NATURE and any(c.nature is ligne.nature for s in sources for c in s.champs):
            lus.add(signe)
        elif ligne.lire_par == PAR_DECLARATION and any(c.signe == signe for s in sources for c in s.champs_filtrables()):
            lus.add(signe)
    return frozenset(lus)


def phrases_pour(sources: Iterable[Source]) -> dict[str, str]:
    sources = tuple(sources)
    phrases: dict[str, str] = {}
    for signe in lus_pour(sources):
        ligne = SIGNES[signe]
        if ligne.lire_par == PAR_DECLARATION:
            champ = next((c for s in sources for c in s.champs_filtrables() if c.signe == signe), None)
            phrase = dict(champ.phrases).get(champ.valeur_du_signe, "") if champ is not None else ""
        else:
            phrase = ligne.phrase
        if phrase:
            phrases[signe] = phrase
    return phrases


def signes_pris_ailleurs(table: Mapping[str, Signe], ailleurs: Mapping[str, Iterable[str]], decisions: Mapping[str, str] | None = None) -> dict[str, list[str]]:
    pris: dict[str, list[str]] = {}
    for signe, ligne in table.items():
        if not ligne.lire_par or signe in (decisions or {}):
            continue
        for endroit, signes in ailleurs.items():
            if signe in signes:
                pris.setdefault(signe, []).append(endroit)
    return pris
