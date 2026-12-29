from __future__ import annotations

import sqlite3

from typing import Any, Sequence

from ._actes_requetes import (
    COUT_AGREGAT,
    COUT_DIRECT,
    COUT_JOINTURE,
    FILTRES,
    SQL_ACTES_DU_DOSSIER,
    FiltreInconnu,
    construire_requete,
    filtres_disponibles,
)
from ._actes_schema import (
    ATTRIBUTS_CONNUS,
    ETAT_CONSTATEE,
    ETAT_PROJETEE,
    EXIGENCES_LIEN,
    FORCE_ABSENT,
    FORCE_AFFIRME,
    FORCE_PIECE,
    CONFIANCES,
    CONFIANCE_FAIBLE,
    CONFIANCE_FORTE,
    CONFIANCE_MOYENNE,
    KINDS,
    NATURES,
    ORIGINE_CORRIGE,
    ORIGINE_EXTRAIT,
    PORTEES,
    MAJORITE_NON_ENONCEE,
    PROVENANCES,
    RELATIONS,
    RESULTATS,
    RESULTATS_AUTORISANTS,
    TVA_REGIMES,
    SOURCES_AFFIRMATION,
    TABLE_ACTES,
    TABLE_ATTRIBUTS,
    TABLE_DOSSIERS,
    TABLE_LIENS,
    TABLE_TRACES,
    acte_id_decision_cs,
    acte_id_resolution,
    acte_id_urgence,
    diffusable,
    lien_id,
    montant_nombre,
    montant_texte,
    resultat_valide,
)
from ._montants import MontantIllisible, montant_decimal
from ._actes_store import (
    GouvernanceStoreIndisponible,
    NOMS_VUES,
    SchemaDeGouvernanceDivergent,
    connexion,
    ecrire,
    lire_table,
    lire_vue,
    preparer,
    store_path,
)

__all__ = [
    "ATTRIBUTS_CONNUS", "COUT_AGREGAT", "COUT_DIRECT", "COUT_JOINTURE",
    "CONFIANCES", "CONFIANCE_FAIBLE", "CONFIANCE_FORTE",
    "CONFIANCE_MOYENNE", "ETAT_CONSTATEE", "ETAT_PROJETEE", "EXIGENCES_LIEN", "FILTRES",
    "FORCE_ABSENT", "FORCE_AFFIRME", "FORCE_PIECE", "FiltreInconnu",
    "GouvernanceStoreIndisponible", "KINDS", "NATURES", "ORIGINE_CORRIGE",
    "MAJORITE_NON_ENONCEE", "ORIGINE_EXTRAIT", "PORTEES", "PROVENANCES",
    "RELATIONS", "RESULTATS", "RESULTATS_AUTORISANTS", "TVA_REGIMES",
    "SOURCES_AFFIRMATION", "SQL_ACTES_DU_DOSSIER",
    "TABLE_ACTES", "TABLE_ATTRIBUTS", "TABLE_DOSSIERS", "TABLE_LIENS",
    "TABLE_TRACES",
    "acte_id_decision_cs", "acte_id_resolution", "acte_id_urgence",
    "actes_du_dossier", "connexion", "construire_requete", "constats",
    "cumul_delegations", "diffusable", "ecrire", "filtres_disponibles",
    "jours_entre", "lien_id", "lire_table", "lire_vue", "matrice",
    "MontantIllisible", "montant_decimal", "montant_nombre", "montant_texte",
    "preparer", "resultat_valide",
    "store_path",
]


def jours_entre(depuis: str, jusqu_a: str) -> int | None:
    from datetime import date

    if not depuis or not jusqu_a:
        return None
    try:
        a = date.fromisoformat(depuis)
        b = date.fromisoformat(jusqu_a)
    except ValueError:
        return None
    return (b - a).days


def constats(
    instance: Any,
    criteres: Sequence[tuple[str, str, Any]] = (),
    *,
    aujourd_hui: str = "",
    limite: int | None = None,
) -> list[dict[str, Any]]:
    lignes = lire_vue(
        instance, "v_constats", criteres,
        ordre="montant_en_jeu IS NULL, montant_en_jeu DESC, code, sujet_id",
        limite=limite,
    )
    if aujourd_hui:
        for ligne in lignes:
            ligne["anciennete_jours"] = jours_entre(
                str(ligne.get("date_fait") or ""), aujourd_hui
            )
    return lignes


def matrice(
    instance: Any,
    criteres: Sequence[tuple[str, str, Any]] = (),
    *,
    limite: int | None = None,
) -> list[dict[str, Any]]:
    return lire_vue(
        instance, "v_matrice_gouvernance", criteres,
        ordre="date_effet DESC, CAST(numero AS INTEGER), CAST(sous_numero AS INTEGER)",
        limite=limite,
    )


def cumul_delegations(
    instance: Any, criteres: Sequence[tuple[str, str, Any]] = ()
) -> list[dict[str, Any]]:
    return lire_vue(
        instance, "v_cumul_delegation", criteres,
        ordre="cumul DESC, delegation_id",
    )


def actes_du_dossier(instance: Any, dossier_id: str) -> list[dict[str, Any]]:
    with connexion(instance) as cx:
        try:
            curseur = cx.execute(SQL_ACTES_DU_DOSSIER, (dossier_id,))
        except sqlite3.OperationalError as exc:
            manquant = str(exc).split("no such table:")[-1].strip()
            if "no such table" in str(exc) and manquant not in NOMS_VUES:
                return []
            raise SchemaDeGouvernanceDivergent(
                f"dossier '{dossier_id}': la lecture des actes a echoue sur "
                f"\"{exc}\". Une liste vide ici s'afficherait comme "
                "\"aucune autorisation identifiee\", ce qui affirmerait "
                "quelque chose sur la copropriete au lieu de dire que la "
                "question n'a pas pu etre posee."
            ) from exc
        return [dict(row) for row in curseur]
