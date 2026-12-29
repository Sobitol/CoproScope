from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from ..core.reconnaissance_des_mots import mots, plier
from .declarations import Source, SourceInvalide
from .filtres import TYPE, Filtre

SIGNES = "/§"
_SIGNE = re.compile(r"(?<!\S)[/§]([^\s/§]+)(?=\s|$)")


@dataclass(frozen=True)
class SigneDeType:

    type: str
    debut: int
    fin: int


def _formes(source: Source) -> list[str]:
    return [mots(abreviation)[0] for abreviation in source.abreviations]


def verifier_les_abreviations(sources: Iterable[Source]) -> None:
    vues: list[tuple[str, str]] = []
    for source in sources:
        for forme in _formes(source):
            for autre, de_qui in vues:
                if forme == autre or forme.startswith(autre) or autre.startswith(forme):
                    raise SourceInvalide(
                        f"sources « {de_qui} » et « {source.cle} » : les abréviations « {autre} » et « {forme} » se confondent "
                        f"(égales, ou l'une commence l'autre) ; « /{autre} » serait lue de deux façons")
            vues.append((forme, source.cle))


def lire_les_signes_de_type(texte: str, sources: Iterable[Source]) -> tuple[str, list[Filtre], list[SigneDeType]]:
    sources = tuple(sources)
    verifier_les_abreviations(sources)
    par_forme = {forme: source.type for source in sources for forme in _formes(source)}
    if not par_forme:
        return texte, [], []
    filtres: list[Filtre] = []
    lus: list[SigneDeType] = []

    def retirer(trouve: re.Match[str]) -> str:
        type_ = par_forme.get(plier(trouve.group(1)))
        if type_ is None:
            return trouve.group(0)
        filtres.append(Filtre(TYPE, type_))
        lus.append(SigneDeType(type_, trouve.start(), trouve.end()))
        return " " * len(trouve.group(0))

    return _SIGNE.sub(retirer, texte), filtres, lus
