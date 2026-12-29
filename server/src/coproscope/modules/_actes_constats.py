from __future__ import annotations

from ._actes_typologie import CTRL_EXECUTION, CTRL_MAJORITE, portees_retirees, portees_soumises
from ._actes_vocabulaire import (
    IMPUTATION_BUDGET,
    IMPUTATION_INDETERMINEE,
    MAJORITE_NON_ENONCEE,
    PROV_CONTREDIT,
)
from ._actes_schema import TABLE_ACTES, TABLE_LIENS, sql_reel


def _liste(valeurs: tuple[str, ...]) -> str:
    return ", ".join("'{0}'".format(v) for v in valeurs)


def _hors_controle(colonne: str, controle: str) -> str:
    retirees = portees_retirees(controle)
    if not retirees:
        return ""
    return f"\n   AND {colonne} NOT IN ({_liste(retirees)})"


def vue_constats(lien_vivant: str) -> str:
    hors_execution = _hors_controle("e.portee", CTRL_EXECUTION)
    hors_majorite = _hors_controle("a.portee", CTRL_MAJORITE)
    return f"""
CREATE VIEW IF NOT EXISTS v_constats AS
SELECT 'ACTE_SANS_FONDEMENT' AS code, 'acte' AS sujet_kind, m.acte_id AS sujet_id,
       m.exercice, m.date_effet AS date_fait, '' AS date_echeance,
       {sql_reel('m.montant_autorise')} AS montant_en_jeu,
       'Decision du conseil syndical ' ||
       CASE WHEN m.date_effet <> '' THEN 'du ' || m.date_effet
            ELSE 'dont la date n''a pas ete lue' END ||
       ' (' || m.acte_id || ') : aucune delegation en vigueur ne la fonde.'
       AS motif
  FROM v_liens_manquants m WHERE m.sens = 'ARRIERE'

UNION ALL
SELECT 'OBLIGATION_NON_TENUE', 'acte', m.acte_id, m.exercice,
       m.date_effet, m.echeance,
       {sql_reel('m.montant_autorise')},
       CASE m.regle
         WHEN 'AG_APPROBATION_COMPTES' THEN
           'Decision du ' || m.date_effet || ' : aucun compte rendu devant l''assemblee du '
           || m.echeance || ' qui a approuve les comptes (article 21-5).'
         ELSE
           'Depense engagee en urgence le ' || m.date_effet ||
           ' : elle n''a pas ete portee a l''assemblee du ' || m.echeance || '.'
       END
  FROM v_liens_manquants m WHERE m.sens = 'AVANT' AND m.echeance <> ''

UNION ALL
SELECT 'URGENCE_JAMAIS_PORTEE', 'acte', m.acte_id, m.exercice,
       m.date_effet, '',
       {sql_reel('m.montant_autorise')},
       'Depense engagee en urgence le ' || m.date_effet ||
       ' : aucune assemblee ne s''est tenue depuis. Elle n''a ete portee nulle part.'
  FROM v_liens_manquants m
 WHERE m.sens = 'AVANT' AND m.echeance = '' AND m.regle = 'AG_SUIVANTE'
   AND m.date_effet <> ''

UNION ALL
SELECT 'ECHEANCE_INCALCULABLE', 'acte', m.acte_id, m.exercice,
       '', '',
       {sql_reel('m.montant_autorise')},
       'Acte ' || m.acte_id || ' : une obligation datee lui est attachee (' ||
       m.regle || '), et la date de l''acte n''a pas ete lue. Ni tenue ni ' ||
       'manquee ne peut etre etabli tant que cette date manque.'
  FROM v_liens_manquants m
 WHERE m.sens = 'AVANT' AND m.date_effet = ''

UNION ALL
SELECT 'DELEGATION_EXPIREE', 'acte', l.source_id, a.exercice,
       a.date_effet, d.valide_au,
       {sql_reel('a.montant_autorise')},
       'Decision du ' || a.date_effet || ' adossee a la delegation du ' ||
       d.date_effet || ', dont la validite s''arretait le ' || d.valide_au || '.'
  FROM {TABLE_LIENS} l
  JOIN v_actes a ON a.acte_id = l.source_id
  JOIN v_actes d ON d.acte_id = l.target_id
 WHERE l.relation = 'FONDE_PAR' AND l.provenance <> '{PROV_CONTREDIT}'
   AND d.valide_au <> '' AND a.date_effet <> '' AND a.date_effet > d.valide_au

UNION ALL
SELECT 'PLAFOND_DEPASSE', 'acte', c.delegation_id, c.exercice_vote,
       c.valide_du, c.valide_au, c.cumul - c.plafond,
       'Delegation votee le ' || c.delegation_votee_le || ' : ' ||
       CAST(c.depenses_cumulees AS TEXT) || ' depenses cumulees pour ' ||
       printf('%.2f', c.cumul) ||
       CASE WHEN c.periode_lue = 1
            THEN ' EUR sur la periode du ' || c.valide_du || ' au ' || c.valide_au
            ELSE ' EUR, toutes dates confondues faute de periode lue'
       END ||
       ', plafond arrete a ' || printf('%.2f', c.plafond) || ' EUR.'
  FROM v_cumul_delegation c
 WHERE c.plafond IS NOT NULL AND c.cumul > c.plafond

UNION ALL
SELECT 'DELEGATION_SANS_PERIODE', 'acte', c.delegation_id, c.exercice_vote,
       c.delegation_votee_le, '', c.cumul,
       'Delegation votee le ' || c.delegation_votee_le || ' : sa periode de ' ||
       'validite n''a pas ete lue (article 21-3, deux ans au plus). Le cumul ' ||
       'de ' || printf('%.2f', c.cumul) || ' EUR porte donc sur toutes les ' ||
       'depenses rattachees, sans borne de date, et ne peut pas etre oppose ' ||
       'au plafond.'
  FROM v_cumul_delegation c
 WHERE c.periode_lue = 0 AND c.depenses_cumulees > 0

UNION ALL
SELECT 'DELEGATION_TROP_LONGUE', 'acte', c.delegation_id, c.exercice_vote,
       c.valide_du, c.valide_au, NULL,
       'Delegation votee le ' || c.delegation_votee_le || ' : elle court du ' ||
       c.valide_du || ' au ' || c.valide_au || ', soit ' ||
       CAST(CAST(julianday(c.valide_au) - julianday(c.valide_du) AS INTEGER) AS TEXT) ||
       ' jours. L''article 21-3 borne la delegation a deux ans.'
  FROM v_cumul_delegation c
 WHERE c.periode_lue = 1
   AND julianday(c.valide_au) - julianday(c.valide_du) > 731

UNION ALL
SELECT 'ACTE_SANS_EXECUTION', 'acte', e.acte_id, e.exercice,
       e.date_effet, '', e.montant_autorise,
       'Resolution du ' || e.date_effet || ' (' || e.acte_id ||
       ') adoptee pour ' || printf('%.2f', e.montant_autorise) ||
       ' EUR : aucune depense ne lui est rattachee.'
  FROM v_execution e
 WHERE e.etat = 'CONSTATEE' AND e.resultat = 'ADOPTEE'  -- jamais VOTE_SANS_FORMULE
   AND e.montant_autorise IS NOT NULL AND e.montant_autorise > 0
   AND e.depenses_rattachees = 0{hors_execution}

UNION ALL
SELECT 'EXECUTION_NON_CONTROLABLE', 'acte', e.acte_id, e.exercice,
       e.date_effet, '', NULL,
       'Resolution ' || e.acte_id ||
       CASE WHEN e.date_effet <> '' THEN ' du ' || e.date_effet ELSE '' END ||
       ' adoptee, ' ||
       'soumise au controle d''execution, et aucun montant n''a ete lu sur ' ||
       'elle. Le rapprochement entre ce qui a ete vote et ce qui a ete paye ' ||
       'ne peut pas etre conduit: ce n''est pas l''absence de manquement.'
  FROM v_execution e
 WHERE e.etat = 'CONSTATEE' AND e.resultat = 'ADOPTEE'
   AND 1 = 1{hors_execution}
   AND e.depenses_rattachees = 0
   AND (e.montant_autorise IS NULL OR e.montant_autorise <= 0)

UNION ALL
SELECT 'MONTANT_DIVERGENT', 'acte', e.acte_id, e.exercice,
       e.date_effet, '', ABS(e.montant_paye - e.montant_autorise),
       'Resolution du ' || e.date_effet || ' : ' || printf('%.2f', e.montant_paye) ||
       ' EUR payes pour ' || printf('%.2f', e.montant_autorise) || ' EUR votes.'
  FROM v_execution e
 WHERE e.montant_autorise IS NOT NULL AND e.montant_autorise > 0
   AND e.depenses_rattachees > 0
   AND ABS(e.montant_paye - e.montant_autorise) > 0.005{hors_execution}

UNION ALL
SELECT 'PORTEE_NON_LUE', 'acte', a.acte_id, a.exercice,
       a.date_effet, '',
       {sql_reel('a.montant_effectif')},
       'Acte ' || a.acte_id ||
       CASE WHEN a.date_effet <> '' THEN ' du ' || a.date_effet ELSE '' END ||
       ' : aucune portee n''a ete lue sur cet acte. Les sept controles sont ' ||
       'donc affiches « ne s''applique pas », et l''absence de manquement ne ' ||
       'vaut ici aucune conformite: rien n''a ete verifie.'
  FROM v_acte_effectif a
 WHERE COALESCE(a.portee, '') = '' AND a.etat <> 'PROJETEE'

UNION ALL
SELECT 'ISSUE_NON_ENONCEE', 'acte', a.acte_id, a.exercice,
       a.date_effet, '',
       {sql_reel('a.montant_effectif')},
       'Resolution ' || a.numero || ' du ' || a.date_effet ||
       ' : les voix sont comptees, le proces-verbal '
       || 'n''enonce pas l''issue. Rien n''autorise a conclure a l''adoption.'
  FROM v_acte_effectif a
 WHERE a.resultat = 'VOTE_SANS_FORMULE' AND a.etat <> 'PROJETEE'

UNION ALL
SELECT 'ISSUE_NON_TRACEE', 'acte', a.acte_id, a.exercice,
       a.date_effet, '',
       {sql_reel('a.montant_effectif')},
       'Resolution ' || a.numero || ' du ' || a.date_effet ||
       ' : le proces-verbal a ete lu et ne trace aucune issue - ni voix, ni '
       || 'formule d''adoption ou de rejet, ni mention d''absence de vote. '
       || 'C''est un constat sur le document, pas une piece manquante.'
  FROM v_acte_effectif a
 WHERE a.resultat = 'SANS_ISSUE_TRACEE' AND a.etat <> 'PROJETEE'

UNION ALL
SELECT 'ISSUE_NON_LUE_A_RELIRE', 'acte', a.acte_id, a.exercice,
       a.date_effet, '',
       {sql_reel('a.montant_effectif')},
       'Resolution ' || a.numero ||
       CASE WHEN a.date_effet <> '' THEN ' du ' || a.date_effet ELSE '' END ||
       ' : le proces-verbal dit bien ce que l''assemblee a decide sur cette '
       || 'resolution, et le logiciel n''a pas su lire sa conclusion. Ce '
       || 'n''est ni une piece manquante ni un silence du syndic : le '
       || 'document est au dossier, et il conclut. Le defaut est dans notre '
       || 'lecture, et il demande une relecture humaine - tant qu''elle n''est '
       || 'pas faite, cette resolution n''autorise aucune depense.'
  FROM v_acte_effectif a
 WHERE a.resultat = 'ISSUE_NON_LUE' AND a.etat <> 'PROJETEE'

UNION ALL
SELECT 'MAJORITE_NON_ENONCEE', 'acte', a.acte_id, a.exercice,
       a.date_effet, '',
       {sql_reel('a.montant_effectif')},
       'Resolution ' || a.numero || ' du ' || a.date_effet ||
       ' : aucune majorite n''est enoncee par le proces-verbal.'
  FROM v_acte_effectif a
 WHERE a.majorite_annoncee = '{MAJORITE_NON_ENONCEE}' AND a.etat <> 'PROJETEE'{hors_majorite}

UNION ALL
SELECT 'TVA_INCOHERENTE', 'dossier', t.dossier_id, t.exercice,
       t.date_depense, '',
       ABS(t.tva_comptable - t.tva_attendue),
       'Depense du ' || t.date_depense || ' (' || substr(t.libelle,1,50) ||
       ') : la comptabilite retient ' || printf('%.2f', t.tva_comptable) ||
       ' de T.V.A. quand la piece en annonce ' || printf('%.2f', t.tva_attendue)
       || CASE t.tva_regime
            WHEN 'NON_APPLICABLE' THEN ' - la piece porte T.V.A. non applicable.'
            WHEN 'EXONERE' THEN ' - cette depense ne supporte pas de T.V.A.'
            ELSE ' au taux de ' || t.taux_tva_annonce || ' %.' END
  FROM v_dossiers_tva t
 WHERE t.tva_attendue IS NOT NULL AND t.tva_comptable IS NOT NULL
   AND ABS(t.tva_comptable - t.tva_attendue) > 0.005

UNION ALL
SELECT 'EURO_SANS_ACTE', 'dossier', d.dossier_id, d.exercice,
       d.date_depense, '',
       {sql_reel('d.montant_ttc')},
       'Depense du ' || d.date_depense || ' (' || substr(d.libelle,1,60) ||
       ', ' || d.fournisseur || ') : imputee ' || d.imputation ||
       ', donc hors budget previsionnel, et aucun acte d''autorisation ne la couvre.'
  FROM v_dossiers d
 WHERE d.imputation NOT IN ('{IMPUTATION_BUDGET}', '{IMPUTATION_INDETERMINEE}')
   AND NOT EXISTS (
        SELECT 1 FROM {TABLE_LIENS} l
        WHERE l.relation = 'AUTORISE' AND l.target_kind = 'dossier'
          AND l.target_id = d.dossier_id AND ({lien_vivant}))

UNION ALL
SELECT 'IMPUTATION_A_TRANCHER', 'dossier', d.dossier_id, d.exercice,
       d.date_depense, '',
       {sql_reel('d.montant_ttc')},
       'Depense du ' || d.date_depense || ' (' || substr(d.libelle,1,60) ||
       ', ' || d.fournisseur || ') : aucun acte ne la couvre, et son imputation '
       || 'n''est pas tranchee. Deux reponses possibles, et une seule est un '
       || 'manquement : depense courante de maintenance couverte par le budget '
       || 'previsionnel deja vote (art. 14-1 I), ou depense de travaux exigeant '
       || 'un vote separe (decret art. 44). Le partage tient a la definition de '
       || 'la maintenance de l''article 45 et se tranche piece par piece.'
  FROM v_dossiers d
 WHERE d.imputation = '{IMPUTATION_INDETERMINEE}'
   AND NOT EXISTS (
        SELECT 1 FROM {TABLE_LIENS} l
        WHERE l.relation = 'AUTORISE' AND l.target_kind = 'dossier'
          AND l.target_id = d.dossier_id AND ({lien_vivant}))

UNION ALL
SELECT 'ACTE_REIDENTIFIE_PAR_HUMAIN', 'acte', machine.acte_id, machine.exercice,
       machine.date_effet, '',
       {sql_reel('machine.montant_autorise')},
       'Acte ' || machine.acte_id || ' : un humain a corrige la date, le ' ||
       'numero ou le sous-numero de la meme resolution du meme document, ce ' ||
       'qui a produit un second acte (' || humain.acte_id || '). Les deux ' ||
       'restent lus. Un seul decrit la resolution: c''est a trancher.'
  FROM v_actes machine
  JOIN {TABLE_ACTES} humain
    ON humain.origine = 'CORRIGE_HUMAIN'
   AND humain.doc_id = machine.doc_id
   AND humain.etat = machine.etat
   AND humain.resolution_id <> '' AND humain.resolution_id = machine.resolution_id
   AND humain.acte_id <> machine.acte_id
 WHERE machine.origine = 'EXTRAIT'

UNION ALL
SELECT 'REDDITION_NON_VERIFIABLE', 'acte', m.acte_id, m.exercice,
       m.date_effet, '',
       {sql_reel('m.montant_autorise')},
       'Decision du ' || m.date_effet || ' (' || m.acte_id || ') : une ' ||
       'assemblee s''est tenue depuis, et aucune n''est reconnue comme ayant ' ||
       'approuve les comptes. Le compte rendu de l''article 21-5 ne peut pas ' ||
       'etre rapproche d''une assemblee: ce n''est pas qu''il n''est pas du.'
  FROM v_liens_manquants m
 WHERE m.sens = 'AVANT' AND m.regle = 'AG_APPROBATION_COMPTES'
   AND m.echeance = '' AND m.date_effet <> ''
   AND EXISTS (SELECT 1 FROM v_actes x
                WHERE x.nature = 'RESOLUTION_AG' AND x.etat = 'CONSTATEE'
                  AND x.date_effet > m.date_effet)

UNION ALL
SELECT 'PV_SANS_DATE_LUE', 'document', a.doc_id, a.exercice,
       '', '', NULL,
       'Un proces-verbal a ete lu sans que sa date d''assemblee soit reconnue : '
       || CAST(COUNT(*) AS TEXT) || ' resolutions sont rattachees a une assemblee sans date.'
  FROM v_actes a
 WHERE a.nature = 'RESOLUTION_AG' AND a.date_effet = ''
 GROUP BY a.doc_id;
"""


NOM_VUE = "v_constats"
