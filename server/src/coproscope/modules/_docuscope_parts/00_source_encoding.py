from __future__ import annotations

from pathlib import Path


SOURCE_ENCODINGS_STRICTS = ("utf-8-sig", "cp1252")

SOURCE_ENCODING_DERNIER_RECOURS = "latin-1"

CARACTERE_DE_REMPLACEMENT = "\ufffd"


def decode_source(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    for encoding in SOURCE_ENCODINGS_STRICTS:
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        if encoding == SOURCE_ENCODINGS_STRICTS[0]:
            return text, ""
        return text, (
            f"Source non decodable en UTF-8, relue en {encoding}. "
            "Verifier les caracteres accentues avant toute citation."
        )

    text = raw.decode(SOURCE_ENCODING_DERNIER_RECOURS, errors="replace")
    remplaces = text.count(CARACTERE_DE_REMPLACEMENT)
    return text, (
        "Encodage de la source non identifie, lecture de dernier recours en "
        f"{SOURCE_ENCODING_DERNIER_RECOURS} ({remplaces} caractere(s) remplace(s)). "
        "Le texte extrait peut differer de la source."
    )
