from __future__ import annotations

import re
from decimal import Decimal

from ._comptes_extraction_lexique import (
    detecter_separateur_decimal,
    est_compte,
    est_date,
    est_taux_plausible,
    identite_taxe_tient,
    lire_montant,
    marqueur_de,
    taxe_incluse,
)
from ._comptes_extraction_mise_en_page import (
    _MOT_TOTAL,
    _PARTS,
    _TOTAL_COURANTES,
    _TOTAL_GENERAL,
    _TOTAL_TRAVAUX,
    _COMPTE_ET_LIBELLE,
    _CODE_SEUL,
    _colonnes_annoncees,
    _compacte,
    _est_bruit,
    _est_reference,
    _exercice,
    _libelle_de_total,
    _marqueur_de_ligne,
)
from ._comptes_extraction_modele import (
    CLE,
    COLONNES_NON_LIABLES,
    COMPTE,
    CONVENTION_INCONNUE,
    COURANTES,
    DETAILLE,
    GENERAL,
    HT_TAXE_AJOUTEE,
    SEPARATEUR_INDECIDABLE,
    SOUS_POSTE,
    SYNTHESE,
    TAXE_DISCORDANTE,
    TOTAL_ABSENT,
    TOTAL_GENERAL_ABSENT,
    TOTAL_LIGNE,
    TRAVAUX,
    TTC_TAXE_INCLUSE,
    ConstatExtraction,
    EtatDepenses,
    LigneEtat,
    ProfilTableau,
    TotalEtat,
)


class _Enregistrement:

    def __init__(self) -> None:
        self.date = ""
        self.reference = ""
        self.libelle_mots: list[str] = []
        self.nombres: list[str] = []

    def vide(self) -> bool:
        return not self.nombres and not self.libelle_mots and not self.date


def _granularite(lignes: list[LigneEtat]) -> str:
    if not lignes:
        return SYNTHESE
    datees = sum(1 for ligne in lignes if ligne.date)
    return DETAILLE if datees * 2 > len(lignes) else SYNTHESE


def _lier(
    bruts: list[str],
    separateur: str,
) -> tuple[Decimal | None, Decimal | None, Decimal | None, Decimal | None, bool]:
    valeurs = [lire_montant(brut, separateur) for brut in bruts]
    valeurs = [valeur for valeur in valeurs if valeur is not None]
    if not valeurs:
        return None, None, None, None, True
    montant = valeurs[0]
    if len(valeurs) == 1:
        return montant, None, None, None, True

    taux_candidat = valeurs[-2]
    taxe_candidate = valeurs[-1]
    if len(valeurs) >= 3 and est_taux_plausible(taux_candidat):
        for incluse in (True, False):
            if identite_taxe_tient(montant, taux_candidat, taxe_candidate, incluse=incluse):
                locatives = valeurs[1] if len(valeurs) == 4 else None
                if len(valeurs) > 4:
                    return montant, None, taux_candidat, taxe_candidate, False
                return montant, locatives, taux_candidat, taxe_candidate, True
        if len(valeurs) <= 4:
            locatives = valeurs[1] if len(valeurs) == 4 else None
            return montant, locatives, taux_candidat, taxe_candidate, True

    if len(valeurs) == 2:
        return montant, valeurs[1], None, None, True
    if len(valeurs) == 3:
        return montant, valeurs[1], None, valeurs[2], True
    return montant, None, None, None, False


def _portee_du_total(libelle: str, dans_cle: bool, apres_compte: bool) -> str:
    compact = _compacte(libelle)
    if _TOTAL_GENERAL in compact:
        return GENERAL
    if _TOTAL_COURANTES in compact:
        return COURANTES
    if _TOTAL_TRAVAUX in compact:
        return TRAVAUX
    if "***" in libelle or _PARTS.search(libelle):
        return CLE
    if libelle.strip().startswith("---"):
        return COMPTE
    if apres_compte:
        return SOUS_POSTE
    return CLE if dans_cle else COMPTE


