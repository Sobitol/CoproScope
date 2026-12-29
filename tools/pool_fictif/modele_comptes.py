# -*- coding: utf-8 -*-
from __future__ import annotations

from datetime import date

if __package__ in (None, ""):
    from comptes import (
        Annexe1, Annexe2, Annexe3, Annexe4, Annexe5, AnnexesExercice, Bloc, Categorie, Ligne, MontantDate,
        OperationAnnexe4, TravauxVotes)
    from formats import pourcentage
else:
    from .comptes import (
        Annexe1, Annexe2, Annexe3, Annexe4, Annexe5, AnnexesExercice, Bloc, Categorie, Ligne, MontantDate,
        OperationAnnexe4, TravauxVotes)
    from .formats import pourcentage

COMPTE_REDEVANCE = "614"
COMPTE_RESTE_DU_BUDGET = "615"

REALISE_N_1, BUDGET_N, REALISE_N, BUDGET_N_1, BUDGET_N_2 = range(5)


def _dans(jour: date, debut: date, fin: date) -> bool:
    return debut <= jour <= fin


def charges_courantes(v, contrat) -> dict[str, tuple[int, ...]]:
    budgets = {BUDGET_N: v.budget_2025.montant, BUDGET_N_1: v.budget_2026.montant,
               BUDGET_N_2: v.budget_2027_a_voter.montant}
    lignes = {compte: list(valeurs) for compte, valeurs in v.charges_courantes}
    for rang in (BUDGET_N, REALISE_N, BUDGET_N_1, BUDGET_N_2):
        if lignes[COMPTE_REDEVANCE][rang] is None:
            lignes[COMPTE_REDEVANCE][rang] = contrat.redevance_annuelle_ttc
    for rang, budget in budgets.items():
        vides = [compte for compte, valeurs in lignes.items() if valeurs[rang] is None]
        if vides != [COMPTE_RESTE_DU_BUDGET]:
            raise ValueError("colonne %d: le reste du budget doit aller au seul compte %s, pas a %s"
                             % (rang, COMPTE_RESTE_DU_BUDGET, vides))
        reste = budget - sum(valeurs[rang] for valeurs in lignes.values() if valeurs[rang] is not None)
        if reste < 0:
            raise ValueError("colonne %d: les comptes depassent le budget vote de %d centimes" % (rang, -reste))
        lignes[COMPTE_RESTE_DU_BUDGET][rang] = reste
    for compte, valeurs in lignes.items():
        if None in valeurs:
            raise ValueError("compte %s: une valeur manque et ne se deduit de rien" % compte)
    return {compte: tuple(valeurs) for compte, valeurs in lignes.items()}


def total_realise_2024(v, contrat) -> int:
    return sum(valeurs[REALISE_N_1] for valeurs in charges_courantes(v, contrat).values())


def _factures_de_l_exercice(factures, debut: date, fin: date):
    return [facture for facture in factures if _dans(facture.date, debut, fin)]


def construire_annexes_2025(v, contrat, operations, travaux_urgents) -> AnnexesExercice:
    annee = v.budget_2025.exercice
    if (v.exercice_etat_financier_2024 + 1, annee + 1, annee + 2) != (annee, v.budget_2026.exercice,
                                                                        v.budget_2027_a_voter.exercice):
        raise ValueError("les exercices N-1, N, N+1 et N+2 ne se suivent pas")
    debut, fin = date(annee, 1, 1), date(annee, 12, 31)
    colonnes_2 = ("exercice precedent approuve %d" % (annee - 1), "exercice clos, budget vote %d" % annee,
                  "exercice clos, realise a approuver %d" % annee,
                  "budget previsionnel en cours, vote %d" % (annee + 1),
                  "budget previsionnel a voter %d" % (annee + 2))

    courantes = charges_courantes(v, contrat)
    bloc_charges = Bloc("CHARGES POUR OPERATIONS COURANTES", "Total des charges pour operations courantes",
                        tuple(Ligne(compte, valeurs) for compte, valeurs in courantes.items()), 5)
    provisions = (v.provisions_courantes_2024, v.budget_2025.montant, v.budget_2025.montant,
                  v.budget_2026.montant, v.budget_2027_a_voter.montant)
    bloc_produits = Bloc("PRODUITS POUR OPERATIONS COURANTES", "Total des produits pour operations courantes",
                         (Ligne("701", provisions),), 5)

    lignes_5, lignes_4, realises_votes = [], [], 0
    for operation in operations:
        vote = operation.assemblee.resolution(operation.resolution)
        factures = _factures_de_l_exercice(operation.factures, debut, fin)
        realise = sum(facture.ttc for facture in factures)
        realises_votes += realise
        recu = pourcentage(vote.montant, v.taux_appel_travaux_ravalement)
        lignes_5.append(TravauxVotes(
            operation.libelle, MontantDate(vote.montant, operation.assemblee.date),
            MontantDate(realise, v.acompte_paye_le), MontantDate(realise, max(f.date for f in factures)),
            MontantDate(recu, v.appel_travaux_recu_le), MontantDate(0, None)))
        lignes_4.append(OperationAnnexe4(operation.libelle, vote.montant, realise, recu))
    annexe5 = Annexe5(tuple(lignes_5))
    annexe4 = Annexe4(("depenses votees %d, hors budget previsionnel" % annee,
                       "realise a approuver %d, depenses" % annee,
                       "realise a approuver %d, provisions appelees, emprunts et subventions recus, "
                       "affectation du fonds de travaux" % annee, "solde"),
                      tuple(lignes_4), ())

    urgents = sum(f.ttc for t in travaux_urgents for f in _factures_de_l_exercice(t.factures, debut, fin))
    bloc_travaux = Bloc("CHARGES POUR TRAVAUX ET OPERATIONS EXCEPTIONNELLES",
                        "Total des charges pour travaux et operations exceptionnelles", (
                            Ligne("671", (0, None, realises_votes, None, None)),
                            Ligne("672", (0, None, urgents, None, None))), 5)
    bloc_produits_travaux = Bloc("PRODUITS POUR TRAVAUX ET OPERATIONS EXCEPTIONNELLES",
                                 "Total des produits pour travaux et operations exceptionnelles",
                                 (Ligne("702", (0, None, annexe5.total("D"), None, None)),), 5)
    annexe2 = Annexe2(colonnes_2, bloc_charges, bloc_produits, bloc_travaux, bloc_produits_travaux)

    comptes_ventiles = [compte for _, comptes in v.categories_annexe_3 for compte in comptes]
    if sorted(comptes_ventiles) != sorted(courantes):
        raise ValueError("l'annexe 3 doit ventiler chaque compte de charges courantes une fois et une seule")
    annexe3 = Annexe3(colonnes_2, tuple(
        Categorie(libelle, comptes, tuple(sum(courantes[c][rang] for c in comptes) for rang in range(5)),
                  (0, 0, 0, 0, 0))
        for libelle, comptes in v.categories_annexe_3), provisions)

    annexe1 = _etat_financier(v, annexe2, annexe5, annee)
    return AnnexesExercice(annee, debut, fin, v.date_annexes_2025, annexe1, annexe2, annexe3, annexe4, annexe5)


