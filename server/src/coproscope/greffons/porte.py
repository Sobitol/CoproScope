from __future__ import annotations

import importlib
import pkgutil
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field

from .refus import Refus

PAQUET_DES_PORTES = "coproscope.greffons.portes"

GENRE_VALEUR = "valeur"
GENRE_LISTE = "liste"
GENRE_FILTRES = "filtres"
GENRES = (GENRE_VALEUR, GENRE_LISTE, GENRE_FILTRES)

CHAMPS_COMMUNS = ("point", "nom")

_FORME_D_UN_NOM_DE_PORTE = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+")
_FORME_D_UN_NOM_DE_CHAMP = re.compile(r"[a-z][a-z0-9_]*")


@dataclass(frozen=True)
class ChampDePorte:

    nom: str
    genre: str
    valeurs: tuple[str, ...] = ()
    filtres: tuple[tuple[str, tuple[str, ...]], ...] = ()
    obligatoire: bool = True
    maximum: int = 10

    def __post_init__(self) -> None:
        if self.genre not in GENRES:
            raise ValueError(f"genre de champ inconnu : {self.genre!r} (admis : {', '.join(GENRES)})")
        if not _FORME_D_UN_NOM_DE_CHAMP.fullmatch(self.nom) or self.nom in CHAMPS_COMMUNS:
            raise ValueError(f"nom de champ de porte refusé : {self.nom!r}")
        if self.maximum < 1:
            raise ValueError("un champ de porte admet au moins un élément")

    def filtres_admis(self) -> dict[str, tuple[str, ...]]:
        return dict(self.filtres)


def _aucun_refus(_contribution: Mapping[str, object]) -> Iterable[Refus]:
    return ()


def _aucun_nom() -> frozenset[str]:
    return frozenset()


@dataclass(frozen=True)
class Porte:

    nom: str
    libelle: str
    champs: Callable[[], tuple[ChampDePorte, ...]]
    verifier: Callable[[Mapping[str, object]], Iterable[Refus]] = field(default=_aucun_refus)
    noms_pris: Callable[[], frozenset[str]] = field(default=_aucun_nom)

    def __post_init__(self) -> None:
        if not _FORME_D_UN_NOM_DE_PORTE.fullmatch(self.nom):
            raise ValueError(f"nom de porte refusé : {self.nom!r}")
        if not self.libelle.strip():
            raise ValueError(f"la porte {self.nom} doit dire ce qu'elle permet")


class PorteEnDouble(ValueError):
    pass


def decouvrir_portes(paquet: str = PAQUET_DES_PORTES) -> dict[str, Porte]:
    racine = importlib.import_module(paquet)
    trouvees: dict[str, tuple[Porte, str]] = {}
    modules = sorted(pkgutil.walk_packages(racine.__path__, prefix=paquet + "."), key=lambda i: i.name)
    for info in modules:
        if any(morceau.startswith("_") for morceau in info.name.removeprefix(paquet + ".").split(".")):
            continue
        module = importlib.import_module(info.name)
        for valeur in vars(module).values():
            if not isinstance(valeur, Porte):
                continue
            deja = trouvees.get(valeur.nom)
            if deja is not None and deja[0] is not valeur and deja[0] != valeur:
                raise PorteEnDouble(f"la porte {valeur.nom} est déclarée par {deja[1]} et par {info.name}")
            trouvees.setdefault(valeur.nom, (valeur, info.name))
    return {nom: porte for nom, (porte, _module) in sorted(trouvees.items())}
