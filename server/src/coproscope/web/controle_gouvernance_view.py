from __future__ import annotations

from typing import Any

from ._controle_gouvernance_acces_piece import poser_les_chemins_du_lecteur, resumer_acces
from ._controle_gouvernance_accueil import habiller_pastilles, poser_signaux
from ._controle_gouvernance_panne import panne_instrument
from ..core.common import InstanceConfig
from ..modules import actes_autorisation as A
from . import _controle_gouvernance_constats as C
from ._controle_gouvernance_etat import (
    EXIGENCES_BACK,
    PRET,
    diagnostiquer,
)
from ..modules.ancres.lecteur import equivalents_des_actes
from ._controle_gouvernance_source import (
    CHAMPS_BARRE,
    CHAMP_PAR_CLE,
    CONCLUSIONS,
    NATURES,
    PORTEES,
    RESULTATS,
    STATUTS_BULLE,
    appliquer_filtres,
    construire_lignes,
    libelle_filtres,
)

from ._controle_gouvernance_limites import (
    _a_valider_seuil,
    _delegations,
    _hors_ecran,
    _limites,
    _seuils_en_vigueur,
)

ROUTE = "/controle-gouvernance"

COLONNES = (
    ("Décision", "cs-col-decision"),
    ("Montant", "cs-col-montant"),
    ("Ce qui la fonde", "cs-col-fonde"),
    ("Seuils franchis", "cs-col-declencheur"),
    ("Exécution", "cs-col-execution"),
    ("Ma conclusion", "cs-col-conclusion"),
)


def lire_etat_url(params: Any) -> dict[str, Any]:
    filtres: dict[str, str] = {}
    for cle, valeur in (params or {}).items():
        if cle.startswith("f_") and valeur and valeur != "toutes":
            court = cle[2:]
            if court in CHAMP_PAR_CLE:
                filtres[court] = str(valeur)
    attendu: int | None = None
    brut = str((params or {}).get("n") or "")
    if brut.isdigit():
        attendu = int(brut)
    return {
        "vue": "tableau" if str((params or {}).get("vue") or "") == "tableau" else "synthese",
        "filtres": filtres,
        "attendu": attendu,
        "constat": str((params or {}).get("constat") or ""),
        "ligne": str((params or {}).get("ligne") or ""),
    }


def _charger(instance: InstanceConfig) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    diagnostic = diagnostiquer(instance)
    if diagnostic["etat"] != PRET:
        return diagnostic, []
    matrice = A.matrice(instance)
    constats = A.constats(instance)
    traces = A.lire_table(instance, A.TABLE_TRACES)
    with equivalents_des_actes(instance) as equivalents:
        return diagnostic, construire_lignes(matrice, constats, traces, equivalents)


def build_controle_gouvernance_view(
    instance: InstanceConfig,
    year: int,
    params: Any = None,
    *,
    token: str = "",
) -> dict[str, Any]:
    etat = lire_etat_url(params)
    diagnostic, lignes = _charger(instance)
    filtres = etat["filtres"]
    visibles = appliquer_filtres(lignes, filtres)
    marquees = C.lignes_marquees(lignes, source=C.SOURCE_PIECES)
    marquees_outil = C.lignes_marquees(lignes, source=C.SOURCE_OUTIL)
    for ligne in lignes:
        ligne["rompu"] = ligne["id"] in marquees
        ligne["outil"] = ligne["id"] in marquees_outil
    poser_signaux(lignes)
    poser_les_chemins_du_lecteur(lignes, diagnostic.get("acces") or {})

    for ligne in visibles:
        ligne["href"] = C.url_vue(
            ROUTE, "tableau", filtres,
            constat=etat["constat"], ligne=ligne["id"], token=token,
        )

    constats = []
    constats_outil = []
    for constat in C.CONSTATS:
        mesure = C.mesurer(lignes, constat)
        if not mesure["n"]:
            continue
        mesure["lien"] = C.url_vue(
            ROUTE, "synthese", constat["filtre"],
            constat=constat["cle"], attendu=mesure["n"], token=token,
        ) + "#cs-liste"
        if constat["source"] == C.SOURCE_OUTIL:
            constats_outil.append(mesure)
        else:
            constats.append(mesure)

    constats = habiller_pastilles(constats, etat["constat"], filtres)
    constats_outil = habiller_pastilles(constats_outil, etat["constat"], filtres)
    selection = next((l for l in lignes if l["id"] == etat["ligne"]), None)
    arithmetique = C.arithmetique(lignes)
    calme = [l for l in lignes if not l["rompu"]]
    couverture = _couverture(year, lignes)

    return {
        "route": ROUTE,
        "vue": etat["vue"],
        "diagnostic": diagnostic,
        "acces_pieces": resumer_acces(lignes, diagnostic.get("acces") or {}),
        "disponible": diagnostic["etat"] == PRET and bool(lignes),
        "exigences_back": EXIGENCES_BACK,
        "identite": {
            "nom": instance.display_name,
            "exercice_courant": str(year),
            "exercices": couverture["exercices"],
            "couverture": couverture["phrase"],
            "total": len(lignes),
            "resolutions": diagnostic["resolutions"],
        },
        "onglets": [
            {"cle": "synthese", "label": "Liste", "n": len(marquees),
             "actif": etat["vue"] == "synthese",
             "href": C.url_vue(ROUTE, "synthese", filtres, token=token)},
            {"cle": "tableau", "label": "Tableau détaillé", "n": len(visibles),
             "actif": etat["vue"] == "tableau",
             "href": C.url_vue(ROUTE, "tableau", filtres, token=token)},
        ],
        "titre": (
            "Ce que les pièces établissent, et ce qu'il reste à faire"
            if etat["vue"] == "synthese"
            else (f"{selection['titre']} — {selection['objet']}" if selection
                  else "Décisions et marchés versés dans le modèle")
        ),
        "lead": _lead(etat["vue"], lignes, marquees, marquees_outil, visibles, selection),
        "constats": constats,
        "constats_par_cle": C.CONSTAT_PAR_CLE,
        "accueil": {"tout_href": C.url_vue(ROUTE, "synthese", {}, token=token) + "#cs-liste"},
        "constats_outil": constats_outil,
        "a_outiller": len(marquees_outil),
        "arithmetique": arithmetique,
        "a_demander": len(marquees),
        "calme": len(calme),
        "hors_ecran": _hors_ecran(instance, diagnostic),
        "delegations": _delegations(instance, diagnostic),
        "seuils": _seuils_en_vigueur(instance, diagnostic),
        "colonnes": COLONNES,
        "champs": [
            {
                "cle": champ["cle"],
                "label": champ["label"],
                "actif": bool(filtres.get(champ["cle"])),
                "valeur": filtres.get(champ["cle"], "toutes"),
                "options": [("toutes", "Toutes")] + list(champ["options"].items()),
            }
            for champ in CHAMPS_BARRE
        ],
        "provenance": _provenance(etat, filtres, lignes, visibles, token),
        "lignes": visibles,
        "total": len(lignes),
        "ruptures_visibles": sum(1 for l in visibles if l["rompu"]),
        "selection": selection,
        "retour": C.url_vue(
            ROUTE, etat["vue"], filtres,
            constat=etat["constat"], ligne=etat["ligne"], token=token,
        ),
        "conclusion_ecrite": str(params.get("conclusion_ecrite") or ""),
        "conclusion_refus": str(params.get("conclusion_refus") or ""),
        "fermer_url": C.url_vue(ROUTE, "tableau", filtres, constat=etat["constat"], token=token),
        "limites": _limites(diagnostic, lignes),
        "conclusions": CONCLUSIONS,
        "statuts": STATUTS_BULLE,
        "natures": NATURES,
        "portees": PORTEES,
        "resultats": RESULTATS,
        "token": token,
    }


