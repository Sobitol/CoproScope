from __future__ import annotations

from .forme import FormeRefusee

GENRES = {
    "acte": "acte",
    "resolution": "resolution",
    "assemblee": "assemblee",
    "dossier": "depense",
    "document": "piece",
    "devis_cite": "devis",
    "operation": "operation",
    "case": "case",
    "rattachement": "rattachement",
    "controle": "controle",
    "piece_attendue": "piece_attendue",
}


class GenreInconnu(FormeRefusee):
    pass


def genre_de(mot: str) -> str:
    try:
        return GENRES[mot]
    except KeyError:
        raise GenreInconnu(f"genre d'objet inconnu : {mot!r}") from None
