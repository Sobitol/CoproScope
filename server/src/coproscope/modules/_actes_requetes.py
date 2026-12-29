from __future__ import annotations

import re

from typing import Any, Iterable, Sequence


OPERATEURS: dict[str, str] = {
    "eq": "= ?",
    "ne": "<> ?",
    "lt": "< ?",
    "lte": "<= ?",
    "gt": "> ?",
    "gte": ">= ?",
    "vide": "= ''",
    "non_vide": "<> ''",
    "in": None,
}

OPERATEURS_INTERDITS = ("LIKE", "GLOB", "MATCH", "REGEXP", "||")


COUT_DIRECT = "ATTRIBUT_DIRECT"
COUT_JOINTURE = "JOINTURE"
COUT_AGREGAT = "AGREGAT"

FILTRES: dict[str, tuple[str, str, str, str]] = {
    "exercice": ("v_actes", "exercice", COUT_DIRECT,
                 "colonne, jamais un decoupage: decision back n. 1"),
    "nature": ("v_actes", "nature", COUT_DIRECT,
               "RESOLUTION_AG | DECISION_CS_DELEGUEE | URGENCE_SYNDIC"),
    "etat": ("v_actes", "etat", COUT_DIRECT, "CONSTATEE | PROJETEE"),
    "portee": ("v_actes", "portee", COUT_DIRECT,
               "designation, engagement de depense, autorisation a un "
               "coproprietaire, delegation, seuil, budget, comptes, modalites"),
    "resultat": ("v_actes", "resultat", COUT_DIRECT, "ADOPTEE | REJETEE | ..."),
    "assemblee": ("v_actes", "ag_id", COUT_DIRECT, "l'assemblee d'origine"),
    "date_effet": ("v_actes", "date_effet", COUT_DIRECT,
                   "date de l'acte; '' signifie date non lue"),
    "montant_autorise": ("v_actes", "montant_autorise", COUT_DIRECT,
                         "montant vote ou plafond de delegation"),
    "origine": ("v_actes", "origine", COUT_DIRECT, "EXTRAIT | CORRIGE_HUMAIN"),
    "document": ("v_actes", "doc_id", COUT_DIRECT, "document d'origine"),

    "depense_exercice": ("v_dossiers", "exercice", COUT_DIRECT, ""),
    "depense_date": ("v_dossiers", "date_depense", COUT_DIRECT,
                     "c'est elle qui sert au cumul, pas l'exercice"),
    "depense_montant": ("v_dossiers", "montant_ttc", COUT_DIRECT, ""),
    "fournisseur": ("v_dossiers", "fournisseur", COUT_DIRECT,
                    "egalite sur un fournisseur normalise, jamais un LIKE"),
    "imputation": ("v_dossiers", "imputation", COUT_DIRECT,
                   "BUDGET_PREVISIONNEL | VOTE_SEPARE | FONDS_TRAVAUX | INDETERMINE"),
    "aiguillage": ("v_dossiers", "aiguillage", COUT_DIRECT,
                   "articles 44 et 45; NON_TESTE tant que le trou T4 est ouvert"),

    "cel_seuil_consultation_cs": (
        "v_matrice_gouvernance", "cel_seuil_consultation_cs", COUT_JOINTURE,
        "montant a partir duquel la consultation du conseil syndical est "
        "obligatoire (art. 21 al. 2, premiere phrase)"),
    "cel_seuil_concurrence": (
        "v_matrice_gouvernance", "cel_seuil_concurrence", COUT_JOINTURE,
        "montant a partir duquel la mise en concurrence est obligatoire "
        "(art. 21 al. 2, seconde phrase, hors contrat de syndic)"),
    "cel_seuil": ("v_matrice_gouvernance", "cel_seuil", COUT_JOINTURE,
                  "seuil rattache dont l'obligation declenchee n'a pas ete "
                  "identifiee: le residu, filtrable pour etre resorbe"),
    "cel_avis_cs": ("v_matrice_gouvernance", "cel_avis_cs", COUT_JOINTURE,
                    "consultation prealable de l'art. 21 al. 2; "
                    "PIECE_PRODUITE | AFFIRME_SANS_PIECE | ABSENT | NON_APPLICABLE"),
    "cel_rapport_cs": ("v_matrice_gouvernance", "cel_rapport_cs", COUT_JOINTURE,
                       "compte rendu annuel du conseil syndical (decret art. 22 "
                       "al. 2); exigible des comptes et de la delegation seules"),
    "cel_resolution": ("v_matrice_gouvernance", "cel_resolution", COUT_JOINTURE,
                       "l'adoption est-elle enoncee dans le texte"),
    "cel_annexe": ("v_matrice_gouvernance", "cel_annexe", COUT_JOINTURE, ""),
    "cel_devis": ("v_matrice_gouvernance", "cel_devis", COUT_JOINTURE, ""),
    "cel_execution": ("v_matrice_gouvernance", "cel_execution", COUT_JOINTURE,
                      "la sixieme source: ce qui a ete vote a-t-il ete fait"),
    "acte": ("v_matrice_gouvernance", "acte_id", COUT_DIRECT,
             "la ligne de matrice d'un acte, par son identifiant"),

    "constat": ("v_constats", "code", COUT_AGREGAT,
                "le nom de la rupture; c'est le tri par defaut de la file"),
    "constat_sujet": ("v_constats", "sujet_kind", COUT_AGREGAT,
                      "acte | dossier | document"),
    "constat_exercice": ("v_constats", "exercice", COUT_AGREGAT, ""),
    "constat_montant": ("v_constats", "montant_en_jeu", COUT_AGREGAT,
                        "l'euro en jeu, ou l'euro vote et jamais paye"),
    "constat_echeance": ("v_constats", "date_echeance", COUT_AGREGAT,
                         "la date que l'obligation devait atteindre"),

    "cumul_delegation": ("v_cumul_delegation", "cumul", COUT_AGREGAT,
                         "somme sur la PERIODE de delegation, pas sur l'exercice"),
    "plafond_delegation": ("v_cumul_delegation", "plafond", COUT_AGREGAT,
                           "article 21-2"),
    "depenses_rattachees": ("v_execution", "depenses_rattachees", COUT_AGREGAT, ""),
    "montant_paye": ("v_execution", "montant_paye", COUT_AGREGAT, ""),
}


