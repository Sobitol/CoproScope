# -*- coding: utf-8 -*-
from __future__ import annotations

NON_CLASSES = "__non_classes__"
SANS_DATE = "__sans_date__"

FAMILLES: dict[str, str] = {
    "AG": "Assemblées générales",
    "Assurance": "Assurance",
    "Communication": "Courriers et échanges",
    "Comptes": "Comptes",
    "Comptes_Restreints": "Impayés et relevés bancaires",
    "Conseil_Syndical": "Conseil syndical",
    "Contentieux": "Contentieux",
    "Contrats": "Contrats",
    "Factures_Fournisseurs": "Devis et factures",
    "ITE_Travaux": "Travaux d'isolation par l'extérieur",
    "Incidents": "Incidents et sinistres",
    "Referentiel_Copropriete": "Référentiel de la copropriété",
    "Syndic": "Syndic",
    "Travaux": "Travaux",
}

TYPES: dict[str, str] = {
    "Reglement_Copropriete": "Règlement de copropriété", "EDD": "État descriptif de division",
    "Modificatif_Reglement_EDD": "Modificatif du règlement ou de l'état descriptif",
    "Fiche_Synthetique": "Fiche synthétique", "Carnet_Entretien": "Carnet d'entretien",
    "Diagnostic_Technique": "Diagnostic technique", "Plan": "Plan",
    "Convocation_AG": "Convocation d'assemblée générale", "PV_AG": "Procès-verbal d'assemblée générale",
    "Annexe_AG": "Annexe d'assemblée générale", "Feuille_Presence_AG": "Feuille de présence",
    "CR_CS": "Compte rendu du conseil syndical", "Contrat_Syndic": "Contrat de syndic",
    "Contrat_Assurance": "Contrat d'assurance", "Attestation_Assurance": "Attestation d'assurance",
    "Contrat_Maintenance": "Contrat de maintenance", "Contrat_Fournisseur": "Contrat de fournisseur",
    "Contrat_Travail": "Contrat de travail", "Annexe_Comptable": "Annexe comptable",
    "Budget_Previsionnel": "Budget prévisionnel", "Etat_Depenses": "État des dépenses", "Grand_Livre": "Grand livre",
    "Appel_Fonds": "Appel de fonds", "Fonds_Travaux": "Fonds de travaux", "Impayes": "Impayés",
    "Releve_Bancaire": "Relevé bancaire", "Facture": "Facture", "Avoir": "Avoir",
    "Note_Honoraires": "Note d'honoraires", "Devis": "Devis", "Dossier_Travaux": "Dossier de travaux",
    "Dossier_ITE_Travaux": "Dossier de travaux d'isolation", "Marche_Travaux": "Marché de travaux",
    "Ordre_Service": "Ordre de service", "Situation_Travaux": "Situation de travaux",
    "Reception_Travaux": "Réception de travaux", "Reserve_Travaux": "Réserve à lever",
    "DOE_Travaux": "Dossier des ouvrages exécutés", "Photo_Incident": "Photo d'incident",
    "Declaration_Assurance": "Déclaration d'assurance", "Expertise": "Expertise",
    "Dossier_Sinistre": "Dossier de sinistre", "Contentieux_Nominatif": "Contentieux nominatif",
    "Dossier_Contentieux": "Dossier de contentieux", "Mise_En_Demeure": "Mise en demeure",
    "Recouvrement": "Recouvrement", "Communication": "Communication", "Courrier": "Courrier",
    "Email": "Courriel", "LRAR": "Lettre recommandée", "Accuse_Reception": "Accusé de réception",
    "Preuve_Envoi": "Preuve d'envoi", "Reponse_Syndic": "Réponse du syndic", "Piece_Sensible": "Pièce sensible",
    "AG": "Assemblée générale", "FACTURE_COMPTE": "Facture ou compte", "TRAVAUX": "Travaux",
    "CONTRAT_ASSURANCE_SYNDIC": "Contrat, assurance ou syndic", "COURRIER_REPONSE": "Courrier ou réponse",
    "CONTENTIEUX_INCIDENT": "Contentieux ou incident", "AUTRE_PREUVE": "Autre preuve",
}

GENRES: dict[str, tuple[str, str, str]] = {
    "document": ("Document", "document", "documents"),
    "message": ("Message", "message", "messages"),
    "autre": ("Pièce", "pièce d'un autre genre", "pièces d'un autre genre"),
}

COLONNES: dict[str, str] = {
    "nom": "Nom",
    "date": "Daté du",
    "entree": "Entré le",
    "recu": "Reçu le",
    "de": "De",
    "cite": "Cité par",
}

SENS: dict[str, str] = {
    "texte:croissant": "de A à Z",
    "texte:decroissant": "de Z à A",
    "date:croissant": "du plus ancien au plus récent",
    "date:decroissant": "du plus récent au plus ancien",
}

NON_RECONNU = "non reconnu"
NON_ETABLI = "non établi"


def libelle(sorte: str, code: object) -> str:
    texte = str(code or "").strip()
    if sorte == "famille":
        return "Non classés" if texte == NON_CLASSES else FAMILLES.get(texte, "Famille non reconnue")
    if sorte == "exercice":
        return "Sans date lue" if texte == SANS_DATE else texte
    if sorte == "type":
        return TYPES.get(texte, "")
    if sorte == "genre":
        return GENRES.get(texte, GENRES["autre"])[0]
    if sorte == "colonne":
        return COLONNES.get(texte, "Colonne " + NON_RECONNU)
    if sorte == "sens":
        return SENS.get(texte, "")
    raise ValueError("sorte de libelle inconnue: %r" % sorte)


def compte_de_dossier(genres: dict[str, int], avec_sous_dossiers: bool) -> str:
    bouts = []
    for genre in [g for g in GENRES if genres.get(g)] + [g for g in genres if genres[g] and g not in GENRES]:
        _mot, un, plusieurs = GENRES.get(genre, GENRES["autre"])
        nombre = genres[genre]
        bouts.append("%s %s" % (format(nombre, ",").replace(",", " "), un if nombre == 1 else plusieurs))
    if not bouts:
        return "vide"
    texte = bouts[0] if len(bouts) == 1 else ", ".join(bouts[:-1]) + " et " + bouts[-1]
    return texte + (" en tout" if avec_sous_dossiers else "")
