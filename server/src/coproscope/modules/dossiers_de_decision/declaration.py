# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass

from .._budget_previsionnel_sources import SOURCES

TYPE_AG = "assemblee_generale"
TYPE_CS = "conseil_syndical_sur_delegation"
TYPE_AUTRE = "justice_administration_autre"
TYPES: dict[str, str] = {
    TYPE_AG: "Assemblée générale",
    TYPE_CS: "Conseil syndical, sur délégation",
    TYPE_AUTRE: "Justice, administration, autre",
}


@dataclass(frozen=True)
class NatureDeDossier:

    cle: str
    type: str
    libelle: str


NATURES_DE_DOSSIER: tuple[NatureDeDossier, ...] = (
    NatureDeDossier("ordinaire", TYPE_AG, "ordinaire"),
    NatureDeDossier("extraordinaire", TYPE_AG, "extraordinaire"),
    NatureDeDossier("sur_delegation", TYPE_CS, "sur délégation"),
    NatureDeDossier("justice_jugement", TYPE_AUTRE, "Justice · jugement"),
    NatureDeDossier("justice_ordonnance", TYPE_AUTRE, "Justice · ordonnance"),
    NatureDeDossier("administration_arrete", TYPE_AUTRE, "Administration · arrêté"),
    NatureDeDossier("autre", TYPE_AUTRE, "Autre"),
)


@dataclass(frozen=True)
class NatureDePiece:

    cle: str
    libelle: str
    type_registre: str | None
    feminin: bool = False


NATURES_DE_PIECE: tuple[NatureDePiece, ...] = (
    NatureDePiece("convocation", "convocation", "Convocation_AG", True),
    NatureDePiece("projet_de_convocation", "projet de convocation", None),
    NatureDePiece("annexe_de_convocation", "annexe de convocation", "Annexe_AG", True),
    NatureDePiece("demande_d_inscription", "demande d'inscription", None, True),
    NatureDePiece("pouvoir", "pouvoir", None),
    NatureDePiece("proces_verbal", "procès-verbal", "PV_AG"),
    NatureDePiece("feuille_de_presence", "feuille de présence", "Feuille_Presence_AG", True),
    NatureDePiece("avis_du_conseil", "avis du conseil", None),
    NatureDePiece("compte_rendu_du_conseil", "compte rendu du conseil syndical", "CR_CS"),
    NatureDePiece("devis", "devis", "Devis"),
    NatureDePiece("decision_du_tribunal", "décision du tribunal", None, True),
    NatureDePiece("assignation", "assignation", None, True),
    NatureDePiece("arrete", "arrêté", None),
    NatureDePiece("rapport", "rapport", None),
    NatureDePiece("plan", "plan", "Plan"),
)

QUAND_TOUJOURS = "toujours"
QUAND_COMPTES_APPROUVES = "si_comptes_approuves"
QUAND_BUDGET_VOTE = "si_budget_vote"
QUAND_DEVIS_APPROUVE = "si_devis_approuve"
QUAND_AVIS_REQUIS = "si_avis_requis"
QUAND_DELEGATION_UTILISEE = "si_delegation_utilisee"
QUANDS = (QUAND_TOUJOURS, QUAND_COMPTES_APPROUVES, QUAND_BUDGET_VOTE, QUAND_DEVIS_APPROUVE, QUAND_AVIS_REQUIS,
          QUAND_DELEGATION_UTILISEE)

GROUPE_VALIDITE = "I"
GROUPE_INFORMATION = "II"
PHRASE_DU_GROUPE: dict[str, str] = {
    GROUPE_VALIDITE: "exigée pour que le vote soit valable",
    GROUPE_INFORMATION: "à joindre pour informer les copropriétaires",
}
SOURCE_DE_L_ARTICLE_11 = "d67.11"
NON_VERIFIE = "non vérifié"

CLE_PIECE_D_APPUI = "piece_d_appui"


@dataclass(frozen=True)
class PieceAttendue:

    cle: str
    libelle: str
    nature: str = ""
    sous: str = ""
    groupe: str = ""
    alinea: str = ""
    quand: str = QUAND_TOUJOURS
    par_resolution: bool = False
    seulement_si_creee_par_une_personne: bool = False
    alinea_verifie_le: str = ""

    @property
    def source(self) -> str:
        return SOURCE_DE_L_ARTICLE_11 if self.groupe else ""


def _annexe(cle: str, libelle: str, alinea: str, nature: str, quand: str, groupe: str = GROUPE_VALIDITE,
            par_resolution: bool = False) -> PieceAttendue:
    return PieceAttendue(cle, libelle, nature, "convocation", groupe, alinea, quand, par_resolution)


_PIECE_D_APPUI = PieceAttendue(CLE_PIECE_D_APPUI, "Pièce d'appui", seulement_si_creee_par_une_personne=True)