class FiltreInconnu(ValueError):
    pass


def filtres_disponibles() -> dict[str, list[str]]:
    groupes: dict[str, list[str]] = {
        COUT_DIRECT: [], COUT_JOINTURE: [], COUT_AGREGAT: []
    }
    for nom, (_, _, cout, _) in sorted(FILTRES.items()):
        groupes[cout].append(nom)
    return groupes


def vue_du_filtre(nom: str) -> str:
    try:
        return FILTRES[nom][0]
    except KeyError as exc:
        raise FiltreInconnu(f"Filtre non declare: {nom}") from exc


def construire_where(
    criteres: Sequence[tuple[str, str, Any]],
) -> tuple[str, list[Any]]:
    if not criteres:
        return "", []
    vues = {vue_du_filtre(nom) for nom, _, _ in criteres}
    if len(vues) > 1:
        raise FiltreInconnu(
            "Criteres repartis sur plusieurs vues " + ", ".join(sorted(vues))
            + " : construire une requete par vue, puis croiser explicitement."
        )
    morceaux: list[str] = []
    params: list[Any] = []
    for nom, operateur, valeur in criteres:
        _, colonne, _, _ = FILTRES[nom]
        if operateur == "in":
            valeurs = list(valeur) if isinstance(valeur, Iterable) and not isinstance(valeur, str) else [valeur]
            if not valeurs:
                raise FiltreInconnu(f"Filtre '{nom}': liste de valeurs vide.")
            marques = ",".join("?" for _ in valeurs)
            morceaux.append(f'"{colonne}" IN ({marques})')
            params.extend(valeurs)
            continue
        if operateur not in OPERATEURS:
            raise FiltreInconnu(
                f"Operateur non autorise: {operateur}. Autorises: "
                + ", ".join(sorted(OPERATEURS))
            )
        gabarit = OPERATEURS[operateur]
        if "?" not in gabarit and valeur not in (None, ""):
            raise FiltreInconnu(
                f"Filtre '{nom}': l'operateur '{operateur}' ne prend aucune "
                f"valeur, et {valeur!r} en est une. Elle serait ignoree en "
                "silence: retirez-la, ou choisissez un operateur qui la lit."
            )
        morceaux.append(f'"{colonne}" {gabarit}')
        if "?" in gabarit:
            params.append(valeur)
    return " WHERE " + " AND ".join(morceaux), params


_SENS = ("ASC", "DESC")

_TERME_ORDRE = re.compile(
    r"^(?:CAST\(\s*(?P<caste>[A-Za-z_][A-Za-z_0-9]*)\s+AS\s+"
    r"(?:INTEGER|REAL|TEXT|NUMERIC)\s*\)|(?P<nu>[A-Za-z_][A-Za-z_0-9]*))"
    r"(?:\s+IS\s+(?:NOT\s+)?NULL)?"
    r"(?:\s+(?:ASC|DESC))?$",
    re.IGNORECASE,
)


def _ordre_sur(ordre: str) -> str:
    termes = [t.strip() for t in ordre.split(",")]
    for terme in termes:
        if not _TERME_ORDRE.match(terme):
            raise FiltreInconnu(
                f"Tri refuse: {terme!r}. Un terme de tri est un nom de colonne, "
                "eventuellement dans un CAST, suivi au plus de `IS NULL` et d'un "
                "sens. Une expression libre ouvrirait la seule porte SQL restante."
            )
    return ", ".join(termes)


def construire_requete(
    criteres: Sequence[tuple[str, str, Any]],
    *,
    vue: str | None = None,
    ordre: str = "",
    limite: int | None = None,
) -> tuple[str, list[Any]]:
    if vue is None:
        if not criteres:
            raise FiltreInconnu("Sans critere, la vue doit etre nommee.")
        vue = vue_du_filtre(criteres[0][0])
    where, params = construire_where(criteres)
    sql = f'SELECT * FROM "{vue}"{where}'
    if ordre:
        sql += " ORDER BY " + _ordre_sur(ordre)
    if limite is not None:
        sql += " LIMIT ?"
        params.append(int(limite))
    return sql, params


SQL_ACTES_DU_DOSSIER = """
SELECT a.*, l.provenance, l.force_probatoire, l.motif, l.doute, l.montant_impute
FROM liens_gouvernance l
JOIN v_actes a ON a.acte_id = l.source_id
WHERE l.relation = 'AUTORISE'
  AND l.target_kind = 'dossier' AND l.target_id = ?
  AND l.provenance <> 'HUMAIN_CONTREDIT'
ORDER BY CASE l.provenance
            WHEN 'HUMAIN_CONFIRME' THEN 0
            WHEN 'COPROSCOPE_CALCULE' THEN 1
            WHEN 'SYNDIC_AFFIRME' THEN 2 ELSE 3 END
"""