def lire_etat_depenses(texte: str) -> EtatDepenses:
    lignes = texte.splitlines()
    separateur = detecter_separateur_decimal(lignes)
    constats: list[ConstatExtraction] = []
    if separateur is None:
        constats.append(
            ConstatExtraction(
                code=SEPARATEUR_INDECIDABLE,
                message=(
                    "Le separateur decimal du document n'a pas pu etre etabli. "
                    "Aucun montant n'est lu: une lecture au hasard vaudrait un "
                    "facteur mille sans signe visible."
                ),
            )
        )
        return EtatDepenses(constats=tuple(constats))

    debut, fin = _exercice(lignes)
    etat = _Lecteur(lignes, separateur).lire()
    profil = ProfilTableau(
        separateur_decimal=separateur,
        colonnes=_colonnes_annoncees(lignes),
        convention_montant=etat.convention,
        granularite=_granularite(etat.lignes_lues),
        reference_piece_presente=etat.references_vues,
        emplacement_total_general=(
            TOTAL_LIGNE if any(item.portee == GENERAL for item in etat.totaux) else TOTAL_ABSENT
        ),
        colonne_charges_locatives=any(ligne.charges_locatives is not None for ligne in etat.lignes_lues),
        colonne_taux=any(ligne.taux_taxe is not None for ligne in etat.lignes_lues),
        marqueurs_de_cle_observes=tuple(sorted(etat.marqueurs)),
    )
    constats.extend(etat.constats)
    if profil.emplacement_total_general == TOTAL_ABSENT:
        constats.append(
            ConstatExtraction(
                code=TOTAL_GENERAL_ABSENT,
                message=(
                    "Le document ne porte pas de total general imprime. Les "
                    "totaux disponibles sont ceux des portees plus fines."
                ),
            )
        )
    return EtatDepenses(
        exercice_debut=debut,
        exercice_fin=fin,
        profil=profil,
        lignes=tuple(etat.lignes_lues),
        totaux=tuple(etat.totaux),
        constats=tuple(constats),
    )