PIECES_ATTENDUES_PAR_TYPE: dict[str, tuple[PieceAttendue, ...]] = {
    TYPE_AG: (
        PieceAttendue("convocation", "Convocation", "convocation"),
        _annexe("annexe_comptes", "Comptes : état financier et compte de gestion, avec le comparatif", "1°",
                "annexe_de_convocation", QUAND_COMPTES_APPROUVES),
        _annexe("annexe_budget", "Projet de budget, avec le comparatif du budget voté", "2°",
                "annexe_de_convocation", QUAND_BUDGET_VOTE),
        _annexe("annexe_devis", "Devis de la résolution", "3°", "devis", QUAND_DEVIS_APPROUVE, par_resolution=True),
        _annexe("avis_du_conseil", "Avis du conseil syndical (consultation obligatoire)", "3°", "avis_du_conseil",
                QUAND_AVIS_REQUIS, groupe=GROUPE_INFORMATION),
        PieceAttendue("proces_verbal", "Procès-verbal", "proces_verbal"),
        PieceAttendue("feuille_de_presence", "Feuille de présence", "feuille_de_presence", sous="proces_verbal"),
    ),
    TYPE_CS: (
        PieceAttendue("compte_rendu_du_conseil", "Compte rendu du conseil", "compte_rendu_du_conseil"),
        PieceAttendue("devis_valide", "Devis validé", "devis", sous="compte_rendu_du_conseil"),
        PieceAttendue("delegation_utilisee", "Délégation utilisée", "proces_verbal", sous="compte_rendu_du_conseil",
                      quand=QUAND_DELEGATION_UTILISEE),
    ),
    TYPE_AUTRE: (),
}

PIECES_ATTENDUES_PAR_NATURE_AUTRE: dict[str, tuple[PieceAttendue, ...]] = {
    "justice_jugement": (
        PieceAttendue("jugement", "Jugement", "decision_du_tribunal"),
        PieceAttendue("assignation", "Assignation", "assignation", sous="jugement"),
    ),
    "justice_ordonnance": (
        PieceAttendue("ordonnance", "Ordonnance", "decision_du_tribunal"),
        PieceAttendue("assignation", "Assignation", "assignation", sous="ordonnance"),
    ),
    "administration_arrete": (
        PieceAttendue("arrete", "Arrêté", "arrete"),
        PieceAttendue("rapport_de_visite", "Rapport de visite cité par l'arrêté", "rapport", sous="arrete"),
        PieceAttendue("plan", "Plan", "plan", sous="arrete"),
    ),
    "autre": (),
}


def type_de(cle: str) -> str:
    if cle not in TYPES:
        raise KeyError(f"Type de dossier {cle!r} inconnu. Déclarés : {', '.join(TYPES)}.")
    return TYPES[cle]


def natures_de_dossier(type_cle: str) -> tuple[NatureDeDossier, ...]:
    return tuple(n for n in NATURES_DE_DOSSIER if n.type == type_cle)


def nature_de_dossier(cle: str) -> NatureDeDossier:
    for nature in NATURES_DE_DOSSIER:
        if nature.cle == cle:
            return nature
    raise KeyError(f"Nature de dossier {cle!r} inconnue. Déclarées : {', '.join(n.cle for n in NATURES_DE_DOSSIER)}.")


def nature_de_piece(cle: str) -> NatureDePiece:
    for nature in NATURES_DE_PIECE:
        if nature.cle == cle:
            return nature
    raise KeyError(f"Nature de pièce {cle!r} inconnue. Déclarées : {', '.join(n.cle for n in NATURES_DE_PIECE)}.")


def pieces_attendues(type_cle: str, nature_cle: str = "", *, creee_par_une_personne: bool = False) -> tuple[PieceAttendue, ...]:
    type_de(type_cle)
    pieces = PIECES_ATTENDUES_PAR_TYPE[type_cle]
    if type_cle == TYPE_AUTRE:
        if nature_cle:
            if nature_de_dossier(nature_cle).type != TYPE_AUTRE:
                raise KeyError(f"La nature {nature_cle!r} n'est pas une nature de « {TYPES[TYPE_AUTRE]} ».")
        pieces = PIECES_ATTENDUES_PAR_NATURE_AUTRE.get(nature_cle, ())
    return pieces + ((_PIECE_D_APPUI,) if creee_par_une_personne else ())


def piece_attendue(type_cle: str, nature_cle: str, cle: str, *, creee_par_une_personne: bool = False) -> PieceAttendue:
    for piece in pieces_attendues(type_cle, nature_cle, creee_par_une_personne=creee_par_une_personne):
        if piece.cle == cle:
            return piece
    raise KeyError(f"Pièce attendue {cle!r} inconnue pour ce dossier.")


def natures_absentes_du_registre() -> tuple[str, ...]:
    return tuple(n.cle for n in NATURES_DE_PIECE if n.type_registre is None)


def nature_filtrable(piece: PieceAttendue) -> bool:
    return bool(piece.nature) and nature_de_piece(piece.nature).type_registre is not None


def fondement(piece: PieceAttendue) -> str:
    if not piece.groupe:
        return ""
    source = SOURCES[piece.source]
    verifie = f"alinéa relu le {piece.alinea_verifie_le}" if piece.alinea_verifie_le else NON_VERIFIE
    return (f"{PHRASE_DU_GROUPE[piece.groupe]} · {source.citation()}, {piece.groupe}, {piece.alinea} ({verifie})")
