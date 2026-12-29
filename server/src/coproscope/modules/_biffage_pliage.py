from __future__ import annotations

import unicodedata


class _TableDePliage(dict):

    def __missing__(self, point: int) -> str:
        char = chr(point)
        decomposed = unicodedata.normalize("NFKD", char)
        base = next((item for item in decomposed if not unicodedata.combining(item)), char)
        valeur = base if len(base) == 1 else char
        self[point] = valeur
        return valeur


_PLIAGE = _TableDePliage()


def _fold_preserving(text: str) -> str:

    return text.translate(_PLIAGE)
