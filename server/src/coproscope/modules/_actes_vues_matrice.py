from __future__ import annotations

from ._actes_citations import colonnes_citation, lien_retenu, ordre_de
from ._actes_seuils_normes import ENTREES_SEUIL
from ._actes_schema import FORCE_NON_APPLICABLE, TABLE_LIENS
from ._actes_seuils_applicabilite import portees_exclues
from ._actes_typologie import CTRL_SEUIL, portees_soumises


def cellule(relation: str, *, lien_vivant: str, controle: str = "") -> str:
    soumises = [
        p for p in portees_soumises(controle or relation)
        if p not in portees_exclues(relation)
    ]
    portees = ", ".join("'{0}'".format(p) for p in soumises)
    if not portees:
        return f"'{FORCE_NON_APPLICABLE}'"
    retenue = lien_retenu(
        relation, "force_probatoire",
        table=TABLE_LIENS, lien_vivant=lien_vivant,
        ordre=ordre_de(relation), defaut="ABSENT",
    )
    return f"""CASE WHEN a.portee NOT IN ({portees})
    THEN '{FORCE_NON_APPLICABLE}' ELSE {retenue} END"""


_portees_execution = ", ".join(
    "'{0}'".format(p) for p in portees_soumises('EXECUTION')
)


def cellules_seuil(lien_vivant: str) -> str:
    return "".join(
        "    {0} AS cel_{1},\n{2}".format(
            cellule(entree.relation, lien_vivant=lien_vivant, controle=CTRL_SEUIL),
            entree.prefixe,
            montant_du_seuil(entree, lien_vivant=lien_vivant),
        )
        for entree in ENTREES_SEUIL
    )


def montant_du_seuil(entree, *, lien_vivant: str) -> str:
    valeur = lien_retenu(
        entree.relation, "t.montant_autorise",
        table=TABLE_LIENS, lien_vivant=lien_vivant,
        ordre=ordre_de(entree.relation), defaut="",
    )
    return "    {0} AS montant_{1},\n".format(valeur, entree.prefixe)


def vue_matrice(lien_vivant: str) -> str:
    return f"""
CREATE VIEW IF NOT EXISTS v_matrice_gouvernance AS
SELECT
    a.acte_id, a.nature, a.etat, a.portee, a.exercice, a.ag_id, a.numero,
    a.sous_numero, a.objet, a.date_effet, a.resultat,
    a.montant_effectif AS montant_autorise, a.montant_lu_sur,
    a.entreprise_effective, a.entreprise_lue_sur, a.doc_id,
    a.page AS src_acte_page, a.ancre AS src_acte_ancre,
{colonnes_citation(table=TABLE_LIENS, lien_vivant=lien_vivant)}{cellules_seuil(lien_vivant)}    {cellule('AVIS_CS', lien_vivant=lien_vivant)}          AS cel_avis_cs,
    {cellule('RAPPORT_CS', lien_vivant=lien_vivant)}       AS cel_rapport_cs,
    CASE
        WHEN a.etat = 'PROJETEE' THEN '{FORCE_NON_APPLICABLE}'
        WHEN a.resultat = 'ADOPTEE' THEN 'PIECE_PRODUITE'
        WHEN a.resultat = 'REJETEE' THEN 'PIECE_PRODUITE'
        WHEN a.resultat = 'PAS_DE_VOTE' THEN 'PIECE_PRODUITE'
        WHEN a.resultat = 'VOTE_SANS_FORMULE' THEN 'AFFIRME_SANS_PIECE'
        WHEN a.resultat = 'SANS_ISSUE_TRACEE' THEN 'AFFIRME_SANS_PIECE'
        WHEN a.resultat = 'ISSUE_NON_LUE' THEN 'AFFIRME_SANS_PIECE'
        ELSE 'ABSENT'
    END                            AS cel_resolution,
    {cellule('ANNEXE_VISEE', lien_vivant=lien_vivant)}     AS cel_annexe,
    {cellule('DEVIS_RETENU', lien_vivant=lien_vivant)}     AS cel_devis,
    CASE WHEN a.portee NOT IN ({_portees_execution})
         THEN '{FORCE_NON_APPLICABLE}'
         WHEN a.etat = 'PROJETEE' THEN '{FORCE_NON_APPLICABLE}'
         WHEN e.depenses_rattachees > 0 THEN 'PIECE_PRODUITE' ELSE 'ABSENT' END
                                   AS cel_execution,
    e.depenses_rattachees, e.montant_paye
FROM v_acte_effectif a
JOIN v_execution e ON e.acte_id = a.acte_id AND e.etat = a.etat;
"""

VUE_TAUX = """
CREATE VIEW IF NOT EXISTS v_taux_gouvernance AS
SELECT
    e.exercice,
    COUNT(*)                                                       AS actes,
    SUM(CASE WHEN e.depenses_rattachees > 0 THEN 1 ELSE 0 END)     AS actes_executes,
    SUM(CASE WHEN e.montant_autorise IS NOT NULL AND e.entreprise <> ''
             THEN 1 ELSE 0 END)                                    AS actes_quantifies
FROM v_execution e
WHERE e.etat = 'CONSTATEE'
GROUP BY e.exercice;
"""
