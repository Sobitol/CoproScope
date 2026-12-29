# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

if __package__ in (None, ""):
    from comptes import AnnexesExercice
    from formats import date_longue, euros_entiers, pourcentage
    from modele_comptes import construire_annexes_2025, total_realise_2024
    from structures import (
        ADOPTEE, REJETEE, Assemblee, Attestation, Budget, CasVoulu, Contrat, Convocation, Courrier, Devis,
        AnnexesComptables2024, Facture, LigneDevis, Operation, OrdreDeService, Piece, PointOrdreDuJour, Pool,
        Resolution, Sinistre, TravauxUrgents, Voix)
else:
    from .comptes import AnnexesExercice
    from .formats import date_longue, euros_entiers, pourcentage
    from .modele_comptes import construire_annexes_2025, total_realise_2024
    from .structures import (
        ADOPTEE, REJETEE, Assemblee, Attestation, Budget, CasVoulu, Contrat, Convocation, Courrier, Devis,
        AnnexesComptables2024, Facture, LigneDevis, Operation, OrdreDeService, Piece, PointOrdreDuJour, Pool,
        Resolution, Sinistre, TravauxUrgents, Voix)


COPRO = "Residence Les Glycines (fictive)"
SYNDIC = "Cabinet Exemple Gestion (fictif)"
VILLE = "Ville-Exemple"
ADRESSE = "12 rue de l'Exemple, " + VILLE
ENTREPRISE = "Facades Exemple SARL (fictive)"
ENTREPRISE_ADRESSE = "Zone d'activite Exemple, " + VILLE
ASCENSORISTE = "Ascenseurs Exemple (fictif)"
ASSUREUR = "Exemple Assurances (fictif)"
COUVREUR = "Exemple Couverture SARL (fictive)"

TANTIEMES = 10_000


@dataclass(frozen=True)
class Valeurs:

    heure_des_assemblees: int = 18

    date_ag_2024: date = date(2024, 6, 20)
    voix_ag_2024: tuple[Voix, ...] = (Voix(7_204, 0, 0), Voix(6_700, 504, 0), Voix(6_950, 254, 0))

    date_convocation_ag_2025: date = date(2025, 5, 15)
    date_ag_2025: date = date(2025, 6, 12)
    voix_ag_2025: tuple[Voix, ...] = (
        Voix(7_546, 0, 0), Voix(6_912, 412, 222), Voix(7_120, 426, 0), Voix(5_830, 1_204, 512),
        Voix(6_480, 1_066, 0), Voix(7_010, 536, 0), Voix(2_910, 4_636, 0))

    budget_2025: Budget = Budget(2025, 4_700_000)
    budget_2026: Budget = Budget(2026, 4_800_000)
    budget_2027_a_voter: Budget = Budget(2027, 4_880_000)
    seuil_consultation_conseil: int = 150_000

    exercice_etat_financier_2024: int = 2024
    date_etat_financier_2024: date = date(2025, 3, 31)
    date_annexes_2025: date = date(2026, 3, 31)

    charges_courantes: tuple[tuple[str, tuple[int | None, ...]], ...] = (
        ("601", (612_000, 630_000, 624_530, 640_000, 650_000)),
        ("602", (348_000, 360_000, 371_280, 380_000, 390_000)),
        ("611", (1_140_000, 1_160_000, 1_160_000, 1_190_000, 1_210_000)),
        ("614", (276_000, None, None, None, None)),
        ("615", (495_000, None, 438_650, None, None)),
        ("616", (580_000, 590_000, 601_500, 610_000, 625_000)),
        ("621", (1_170_000, 1_172_000, 1_172_000, 1_192_000, 1_210_000)),
    )
    categories_annexe_3: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("Charges communes generales", ("602", "611", "615", "616", "621")),
        ("Charges d'ascenseurs", ("614",)),
        ("Charges d'eau froide", ("601",)),
    )
    provisions_courantes_2024: int = 4_621_000

    banque_2024: int = 1_893_000
    coproprietaires_a_recevoir_2024: int = 247_000
    fonds_travaux_2024: int = 740_000
    avances_de_tresorerie: int = 800_000
    coproprietaires_excedents_2024: int = 239_000
    fournisseurs_2024: int = 361_000

    cotisation_fonds_travaux_2025: int = 240_000
    taux_appel_travaux_ravalement: int = 50
    appel_travaux_recu_le: date = date(2025, 9, 30)
    acompte_paye_le: date = date(2025, 10, 15)
    encaissements_coproprietaires_2025: int = 9_013_000
    paiements_fournisseurs_2025: int = 7_328_380
    coproprietaires_excedents_2025: int = 239_000

    numero_devis_ravalement: str = "D-2025-041"
    date_devis_ravalement: date = date(2025, 4, 2)
    lignes_devis_ravalement: tuple[LigneDevis, ...] = (
        LigneDevis("Echafaudage et protections", 1_850_000),
        LigneDevis("Nettoyage et reprise des fissures", 2_130_000),
        LigneDevis("Peinture deux couches", 3_020_000),
    )
    taux_tva_travaux: int = 20

    date_ordre_de_service: date = date(2025, 7, 10)
    demarrage_travaux: date = date(2025, 9, 1)

    numero_facture_acompte: str = "F-2025-0915"
    date_facture_acompte: date = date(2025, 9, 15)
    taux_acompte_ravalement: int = 30

    date_contrat_ascenseur: date = date(2025, 1, 1)
    redevance_ascenseur: int = 288_000

    sinistre_constate_le: date = date(2025, 2, 1)
    bache_posee_le: date = date(2025, 2, 2)
    sinistre_declare_le: date = date(2025, 2, 3)

    numero_facture_bache: str = "EC-2025-017"
    date_facture_bache: date = date(2025, 2, 10)
    bache_ht: int = 155_000

    date_courrier_conseil_syndical: date = date(2025, 10, 1)

    date_attestation_assurance: date = date(2025, 1, 10)
    assurance_du: date = date(2025, 1, 1)
    assurance_au: date = date(2025, 12, 31)


