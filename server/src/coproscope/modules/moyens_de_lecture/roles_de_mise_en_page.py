from __future__ import annotations

import re
from typing import Mapping, Sequence

from .contrat import (
    ROLE_EN_TETE_OU_LOGO,
    ROLE_FIGURE,
    ROLE_FORMULE,
    ROLE_LEGENDE,
    ROLE_LISTE,
    ROLE_NON_ETABLI,
    ROLE_NOTE_DE_BAS_DE_PAGE,
    ROLE_PIED_DE_PAGE,
    ROLE_TABLEAU,
    ROLE_TEXTE,
    ROLE_TITRE,
    ROLES_CONNUS,
    MotLu,
    Zone,
    rectangle_englobant,
)

VERSION_DE_LA_REGLE = "zones-par-mots/1"

CORRESPONDANCE_PAR_DEFAUT: dict[str, str] = {
    "title": ROLE_TITRE,
    "section_header": ROLE_TITRE,
    "text": ROLE_TEXTE,
    "list_item": ROLE_LISTE,
    "list": ROLE_LISTE,
    "table": ROLE_TABLEAU,
    "page_header": ROLE_EN_TETE_OU_LOGO,
    "page_footer": ROLE_PIED_DE_PAGE,
    "picture": ROLE_FIGURE,
    "figure": ROLE_FIGURE,
    "caption": ROLE_LEGENDE,
    "footnote": ROLE_NOTE_DE_BAS_DE_PAGE,
    "formula": ROLE_FORMULE,
}

_PREFIXE_BIO = re.compile(r"^(?:(?P<b>[bi])[-_ ])?(?P<nom>.+)$", re.IGNORECASE)
_ETIQUETTE_GENERIQUE = re.compile(r"^label_\d+$")


def forme_de_l_etiquette(etiquette: str) -> tuple[str, str]:
    brut = str(etiquette).strip()
    if brut.lower() == "o":
        return "o", ""
    correspondance = _PREFIXE_BIO.match(brut)
    if correspondance is None:
        return "", ""
    prefixe = (correspondance.group("b") or "").lower()
    nom = re.sub(r"[-\s]+", "_", correspondance.group("nom").strip().lower())
    return prefixe, nom


def etiquettes_generiques(table: Mapping[int, str]) -> bool:
    return bool(table) and all(_ETIQUETTE_GENERIQUE.match(str(v).strip().lower()) for v in table.values())


def role_de_l_etiquette(etiquette: str, correspondance: Mapping[str, str]) -> str:
    _prefixe, nom = forme_de_l_etiquette(etiquette)
    role = correspondance.get(nom, ROLE_NON_ETABLI)
    return role if isinstance(role, str) and role in ROLES_CONNUS else ROLE_NON_ETABLI


def verifier_la_correspondance(correspondance: Mapping[str, str]) -> dict[str, str]:
    pliee: dict[str, str] = {}
    for etiquette, role in correspondance.items():
        if role not in ROLES_CONNUS:
            raise ValueError("role inconnu dans la correspondance : %r" % (role,))
        pliee[forme_de_l_etiquette(etiquette)[1]] = role
    return pliee


def regrouper_en_zones(
    mots: Sequence[MotLu],
    etiquettes: Sequence[tuple[str, float] | None],
    *,
    page_index: int,
    correspondance: Mapping[str, str] = CORRESPONDANCE_PAR_DEFAUT,
) -> tuple[tuple[Zone, ...], int, int]:
    if len(mots) != len(etiquettes):
        raise ValueError("autant d'etiquettes que de mots")
    zones: list[Zone] = []
    sans_etiquette = hors_zone = 0
    courant: list[int] = []
    cle_courante: tuple[str, int] | None = None

    def fermer() -> None:
        nonlocal courant, cle_courante
        if courant:
            zones.append(_zone(mots, etiquettes, courant, page_index, correspondance))
        courant, cle_courante = [], None

    for rang, (mot, etiquette) in enumerate(zip(mots, etiquettes)):
        if etiquette is None:
            sans_etiquette += 1
            fermer()
            continue
        prefixe, nom = forme_de_l_etiquette(etiquette[0])
        if prefixe == "o":
            hors_zone += 1
            fermer()
            continue
        cle = (nom, mot.bloc)
        if prefixe == "b" or cle != cle_courante:
            fermer()
            cle_courante = cle
        courant.append(rang)
    fermer()
    return tuple(zones), sans_etiquette, hors_zone


def _zone(mots: Sequence[MotLu], etiquettes: Sequence[tuple[str, float] | None], indices: list[int],
          page_index: int, correspondance: Mapping[str, str]) -> Zone:
    rectangle = rectangle_englobant([mots[rang].rectangle for rang in indices])
    probabilites = [etiquettes[rang][1] for rang in indices]
    brute = etiquettes[indices[0]][0]
    return Zone(
        role=role_de_l_etiquette(brute, correspondance),
        page_index=page_index,
        rectangle=rectangle,
        score=round(sum(probabilites) / len(probabilites), 6),
        etiquette_brute=str(brute),
        score_minimal=round(min(probabilites), 6),
        nb_mots=len(indices),
        premier_mot=indices[0],
        dernier_mot=indices[-1],
    )
