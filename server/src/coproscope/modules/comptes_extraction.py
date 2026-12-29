from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable

from ._budget_previsionnel_modele import Annexes, BudgetPrevisionnel, Dossier, LigneBudget
from ._comptes_extraction_annexe import lire_annexe
from ._comptes_extraction_controles import (
    PieceJustificative,
    constats_contre_pieces,
    constats_internes,
    totaux_de_bloc,
)
from ._comptes_extraction_etat import lire_etat_depenses
from ._comptes_extraction_modele import (
    AnnexeComptable,
    ConstatExtraction,
    EtatDepenses,
    LigneEtat,
    ProfilTableau,
    TotalEtat,
)

ETAT_DES_DEPENSES = "ETAT_DES_DEPENSES"
ANNEXE = "ANNEXE"
INDETERMINEE = "INDETERMINEE"

_NUMERO_ANNEXE = re.compile(r"ANNEXE\s*N\s*[°ºo]?\s*(\d)", re.IGNORECASE)


@dataclass(frozen=True)
class PieceAssemblee:

    identifiant: str
    texte: str


@dataclass(frozen=True)
class DossierComptable:

    etats: tuple[EtatDepenses, ...] = ()
    annexes: tuple[AnnexeComptable, ...] = ()
    sans_nature: tuple[str, ...] = ()
    constats: tuple[ConstatExtraction, ...] = ()

    def annexe(self, numero: str) -> AnnexeComptable | None:
        for element in self.annexes:
            if element.numero == numero:
                return element
        return None

    def etat_de_exercice(self, fin: str) -> EtatDepenses | None:
        for element in self.etats:
            if element.exercice_fin == fin:
                return element
        return None


def nature_de(texte: str) -> str:
    compact = " ".join(texte[:4000].upper().split())
    if "ETAT DES DEPENSES" in compact:
        return ETAT_DES_DEPENSES
    if "ANNEXE N" in compact:
        return ANNEXE
    return INDETERMINEE


def dossier_comptable(pieces: Iterable[PieceAssemblee]) -> DossierComptable:
    etats: list[EtatDepenses] = []
    annexes: list[AnnexeComptable] = []
    sans_nature: list[str] = []
    constats: list[ConstatExtraction] = []
    for piece in pieces:
        nature = nature_de(piece.texte)
        if nature == ETAT_DES_DEPENSES:
            etat = lire_etat_depenses(piece.texte)
            etats.append(etat)
            constats.extend(_rattacher(etat.constats, piece.identifiant))
            constats.extend(_rattacher(constats_internes(etat), piece.identifiant))
        elif nature == ANNEXE:
            for bloc in _blocs_d_annexe(piece.texte):
                lue = lire_annexe(bloc)
                if not lue.numero and lue.total_charges is None:
                    continue
                annexes.append(lue)
                constats.extend(_rattacher(lue.constats, piece.identifiant))
        else:
            sans_nature.append(piece.identifiant)
    return DossierComptable(
        etats=tuple(etats),
        annexes=tuple(annexes),
        sans_nature=tuple(sans_nature),
        constats=tuple(constats),
    )


def _blocs_d_annexe(texte: str) -> list[str]:
    lignes = texte.splitlines()
    bornes: list[int] = []
    dernier = ""
    for index, brut in enumerate(lignes):
        trouve = _NUMERO_ANNEXE.search(brut)
        if trouve is None:
            continue
        numero = trouve.group(1)
        if numero != dernier:
            bornes.append(index)
            dernier = numero
    if not bornes:
        return [texte]
    blocs: list[str] = []
    for position, borne in enumerate(bornes):
        debut = 0 if position == 0 else bornes[position]
        fin = bornes[position + 1] if position + 1 < len(bornes) else len(lignes)
        bloc = "\n".join(lignes[debut:fin]).strip()
        if bloc:
            blocs.append(bloc)
    return blocs


def _rattacher(
    constats: Iterable[ConstatExtraction],
    identifiant: str,
) -> list[ConstatExtraction]:
    rattaches: list[ConstatExtraction] = []
    for constat in constats:
        if constat.reference_piece:
            rattaches.append(constat)
            continue
        rattaches.append(
            ConstatExtraction(
                code=constat.code,
                message=constat.message,
                reference_piece=identifiant,
                compte=constat.compte,
                valeur_document=constat.valeur_document,
                valeur_calculee=constat.valeur_calculee,
            )
        )
    return rattaches


def dossier_assemblee(
    pieces: Iterable[PieceAssemblee],
    *,
    exercice_du_vote: str = "",
) -> tuple[Dossier, DossierComptable]:
    lu = dossier_comptable(pieces)
    annexe2 = lu.annexe("2")
    annexe3 = lu.annexe("3")
    budget = _budget_depuis(annexe3 or annexe2)
    return (
        Dossier(
            budget=budget,
            annexes=Annexes(
                total_charges_annexe2_courantes=_total_de(annexe2),
                total_charges_annexe3_courantes=_total_de(annexe3),
            ),
            reference=exercice_du_vote,
        ),
        lu,
    )


def _total_de(annexe: AnnexeComptable | None) -> float | None:
    if annexe is None or annexe.total_charges is None:
        return None
    return float(annexe.total_charges)


def _budget_depuis(annexe: AnnexeComptable | None) -> BudgetPrevisionnel:
    if annexe is None:
        return BudgetPrevisionnel()
    lignes: tuple[LigneBudget, ...] = ()
    return BudgetPrevisionnel(lignes=lignes, total_charges=_total_de(annexe))


__all__ = [
    "ANNEXE",
    "AnnexeComptable",
    "ETAT_DES_DEPENSES",
    "EtatDepenses",
    "INDETERMINEE",
    "ConstatExtraction",
    "DossierComptable",
    "LigneEtat",
    "PieceAssemblee",
    "PieceJustificative",
    "ProfilTableau",
    "TotalEtat",
    "constats_contre_pieces",
    "constats_internes",
    "dossier_assemblee",
    "dossier_comptable",
    "lire_annexe",
    "lire_etat_depenses",
    "nature_de",
    "totaux_de_bloc",
]