class _Lecteur:

    def __init__(self, lignes: list[str], separateur: str) -> None:
        self.lignes = lignes
        self.separateur = separateur
        self.lignes_lues: list[LigneEtat] = []
        self.totaux: list[TotalEtat] = []
        self.constats: list[ConstatExtraction] = []
        self.marqueurs: set[str] = set()
        self.dates_vues = False
        self.references_vues = False
        self.convention = CONVENTION_INCONNUE
        self.cle = ""
        self.compte = ""
        self.compte_libelle = ""
        self.sous_poste = ""
        self.attend_cle = True
        self.code_en_attente = ""
        self.total_en_cours: tuple[str, str] | None = None
        self.debut_du_bloc = 0
        self.enregistrement = _Enregistrement()


    def lire(self) -> "_Lecteur":
        for brut in self.lignes:
            self._consommer(brut)
        self._fermer()
        return self


    def _consommer(self, brut: str) -> None:
        nu = brut.strip()
        if _est_bruit(brut):
            return
        if lire_montant(nu, self.separateur) is not None:
            self.enregistrement.nombres.append(nu)
            marqueur = marqueur_de(nu)
            if marqueur:
                self.marqueurs.add(marqueur)
            return
        if self.enregistrement.nombres:
            self._fermer()
        if _MOT_TOTAL.search(nu):
            self._ouvrir_total(nu)
            return
        trouve = _COMPTE_ET_LIBELLE.match(brut)
        if trouve and est_compte(trouve.group(1)):
            self._nouveau_compte(trouve.group(1), trouve.group(2).strip())
            return
        code = _CODE_SEUL.match(nu)
        if code is not None:
            self.code_en_attente = code.group(1)
            return
        if self.code_en_attente:
            self._nouveau_code(self.code_en_attente, nu)
            self.code_en_attente = ""
            return
        if est_date(nu):
            self._fermer()
            self.enregistrement.date = nu
            self.dates_vues = True
            return
        if self.enregistrement.date and not self.enregistrement.reference and _est_reference(nu):
            self.enregistrement.reference = nu
            self.references_vues = True
            return
        if nu.startswith("-") and not self.enregistrement.libelle_mots:
            self._fermer()
            self.enregistrement.libelle_mots.append(nu.lstrip("- ").strip())
            return
        self.enregistrement.libelle_mots.append(nu)

    def _ouvrir_total(self, libelle: str) -> None:
        self._fermer()
        portee = _portee_du_total(libelle, bool(self.cle), bool(self.compte))
        self.total_en_cours = (portee, libelle)
        self.enregistrement = _Enregistrement()

    def _nouveau_compte(self, numero: str, libelle: str) -> None:
        self._fermer()
        self.compte = numero
        self.compte_libelle = libelle
        self.sous_poste = ""
        self.attend_cle = False
        self.code_en_attente = ""

    def _nouveau_code(self, code: str, libelle: str) -> None:
        self._fermer()
        if self.attend_cle or not self.compte:
            self.cle = f"{code} {libelle}".strip()
            self.compte = ""
            self.compte_libelle = ""
            self.sous_poste = ""
            self.attend_cle = False
        else:
            self.sous_poste = f"{code} {libelle}".strip()

    def _fermer(self) -> None:
        enregistrement = self.enregistrement
        self.enregistrement = _Enregistrement()
        if self.total_en_cours is not None:
            portee, libelle = self.total_en_cours
            self.total_en_cours = None
            if enregistrement.nombres:
                self._ajouter_total(portee, libelle, enregistrement.nombres)
            if portee == CLE:
                self.attend_cle = True
                self.compte = ""
            if portee in {COURANTES, TRAVAUX}:
                self.debut_du_bloc = len(self.lignes_lues)
            return
        if enregistrement.vide() or not enregistrement.nombres:
            return
        montant, locatives, taux, taxe, sure = _lier(enregistrement.nombres, self.separateur)
        libelle = " ".join(enregistrement.libelle_mots).strip()
        reference = enregistrement.reference
        if not sure:
            self.constats.append(
                ConstatExtraction(
                    code=COLONNES_NON_LIABLES,
                    message=(
                        "Les nombres de cette ligne ne se lient a aucune "
                        "combinaison de colonnes prouvable. Seul le montant a "
                        "repartir est retenu."
                    ),
                    reference_piece=reference,
                    compte=self.compte,
                    valeur_document=" ".join(enregistrement.nombres),
                )
            )
        self._noter_convention(montant, taux, taxe, reference)
        self.lignes_lues.append(
            LigneEtat(
                cle_repartition=self.cle,
                compte=self.compte,
                compte_libelle=self.compte_libelle,
                sous_poste=self.sous_poste,
                date=enregistrement.date,
                reference_piece=reference,
                libelle=libelle,
                montant_a_repartir=montant,
                charges_locatives=locatives,
                taux_taxe=taux,
                montant_taxe=taxe,
                marqueur_cle=_marqueur_de_ligne(enregistrement.nombres),
            )
        )

    def _noter_convention(
        self,
        montant: Decimal | None,
        taux: Decimal | None,
        taxe: Decimal | None,
        reference: str,
    ) -> None:
        if montant is None or taux is None or taxe is None or taux <= 0:
            return
        if identite_taxe_tient(montant, taux, taxe, incluse=True):
            if self.convention == CONVENTION_INCONNUE:
                self.convention = TTC_TAXE_INCLUSE
            return
        if identite_taxe_tient(montant, taux, taxe, incluse=False):
            if self.convention == CONVENTION_INCONNUE:
                self.convention = HT_TAXE_AJOUTEE
            return
        attendue = taxe_incluse(montant, taux)
        self.constats.append(
            ConstatExtraction(
                code=TAXE_DISCORDANTE,
                message=(
                    "La taxe portee par la ligne ne retombe pas sur le taux "
                    "affiche. Les deux valeurs sont conservees; seul le syndic "
                    "peut dire s'il s'agit d'un parametrage de compte ou d'une "
                    "erreur d'imputation."
                ),
                reference_piece=reference,
                compte=self.compte,
                valeur_document=str(taxe),
                valeur_calculee=str(attendue),
            )
        )

    def _ajouter_total(self, portee: str, libelle: str, bruts: list[str]) -> None:
        valeurs = [lire_montant(brut, self.separateur) for brut in bruts]
        valeurs = [valeur for valeur in valeurs if valeur is not None]
        parts = ""
        trouve = _PARTS.search(libelle)
        if trouve is not None:
            parts = trouve.group(1).strip()
        montant = valeurs[0] if valeurs else None
        locatives: Decimal | None = None
        taxe: Decimal | None = None
        if len(valeurs) == 2:
            if self._second_nombre_est_locatif(portee, valeurs[1]):
                locatives = valeurs[1]
            else:
                taxe = valeurs[1]
        elif len(valeurs) >= 3:
            locatives = valeurs[1]
            taxe = valeurs[2]
        self.totaux.append(
            TotalEtat(
                portee=portee,
                libelle=_libelle_de_total(libelle),
                montant_a_repartir=montant,
                charges_locatives=locatives,
                montant_taxe=taxe,
                parts=parts,
            )
        )

    def _second_nombre_est_locatif(self, portee: str, valeur: Decimal) -> bool:
        if portee in {COURANTES, TRAVAUX}:
            lignes = self.lignes_lues[self.debut_du_bloc :]
        elif portee == GENERAL:
            lignes = self.lignes_lues
        else:
            lignes = self.lignes_lues[-40:]
        somme_locatives = sum(
            (ligne.charges_locatives or Decimal("0")) for ligne in lignes
        )
        somme_taxe = sum((ligne.montant_taxe or Decimal("0")) for ligne in lignes)
        ecart_locatif = abs(somme_locatives - valeur)
        ecart_taxe = abs(somme_taxe - valeur)
        if ecart_locatif != ecart_taxe:
            return ecart_locatif < ecart_taxe
        return any(ligne.charges_locatives is not None for ligne in lignes)


__all__ = ["lire_etat_depenses"]
