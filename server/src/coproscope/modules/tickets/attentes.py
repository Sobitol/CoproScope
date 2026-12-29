# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping, Sequence

from . import schema

ACCUSE, AUTO, INFO, ATTEND, MESSAGE = "accuse", "auto", "info", "attend", "message"
ROLES = {
    "pas_une_vraie_reponse": ACCUSE, "accuse_automatique": ACCUSE, "envoi_groupe": AUTO,
    "pour_information": INFO, "attend_reponse": ATTEND, "vraie_reponse": MESSAGE, "": MESSAGE,
}
REPONSE, INTERVENTION, PIECE = "reponse", "intervention", "piece"
RELIRE = "relire"
LIBELLES_ATTENDUS = {REPONSE: "réponse", PIECE: "pièce", INTERVENTION: "intervention", "avis": "avis", "date": "date",
                     RELIRE: "relire"}
CONSEIL = "conseil_syndical"
SYNDIC = "syndic"
FERMEE_PAR_LES_ELEMENTS = "elements"


@dataclass(frozen=True)
class Echange:

    ligne_id: str
    date: str
    de: str
    a: str
    role: str
    attendu: str
    ne_regle_pas: bool = False


@dataclass
class Attente:

    debiteur: str
    creancier: str
    categorie: str
    ouverte_le: str
    ouverte_par: str
    attendu: str
    relances: list[tuple[str, str]] = field(default_factory=list)
    pieces: list[str] = field(default_factory=list)
    elements: list[dict[str, str]] = field(default_factory=list)
    accuse_par: str = ""
    fermee_le: str = ""
    fermee_par: str = ""

    @property
    def couple(self) -> tuple[str, str]:
        return self.debiteur, self.creancier

    @property
    def ouverte(self) -> bool:
        return not self.fermee_le

    @property
    def plus_ancien_du(self) -> dict[str, str] | None:
        dus = [e for e in self.elements if not e["satisfait_le"]]
        return min(dus, key=lambda e: e["depuis"]) if dus else None

    @property
    def depuis(self) -> str:
        element = self.plus_ancien_du
        return element["depuis"] if element is not None else self.ouverte_le

    def ajouter(self, sorte: str, ref: str, depuis: str) -> None:
        if any(e["sorte"] == sorte and e["ref"] == ref for e in self.elements):
            return
        self.elements.append({"sorte": sorte, "ref": ref, "depuis": depuis, "satisfait_le": ""})
        if sorte == PIECE:
            self.pieces.append(ref)

    def satisfaite(self) -> bool:
        return all(e["satisfait_le"] for e in self.elements)


@dataclass(frozen=True)
class Effet:

    ligne_id: str
    sorte: str
    couples: tuple[tuple[str, str], ...] = ()
    relance: int = 0


@dataclass(frozen=True)
class Calcul:
    ouvertes: tuple[Attente, ...]
    fermees: tuple[Attente, ...]
    effets: Mapping[str, Effet]
    principale: Attente | None


def attendue(categorie: str) -> bool:
    return categorie not in schema.CATEGORIES_NON_ATTENDUES


def _rang(attente: Attente) -> tuple[int, str]:
    return {CONSEIL: 0, SYNDIC: 1}.get(attente.categorie, 2), attente.depuis


def principale(ouvertes: Sequence[Attente]) -> Attente | None:
    return min(ouvertes, key=_rang) if ouvertes else None


def _elements_de(echange: Echange, pieces: Sequence[str]) -> list[tuple[str, str]]:
    elements = [(PIECE, piece) for piece in pieces]
    if echange.attendu == INTERVENTION:
        elements.append((INTERVENTION, echange.ligne_id))
    elif echange.attendu and echange.attendu != PIECE:
        elements.append((REPONSE, echange.ligne_id))
    return elements or [(REPONSE, echange.ligne_id)]


