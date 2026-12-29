from __future__ import annotations

from typing import Any

from ..core.libelle_public import libelle_public_document


COLONNES_IDENTITE: tuple[tuple[str, str], ...] = (("privacy_review_owner", "REVISEUR"),)


def pseudonymise_identites(instance: Any, row: dict[str, str]) -> dict[str, str]:

    from ..modules.table_pseudonyme import pseudonymiser_valeur

    copie = dict(row)
    try:
        from ..modules.biffageops import load_corpus_salt

        sel = load_corpus_salt(instance)
    except Exception:
        sel = None
    for colonne, categorie in COLONNES_IDENTITE:
        valeur = (copie.get(colonne) or "").strip()
        if not valeur:
            continue
        copie[colonne] = pseudonymiser_valeur(sel, categorie, valeur) if sel else identite_non_affichee(categorie)
    return copie


ROLES_AFFICHES: dict[str, str] = {"REVISEUR": "Réviseur"}
ROLE_AFFICHE_PAR_DEFAUT = "Personne"


def identite_non_affichee(categorie: str) -> str:

    role = ROLES_AFFICHES.get(categorie.strip().upper(), ROLE_AFFICHE_PAR_DEFAUT)
    return f"{role} (nom non affiché)"


def libelle_de_fiche(row: dict[str, str]) -> str:

    return libelle_public_document(row)
