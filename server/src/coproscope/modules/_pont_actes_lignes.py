from __future__ import annotations

from typing import Any, Iterable

from . import _decompte_voix as voix
from .ancres.libelle import REPLI_CONVOCATION, ag_id_libelle
from ._actes_schema import (
    acte_id_resolution,
    lien_id,
    montant_texte,
)
from ._actes_seuils_normes import norme_arretee
from ._montants import MontantIllisible
from ._actes_vocabulaire import (
    FORCE_AFFIRME,
    FORCE_PIECE,
    KIND_ACTE,
    KIND_DEVIS_CITE,
    KIND_DOCUMENT,
    NATURE_RESOLUTION_AG,
    ORIGINE_EXTRAIT,
    PORTEE_ENGAGEMENT_DEPENSE,
    PORTEE_ORDINAIRE,
    PORTEE_SEUIL,
    PROV_CALCUL,
    PROV_SYNDIC,
    REL_AVIS_CS,
    REL_DEVIS_RETENU,
    RESULTAT_ADOPTEE,
    SOURCE_ABSENTE,
    SOURCE_CORPS,
    SOURCE_ILLISIBLE,
    SOURCE_ORDRE_DU_JOUR,
)
from ._pont_actes_source import (
    _lu,
    Candidat,
    etat_du_candidat,
    exercice_de,
    exercice_vise,
    issue_acte,
    majorite_lue,
)

ATTR_EXERCICE_VISE = "exercice_vise"
ATTR_DISCORDANCE = "discordance_intitule_corps"
ATTR_PASSERELLE = "passerelle_25_1_utilisee"
ATTR_ASSIETTE = "assiette_du_decompte"
ATTR_PART_VOIX = "part_des_voix_pour"
ATTR_CONSTAT_DENOMINATEUR = "denominateur_imprime_divergent"
ATTR_ANALYSE_OFFRES = "analyse_offres_affirmee"
ATTR_PASSERELLE_CITEE = "passerelle_25_1_citee"
ATTR_PORTEE_MOTIF = "portee_non_reconnue_motif"
ATTR_NORME_SEUIL = "norme_seuil_arretee"
ATTR_NORME_SEUIL_MOTIF = "norme_seuil_non_attribuee_motif"

MOTIF_AUCUNE_REGLE = (
    "aucune des onze regles de typage ne s'est declenchee sur le corps de "
    "cette resolution: le type n'est pas rejete, il n'est pas determine"
)

VOIX_VERSEES: tuple[tuple[str, str], ...] = (
    ("voix_pour", "voix_pour"),
    ("voix_contre", "voix_contre"),
    ("voix_abstention", "voix_abstention"),
    ("base_voix", "denominateur_imprime"),
    ("voix_relevees", "voix_relevees_brutes"),
)


def _entier(valeur: str) -> int | None:
    texte = (valeur or "").strip()
    if not texte.isdigit():
        return None
    return int(texte)


def acte_id_du_candidat(candidat: Candidat) -> str:
    ligne = candidat.ligne
    return acte_id_resolution(
        candidat.date_ag,
        ligne.get("numero", ""),
        sous_numero=ligne.get("sous_numero", ""),
        doc_id=ligne.get("doc_id", ""),
    )


def _ag_id(candidat: Candidat) -> str:
    ligne = candidat.ligne
    if candidat.source == "DEVIS_CITE":
        return ag_id_libelle(
            candidat.date_ag, repli=REPLI_CONVOCATION, convocation_id=ligne.get("convocation_id", "")
        )
    return ligne.get("ag_id", "")


PREFIXE_ANCRE_DE_RANG = "segment "


def ancre_lisible(ancre: str) -> str:
    return "" if ancre.startswith(PREFIXE_ANCRE_DE_RANG) else ancre


