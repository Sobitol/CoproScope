# -*- coding: utf-8 -*-
from __future__ import annotations

if __package__ in (None, ""):
    import comptes as c
    import modele as m
    from formats import date_longue, euros
    from gabarit import ENTETE, MENTION, fait
else:
    from . import comptes as c
    from . import modele as m
    from .formats import date_longue, euros
    from .gabarit import ENTETE, MENTION, fait

LARGEUR_EN_TETE = 90
FIN = "\n"


def _cellule(valeur) -> str:
    return "-" if valeur is None else euros(valeur)


def _valeurs(valeurs, sous_libelle: str = "") -> str:
    return "  " + (sous_libelle + " : " if sous_libelle else "") + " | ".join(_cellule(v) for v in valeurs) + "\n"


def _colonnes(colonnes) -> str:
    morceaux = ["(%d) %s" % (rang, libelle) for rang, libelle in enumerate(colonnes, start=1)]
    lignes, courante = [], "Colonnes :"
    for rang, morceau in enumerate(morceaux):
        suite = morceau + (" ;" if rang < len(morceaux) - 1 else "")
        if len(courante) + 1 + len(suite) > LARGEUR_EN_TETE:
            lignes.append(courante)
            courante = suite
        else:
            courante += " " + suite
    return "\n".join(lignes + [courante]) + "\n"


def _bloc(bloc: c.Bloc) -> str:
    return (bloc.titre + "\n"
            + "".join(ligne.libelle + "\n" + _valeurs(ligne.valeurs) for ligne in bloc.lignes)
            + bloc.libelle_total + "\n" + _valeurs(bloc.total))


def annexe1(a: c.Annexe1) -> str:
    return (
        "ANNEXE N°1 - ETAT FINANCIER APRES REPARTITION\n" + _colonnes(a.colonnes)
        + "I. SITUATION FINANCIERE ET TRESORERIE\n" + _bloc(a.tresorerie) + _bloc(a.provisions_et_avances)
        + "II. CREANCES\n" + _bloc(a.creances)
        + "DETTES\n" + _bloc(a.dettes)
        + "Total general (I) + (II) - tresorerie et creances\n" + _valeurs(a.total_general_tresorerie_et_creances)
        + "Total general (I) + (II) - provisions, avances et dettes\n"
        + _valeurs(a.total_general_provisions_et_dettes)
        + "Emprunts - montant restant du, hors totaux\n" + _valeurs(a.emprunts_restant_du)
    )


def annexe2(a: c.Annexe2) -> str:
    return (
        "ANNEXE N°2 - COMPTE DE GESTION GENERAL ET BUDGET PREVISIONNEL\n" + _colonnes(a.colonnes)
        + _bloc(a.charges_courantes) + _bloc(a.produits_courants)
        + "Solde des operations courantes, excedent (+) ou insuffisance (-)\n" + _valeurs(a.solde_courantes)
        + _bloc(a.charges_travaux) + _bloc(a.produits_travaux)
        + "Solde des travaux et operations exceptionnelles, excedent (+) ou insuffisance (-)\n"
        + _valeurs(a.solde_travaux)
    )


def annexe3(a: c.Annexe3) -> str:
    return (
        "ANNEXE N°3 - VENTILATION PAR CATEGORIES, OPERATIONS COURANTES\n" + _colonnes(a.colonnes)
        + "".join(categorie.libelle + " (comptes " + ", ".join(categorie.comptes) + ")\n"
                  + _valeurs(categorie.charges, "Charges")
                  + _valeurs(categorie.produits_affectes, "Produits affectes")
                  + _valeurs(categorie.net, "Net")
                  for categorie in a.categories)
        + "Total charges nettes\n" + _valeurs(a.total_charges_nettes)
        + "Provisions coproprietaires\n" + _valeurs(a.provisions_coproprietaires)
        + "Solde, excedent (+) ou insuffisance (-)\n" + _valeurs(a.solde)
    )


def _operations_4(operations) -> str:
    return "".join(o.libelle + "\n" + _valeurs((o.depenses_votees, o.depenses_realisees, o.provisions_appelees,
                                                 o.solde)) for o in operations)