def _etat_financier(v, annexe2: Annexe2, annexe5: Annexe5, annee: int) -> Annexe1:
    if v.paiements_fournisseurs_2025 < annexe5.total("B"):
        raise ValueError("les paiements aux fournisseurs sont inferieurs aux travaux declares payes")
    avant = (v.banque_2024 + v.coproprietaires_a_recevoir_2024,
             v.fonds_travaux_2024 + v.avances_de_tresorerie + v.coproprietaires_excedents_2024 + v.fournisseurs_2024)
    if avant[0] != avant[1]:
        raise ValueError("etat financier %d desequilibre: %d contre %d" % (annee - 1, avant[0], avant[1]))
    solde_en_attente = annexe5.total("E")
    banque = v.banque_2024 + v.encaissements_coproprietaires_2025 - v.paiements_fournisseurs_2025
    fournisseurs = (v.fournisseurs_2024 + annexe2.charges_courantes.total[REALISE_N]
                    + annexe2.charges_travaux.total[REALISE_N] - v.paiements_fournisseurs_2025)
    net_coproprietaires = (
        v.coproprietaires_a_recevoir_2024 - v.coproprietaires_excedents_2024
        + annexe2.produits_courants.total[REALISE_N] + v.cotisation_fonds_travaux_2025
        + annexe2.produits_travaux.total[REALISE_N] - v.encaissements_coproprietaires_2025
        - annexe2.solde_courantes[REALISE_N] - (annexe2.solde_travaux[REALISE_N] - solde_en_attente))
    a_recevoir = net_coproprietaires + v.coproprietaires_excedents_2025
    if min(banque, fournisseurs, a_recevoir) < 0:
        raise ValueError("etat financier %d: un solde devient negatif" % annee)
    annexe1 = Annexe1(
        ("exercice precedent approuve %d" % (annee - 1), "exercice clos %d" % annee),
        Bloc("Tresorerie", "Tresorerie disponible - total I", (Ligne("51", (v.banque_2024, banque)),), 2),
        Bloc("Provisions et avances", "Provisions et avances - total I", (
            Ligne("105", (v.fonds_travaux_2024, v.fonds_travaux_2024 + v.cotisation_fonds_travaux_2025)),
            Ligne("1031", (v.avances_de_tresorerie, v.avances_de_tresorerie)),
            Ligne("12", (0, solde_en_attente))), 2),
        Bloc("Creances", "Creances - total II", (
            Ligne("45", (v.coproprietaires_a_recevoir_2024, a_recevoir), "sommes exigibles restant a recevoir"),), 2),
        Bloc("Dettes", "Dettes - total II", (
            Ligne("45", (v.coproprietaires_excedents_2024, v.coproprietaires_excedents_2025), "excedents verses"),
            Ligne("40", (v.fournisseurs_2024, fournisseurs))), 2),
        (0, 0))
    if annexe1.total_general_tresorerie_et_creances != annexe1.total_general_provisions_et_dettes:
        raise ValueError("etat financier %d desequilibre" % annee)
    return annexe1
