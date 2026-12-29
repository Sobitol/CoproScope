# -*- coding: utf-8 -*-
from __future__ import annotations

import importlib
import pkgutil
from dataclasses import dataclass
from types import ModuleType

from .gestes_types import DeclarationInvalide, Geste

PAQUET_DES_DECLARATIONS = "coproscope.gestes_declares"


@dataclass(frozen=True)
class Declarations:

    gestes: tuple[Geste, ...]

    def par_id(self, identifiant: str) -> Geste | None:
        return next((g for g in self.gestes if g.id == identifiant), None)

    def par_commande(self, commande: tuple[str, ...]) -> Geste | None:
        return next((g for g in self.gestes if g.commande and g.commande == tuple(commande)), None)

    def par_route(self, route: str, cle: str = "") -> Geste | None:
        return next((g for g in self.gestes if g.route == route and g.cle_de_route == cle), None)

    def de_module(self, module: str) -> tuple[Geste, ...]:
        return tuple(g for g in self.gestes if g.module == module)


def modules_de_declaration(paquet: ModuleType) -> list[str]:
    return sorted(m.name for m in pkgutil.iter_modules(paquet.__path__) if not m.name.startswith("_"))


def toutes_les_declarations(paquet: str = PAQUET_DES_DECLARATIONS) -> Declarations:
    racine = importlib.import_module(paquet)
    gestes: list[Geste] = []
    for nom in modules_de_declaration(racine):
        module = importlib.import_module(f"{paquet}.{nom}")
        declares = getattr(module, "GESTES_DECLARES", None)
        if declares is None:
            raise DeclarationInvalide(f"module de déclaration « {nom} » : il n'expose pas GESTES_DECLARES")
        if not isinstance(declares, tuple) or not all(isinstance(g, Geste) for g in declares):
            raise DeclarationInvalide(f"module de déclaration « {nom} » : GESTES_DECLARES doit être un tuple de Geste")
        gestes.extend(declares)
    verifier_l_unicite(gestes)
    verifier_les_renvois(gestes)
    return Declarations(tuple(gestes))


def verifier_l_unicite(gestes: list[Geste] | tuple[Geste, ...]) -> None:
    pris: dict[tuple[str, object], str] = {}
    for geste in gestes:
        clefs: list[tuple[str, object]] = [("identifiant", geste.id)]
        if geste.commande:
            clefs.append(("commande", geste.commande))
        if geste.route:
            clefs.append(("route", (geste.route, geste.cle_de_route)))
        for clef in clefs:
            if clef in pris:
                raise DeclarationInvalide(f"geste « {geste.id} » : {clef[0]} déjà pris par « {pris[clef]} »")
            pris[clef] = geste.id


def verifier_les_renvois(gestes: list[Geste] | tuple[Geste, ...]) -> None:
    par_id = {g.id: g for g in gestes}
    for geste in gestes:
        if geste.annulable_par and geste.annulable_par not in par_id:
            raise DeclarationInvalide(f"geste « {geste.id} » : annulable_par désigne un geste qui n'est pas déclaré")
        for cible in geste.lecture:
            lu = par_id.get(cible)
            if lu is None or lu.effet != "lit":
                raise DeclarationInvalide(f"geste « {geste.id} » : sa lecture doit être un geste déclaré qui lit")
