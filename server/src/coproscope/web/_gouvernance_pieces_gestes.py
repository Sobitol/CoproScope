# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import Any

from ..modules.dossiers_de_decision import lecture as lec

ACTION = "/controle-gouvernance/piece"

GESTES = {
    "garder": "Garder celle-ci",
    "bonne": "C'est la bonne",
    "bonne_survol": "Vous pourrez changer ensuite",
    "la_garder": "La garder à la place",
    "defaire": "Défaire",
    "menu": "⋯",
    "menu_titre": "Retirer ou supprimer",
    "retirer": "Retirer de ce dossier",
    "retirer_pas": "Ce n'est pas {article} {nature}.",
    "article_masculin": "un",
    "article_feminin": "une",
    "retirer_pas_sans_nature": "Ce n'est pas la pièce attendue « {attendue} ».",
    "retirer_suite": "La pièce reste dans Documents et passe dans « Pièces à ranger », avec la raison. Vous pourrez la remettre.",
    "corbeille": "Mettre à la corbeille",
    "corbeille_detail": "Introduite par erreur dans CoproScope. Elle sort de toutes les listes. Vous pourrez la remettre depuis la Corbeille, à tout moment. "
                        "Le fichier d'origine, dans votre coffre, n'est jamais touché.",
    "annuler": "Annuler",
    "changer": "Changer…",
    "chercher": "Chercher…",
    "recherche_filtre": "⌕ Pièces · {nature}",
    "recherche_placeholder": "Rechercher une pièce…",
    "recherche_etiquette": "Recherche",
    "recherche_touche": "Entrée",
    "recherche_aide": " elle est gardée pour « {attendue} » de « {dossier} »",
    "recherche_remplace": " ; l'actuelle reste visible, « Remplacée par vous »",
    "comparer": "Comparer",
    "comparer_titre": "{attendue} : {n} versions pour une même pièce · {dossier}",
    "revenir": "← Revenir au dossier",
    "fermer": "× Fermer",
    "cote_a_cote": "Deux pièces côte à côte",
    "legende": "{nom} · page 1 sur {pages}",
    "legende_sans_total": "{nom} · page 1",
    "onglet": "{nom} · {pages} p.",
    "raison_aide": "Les autres versions restent visibles, écartées, avec cette raison. Vous pourrez changer.",
    "garder_ci": "Garder : {nom}",
    "suggeree": " (suggérée)",
    "plus_tard": "Décider plus tard",
    "annonce_garder": "« {titre} » est gardée ; les autres versions restent visibles, écartées.",
    "annonce_bonne": "C'est noté : la pièce est gardée. Vous pourrez changer.",
    "annonce_changer": "« {titre} » est gardée désormais.",
    "annonce_retirer": "Retirée de « {attendue} ». Elle attend dans « Pièces à ranger ».",
    "annonce_corbeille": "« {titre} » est à la corbeille.",
    "refus_generique": "Ce geste n'a rien écrit : la pièce ou le dossier visés ne sont pas reconnus.",
}
PARAMETRES = ("geste_fait", "geste_dossier", "geste_attendue", "geste_doc", "geste_choix", "geste_retrait", "geste_refus")


CORBEILLE_A_L_ECRAN = False


def bouton(geste: str, libelle: str, dossier: str, attendue: str, doc: str = "", *, classe: str = "bouton", survol: str = "") -> dict[str, Any]:
    return {"champs": {"geste": geste, "dossier": dossier, "attendue": attendue, "doc": doc}, "libelle": libelle, "classe": classe, "survol": survol}


def menu(identifiant: str, titre: str, detail: str, dossier: str, attendue: str, doc: str, nature: str, libelle_attendue: str,
         feminin: bool = False) -> dict[str, Any] | None:
    retirer = None
    if attendue:
        pas = GESTES["retirer_pas"].format(article=GESTES["article_feminin" if feminin else "article_masculin"], nature=nature) if nature else GESTES["retirer_pas_sans_nature"].format(attendue=libelle_attendue)
        phrase = f"{pas} {GESTES['retirer_suite']}"
        retirer = {**bouton("retirer", GESTES["retirer"], dossier, attendue, doc), "detail": phrase}
    corbeille = {**bouton("corbeille", GESTES["corbeille"], dossier, attendue, doc), "detail": GESTES["corbeille_detail"]} if CORBEILLE_A_L_ECRAN else None
    if retirer is None and corbeille is None:
        return None
    titre_du_bouton = GESTES["menu_titre"] if corbeille else retirer["libelle"]
    return {"menu": {"id": identifiant, "titre": titre, "detail": detail, "retirer": retirer, "corbeille": corbeille,
                     "bouton": GESTES["menu"], "bouton_titre": titre_du_bouton, "annuler": GESTES["annuler"]}}


