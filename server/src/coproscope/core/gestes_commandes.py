# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse

from .gestes_types import Geste

CLE_DU_GESTE = "geste_id"


def feuilles_du_parseur(parser: argparse.ArgumentParser) -> tuple[tuple[tuple[str, ...], argparse.ArgumentParser], ...]:
    sorties: list[tuple[tuple[str, ...], argparse.ArgumentParser]] = []

    def marcher(courant: argparse.ArgumentParser, chemin: tuple[str, ...]) -> None:
        niveau = next((a for a in courant._actions if isinstance(a, argparse._SubParsersAction)), None)
        if niveau is None:
            sorties.append((chemin, courant))
            return
        vus: set[int] = set()
        for nom, sous in niveau.choices.items():
            if id(sous) not in vus:
                vus.add(id(sous))
                marcher(sous, chemin + (nom,))

    marcher(parser, ())
    return tuple(sorties)


def commandes_du_parseur(parser: argparse.ArgumentParser) -> tuple[tuple[str, ...], ...]:
    return tuple(chemin for chemin, _ in feuilles_du_parseur(parser))


def commandes_de_coulisses(parser: argparse.ArgumentParser) -> tuple[tuple[str, ...], ...]:
    return tuple(chemin for chemin, feuille in feuilles_du_parseur(parser) if not feuille.get_default(CLE_DU_GESTE))


def ajouter_les_commandes_declarees(parser: argparse.ArgumentParser, gestes: tuple[Geste, ...]) -> None:
    for geste in gestes:
        if geste.coulisse or not geste.commande:
            continue
        courant = parser
        for rang, mot in enumerate(geste.commande):
            niveau = next((a for a in courant._actions if isinstance(a, argparse._SubParsersAction)), None)
            if niveau is None:
                niveau = courant.add_subparsers(dest=f"geste_niveau_{rang}")
            courant = niveau.choices.get(mot) or niveau.add_parser(mot)
        courant.set_defaults(**{CLE_DU_GESTE: geste.id})
        if geste.niveau_ia >= 1:
            courant.add_argument("--proposer", action="store_true",
                                 help="Proposer le geste sans l'executer : la personne le fait a l'ecran.")


def identifiant_de_coulisse(chemin: tuple[str, ...]) -> str:
    return "coulisses." + ".".join(mot.replace("-", "_") for mot in chemin)


def coulisses_du_parseur(parser: argparse.ArgumentParser) -> tuple[Geste, ...]:
    return tuple(
        Geste(id=identifiant_de_coulisse(chemin), module="coulisses", commande=chemin, coulisse=True, lit=None, ecrit=None)
        for chemin in commandes_de_coulisses(parser)
    )
