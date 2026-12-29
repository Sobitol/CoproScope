# -*- coding: utf-8 -*-

from __future__ import annotations

from typing import Any

from ..modules import _actes_vocabulaire as vocabulaire
from ._controle_gouvernance_vocabulaire import euros

MOTS_DES_NATURES = {
    vocabulaire.PREUVE_LIGNE_D_ANNEXE: "Ligne d'annexe",
    vocabulaire.PREUVE_LIGNE_DE_DEPENSES: "Ligne de l'état des dépenses",
    vocabulaire.PREUVE_FACTURE: "Facture",
    vocabulaire.PREUVE_LIGNE_DE_RELEVE: "Ligne de relevé",
    vocabulaire.PREUVE_APPEL_DE_FONDS: "Appel de fonds",
}
MOTS_DES_SENS = {vocabulaire.SENS_DEPENSE: "Dépenses", vocabulaire.SENS_RECETTE: "Recettes"}
CASE_DE_LA_NATURE = {
    vocabulaire.PREUVE_FACTURE: "preuve",
    vocabulaire.PREUVE_LIGNE_D_ANNEXE: "comptes",
    vocabulaire.PREUVE_LIGNE_DE_DEPENSES: "comptes",
    vocabulaire.PREUVE_LIGNE_DE_RELEVE: "paiements",
    vocabulaire.PREUVE_APPEL_DE_FONDS: "paiements",
}

PHRASES = {
    "total": "{n} pièce(s) : {montant}",
    "total_partiel": "{n} pièce(s) : {montant}, montant non lu sur {m} pièce(s)",
    "total_non_lu": "{n} pièce(s) : montant non lu",
    "factures": "Factures ({n})",
    "paye": "Payé",
    "reste_du": "Reste dû",
    "non_lu": "non lu",
    "realise": "Réalisé : non lu",
    "reception": "Réception : non lue",
    "vote_recette": "Plan de financement non lu",
    "comptes_recette": "Recettes de l'annexe non lues",
    "recu": "Appelé ou reçu",
    "a_recevoir": "Subventions et emprunts à recevoir",
    "sans_objet": "sans objet : une recette ne s'exécute pas",
    "solde": "Solde en attente (annexe : E = D − C) : non lu",
    "solde_impossible": "Les recettes et les dépenses de l'annexe ne sont pas lues : le solde ne se calcule pas",
    "controle_impossible": "contrôle impossible",
    "ajouter": "+ Ajouter une preuve",
    "corriger": "Corriger un rattachement",
    "une_a_une": "une à une",
    "detacher": "Détacher",
    "rattacher_question": "Choisissez la pièce à déplacer, puis l'opération où elle va.",
    "rattacher_pieces": "Pièces de l'opération",
    "rattacher_vers": "L'opération où elle va",
    "rattacher_aide": "Cherchez par le nom de l'opération",
    "rattacher_changer": "Choisir une autre opération",
    "rattacher_pied": "Rien ne s'écrit avant « Déplacer » ou « Détacher ».",
    "rattacher_ok": "Déplacer",
    "sans_montant": "montant non lu",
    "les_documents": "les {n} documents",
    "fermer": "Fermer",
    "fen_op": "L'opération",
    "fen_piece": "La pièce",
    "fen_piece_aide": "Cherchez par le nom, le fournisseur ou le numéro",
    "aide_meme_contenu": "Un même contenu, plusieurs documents",
    "aide_meme_contenu_texte": "Un total peut figurer dans deux documents. Comparez les montants pour repérer un écart. Si vous avez plusieurs versions d’un document, vérifiez laquelle est la bonne.",
    "aide_comparer": "Comparer les documents de l’exercice",
    "aide_comparer_titre": "Pas encore branché : la comparaison de deux documents n’existe pas au tronc.",
    "fen_a_choisir": "Choisir…",
    "fen_requis": "requis",
    "fen_changer": "Choisir une autre pièce",
    "fen_sens": "Sens",
    "fen_nature": "Nature de la pièce",
    "fen_montant": "Montant (€)",
    "fen_montant_aide": "facultatif : laissé vide, on reprend le montant lu par CoproScope sur la facture, sinon il reste « non lu »",
    "fen_motif": "Pourquoi (facultatif)",
    "fen_pied": "Rien ne s'écrit avant « Ajouter la preuve ».",
    "fen_annuler": "Annuler",
    "fen_enregistrer": "Ajouter la preuve",
    "demande": "Demande au syndic",
    "demande_titre": "Le panier des pièces et des questions pour le syndic, sur tout CoproScope : il s'ouvre sur la page Tickets. {n} au panier.",
    "rapport": "Rapport pour l'assemblée",
    "rapport_titre": "Le rapport n'est pas encore branché sur cette page : il n'existe pas au tronc.",
}

VUE_DE_LA_PIECE = "comptes.preuve"
VUE_DE_L_OPERATION = "comptes.rattacher"


def choix() -> dict[str, Any]:
    return {
        "sens": [(s, MOTS_DES_SENS[s]) for s in vocabulaire.SENS], "sens_defaut": vocabulaire.SENS_DEPENSE,
        "natures": [(n, MOTS_DES_NATURES[n]) for n in vocabulaire.NATURES_DE_PREUVE],
    }


def mot(cle: str, **donnees: Any) -> str:
    return PHRASES[cle].format(**donnees)


def total(preuves: list[dict[str, Any]]) -> dict[str, Any]:
    lus = [p["centimes"] for p in preuves if p["centimes"] is not None]
    manquent = len(preuves) - len(lus)
    somme = euros(sum(lus) / 100) if lus else ""
    if not preuves:
        texte = ""
    elif not lus:
        texte = mot("total_non_lu", n=len(preuves))
    elif manquent:
        texte = mot("total_partiel", n=len(preuves), montant=somme, m=manquent)
    else:
        texte = mot("total", n=len(preuves), montant=somme)
    return {"n": len(preuves), "montant": somme, "manquent": manquent, "texte": texte}


def repartir(preuves: list[dict[str, Any]]) -> dict[str, dict[str, list[dict[str, Any]]]]:
    sortie: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for p in preuves:
        case = CASE_DE_LA_NATURE.get(p["nature"], "")
        if not case:
            continue
        sens = p["sens"] or vocabulaire.SENS_DEPENSE
        sortie.setdefault(case, {}).setdefault(sens, []).append(p)
    return sortie


def suite(preuves: list[dict[str, Any]]) -> dict[str, Any]:
    par_case = repartir(preuves)
    recettes = {case: sens.get(vocabulaire.SENS_RECETTE, []) for case, sens in par_case.items()}
    recu = recettes.get("paiements", [])
    comptes = recettes.get("comptes", [])
    return {
        "sens": MOTS_DES_SENS[vocabulaire.SENS_RECETTE],
        "vote": mot("vote_recette"),
        "comptes": {"texte": total(comptes)["texte"] or mot("comptes_recette"), "pieces": comptes, "lu": bool(comptes)},
        "recu": {"libelle": mot("recu"), "texte": total(recu)["texte"] or mot("non_lu"), "pieces": recu},
        "a_recevoir": {"libelle": mot("a_recevoir"), "texte": mot("non_lu")},
        "sans_objet": mot("sans_objet"),
        "solde": {"texte": mot("solde"), "impossible": mot("solde_impossible"), "mot": mot("controle_impossible")},
    }
