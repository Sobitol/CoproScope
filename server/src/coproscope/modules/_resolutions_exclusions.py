# -*- coding: utf-8 -*-
from __future__ import annotations

import re

ENGAGE_UN_MARCHE_RE = re.compile(
    r"(?i)\bmarch[ée]s?\b|\bcontrats?\b|\bdevis\b|\btravaux\b|\bprestat\w*"
    r"|\bentreprise\b|\bfournisseur\b|\bmise\s+en\s+concurrence\b"
)

FONCTIONNEMENT_ASSEMBLEE_RE = re.compile(
    r"(?i)\bquitus\b|approb\w*\s+des\s+comptes|arr[êe]t[ée]\s+des\s+comptes"
    r"|\b[ée]lection\b|d[ée]signation\s+des\s+membres|proc[èe]s-verbal\s+de\s+la\s+pr[ée]c[ée]dente"
)


def controles_exclus(segment: str) -> list[dict[str, str]]:
    exclusions: list[dict[str, str]] = []
    if FONCTIONNEMENT_ASSEMBLEE_RE.search(segment) and not ENGAGE_UN_MARCHE_RE.search(segment):
        exclusions.append({
            "controle": "SEUIL",
            "motif": (
                "Cette resolution porte sur le fonctionnement de l'assemblee - comptes deja "
                "executes, quitus, election - et ne passe aucun marche ni contrat. Le seuil de "
                "l'article 21 alinea 2 mesure des marches et des contrats a passer: il ne peut "
                "pas etre franchi ici."
            ),
            "fondement": "loi 65-557, article 21 alinea 2",
        })
    return exclusions
