from __future__ import annotations

from typing import Any, Iterable

from . import _resolutions_registre
from ._actes_schema import lien_id
from ._actes_seuils_normes import (
    NORME_NON_ATTRIBUEE,
    NormeSeuil,
    norme_arretee,
)
from ._actes_vocabulaire import (
    FORCE_AFFIRME,
    FORCE_PIECE,
    KIND_ACTE,
    KIND_DEVIS_CITE,
    KIND_DOCUMENT,
    ORIGINE_EXTRAIT,
    PORTEE_ENGAGEMENT_DEPENSE,
    PORTEE_SEUIL,
    PROV_CALCUL,
    PROV_SYNDIC,
    REL_AVIS_CS,
    REL_DEVIS_RETENU,
    RESULTAT_ADOPTEE,
)
from ._pont_actes_source import Candidat, _lu


MOTIF_NORME_ABSENTE = (
    "la norme arretee par cette deliberation n'a pas ete recherchee: le lien "
    "est rattache sans dire quelle obligation le montant declenche"
)


def _lien(
    acte: dict[str, str],
    relation: str,
    target_kind: str,
    target_id: str,
    provenance: str,
    force: str,
    motif: str,
    *,
    libelle_cible: str = "",
    montant_impute: str = "",
    doute: str = "",
) -> dict[str, str]:
    return {
        "lien_id": lien_id(
            KIND_ACTE, acte["acte_id"], relation, target_kind, target_id, provenance
        ),
        "source_kind": KIND_ACTE,
        "source_id": acte["acte_id"],
        "relation": relation,
        "target_kind": target_kind,
        "target_id": target_id,
        "provenance": provenance,
        "force_probatoire": force,
        "motif": motif,
        "doute": doute,
        "montant_impute": montant_impute,
        "libelle_cible": libelle_cible,
        "echeance": "",
        "constate_le": acte.get("date_effet", ""),
        "auteur": "",
        "page": acte.get("page", ""),
        "ancre": acte.get("ancre", ""),
        "doc_id": acte.get("doc_id", ""),
        "origine": ORIGINE_EXTRAIT,
    }


def liens_du_devis(candidat: Candidat, acte: dict[str, str]) -> list[dict[str, str]]:
    ligne = candidat.ligne
    liens: list[dict[str, str]] = []
    entreprise = ligne.get("entreprise", "")
    montant, _ = _lu(ligne.get("montant_ttc", ""))
    cible = ligne.get("devis_cite_id", "")
    if cible:
        libelle = " , ".join(x for x in (entreprise, f"{montant} EUR" if montant else "") if x)
        liens.append(
            _lien(
                acte,
                REL_DEVIS_RETENU,
                KIND_DEVIS_CITE,
                cible,
                PROV_SYNDIC,
                FORCE_AFFIRME,
                (
                    f"La convocation de l'assemblee du {acte['date_effet']} cite "
                    f"ce devis au point {ligne.get('numero', '')}"
                    + (f"-{ligne['sous_numero']}" if ligne.get("sous_numero") else "")
                    + (
                        f" pour {montant} EUR, sans joindre la piece."
                        if montant
                        else " sans en chiffrer le montant."
                    )
                ),
                libelle_cible=libelle,
                montant_impute=montant,
                doute=(
                    "devis cite et chiffre par la convocation, aucune piece jointe"
                    if montant
                    else "montant du devis non lu dans la convocation"
                ),
            )
        )
    if (ligne.get("avis_cs_affirme") or "").lower() == "oui":
        liens.append(
            _lien(
                acte,
                REL_AVIS_CS,
                KIND_DOCUMENT,
                "",
                PROV_SYNDIC,
                FORCE_AFFIRME,
                (
                    "La convocation affirme que le conseil syndical a ete "
                    "consulte sur ce projet. Aucune piece n'est jointe a "
                    "l'appui, et aucun document du dossier n'a ete rattache a "
                    "cette affirmation."
                ),
                doute="avis affirme par le syndic, piece non localisee",
            )
        )
    return liens


def normes_seuil(
    candidats: Iterable[Candidat], actes: Iterable[dict[str, str]]
) -> dict[str, tuple[NormeSeuil, str]]:
    normes: dict[str, tuple[NormeSeuil, str]] = {}
    for candidat, acte in zip(candidats, actes, strict=True):
        if acte.get("portee") != PORTEE_SEUIL:
            continue
        normes[acte["acte_id"]] = norme_arretee(
            candidat.ligne.get("qualifications", "")
        )
    return normes


def liens_seuil(
    actes: Iterable[dict[str, str]],
    etats_par_date: dict[str, list[dict[str, Any]]],
    normes_par_acte: dict[str, tuple[NormeSeuil, str]],
) -> list[dict[str, str]]:
    liste = list(actes)
    seuils = [
        a for a in liste
        if a["portee"] == PORTEE_SEUIL
        and a["resultat"] == RESULTAT_ADOPTEE
        and a["valide_du"]
    ]
    liens: list[dict[str, str]] = []
    for acte in liste:
        if acte["portee"] != PORTEE_ENGAGEMENT_DEPENSE or not acte["date_effet"]:
            continue
        date = acte["date_effet"]
        applicables = [
            s for s in seuils
            if s["valide_du"] <= date and (not s["valide_au"] or date <= s["valide_au"])
        ]
        if not applicables:
            continue
        etats = etats_par_date.get(date, [])
        doutes = [
            e["seuil"] for e in etats
            if e.get("reprise_seuil_anterieur") or e.get("seuils_concurrents")
        ]
        for seuil in sorted(applicables, key=lambda s: s["valide_du"]):
            norme, motif_norme = normes_par_acte.get(
                seuil["acte_id"], (NORME_NON_ATTRIBUEE, MOTIF_NORME_ABSENTE)
            )
            liens.append(
                _lien(
                    acte,
                    norme.relation,
                    KIND_ACTE,
                    seuil["acte_id"],
                    PROV_CALCUL,
                    FORCE_PIECE,
                    (
                        f"Article 21 alinea 2: {norme.phrase}. Ce montant a "
                        f"ete arrete le {seuil['date_effet']}"
                        + (
                            f" a {seuil['montant_autorise']} EUR"
                            if seuil["montant_autorise"]
                            else " sans montant lisible"
                        )
                        + (
                            f", pour une validite s'arretant le {seuil['valide_au']}."
                            if seuil["valide_au"]
                            else ", sans terme enonce."
                        )
                    ),
                    libelle_cible=(
                        f"{norme.libelle} du {seuil['date_effet']}, "
                        f"resolution {seuil['numero']}"
                    ),
                    doute=" ; ".join(
                        x for x in (
                            motif_norme,
                            (
                                "plusieurs seuils adoptes sont actifs a cette date: "
                                + ", ".join(doutes)
                                if doutes
                                else ""
                            ),
                        ) if x
                    ),
                )
            )
    return liens
