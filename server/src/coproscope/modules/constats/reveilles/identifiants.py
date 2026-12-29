from __future__ import annotations

from typing import Any

from ....core._controles_identifiants_tables import REFERENCES_DATEES
from ....core.controles_identifiants import Statut, controle_siren_ou_siret
from ..forme import (
    A_REGARDER, PAS_ENCORE_LUE, REFERENCE_DATEE, REGLE_DU_PRODUIT, Appui, Constat, Entree, Fondement, Occurrence, Phrase,
    Sujet,
)
from ..lecteurs._fichiers import FACTURES, tous_les_fichiers
from ..matiere import Besoin, inapplicable, juger
from ..registre import Controle

CLE, CLE_AUTRES = "identifiants.cles", "identifiants.tva_et_iban"
NUMERO, TVA, IBAN = "numero_d_entreprise", "numero_de_tva_francais", "iban"


def _fondement(source: str) -> Fondement:
    reference = REFERENCES_DATEES.get(source)
    if reference is None or not reference.adresse:
        return Fondement(REGLE_DU_PRODUIT)
    return Fondement(REFERENCE_DATEE, source)


SOURCES_DES_CLES = ("insee.siren_definition", "insee.cle_luhn", "stdnum.siret_la_poste", "coproscope.numero_nul")
FONDEMENTS = tuple(dict.fromkeys(_fondement(s) for s in SOURCES_DES_CLES))
FONDEMENTS_AUTRES = tuple(_fondement(s) for s in ("ue.tva_structure", "swift.registre_iban_r94"))


def _numero(ligne: dict[str, str]):
    resultat = controle_siren_ou_siret(ligne.get("siren_siret") or "")
    return None if resultat.motif == "valeur_absente" else resultat


def _sujet(ligne: dict[str, str], annee: str) -> Sujet:
    piece = (ligne.get("doc_id") or "").strip()
    return Sujet("piece", piece) if piece else Sujet("controle", annee)


def _a_signaler(fichiers: dict[str, list[dict[str, str]] | None]) -> dict[Sujet, dict[str, Any]]:
    groupes: dict[Sujet, dict[str, Any]] = {}
    for annee, lignes in fichiers.items():
        for ligne in lignes or ():
            resultat = _numero(ligne)
            if resultat is None or resultat.statut is Statut.CONFORME:
                continue
            decisif = resultat.decisif
            vu = groupes.setdefault(_sujet(ligne, annee), {"exercices": set(), "ecarts": {}})
            vu["exercices"].add(annee)
            vu["ecarts"][(decisif.motif, decisif.details)] = decisif.source
    return groupes


def _constat(sujet: Sujet, vu: dict[str, Any]) -> Constat:
    occurrences = [
        Occurrence(Phrase.de(f"identifiants.{motif}", **dict(details))) for motif, details in vu["ecarts"]
    ]
    seule = occurrences[0] if len(occurrences) == 1 else None
    return Constat(
        CLE, sujet, A_REGARDER,
        seule.phrase if seule else Phrase.de("constats.plusieurs_lignes", nombre=len(occurrences)),
        tuple(_fondement(source) for source in vu["ecarts"].values()),
        exercices=tuple(vu["exercices"]),
        appuis=(Appui(sujet.identifiant),) if sujet.genre == "piece" else (),
        ne_prouve_pas=(Phrase.de("identifiants.numero_peut_etre_mal_lu"),),
        occurrences=() if seule else tuple(occurrences),
    )


def _annee_sans_ecart(annee: str | None, lignes: list[dict[str, str]] | None) -> list[Constat]:
    lus = sum(_numero(ligne) is not None for ligne in lignes or ())
    return juger(
        CLE, FONDEMENTS, annee, list,
        bloquants=(Besoin(FACTURES, lambda _: bool(lignes)),),
        pour_rien=(Besoin(NUMERO, lambda _: lus > 0),),
        reserves=(Phrase.de("identifiants.numeros_controles", controles=lus, sans_numero=len(lignes or ()) - lus),))


def _lire(instance: Any, exercice: str | None) -> list[Constat]:
    fichiers = tous_les_fichiers(instance, exercice, "invoice_evidence") or {exercice: None}
    groupes = _a_signaler(fichiers)
    signales = {annee for vu in groupes.values() for annee in vu["exercices"]}
    constats = [_constat(sujet, vu) for sujet, vu in groupes.items()]
    for annee, lignes in fichiers.items():
        if annee not in signales:
            constats += _annee_sans_ecart(annee, lignes)
    return constats


def _lire_les_autres(instance: Any, exercice: str | None) -> list[Constat]:
    manquantes = (Entree(TVA, PAS_ENCORE_LUE), Entree(IBAN, PAS_ENCORE_LUE))
    return [inapplicable(CLE_AUTRES, FONDEMENTS_AUTRES, None, manquantes)]


CONTROLES = (
    Controle(CLE, "B", ("piece",), (FACTURES, NUMERO), FONDEMENTS, _lire, (REFERENCES_DATEES,)),
    Controle(CLE_AUTRES, "B", ("piece",), (TVA, IBAN), FONDEMENTS_AUTRES, _lire_les_autres, (REFERENCES_DATEES,)),
)
