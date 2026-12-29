from __future__ import annotations

import re


def _norme(texte: str) -> str:
    return re.sub(r"\s+", " ", texte or "").strip()


def transmissions_emboitees(textes: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    normes = {doc: _norme(texte) for doc, texte in textes.items() if doc and _norme(texte)}

    def prolonge(autre: str, doc: str) -> bool:
        if autre == doc or not normes[autre].startswith(normes[doc]):
            return False
        return len(normes[autre]) > len(normes[doc]) or autre < doc

    partielles: dict[str, str] = {}
    ambigus: list[str] = []
    for doc in sorted(normes):
        prolongements = [autre for autre in normes if prolonge(autre, doc)]
        if not prolongements:
            continue
        complet = max(prolongements, key=lambda d: (len(normes[d]), [-ord(c) for c in d]))
        if all(normes[complet].startswith(normes[p]) for p in prolongements):
            partielles[doc] = complet
        else:
            ambigus.append(doc)
    return partielles, ambigus