def calculer(
    echanges: Sequence[Echange],
    categories: Mapping[str, str],
    *,
    pieces_par_echange: Mapping[str, Sequence[str]] | None = None,
    fin_des_pieces: Mapping[str, str] | None = None,
    constats: Iterable[str] = (),
) -> Calcul:
    pieces_par_echange = pieces_par_echange or {}
    fin_des_pieces = fin_des_pieces or {}
    constats = sorted(constats)
    ouvertes: dict[tuple[str, str], Attente] = {}
    fermees: list[Attente] = []
    effets: dict[str, Effet] = {}

    def satisfaire_avant(jour: str | None) -> None:
        for cle, attente in list(ouvertes.items()):
            for element in attente.elements:
                if element["satisfait_le"]:
                    continue
                if element["sorte"] == PIECE:
                    fin = fin_des_pieces.get(element["ref"], "")
                elif element["sorte"] == INTERVENTION:
                    fin = next((c for c in constats if c >= element["depuis"]), "")
                else:
                    continue
                if fin and (jour is None or fin < jour):
                    element["satisfait_le"] = max(fin, element["depuis"])
            if attente.satisfaite():
                attente.fermee_le = max(e["satisfait_le"] for e in attente.elements)
                attente.fermee_par = FERMEE_PAR_LES_ELEMENTS
                fermees.append(ouvertes.pop(cle))

    for echange in echanges:
        satisfaire_avant(echange.date)
        x, y = echange.de, echange.a
        if echange.role in (ACCUSE, AUTO):
            if echange.role == ACCUSE and (x, y) in ouvertes:
                ouvertes[(x, y)].accuse_par = echange.ligne_id
            effets[echange.ligne_id] = Effet(echange.ligne_id, "accuse" if echange.role == ACCUSE else "sans_effet")
            continue
        sortes: list[str] = []
        couples: list[tuple[str, str]] = []
        relance = 0
        due = ouvertes.get((x, y))
        if due is not None and not echange.ne_regle_pas:
            for element in due.elements:
                if element["sorte"] == REPONSE and not element["satisfait_le"]:
                    element["satisfait_le"] = echange.date
            if due.satisfaite():
                due.fermee_le, due.fermee_par = echange.date, echange.ligne_id
                fermees.append(ouvertes.pop((x, y)))
                sortes.append("ferme")
                couples.append((x, y))
            else:
                sortes.append("reponse_sans_ce_qui_est_attendu")
        pieces = list(pieces_par_echange.get(echange.ligne_id, ()))
        ouvre = echange.role == ATTEND or (
            echange.role == MESSAGE and (attendue(categories.get(y, "")) or bool(echange.attendu) or bool(pieces))
        )
        if not ouvre or x == y:
            sortes.append("information" if echange.role == INFO else "sans_reponse_attendue")
        else:
            cible = ouvertes.get((y, x))
            if cible is None and not echange.attendu and categories.get(x) == CONSEIL:
                autres = sorted((a for a in ouvertes.values() if a.debiteur == y), key=lambda a: a.depuis)
                cible = autres[0] if autres else None
            if cible is not None and echange.attendu:
                for sorte, ref in _elements_de(echange, pieces):
                    cible.ajouter(sorte, ref, echange.date)
                sortes.append("ajoute")
                couples.append(cible.couple)
            elif cible is not None:
                cible.relances.append((echange.ligne_id, echange.date))
                for piece in pieces:
                    cible.ajouter(PIECE, piece, echange.date)
                relance = len(cible.relances)
                sortes.append("relance")
                couples.append(cible.couple)
            else:
                attente = Attente(
                    debiteur=y, creancier=x, categorie=categories.get(y, ""), ouverte_le=echange.date,
                    ouverte_par=echange.ligne_id, attendu=echange.attendu,
                )
                for sorte, ref in _elements_de(echange, pieces):
                    attente.ajouter(sorte, ref, echange.date)
                ouvertes[(y, x)] = attente
                sortes.append("ouvre")
                couples.append((y, x))
        effets[echange.ligne_id] = Effet(echange.ligne_id, "+".join(sortes), tuple(couples), relance)
    satisfaire_avant(None)
    rangees = sorted(ouvertes.values(), key=lambda a: a.depuis)
    return Calcul(tuple(rangees), tuple(fermees), effets, principale(rangees))
