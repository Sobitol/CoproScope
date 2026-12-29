# -*- coding: utf-8 -*-
from __future__ import annotations

from .ancres.assemblee import ROLE_CONVOCATION, ROLE_PROCES_VERBAL

ROLES_DE_SEANCE: tuple[str, ...] = (ROLE_CONVOCATION, ROLE_PROCES_VERBAL)

ROLE_ANNEXE = "annexe"
ROLE_FEUILLE_DE_PRESENCE = "feuille_de_presence"

ROLE_DE_LA_PIECE_PAR_LE_TYPE: dict[str, str] = {
    "Convocation_AG": ROLE_CONVOCATION,
    "PV_AG": ROLE_PROCES_VERBAL,
    "Annexe_AG": ROLE_ANNEXE,
    "Feuille_Presence_AG": ROLE_FEUILLE_DE_PRESENCE,
}

ROLE_DE_SEANCE_ANNONCE_PAR_LE_TYPE: dict[str, str] = {
    type_: role for type_, role in ROLE_DE_LA_PIECE_PAR_LE_TYPE.items() if role in ROLES_DE_SEANCE
}


def est_une_piece_d_assemblee(document_type: object) -> bool:
    return str(document_type or "").strip() in ROLE_DE_LA_PIECE_PAR_LE_TYPE
