from __future__ import annotations

from ._actes_citations import ORDRE_PROBANT as _ORDRE_PROBANT
from ._actes_constats import vue_constats
from ._actes_vues_matrice import VUE_TAUX, vue_matrice
from ._actes_schema import (
    ACTE_FIELDS,
    EXIGENCES_LIEN,
    PORTEE_APPROBATION_COMPTES,
    PORTEE_DELEGATION_CS,
    PROV_CONTREDIT,
    TABLE_ACTES,
    TABLE_DOSSIERS,
    TABLE_LIENS,
    sql_reel,
    sql_taux,
)


_LIEN_VIVANT = f"""
    l.provenance <> '{PROV_CONTREDIT}'
    AND NOT EXISTS (
        SELECT 1 FROM {TABLE_LIENS} c
        WHERE c.source_kind = l.source_kind AND c.source_id = l.source_id
          AND c.relation = l.relation
          AND c.target_kind = l.target_kind AND c.target_id = l.target_id
          AND c.provenance = '{PROV_CONTREDIT}'
    )
"""


_FONDEMENT_VIVANT = f"""
    f.provenance <> '{PROV_CONTREDIT}'
    AND NOT EXISTS (
        SELECT 1 FROM {TABLE_LIENS} c
        WHERE c.source_kind = f.source_kind AND c.source_id = f.source_id
          AND c.relation = f.relation
          AND c.target_kind = f.target_kind AND c.target_id = f.target_id
          AND c.provenance = '{PROV_CONTREDIT}'
    )
"""


def _valeurs_exigences() -> str:
    lignes = ", ".join(
        "('{0}','{1}','{2}','{3}')".format(*ligne) for ligne in EXIGENCES_LIEN
    )
    return f"exigences(nature, relation, sens, regle) AS (VALUES {lignes})"


_V_ACTES = f"""
CREATE VIEW IF NOT EXISTS v_actes AS
SELECT a.* FROM {TABLE_ACTES} a
WHERE a.origine = 'CORRIGE_HUMAIN'
   OR NOT EXISTS (
        SELECT 1 FROM {TABLE_ACTES} h
        WHERE h.acte_id = a.acte_id AND h.etat = a.etat
          AND h.origine = 'CORRIGE_HUMAIN'
   );
"""

_V_DOSSIERS = f"""
CREATE VIEW IF NOT EXISTS v_dossiers AS
SELECT d.* FROM {TABLE_DOSSIERS} d
WHERE d.origine = 'CORRIGE_HUMAIN'
   OR NOT EXISTS (
        SELECT 1 FROM {TABLE_DOSSIERS} h
        WHERE h.dossier_id = d.dossier_id AND h.origine = 'CORRIGE_HUMAIN'
   );
"""

_V_DOSSIERS_TVA = f"""
CREATE VIEW IF NOT EXISTS v_dossiers_tva AS
SELECT
    d.*,
    CASE
        WHEN d.tva_regime IN ('NON_APPLICABLE', 'EXONERE') THEN 0.0
        WHEN d.taux_tva_annonce <> '' AND d.montant_ttc <> '' THEN
            ROUND({sql_reel('d.montant_ttc')} * {sql_taux('d.taux_tva_annonce')}
                  / (100.0 + {sql_taux('d.taux_tva_annonce')}), 2)
        ELSE NULL
    END                                                   AS tva_attendue,
    {sql_reel('d.tva_annoncee')}              AS tva_comptable
FROM v_dossiers d;
"""

