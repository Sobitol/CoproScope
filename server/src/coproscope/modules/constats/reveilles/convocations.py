from __future__ import annotations

from typing import Any

from ... import _convocation_store
from ..forme import (
    INAPPLICABLE, PAS_ENCORE_LUE, REGLE_DU_PRODUIT, Appui, Constat, Entree, Fondement, Occurrence, Phrase,
)
from ..matiere import Besoin, juger, portee
from ..registre import Controle

CLE = "convocations.pieces_citees"
CONVOCATIONS, ANNEXES, PAR_LEUR_NOM = "convocations", "annexes_au_dossier", "pieces_citees_par_leur_nom"
FONDEMENTS = (Fondement(REGLE_DU_PRODUIT),)


def _numeros_par_piece(lignes: list[dict[str, str]]) -> dict[str, set[int]]:
    cites: dict[str, set[int]] = {}
    for ligne in lignes:
        numeros = {int(n) for n in (ligne.get("annexes_citees") or "").split(";") if n.strip().isdigit()}
        if numeros and (piece := (ligne.get("doc_id") or "").strip()):
            cites.setdefault(piece, set()).update(numeros)
    return cites


def _constat(lignes: list[dict[str, str]]) -> Constat:
    cites = _numeros_par_piece(lignes)
    occurrences = tuple(
        Occurrence(Phrase.de("convocations.annexes_citees", numeros=tuple(sorted(numeros))), (Appui(piece),))
        for piece, numeros in cites.items())
    manquantes = [Entree(PAR_LEUR_NOM, PAS_ENCORE_LUE)]
    if cites:
        manquantes.append(Entree(ANNEXES, PAS_ENCORE_LUE))
    return Constat(
        CLE, portee(None), INAPPLICABLE,
        Phrase.de("convocations.citations_non_verifiees",
                  convocations=len({ligne.get("doc_id") for ligne in lignes}), qui_citent_un_numero=len(cites)),
        FONDEMENTS, entrees_manquantes=tuple(manquantes), occurrences=occurrences,
    )


def _lire(instance: Any, exercice: str | None) -> list[Constat]:
    lignes = _convocation_store.lire(instance, "convocations")
    return juger(
        CLE, FONDEMENTS, None, lambda: [_constat(lignes)],
        bloquants=(Besoin(CONVOCATIONS, lambda _: bool(lignes)),))


CONTROLES = (Controle(CLE, "D", ("piece",), (CONVOCATIONS, ANNEXES, PAR_LEUR_NOM), FONDEMENTS, _lire),)