VALEURS = Valeurs()


def _assemblee_2024(v: Valeurs) -> Assemblee:
    intitules = (
        ("Election du president de seance", "24"),
        ("Approbation des comptes de l'exercice %d" % (v.exercice_etat_financier_2024 - 1), "24"),
        ("Mandat donne au syndic de faire etablir des devis pour le ravalement des facades", "24"),
    )
    return Assemblee(v.date_ag_2024, v.heure_des_assemblees, tuple(
        Resolution(rang, intitule, majorite, voix, ADOPTEE)
        for rang, ((intitule, majorite), voix) in enumerate(zip(intitules, v.voix_ag_2024), start=1)))


def _assemblee_2025(v: Valeurs, devis: Devis) -> Assemblee:
    voix = dict(enumerate(v.voix_ag_2025, start=1))
    return Assemblee(v.date_ag_2025, v.heure_des_assemblees, (
        Resolution(1, "Election du president de seance", "24", voix[1], ADOPTEE),
        Resolution(2, "Approbation des comptes de l'exercice %d" % v.exercice_etat_financier_2024,
                   "24", voix[2], ADOPTEE),
        Resolution(3, "Budget previsionnel de l'exercice %d pour un montant de %s euros"
                   % (v.budget_2026.exercice, euros_entiers(v.budget_2026.montant)),
                   "24", voix[3], ADOPTEE, montant=v.budget_2026.montant),
        Resolution(4, "Travaux de ravalement des facades selon le devis %s de %s pour %s euros TTC"
                   % (devis.numero, devis.entreprise, euros_entiers(devis.ttc)),
                   "25", voix[4], ADOPTEE, montant=devis.ttc),
        Resolution(5, "Renouvellement du contrat d'entretien de l'ascenseur avec %s pour %s euros par an"
                   % (ASCENSORISTE, euros_entiers(v.redevance_ascenseur)),
                   None, voix[5], ADOPTEE, montant=v.redevance_ascenseur,
                   anomalie="majorite non enoncee: le controle doit la signaler"),
        Resolution(6, "Montant des marches a partir duquel la consultation du conseil syndical est obligatoire, "
                   "fixe a %s euros" % euros_entiers(v.seuil_consultation_conseil),
                   "25", voix[6], None, montant=v.seuil_consultation_conseil,
                   anomalie="issue non enoncee: des voix comptees, aucune formule d'adoption"),
        Resolution(7, "Pose de compteurs d'eau individuels", "24", voix[7], REJETEE,
                   anomalie="resolution rejetee"),
    ))