_V_ACTE_EFFECTIF = f"""
CREATE VIEW IF NOT EXISTS v_acte_effectif AS
SELECT
    a.*,
    COALESCE(NULLIF(a.montant_autorise, ''), (
        SELECT l.montant_impute FROM {TABLE_LIENS} l
        WHERE l.source_kind = 'acte' AND l.source_id = a.acte_id
          AND l.relation = 'DEVIS_RETENU' AND l.montant_impute <> ''
          AND ({_LIEN_VIVANT})
        {_ORDRE_PROBANT.tri}
        LIMIT 1), '')                              AS montant_effectif,
    CASE
        WHEN a.montant_autorise <> ''
            THEN CASE WHEN a.montant_source <> '' THEN a.montant_source
                      ELSE 'CORPS_RESOLUTION' END
        WHEN EXISTS (SELECT 1 FROM {TABLE_LIENS} l
                     WHERE l.source_kind = 'acte' AND l.source_id = a.acte_id
                       AND l.relation = 'DEVIS_RETENU' AND l.montant_impute <> ''
                       AND ({_LIEN_VIVANT}))
            THEN 'DEVIS_LIE'
        ELSE 'ABSENT'
    END                                            AS montant_lu_sur,
    COALESCE(NULLIF(a.entreprise, ''), (
        SELECT l.libelle_cible FROM {TABLE_LIENS} l
        WHERE l.source_kind = 'acte' AND l.source_id = a.acte_id
          AND l.relation = 'DEVIS_RETENU' AND l.libelle_cible <> ''
          AND ({_LIEN_VIVANT})
        {_ORDRE_PROBANT.tri}
        LIMIT 1), '')                              AS entreprise_effective,
    CASE
        WHEN a.entreprise <> ''
            THEN CASE WHEN a.entreprise_source <> '' THEN a.entreprise_source
                      ELSE 'CORPS_RESOLUTION' END
        WHEN EXISTS (SELECT 1 FROM {TABLE_LIENS} l
                     WHERE l.source_kind = 'acte' AND l.source_id = a.acte_id
                       AND l.relation = 'DEVIS_RETENU' AND l.libelle_cible <> ''
                       AND ({_LIEN_VIVANT}))
            THEN 'DEVIS_LIE'
        ELSE 'ABSENT'
    END                                            AS entreprise_lue_sur
FROM v_actes a;
"""

CHAMPS_DIVERGEABLES: tuple[str, ...] = tuple(
    champ for champ in ACTE_FIELDS
    if champ not in (
        "acte_id", "etat", "origine",
        "doc_id", "resolution_id", "page", "ancre", "confiance",
    )
)


def _divergence(champ: str) -> str:
    return f"""
    SELECT '{champ}' AS nom, x.{champ} AS valeur_machine,
           y.{champ} AS valeur_humaine, x.acte_id AS aid, x.etat AS aetat
      FROM {TABLE_ACTES} x JOIN {TABLE_ACTES} y
        ON y.acte_id = x.acte_id AND y.etat = x.etat
       AND x.origine='EXTRAIT' AND y.origine='CORRIGE_HUMAIN'"""


_V_DIVERGENCES = f"""
CREATE VIEW IF NOT EXISTS v_divergences_humaines AS
SELECT
    h.acte_id                AS sujet_id,
    'acte'                   AS sujet_kind,
    h.etat                   AS etat,
    champ.nom                AS champ,
    champ.valeur_machine     AS valeur_machine,
    champ.valeur_humaine     AS valeur_humaine
FROM {TABLE_ACTES} h
JOIN {TABLE_ACTES} m
  ON m.acte_id = h.acte_id AND m.etat = h.etat AND m.origine = 'EXTRAIT'
JOIN ({" UNION ALL".join(_divergence(c) for c in CHAMPS_DIVERGEABLES)}
) champ ON champ.aid = h.acte_id AND champ.aetat = h.etat
WHERE h.origine = 'CORRIGE_HUMAIN'
  AND champ.valeur_machine <> champ.valeur_humaine
GROUP BY h.acte_id, h.etat, champ.nom;
"""


_V_LIENS_MANQUANTS = f"""
CREATE VIEW IF NOT EXISTS v_liens_manquants AS
WITH {_valeurs_exigences()}
SELECT
    a.acte_id, a.nature, a.etat, a.portee, a.exercice, a.objet,
    a.date_effet, a.montant_effectif AS montant_autorise, a.doc_id,
    e.relation, e.sens, e.regle,
    CASE
        WHEN a.date_effet = '' THEN ''
        WHEN e.regle = 'AG_APPROBATION_COMPTES' THEN COALESCE((
            SELECT MIN(x.date_effet) FROM v_actes x
            WHERE x.portee = '{PORTEE_APPROBATION_COMPTES}'
              AND x.etat = 'CONSTATEE' AND x.date_effet <> ''
              AND x.date_effet > a.date_effet), '')
        WHEN e.regle = 'AG_SUIVANTE' THEN COALESCE((
            SELECT MIN(x.date_effet) FROM v_actes x
            WHERE x.nature = 'RESOLUTION_AG'
              AND x.etat = 'CONSTATEE' AND x.date_effet <> ''
              AND x.date_effet > a.date_effet), '')
        ELSE ''
    END AS echeance
FROM v_acte_effectif a
JOIN exigences e ON e.nature = a.nature
WHERE a.etat <> 'PROJETEE'
  AND NOT EXISTS (
    SELECT 1 FROM {TABLE_LIENS} l
    WHERE l.source_kind = 'acte' AND l.source_id = a.acte_id
      AND l.relation = e.relation
      AND ({_LIEN_VIVANT})
);
"""


