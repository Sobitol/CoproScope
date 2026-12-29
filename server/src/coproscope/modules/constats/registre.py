from __future__ import annotations

import importlib
import pkgutil
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from . import fondements, lecteurs, reveilles
from .forme import GENRES_A_CLE, Fondement, FormeRefusee, nom_valide

QUESTIONS = ("A", "B", "C", "D", "E")
_PAQUETS = (lecteurs, reveilles)


class ControleRefuse(FormeRefusee):
    pass


@dataclass(frozen=True)
class Controle:
    cle: str
    question: str
    lit: tuple[str, ...]
    entrees: tuple[str, ...]
    fondement: tuple[Fondement, ...]
    lire: Callable[[Any, str | None], Any]
    registres: tuple[Mapping[str, Any], ...] = ()
    toute_question: bool = False

    def __post_init__(self) -> None:
        if not nom_valide(self.cle):
            raise ControleRefuse(f"clé de contrôle refusée : {self.cle!r}")
        nom = f"contrôle « {self.cle} »"
        if self.question not in QUESTIONS:
            raise ControleRefuse(f"{nom} : question {self.question!r} hors des cinq")
        for attribut in ("lit", "entrees", "fondement"):
            valeur = getattr(self, attribut)
            if not isinstance(valeur, tuple) or not valeur:
                raise ControleRefuse(f"{nom} : « {attribut} » doit être une suite non vide")
        if not all(nom_valide(v) for v in (*self.lit, *self.entrees)):
            raise ControleRefuse(f"{nom} : un genre lu ou une entrée n'est pas un nom")
        if not all(isinstance(f, Fondement) for f in self.fondement):
            raise ControleRefuse(f"{nom} : un fondement n'est pas un Fondement")
        if not callable(self.lire):
            raise ControleRefuse(f"{nom} : « lire » n'est pas une fonction")


def _verifier_les_fondements(controles: list[Controle]) -> None:
    for controle in controles:
        for fondement in controle.fondement:
            if fondement.genre not in GENRES_A_CLE:
                continue
            try:
                fondements.verifier(fondement.genre, fondement.cle, controle.registres)
            except fondements.CleRefusee as faute:
                raise ControleRefuse(f"contrôle « {controle.cle} » : {faute}") from faute


def _du_module(chemin: str) -> list[Controle]:
    try:
        module = importlib.import_module(chemin)
    except FormeRefusee as faute:
        raise ControleRefuse(f"module « {chemin} » : {faute}") from faute
    declares = getattr(module, "CONTROLES", None)
    if not declares or not all(isinstance(c, Controle) for c in declares):
        raise ControleRefuse(f"module « {chemin} » : il n'expose pas CONTROLES (une suite de Controle)")
    return list(declares)


def modules_de_controle() -> tuple[str, ...]:
    return tuple(
        f"{paquet.__name__}.{nom}"
        for paquet in _PAQUETS
        for nom in sorted(m.name for m in pkgutil.iter_modules(paquet.__path__) if not m.name.startswith("_"))
    )


def du_module(chemin: str, origines: dict[str, str]) -> list[Controle]:
    declares = _du_module(chemin)
    _verifier_les_fondements(declares)
    prises = dict(origines)
    for controle in declares:
        if controle.cle in prises:
            raise ControleRefuse(f"clé « {controle.cle} » prise deux fois : {prises[controle.cle]} et {chemin}")
        prises[controle.cle] = chemin
    origines.update(prises)
    return declares


def controles() -> tuple[Controle, ...]:
    origines: dict[str, str] = {}
    trouves = [c for chemin in modules_de_controle() for c in du_module(chemin, origines)]
    return tuple(sorted(trouves, key=lambda c: c.cle))
