from __future__ import annotations

import re

from ._biffage_identites import _MAJ, _MIN, _nom_recevable
from ._biffage_sel import ALIAS_PATTERN, normalize_identity_key


CORPUS_SUSPECT_FIELDS = [
    "doc_id",
    "genere_le",
    "forme",
    "occurrences",
    "motif",
    "racine_normalisee",
    "nb_documents",
    "appariement_propose",
]


def suspects_residuels(markdown: str) -> dict[str, int]:

    sans_alias = ALIAS_PATTERN.sub(" ", markdown)
    trouves: dict[str, int] = {}
    for motif in (_MOTIF_SUSPECT_MIXTE, _MOTIF_SUSPECT_MAJ):
        for match in motif.finditer(sans_alias):
            valeur = match.group(0).strip()
            if not _nom_recevable(valeur):
                continue
            trouves[valeur] = trouves.get(valeur, 0) + 1
    return trouves


def racine_de_forme(forme: str) -> str:

    tokens = [cle for cle in (normalize_identity_key(mot) for mot in forme.split()) if cle]
    return "|".join(sorted(tokens))


def complete_la_file(
    suspects_rows: list[dict[str, str]],
    entrees_annuaire: list[dict[str, str]],
) -> list[dict[str, str]]:

    documents_par_racine: dict[str, set[str]] = {}
    for row in suspects_rows:
        racine = row.get("racine_normalisee", "")
        if racine:
            documents_par_racine.setdefault(racine, set()).add(row.get("doc_id", ""))

    entites_par_racine: dict[str, set[str]] = {}
    for entree in entrees_annuaire:
        nom = entree.get("nom_normalise", "")
        alias = entree.get("alias", "")
        if nom and alias:
            entites_par_racine.setdefault(nom, set()).add(alias)

    completees = []
    for row in suspects_rows:
        racine = row.get("racine_normalisee", "")
        aliases: set[str] = set()
        for token in racine.split("|"):
            aliases |= entites_par_racine.get(token, set())
        completees.append(
            {
                **row,
                "nb_documents": str(len(documents_par_racine.get(racine, set()))),
                "appariement_propose": next(iter(aliases)) if len(aliases) == 1 else "",
            }
        )
    return completees


_MOTIF_SUSPECT_MAJ = re.compile(rf"\b[{_MAJ}][{_MAJ}'’\-]{{3,}}\b")
_MOTIF_SUSPECT_MIXTE = re.compile(
    rf"\b[{_MAJ}][{_MIN}]{{2,}}\s+[{_MAJ}][{_MAJ}'’\-]{{2,}}\b|\b[{_MAJ}][{_MAJ}'’\-]{{2,}}\s+[{_MAJ}][{_MIN}]{{2,}}\b"
)
