from __future__ import annotations

import html
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..core.refus_d_ouverture import RefusDOuverture

COURT = "⚠ Ne s'ouvre pas"


@dataclass(frozen=True)
class Refusee:
    nom: str
    phrase: str


class Decouvertes(list[Any]):

    def __init__(self, ouvrables: Iterable[Any] = (), refusees: Iterable[Refusee] = ()) -> None:
        super().__init__(ouvrables)
        self.refusees = tuple(refusees)


def refusee(fiche: Path, refus: RefusDOuverture) -> Refusee | None:
    dossier = fiche.resolve().parent
    nom = dossier.parent.name if dossier.name.lower() == "instance" else dossier.name
    return Refusee(nom, refus.PHRASE) if refus.PHRASE else None


def refusees_de(decouvertes: object) -> tuple[Refusee, ...]:
    return getattr(decouvertes, "refusees", ())


def carte(refusee: Refusee) -> str:
    nom, phrase = html.escape(refusee.nom), html.escape(refusee.phrase)
    return "\n".join((
        f'<div class="module-card instance-choice" tabindex="0" title="{phrase}" aria-label="{nom} : {phrase}">',
        f"  <strong>{nom}</strong>",
        f"  <small>{html.escape(COURT)}</small>",
        "</div>",
    ))