_V_CUMUL = f"""
CREATE VIEW IF NOT EXISTS v_cumul_delegation AS
SELECT
    d.acte_id                                        AS delegation_id,
    d.objet                                          AS delegation_objet,
    d.date_effet                                     AS delegation_votee_le,
    d.valide_du, d.valide_au, d.exercice             AS exercice_vote,
    {sql_reel('d.montant_autorise')}      AS plafond,
    COUNT(DISTINCT dep.dossier_id)                   AS depenses_cumulees,
    COALESCE(SUM({sql_reel('dep.montant_ttc')}), 0.0) AS cumul,
    CASE WHEN d.valide_du <> '' AND d.valide_au <> '' THEN 1 ELSE 0 END
                                                     AS periode_lue
FROM v_actes d
LEFT JOIN (
    SELECT DISTINCT f.target_id AS delegation_id, l.target_id AS dossier_id
    FROM {TABLE_LIENS} f
    JOIN {TABLE_LIENS} l
      ON l.relation = 'AUTORISE'
     AND l.source_kind = 'acte' AND l.source_id = f.source_id
    WHERE f.relation = 'FONDE_PAR' AND f.target_kind = 'acte'
      AND ({_FONDEMENT_VIVANT})
      AND ({_LIEN_VIVANT})
) ld ON ld.delegation_id = d.acte_id
LEFT JOIN v_dossiers dep
       ON dep.dossier_id = ld.dossier_id
      AND (d.valide_du = '' OR dep.date_depense >= d.valide_du)
      AND (d.valide_au = '' OR dep.date_depense <= d.valide_au)
WHERE d.portee = '{PORTEE_DELEGATION_CS}'
GROUP BY d.acte_id, d.etat;
"""


_V_EXECUTION = f"""
CREATE VIEW IF NOT EXISTS v_execution AS
SELECT
    a.acte_id, a.nature, a.etat, a.portee, a.exercice, a.objet,
    a.entreprise_effective AS entreprise, a.entreprise_lue_sur, a.montant_lu_sur,
    a.date_effet, a.resultat,
    {sql_reel('a.montant_effectif')}      AS montant_autorise,
    COUNT(DISTINCT dep.dossier_id)                   AS depenses_rattachees,
    COALESCE(SUM({sql_reel('dep.montant_ttc')}), 0.0) AS montant_paye
FROM v_acte_effectif a
LEFT JOIN (
    SELECT DISTINCT l.source_id AS acte_id, l.target_id AS dossier_id
    FROM {TABLE_LIENS} l
    WHERE l.relation = 'AUTORISE' AND l.source_kind = 'acte'
      AND ({_LIEN_VIVANT})
) ld ON ld.acte_id = a.acte_id
LEFT JOIN v_dossiers dep ON dep.dossier_id = ld.dossier_id
GROUP BY a.acte_id, a.etat;
"""


VUES: tuple[str, ...] = (
    _V_ACTES,
    _V_DOSSIERS,
    _V_DOSSIERS_TVA,
    _V_ACTE_EFFECTIF,
    _V_DIVERGENCES,
    _V_LIENS_MANQUANTS,
    _V_CUMUL,
    _V_EXECUTION,
    vue_matrice(_LIEN_VIVANT),
    vue_constats(_LIEN_VIVANT),
    VUE_TAUX,
)

NOMS_VUES: tuple[str, ...] = (
    "v_actes",
    "v_dossiers",
    "v_dossiers_tva",
    "v_acte_effectif",
    "v_divergences_humaines",
    "v_liens_manquants",
    "v_cumul_delegation",
    "v_execution",
    "v_matrice_gouvernance",
    "v_constats",
    "v_taux_gouvernance",
)
