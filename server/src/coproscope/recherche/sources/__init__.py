from __future__ import annotations

import importlib
import pkgutil

from ..abreviations import verifier_les_abreviations
from ..declarations import Source, SourceInvalide
from ..filtres import verifier_les_mots_cles


def toutes_les_sources() -> tuple[Source, ...]:
    sources: list[Source] = []
    noms = sorted(m.name for m in pkgutil.iter_modules(__path__) if not m.name.startswith("_"))
    for nom in noms:
        module = importlib.import_module(f"{__name__}.{nom}")
        source = getattr(module, "SOURCE", None)
        if source is None:
            raise SourceInvalide(f"module de source « {nom} » : il n'expose pas SOURCE")
        if not isinstance(source, Source):
            raise SourceInvalide(
                f"module de source « {nom} » : SOURCE n'est pas une source valide "
                f"(une source déclare lire(instance, lecteur) et empreinte(instance))"
            )
        sources.append(source)
    verifier_l_unicite(sources)
    return tuple(sources)


def verifier_l_unicite(sources: list[Source] | tuple[Source, ...]) -> None:
    for attribut in ("cle", "type"):
        vues: set[str] = set()
        for source in sources:
            valeur = getattr(source, attribut)
            if valeur in vues:
                raise SourceInvalide(f"source « {source.cle} » : {attribut} « {valeur} » déjà pris par une autre source")
            vues.add(valeur)
    verifier_les_mots_cles(sources)
    verifier_les_abreviations(sources)
