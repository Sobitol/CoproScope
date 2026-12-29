# -*- coding: utf-8 -*-
from __future__ import annotations

import re

from typing import Iterable

DEBRANCHES: dict[str, str] = {
    "ajouter_document": "RM-2026-0003",
    "messages_entrants": "RM-2026-0031",
    "courriers_preuves": "RM-2026-0028",
    "synchro_drive": "RM-2026-0014",
    "relais_ia": "RM-2026-0211",
}


def rebranchements(rebrancher: Iterable[str] = ()) -> frozenset[str]:
    demandes = frozenset(rebrancher)
    inconnus = sorted(demandes - set(DEBRANCHES))
    if inconnus:
        raise ValueError("ecrans a rebrancher inconnus: %s" % inconnus)
    return demandes


RETIRES: tuple[str, ...] = (
    "/actions",
    "/suggestions",
    "/pilotage",
    "/depot",
    "/gouvernance",
    "/confidentialite",
    "/coffre/partage",
)

CHEMINS_DEBRANCHES: dict[str, tuple[str, ...]] = {
    "ajouter_document": ("/documents/ajouter",),
    "messages_entrants": ("/messages/entrants",),
    "courriers_preuves": ("/courriers/preuves",),
    "synchro_drive": ("/coffre/drive",),
    "relais_ia": ("/ia/relais",),
}


def chemins_non_servis(rebranches: frozenset[str]) -> tuple[str, ...]:
    debranches = [c for cle, chemins in CHEMINS_DEBRANCHES.items() if cle not in rebranches for c in chemins]
    return RETIRES + tuple(debranches)


def entree(cle: str, rebranches: frozenset[str], *, classe: str, libelle: str, raison: str) -> dict[str, object]:
    import html

    from markupsafe import Markup

    from .etat_des_ecrans import ancre_en_pause

    chemin = CHEMINS_DEBRANCHES[cle][0]
    if cle in rebranches:
        return {"libelle": libelle, "href": chemin, "grise": ""}
    return {"libelle": libelle, "href": "",
            "grise": Markup(ancre_en_pause(classe, chemin, libelle, raison, html.escape(libelle)))}


def sous(chemin: str, prefixes: Iterable[str]) -> str | None:
    for prefixe in prefixes:
        if chemin == prefixe or chemin.startswith(prefixe + "/"):
            return prefixe
    return None


_ANCRE = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.S | re.I)
_HREF = re.compile(r"""\bhref\s*=\s*(["'])(.*?)\1""", re.S | re.I)


def neutraliser_liens(html: str, prefixes: tuple[str, ...]) -> tuple[str, int]:
    from ._parcours_liens import lien_interne

    compte = 0

    def remplacer(m):
        nonlocal compte
        href = _HREF.search(m.group(1))
        if not href:
            return m.group(0)
        interne = lien_interne(href.group(2))
        if interne is None or sous(interne.split("?", 1)[0], prefixes) is None:
            return m.group(0)
        compte += 1
        return '<span class="cs-lien-retire">%s</span>' % m.group(2)

    return _ANCRE.sub(remplacer, html), compte