def annexe4(a: c.Annexe4) -> str:
    return (
        "ANNEXE N°4 - VENTILATION, TRAVAUX DE L'ARTICLE 14-2 ET OPERATIONS EXCEPTIONNELLES\n"
        + _colonnes(a.colonnes)
        + "TRAVAUX DE L'ARTICLE 14-2\n" + _operations_4(a.travaux_14_2)
        + "TOTAL TRAVAUX ARTICLE 14-2\n" + _valeurs(a.total_travaux_14_2)
        + "OPERATIONS EXCEPTIONNELLES\n" + _operations_4(a.operations_exceptionnelles)
        + "TOTAL OPERATIONS EXCEPTIONNELLES\n" + _valeurs(a.total_operations_exceptionnelles)
        + "TOTAL TRAVAUX DE L'ART. 14-2 ET OPERATIONS EXCEPTIONNELLES\n" + _valeurs(a.total)
    )


_COLONNES_5 = (
    ("A", "A travaux votes"),
    ("B", "B travaux payes"),
    ("C", "C travaux realises"),
    ("D", "D provisions appelees, emprunts et subventions recus, fonds de travaux"),
    ("E", "E = D - C, solde en attente sur travaux"),
    ("F", "F subventions et emprunts a recevoir"),
)


def _montant_date(montant_date) -> str:
    if montant_date.date is None:
        return euros(montant_date.montant)
    return "%s, le %s" % (euros(montant_date.montant), date_longue(montant_date.date))


def annexe5(a: c.Annexe5) -> str:
    texte = "ANNEXE N°5 - ETAT DES TRAVAUX VOTES NON ENCORE CLOTURES" + FIN
    for ligne in a.lignes:
        cellules = {"A": _montant_date(ligne.a_votes), "B": _montant_date(ligne.b_payes),
                    "C": _montant_date(ligne.c_realises), "D": _montant_date(ligne.d_recus),
                    "E": euros(ligne.e_solde_en_attente), "F": _montant_date(ligne.f_a_recevoir)}
        texte += ligne.libelle + FIN + "".join("  %s : %s%s" % (libelle, cellules[lettre], FIN)
                                               for lettre, libelle in _COLONNES_5)
    texte += "TOTAL" + FIN + "".join("  %s : %s%s" % (libelle, euros(a.total(lettre)), FIN)
                                     for lettre, libelle in _COLONNES_5)
    return texte + "Le solde E correspond au solde du compte 12 dans l'annexe n°1." + FIN


def annexes_exercice(a: c.AnnexesExercice) -> str:
    return (
        "ANNEXES COMPTABLES DE L'EXERCICE %d\n" % a.exercice + ENTETE + fait(a.etablies_le)
        + "Exercice du %s au %s. Montants en euros.\n\n" % (date_longue(a.debut), date_longue(a.fin))
        + "\n".join((annexe1(a.annexe1), annexe2(a.annexe2), annexe3(a.annexe3), annexe4(a.annexe4),
                     annexe5(a.annexe5))).rstrip("\n")
        + MENTION
    )


def annexes_comptables_2024(a: m.AnnexesComptables2024) -> str:
    return (
        "ANNEXES COMPTABLES DE L'EXERCICE %d\n" % a.exercice
        + ENTETE + fait(a.etabli_le)
        + "Exercice du %s au %s\n\n" % (date_longue(a.debut), date_longue(a.fin))
        + "ANNEXE N°1 - ETAT FINANCIER APRES REPARTITION\n"
        + "Tresorerie au %s : %s euros\n" % (date_longue(a.fin), euros(a.tresorerie))
        + "Fonds travaux : %s euros\n\n" % euros(a.fonds_travaux)
        + "ANNEXE N°2 - COMPTE DE GESTION GENERAL ET BUDGET PREVISIONNEL\n"
        + "Charges et produits de l'exercice\n"
        + "Total des charges pour operations courantes : %s euros\n" % euros(a.total_charges_courantes)
        + "Total des produits pour operations courantes : %s euros" % euros(a.total_produits_courants)
        + MENTION
    )