def construire(v: Valeurs = VALEURS) -> Pool:
    devis = Devis(v.numero_devis_ravalement, v.date_devis_ravalement, ENTREPRISE, ENTREPRISE_ADRESSE,
                  "ravalement des facades sur rue et sur cour", v.lignes_devis_ravalement,
                  v.taux_tva_travaux, "trois mois")
    ag_2024 = _assemblee_2024(v)
    ag_2025 = _assemblee_2025(v, devis)
    convocation = Convocation(v.date_convocation_ag_2025, ag_2025, "salle commune de la residence", (
        PointOrdreDuJour(1, "Election du president de seance", "24"),
        PointOrdreDuJour(2, "Approbation des comptes de l'exercice %d" % v.exercice_etat_financier_2024, "24"),
        PointOrdreDuJour(3, "Budget previsionnel de l'exercice %d" % v.budget_2026.exercice, "24"),
        PointOrdreDuJour(4, "Travaux de ravalement des facades, devis joint %s pour %s euros TTC"
                         % (devis.numero, euros_entiers(devis.ttc)), "25"),
        PointOrdreDuJour(5, "Renouvellement du contrat d'entretien de l'ascenseur", "24"),
        PointOrdreDuJour(6, "Montant de consultation obligatoire du conseil syndical", "25"),
        PointOrdreDuJour(7, "Pose de compteurs d'eau individuels", "24"),
    ), ("comptes de l'exercice %d" % v.exercice_etat_financier_2024,
        "budget previsionnel %d" % v.budget_2026.exercice, "devis de ravalement"))
    ordre_de_service = OrdreDeService(v.date_ordre_de_service, ENTREPRISE, ag_2025, 4, devis,
                                      v.demarrage_travaux, "dix semaines")
    acompte = Facture(
        v.numero_facture_acompte, v.date_facture_acompte, ENTREPRISE,
        "acompte de %d %% sur les travaux de ravalement, devis %s, ordre de service du %s"
        % (v.taux_acompte_ravalement, devis.numero, date_longue(ordre_de_service.date)),
        pourcentage(devis.total_ht, v.taux_acompte_ravalement), devis.taux_tva)
    contrat = Contrat(v.date_contrat_ascenseur, ASCENSORISTE,
                      "Contrat de maintenance d'un ascenseur de 630 kg : visites mensuelles, "
                      "depannage 24 heures sur 24.", "un an renouvelable", v.redevance_ascenseur)
    sinistre = Sinistre("degat des eaux", v.sinistre_constate_le, "la cage d'escalier B",
                        "infiltration depuis la toiture-terrasse", v.sinistre_declare_le,
                        "l'assureur multirisque immeuble", v.bache_posee_le)
    courrier = Courrier(
        v.date_courrier_conseil_syndical, "Conseil syndical de la " + COPRO, SYNDIC,
        "demande de communication de pieces",
        "Nous vous demandons de nous communiquer, pour les travaux de ravalement des facades en cours :", (
            "le PV de reception des travaux, s'il a ete signe",
            "l'attestation d'assurance dommages-ouvrage souscrite pour ces travaux",
            "le rapport d'expertise du %s du %s" % (sinistre.nature, date_longue(sinistre.constate_le)),
        ), "Nous vous remercions de votre reponse sous quinze jours.")
    attestation = Attestation(v.date_attestation_assurance, ASSUREUR, "multirisque immeuble",
                              v.assurance_du, v.assurance_au)
    annee = v.exercice_etat_financier_2024
    etat_2024 = AnnexesComptables2024(annee, date(annee, 1, 1), date(annee, 12, 31), v.date_etat_financier_2024,
                                      total_realise_2024(v, contrat), v.provisions_courantes_2024,
                                      v.fonds_travaux_2024, v.banque_2024)
    ravalement = Operation("ravalement", "Ravalement des facades", ag_2025, 4, devis, ordre_de_service, (acompte,))
    bache = Facture(
        v.numero_facture_bache, v.date_facture_bache, COUVREUR,
        "pose en urgence d'une bache sur la toiture-terrasse le %s, apres le %s constate le %s dans %s"
        % (date_longue(sinistre.bache_le), sinistre.nature, date_longue(sinistre.constate_le), sinistre.lieu),
        v.bache_ht, v.taux_tva_travaux)
    urgents = TravauxUrgents(
        "bache", "Bache de la toiture-terrasse apres le degat des eaux", sinistre, (bache,),
        "facture de travaux urgents sans resolution au dossier: la depense est a classer")
    annexes_2025 = construire_annexes_2025(v, contrat, (ravalement,), (urgents,))
    pieces = (
        Piece("proces_verbal_ag_%d" % ag_2024.date.year, "PV_AG", ag_2024.date, ag_2024.date.year, ag_2024),
        Piece("convocation_ag_%d" % ag_2025.date.year, "Convocation_AG", convocation.date, ag_2025.date.year,
              convocation),
        Piece("proces_verbal_ag_%d" % ag_2025.date.year, "PV_AG", ag_2025.date, ag_2025.date.year, ag_2025),
        Piece("devis_ravalement_facades", "Devis", devis.date, devis.date.year, devis),
        Piece("ordre_de_service_ravalement", "Ordre_Service", ordre_de_service.date, ordre_de_service.date.year,
              ordre_de_service),
        Piece("facture_acompte_ravalement", "Facture", acompte.date, acompte.date.year, acompte),
        Piece("contrat_entretien_ascenseur", "Contrat_Maintenance", contrat.date, contrat.date.year, contrat),
        Piece("declaration_sinistre_degat_des_eaux", "Declaration_Assurance", sinistre.declare_le,
              sinistre.declare_le.year, sinistre),
        Piece("courrier_demande_pieces_au_syndic", "Courrier", courrier.date, courrier.date.year, courrier),
        Piece("annexes_comptables_exercice_%d" % annee, "Annexe_Comptable", etat_2024.etabli_le, annee,
              etat_2024),
        Piece("attestation_assurance_multirisque", "Attestation_Assurance", attestation.date,
              attestation.date.year, attestation),
        Piece("facture_bache_toiture_terrasse", "Facture", bache.date, bache.date.year, bache),
        Piece("annexes_comptables_exercice_%d" % annexes_2025.exercice, "Annexe_Comptable",
              annexes_2025.etablies_le, annexes_2025.exercice, annexes_2025),
    )
    return Pool(
        ag_2024=ag_2024, convocation_ag_2025=convocation, ag_2025=ag_2025, devis_ravalement=devis,
        ordre_de_service_ravalement=ordre_de_service, facture_acompte_ravalement=acompte,
        contrat_ascenseur=contrat, sinistre=sinistre, courrier_conseil_syndical=courrier,
        attestation_multirisque=attestation, annexes_2024=etat_2024, annexes_2025=annexes_2025,
        budget_2025=v.budget_2025, budget_2026=v.budget_2026, budget_2027_a_voter=v.budget_2027_a_voter,
        seuil_consultation_conseil=v.seuil_consultation_conseil, operations=(ravalement,),
        travaux_urgents=(urgents,), cas_voulus=_cas_voulus((ag_2024, ag_2025), (urgents,)), pieces=pieces)


