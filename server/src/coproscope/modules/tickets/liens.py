# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

from . import schema
from .lecture import Ligne

EN_VIGUEUR = "en_vigueur"
PROPOSE = "propose"
ETEINT = "eteint"

Couple = tuple[str, str, str, str, str]


@dataclass(frozen=True)
class EtatCouple:

    couple: Couple
    statut: str
    decisif: Mapping[str, str] | None
    propositions: tuple[Mapping[str, str], ...]

    @property
    def source(self) -> tuple[str, str]:
        return self.couple[0], self.couple[1]

    @property
    def relation(self) -> str:
        return self.couple[2]

    @property
    def cible(self) -> tuple[str, str]:
        return self.couple[3], self.couple[4]


def couple(lien: Mapping[str, str]) -> Couple:
    return (
        lien["source_kind"], lien["source_id"], lien["relation"], lien["target_kind"],
        lien["target_id"],
    )


def derniers_passages(journal: Iterable[Ligne]) -> dict[str, str]:
    passages: dict[str, str] = {}
    for ligne in journal:
        if ligne.type == "passage_de_regle":
            passages[str(ligne.contenu.get("regle", ""))] = ligne.ligne_id
    return passages


def resoudre(liens: Sequence[Mapping[str, str]], passages: Mapping[str, str]) -> dict[Couple, EtatCouple]:
    decisifs: dict[Couple, Mapping[str, str]] = {}
    vivantes: dict[Couple, list[Mapping[str, str]]] = {}
    ordre: dict[Couple, None] = {}
    for lien in liens:
        cle = couple(lien)
        ordre.setdefault(cle, None)
        if lien["provenance"] in schema.PROVENANCES_DECISIVES:
            decisifs[cle] = lien
        elif lien["provenance"] == "propose" and passages.get(lien["regle"]) == lien["passage_id"]:
            vivantes.setdefault(cle, []).append(lien)
    etats: dict[Couple, EtatCouple] = {}
    for cle in ordre:
        decisif = decisifs.get(cle)
        propositions = tuple(vivantes.get(cle, ()))
        if decisif is not None:
            statut = EN_VIGUEUR if decisif["provenance"] in schema.PROVENANCES_EN_VIGUEUR else ETEINT
        elif propositions:
            statut = PROPOSE
        else:
            continue
        etats[cle] = EtatCouple(cle, statut, decisif, propositions if decisif is None else ())
    return etats


def portant_un_geste(liens: Iterable[Mapping[str, str]]) -> set[Couple]:
    return {couple(lien) for lien in liens if lien["provenance"] in schema.PROVENANCES_DECISIVES}


def en_vigueur(
    etats: Mapping[Couple, EtatCouple], *, relation: str | None = None
) -> list[EtatCouple]:
    return [
        etat for etat in etats.values()
        if etat.statut == EN_VIGUEUR and (relation is None or etat.relation == relation)
    ]


def proposes(
    etats: Mapping[Couple, EtatCouple], *, relation: str | None = None
) -> list[EtatCouple]:
    return [
        etat for etat in etats.values()
        if etat.statut == PROPOSE and (relation is None or etat.relation == relation)
    ]