def comparer(identifiant: str, titre: str, dossier: str, attendue: str, pieces: list[dict[str, Any]], defaut: str) -> dict[str, Any]:
    vues = pieces[:2]
    return {"comparer": {
        "id": identifiant, "titre": titre, "bouton": GESTES["comparer"], "revenir": GESTES["revenir"], "fermer": GESTES["fermer"],
        "mode": GESTES["cote_a_cote"], "aide": GESTES["raison_aide"], "plus_tard": GESTES["plus_tard"], "defaut": defaut,
        "champs": {"geste": "garder", "dossier": dossier, "attendue": attendue},
        "onglets": [GESTES["onglet"].format(nom=p["nom"], pages=p["pages"]) if p["pages"] else p["nom"] for p in pieces],
        "feuilles": [{"legende": (GESTES["legende"].format(nom=p["nom"], pages=p["pages"]) if p["pages"] else GESTES["legende_sans_total"].format(nom=p["nom"])),
                      "image": f"/documents/{p['doc']}/page?n=1", "nom": p["nom"]} for p in vues],
        "choix": [{"doc": p["doc"], "libelle": GESTES["garder_ci"].format(nom=p["nom"]) + (GESTES["suggeree"] if p["suggeree"] else "")} for p in pieces],
    }}


def recherche(identifiant: str, vue: str, nature: str, attendue_libelle: str, dossier_titre: str, dossier: str, attendue: str,
              *, geste_bouton: str, classe: str, remplace: bool) -> dict[str, Any]:
    aide = GESTES["recherche_aide"].format(attendue=attendue_libelle, dossier=dossier_titre) + (GESTES["recherche_remplace"] if remplace else "") + "."
    return {"recherche": {
        "id": identifiant, "vue": vue, "bouton": geste_bouton, "classe": classe, "filtre": GESTES["recherche_filtre"].format(nature=nature),
        "placeholder": GESTES["recherche_placeholder"], "aide": aide, "etiquette": GESTES["recherche_etiquette"],
        "touche": GESTES["recherche_touche"], "champs": {"geste": "changer", "dossier": dossier, "attendue": attendue}}}


def gestes_d_une_piece(etat: str, dossier: str, attendue: str, doc: str, un_menu: dict[str, Any] | None = None,
                       une_recherche: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    plus = [un_menu] if un_menu else []
    if etat == lec.A_CHOISIR:
        return [bouton("garder", GESTES["garder"], dossier, attendue, doc), *plus]
    if etat == lec.A_VERIFIER:
        return [bouton("bonne", GESTES["bonne"], dossier, attendue, doc, survol=GESTES["bonne_survol"]), *([une_recherche] if une_recherche else []), *plus]
    return []


def geste_d_une_ecartee(dossier: str, attendue: str, doc: str) -> list[dict[str, Any]]:
    return [bouton("garder", GESTES["la_garder"], dossier, attendue, doc, classe="mini")]


def annonce(params: dict[str, Any], titres: dict[str, str], roles: dict[tuple[str, str], str]) -> dict[str, Any] | None:
    refus = str(params.get("geste_refus") or "")
    if refus:
        return {"texte": refus, "refus": True, "defaire": None}
    fait = str(params.get("geste_fait") or "")
    dossier, attendue, doc = (str(params.get(k) or "") for k in ("geste_dossier", "geste_attendue", "geste_doc"))
    modeles = {"garder": GESTES["annonce_garder"], "bonne": GESTES["annonce_bonne"], "changer": GESTES["annonce_changer"],
               "changer_remise": GESTES["annonce_changer"],
               "retirer": GESTES["annonce_retirer"], "corbeille": GESTES["annonce_corbeille"]}
    if fait not in modeles:
        return None
    texte = modeles[fait].format(titre=titres.get(doc, ""), attendue=roles.get((dossier, attendue), ""))
    defaire = bouton("defaire", GESTES["defaire"], dossier, attendue) if fait in ("garder", "bonne", "changer") else None
    if fait in ("retirer", "changer_remise"):
        defaire = bouton("remettre" if fait == "retirer" else "defaire_remise", GESTES["defaire"], dossier, attendue, doc)
    if defaire:
        defaire["champs"].update(choix_id=str(params.get("geste_choix") or ""), retrait_id=str(params.get("geste_retrait") or ""))
    return {"texte": texte, "refus": False, "defaire": defaire}