def _ancre(candidat: Candidat) -> str:
    ligne = candidat.ligne
    if candidat.source == "DEVIS_CITE":
        numero = ligne.get("numero", "")
        sous = ligne.get("sous_numero", "")
        return f"sous-point {numero}-{sous}" if sous else f"point {numero}"
    return f"{PREFIXE_ANCRE_DE_RANG}{ligne.get('position', '')}"


def _montant_et_source(candidat: Candidat) -> tuple[str, str]:
    ligne = candidat.ligne
    if candidat.source == "DEVIS_CITE":
        montant, illisible = _lu(ligne.get("montant_ttc", ""))
        if montant:
            return montant, SOURCE_ORDRE_DU_JOUR
        return "", SOURCE_ILLISIBLE if illisible else SOURCE_ABSENTE
    montant, illisible_corps = _lu(ligne.get("montant_seuil", ""))
    if montant:
        return montant, SOURCE_CORPS
    intitule, illisible_intitule = _lu(ligne.get("montant_intitule", ""))
    if intitule:
        return intitule, SOURCE_ORDRE_DU_JOUR
    if illisible_corps or illisible_intitule:
        return "", SOURCE_ILLISIBLE
    return "", SOURCE_ABSENTE


def ligne_acte(candidat: Candidat) -> dict[str, str]:
    ligne = candidat.ligne
    montant, montant_source = _montant_et_source(candidat)
    entreprise = ligne.get("entreprise", "")
    issue_brute = (
        "PROJET" if candidat.source == "DEVIS_CITE" else ligne.get("resultat", "")
    )
    return {
        "acte_id": acte_id_du_candidat(candidat),
        "nature": NATURE_RESOLUTION_AG,
        "etat": etat_du_candidat(candidat),
        "portee": candidat.portee,
        "date_effet": candidat.date_ag,
        "exercice": exercice_de(candidat.date_ag),
        "ag_id": _ag_id(candidat),
        "numero": ligne.get("numero", ""),
        "sous_numero": ligne.get("sous_numero", ""),
        "objet": ligne.get("objet", ""),
        "montant_autorise": montant,
        "entreprise": entreprise,
        "montant_source": montant_source,
        "entreprise_source": SOURCE_ORDRE_DU_JOUR if entreprise else SOURCE_ABSENTE,
        "valide_du": ligne.get("valide_du", ""),
        "valide_au": ligne.get("valide_au", ""),
        "majorite_annoncee": majorite_lue(ligne.get("majorite_annoncee", "")),
        "majorite_requise": "",
        "majorite_appliquee": ligne.get("majorite_appliquee", ""),
        "resultat": issue_acte(issue_brute),
        "resolution_id": ligne.get("resolution_id", "")
        or ligne.get("devis_cite_id", ""),
        "page": ligne.get("page", ""),
        "ancre": _ancre(candidat),
        "confiance": (
            "moyenne" if candidat.source == "DEVIS_CITE"
            else ligne.get("confiance", "moyenne")
        ),
        "doc_id": ligne.get("doc_id", ""),
        "origine": ORIGINE_EXTRAIT,
    }


def _attribut(
    acte: dict[str, str], nom: str, valeur: str, provenance: str
) -> dict[str, str]:
    return {
        "attribut_id": f"{acte['acte_id']}|{nom}",
        "acte_id": acte["acte_id"],
        "nom": nom,
        "valeur": valeur,
        "provenance": provenance,
        "page": acte.get("page", ""),
        "ancre": acte.get("ancre", ""),
        "doc_id": acte.get("doc_id", ""),
        "origine": ORIGINE_EXTRAIT,
    }


def _decompte(candidat: Candidat) -> voix.Verdict | None:
    ligne = candidat.ligne
    if candidat.source == "DEVIS_CITE":
        return None
    pour = _entier(ligne.get("voix_pour", ""))
    if pour is None:
        return None
    return voix.decompte_resolution(
        ligne.get("majorite_appliquee", "") or ligne.get("majorite_annoncee", ""),
        voix_pour=pour,
        voix_contre=_entier(ligne.get("voix_contre", "")),
        voix_abstention=_entier(ligne.get("voix_abstention", "")),
        denominateur_ecrit=_entier(ligne.get("base_voix", "")),
    )


