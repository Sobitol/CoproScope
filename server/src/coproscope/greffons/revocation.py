from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from coproscope.plugins import catalog

AUCUNE_REVOCATION_PUBLIEE = "aucune révocation publiée"


@dataclass(frozen=True)
class Revocations:

    identifiants: frozenset[str]
    source: str
    note: str = ""

    def __contains__(self, identifiant: object) -> bool:
        return identifiant in self.identifiants

    def __iter__(self) -> Iterator[str]:
        return iter(sorted(self.identifiants))

    def __len__(self) -> int:
        return len(self.identifiants)


def lire_les_revoques() -> Revocations:
    brutes = catalog.REVOKED_PLUGIN_IDS_V1
    if isinstance(brutes, (str, bytes)) or not isinstance(brutes, (tuple, list, frozenset, set)):
        raise ValueError("la liste des greffons révoqués du catalogue n'est pas une liste")
    if any(not isinstance(i, str) or not i.strip() for i in brutes):
        raise ValueError("la liste des greffons révoqués du catalogue ne porte que des identifiants non vides")
    identifiants = frozenset(brutes)
    return Revocations(identifiants, catalog.CATALOG_VERSION, "" if identifiants else AUCUNE_REVOCATION_PUBLIEE)
