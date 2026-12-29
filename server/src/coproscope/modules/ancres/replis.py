# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass

OBJET_FACTURE = "facture"
OBJET_LIGNE_DEPENSE = "ligne_depense"
HORS_LOT = "hors_lot"


@dataclass(frozen=True)
class Repli:
    fichier: str
    forme: str
    objet: str
    designe: str


F = "modules/factureops.py"
C1 = "modules/_accounting_parts/01_constants_and_supplier_controls.py"
C2 = "modules/_accounting_parts/02_alias_matching.py"
C4 = "modules/_accounting_parts/04_review_rows.py"

REPLIS_A_RANG: tuple[Repli, ...] = (
    Repli(F, "DOC-SCAN-{index + 1:04d}", OBJET_FACTURE,
          "une pièce trouvée dans la zone brute sans ligne au registre : son rang dans le tri des chemins"),
    Repli(F, "INV-{year}-{len(rows) + index:04d}", OBJET_FACTURE,
          "une ligne de preuves sans doc_id : son rang dans le fichier, décalé par les lignes déjà lues"),
    Repli(F, "DOC-{len(invoices) + 1:04d}", OBJET_FACTURE,
          "une facture lue sans doc_id : son ordre d'arrivée dans le passage"),
    Repli(C1, "INV-{year}-{len(rows) + index:04d}", OBJET_FACTURE,
          "copie du repli de factureops pour les preuves préchargées"),
    Repli(C4, "DOC-SCAN-{index + 1:04d}", OBJET_FACTURE,
          "copie du repli de factureops pour la zone brute"),
    Repli(C2, "INV-{year}-DILIGENCE-{len(rows) + index:04d}", OBJET_FACTURE,
          "un déclencheur de diligence fournisseur : son rang parmi ceux déjà construits"),
    Repli(C1, "DEP-{year}-{len(rows) + index:04d}", OBJET_LIGNE_DEPENSE,
          "une ligne de dépense d'un CSV sans identifiant : son rang dans le fichier, décalé par les lignes déjà lues"),
    Repli("modules/_comptes_extraction_pont.py", "DEP-{annee}-{rang:04d}", OBJET_LIGNE_DEPENSE,
          "l'étiquette historique d'une ligne : son rang dans le sac des pièces triées (l'ancre, elle, est (pièce, rang))"),
)

REPLIS_HERITES: tuple[Repli, ...] = (
    Repli(F, "INV-{year}-{invoice.get('doc_id', '')}-{anomaly}", OBJET_FACTURE,
          "l'identifiant d'une anomalie de facture : il contient le doc_id, donc le rang quand celui-ci est un repli"),
)

AUTRES_OBJETS: tuple[Repli, ...] = (
    Repli(C4, "REV-{year}-{index:04d}", HORS_LOT, "une ligne de la revue comptable"),
    Repli(C4, "GRP-{year}-{index:04d}", HORS_LOT, "un groupe de la revue comptable"),
    Repli("modules/_biffage_aides.py", "MAP-{doc_id}-{signal.category}-{len(rows) + 1:04d}",
          HORS_LOT, "une ligne de la table de correspondance du biffage"),
    Repli("modules/_biffage_annuaire.py", "PERS-{len(self.rows) + 1:05d}", HORS_LOT,
          "une personne de l'annuaire du corpus"),
    Repli("modules/_biffage_markdown.py", "MAP-{doc_id}-{identite.categorie}-{len(rows) + 1:04d}",
          HORS_LOT, "une ligne de la table de correspondance du corpus"),
    Repli("modules/_demoops_parts/01_fixtures_and_registers.py", "DEMO-DOC-{index:03d}", HORS_LOT,
          "un document de l'exemple partageable"),
    Repli("modules/_docuscope_parts/04_completeness_and_kpis.py", "PRV-{index:03d}", HORS_LOT,
          "une ligne de preuve de complétude"),
    Repli("web/agcontentieux_view.py", "AG-{year}-{index}", HORS_LOT,
          "un espace réservé d'écran sans registre (laissé par O9, deux sites)"),
    Repli("web/agcontentieux_view.py", "AG-{year}-{index}", HORS_LOT, "idem, second site"),
    Repli("web/compta_rapprochement_view.py", "REC-{index:03d}-{digest}", HORS_LOT, "une ligne d'écran de rapprochement"),
    Repli("web/contractops_view.py", "CTR-{index:02d}-{digest}", HORS_LOT, "une ligne d'écran de contrat"),
    Repli("web/document_intake_view.py", "DOC-A-NOMMER-{index:03d}", HORS_LOT,
          "un document d'accueil encore sans nom"),
    Repli("web/viewmodels/_accounting_questions.py", "REQ-DOC-{row.get('proof_id', index)}", HORS_LOT,
          "une demande de pièce d'écran"),
)
