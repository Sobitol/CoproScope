from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from coproscope.plugins.catalog import PluginContribution

from .chargeur import GreffonLu


@dataclass(frozen=True)
class Registre:

    par_greffon: Mapping[str, tuple[PluginContribution, ...]]

    def greffons(self) -> tuple[str, ...]:
        return tuple(sorted(self.par_greffon))

    def points(self) -> tuple[str, ...]:
        return tuple(sorted({c.point for contributions in self.par_greffon.values() for c in contributions}))

    def contributions(self, point: str) -> tuple[tuple[str, PluginContribution], ...]:
        return tuple((plugin_id, c) for plugin_id in self.greffons() for c in self.par_greffon[plugin_id] if c.point == point)

    def sans(self, plugin_id: str) -> Registre:
        return Registre(MappingProxyType({k: v for k, v in self.par_greffon.items() if k != plugin_id}))


def construire_le_registre(greffons: Iterable[GreffonLu]) -> Registre:
    rangees: dict[str, tuple[PluginContribution, ...]] = {}
    noms: set[str] = set()
    for greffon in greffons:
        if greffon.plugin_id in rangees:
            raise ValueError(f"greffon passé deux fois : {greffon.plugin_id}")
        for contribution in greffon.manifeste.contributions:
            if contribution.nom in noms:
                raise ValueError(f"nom de contribution porté deux fois : {contribution.nom}")
            noms.add(contribution.nom)
        rangees[greffon.plugin_id] = tuple(greffon.manifeste.contributions)
    return Registre(MappingProxyType(rangees))