def _cas_voulus(assemblees, travaux_urgents) -> tuple[CasVoulu, ...]:
    return tuple(
        [CasVoulu("%s_resolution_%d" % (ag.ag_id, r.numero), r.anomalie)
         for ag in assemblees for r in ag.resolutions if r.anomalie]
        + [CasVoulu("travaux_urgents_" + t.cle, t.anomalie) for t in travaux_urgents]
        + [
            CasVoulu("pv_de_reception_absent",
                     "les travaux de ravalement ont commence et aucun PV de reception n'est au dossier: "
                     "la chaine doit le reclamer"),
            CasVoulu("budget_2025_sans_resolution",
                     "l'annexe 2 de 2025 porte un budget vote 2025, et l'annexe 1 une cotisation au fonds "
                     "de travaux, alors qu'aucun PV du pool ne les vote"),
            CasVoulu("annexe_4_omet_les_travaux_urgents",
                     "l'annexe 4 de 2025 ne porte que les operations votees: les travaux urgents du compte "
                     "672 en sont absents, et l'egalite CTRL-A10-2 rend un ecart egal a ce compte"),
            CasVoulu("exercice_2024_aux_pieces_manquantes",
                     "la piece comptable de 2024 ne porte que quatre chiffres: ni numero de compte, ni "
                     "colonne N-1, ni budget, ni annexes 3 a 5"),
        ])


POOL = construire(VALEURS)

AG_2024 = POOL.ag_2024
CONVOCATION_AG_2025 = POOL.convocation_ag_2025
AG_2025 = POOL.ag_2025
DEVIS_RAVALEMENT = POOL.devis_ravalement
ORDRE_DE_SERVICE_RAVALEMENT = POOL.ordre_de_service_ravalement
FACTURE_ACOMPTE_RAVALEMENT = POOL.facture_acompte_ravalement
CONTRAT_ASCENSEUR = POOL.contrat_ascenseur
SINISTRE_DEGAT_DES_EAUX = POOL.sinistre
COURRIER_CONSEIL_SYNDICAL = POOL.courrier_conseil_syndical
ATTESTATION_MULTIRISQUE = POOL.attestation_multirisque
ANNEXES_2024 = POOL.annexes_2024
ANNEXES_2025 = POOL.annexes_2025
BUDGET_2025 = POOL.budget_2025
BUDGET_2026 = POOL.budget_2026
BUDGET_2027_A_VOTER = POOL.budget_2027_a_voter
CAS_VOULUS = POOL.cas_voulus
OPERATIONS = POOL.operations
TRAVAUX_URGENTS = POOL.travaux_urgents
FACTURE_BACHE = POOL.travaux_urgents[0].factures[0]
PIECES = POOL.pieces