def _couverture(year: int, lignes: list[dict[str, Any]]) -> dict[str, Any]:
    exercices = sorted({l["exercice"] for l in lignes if l["exercice"]})
    hors = sum(1 for l in lignes if not l["exercice"])
    if not lignes:
        return {"exercices": [], "phrase": ""}
    if exercices:
        etendue = (
            f"exercice {exercices[0]}" if len(exercices) == 1
            else "exercices " + ", ".join(exercices)
        )
    else:
        etendue = "aucun exercice lisible"
    phrase = (
        f"Tous exercices confondus : {etendue}. Les contrôles traversent les "
        f"exercices — un seuil voté une année arme le contrôle des années "
        f"suivantes — donc cet écran ne se limite pas à l'exercice {year} de "
        f"l'application."
    )
    if hors:
        phrase += (
            f" {hors} actes n'ont aucun exercice lisible : leur date d'assemblée "
            "n'a pas été lue."
        )
    return {"exercices": exercices, "phrase": phrase}


def _lead(
    vue: str,
    lignes: list[dict[str, Any]],
    marquees: set[str],
    marquees_outil: set[str],
    visibles: list[dict[str, Any]],
    selection: dict[str, Any] | None,
) -> str:
    if vue == "synthese":
        if not lignes:
            return "Aucun acte n'est encore versé dans le modèle"
        return f"{len(marquees)} points à instruire sur {len(lignes)} décisions lues, établis par les pièces."
    if selection:
        montant = selection["montant"]
        return (
            f"{NATURES.get(selection['nature'], 'Acte')} — {selection['source']} — "
            + (montant["valeur"] if montant["etat"] != "absent" else "aucun montant énoncé")
        )
    rompues = sum(1 for l in visibles if l["rompu"])
    return f"{len(visibles)} lignes affichées, {rompues} avec une chaîne rompue"


def _provenance(
    etat: dict[str, Any],
    filtres: dict[str, str],
    lignes: list[dict[str, Any]],
    visibles: list[dict[str, Any]],
    token: str,
) -> dict[str, Any]:
    puces = libelle_filtres(filtres)
    constat = C.CONSTAT_PAR_CLE.get(etat["constat"])
    panne = panne_instrument(etat["attendu"], len(visibles))
    return {
        "actif": bool(puces),
        "panne": panne,
        "divergent": panne is not None,
        "attendu": etat["attendu"],
        "trouve": len(visibles),
        "titre": constat["titre"] if constat else "",
        "aide": constat["aide"] if constat else "",
        "intention": constat["intention"] if constat else "",
        "total": len(lignes),
        "puces": [
            {**puce, "href": C.url_sans_filtre(
                ROUTE, filtres, puce["cle"], constat=etat["constat"], token=token, vue=etat["vue"])}
            for puce in puces
        ],
        "tout_href": C.url_vue(ROUTE, etat["vue"], {}, token=token),
        "retour_href": C.url_vue(ROUTE, "synthese", filtres, token=token),
    }