def lignes_attributs(candidat: Candidat, acte: dict[str, str]) -> list[dict[str, str]]:
    ligne = candidat.ligne
    attributs: list[dict[str, str]] = []

    if candidat.portee == PORTEE_ORDINAIRE:
        attributs.append(
            _attribut(
                acte,
                ATTR_PORTEE_MOTIF,
                " ; ".join(candidat.portee_indices) or MOTIF_AUCUNE_REGLE,
                PROV_CALCUL,
            )
        )

    if candidat.portee == PORTEE_SEUIL:
        norme, motif = norme_arretee(ligne.get("qualifications", ""))
        attributs.append(
            _attribut(acte, ATTR_NORME_SEUIL, norme.relation, PROV_CALCUL)
        )
        if motif:
            attributs.append(
                _attribut(acte, ATTR_NORME_SEUIL_MOTIF, motif, PROV_CALCUL)
            )

    vise = exercice_vise(candidat.segment)
    if vise and vise != acte["exercice"]:
        attributs.append(_attribut(acte, ATTR_EXERCICE_VISE, vise, PROV_SYNDIC))

    if candidat.source == "DEVIS_CITE":
        if ligne.get("cle_repartition"):
            attributs.append(
                _attribut(acte, "cle_repartition", ligne["cle_repartition"], PROV_SYNDIC)
            )
        if ligne.get("montant_intitule") and ligne.get("discordance_intitule_corps"):
            attributs.append(
                _attribut(
                    acte, ATTR_DISCORDANCE,
                    ligne["discordance_intitule_corps"], PROV_SYNDIC,
                )
            )
        if (ligne.get("analyse_offres_affirmee") or "").lower() == "oui":
            attributs.append(
                _attribut(acte, ATTR_ANALYSE_OFFRES, "oui", PROV_SYNDIC)
            )
        return attributs

    if ligne.get("divergences"):
        attributs.append(
            _attribut(acte, ATTR_DISCORDANCE, ligne["divergences"], PROV_SYNDIC)
        )
    for colonne, nom in VOIX_VERSEES:
        valeur = (ligne.get(colonne) or "").strip()
        if valeur:
            attributs.append(_attribut(acte, nom, valeur, PROV_SYNDIC))

    if (ligne.get("passerelle_citee") or "").lower() == "oui":
        attributs.append(_attribut(acte, ATTR_PASSERELLE_CITEE, "oui", PROV_SYNDIC))
    if (ligne.get("passerelle_utilisee") or "").lower() == "oui":
        attributs.append(_attribut(acte, ATTR_PASSERELLE, "oui", PROV_SYNDIC))

    verdict = _decompte(candidat)
    if verdict is None:
        return attributs
    if verdict.assiette:
        attributs.append(
            _attribut(acte, ATTR_ASSIETTE, verdict.assiette, PROV_CALCUL)
        )
    if verdict.affichable:
        attributs.append(
            _attribut(acte, ATTR_PART_VOIX, f"{verdict.pourcentage:.2f}", PROV_CALCUL)
        )
    for constat in verdict.constats:
        attributs.append(
            _attribut(acte, ATTR_CONSTAT_DENOMINATEUR, constat, PROV_CALCUL)
        )
    return attributs


def collisions(actes: Iterable[dict[str, str]]) -> dict[str, list[str]]:
    par_id: dict[str, list[str]] = {}
    for acte in actes:
        docs = par_id.setdefault(acte["acte_id"], [])
        if acte["doc_id"] not in docs:
            docs.append(acte["doc_id"])
    return {cle: docs for cle, docs in par_id.items() if len(docs) > 1}
