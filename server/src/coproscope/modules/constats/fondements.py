from __future__ import annotations

from typing import Any, Iterable, Mapping

from .forme import REFERENCE_DATEE, TEXTE_DE_DROIT, FormeRefusee

_IDENTIFIANT = {TEXTE_DE_DROIT: ("legiarti",), REFERENCE_DATEE: ("url", "adresse")}


class CleRefusee(FormeRefusee):
    pass


def verifier(genre: str, cle: str, registres: Iterable[Mapping[str, Any]]) -> None:
    trouves = {
        getattr(table[cle], attribut)
        for table in registres if cle in table
        for attribut in _IDENTIFIANT[genre] if getattr(table[cle], attribut, "")
    }
    if not trouves:
        raise CleRefusee(f"la clé « {cle} » est absente des registres déclarés pour le genre « {genre} »")
    if len(trouves) > 1:
        raise CleRefusee(f"la clé « {cle} » désigne deux textes différents")
