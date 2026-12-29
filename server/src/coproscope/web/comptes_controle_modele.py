# -*- coding: utf-8 -*-

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from typing import Any

from ..modules import _actes_lectures as lectures
from ..modules import _actes_schema as schema
from ..modules import _actes_store as store
from ..modules import _actes_vocabulaire as vocabulaire
from ..modules import _controle_liens as liens
from ..modules import _operations as operations
from . import _cellule_controle as cellule_commune
from . import comptes_controle_structure as structure
from ._controle_gouvernance_acces_piece import acces_aux_pieces, chemin_de_piece, date_lisible
from ._controle_gouvernance_vocabulaire import euros

CODE_ETAT_DES_DEPENSES, CODE_ANNEXES = "ETAT_DES_DEPENSES", "ANNEXES"
CODES_DE_CONTROLE = (CODE_ETAT_DES_DEPENSES, CODE_ANNEXES)
BLOC_TRAVAUX, BLOC_COURANTES, BLOC_SYNTHESE = "travaux", "courantes", "synthese"
BLOCS = (BLOC_TRAVAUX, BLOC_COURANTES, BLOC_SYNTHESE)
FONDEMENT_DU_BLOC = {BLOC_TRAVAUX: vocabulaire.FONDEMENT_TRAVAUX_VOTES, BLOC_COURANTES: vocabulaire.FONDEMENT_COURANTE}

COLONNES = (
    {"k": "verdict", "t": "Verdict", "sorte": "texte", "defaut": True},
    {"k": "operation", "t": "L'opération · ce qui l'autorise", "sorte": "texte", "defaut": True},
    {"k": "sens", "t": "Sens", "sorte": "categorie", "defaut": True},
    {"k": "vote", "t": "Voté ou prévu", "sorte": "montant", "defaut": True},
    {"k": "comptes", "t": "Dans les comptes du syndic", "sous": "état des dépenses, synthèse, factures", "sorte": "texte", "defaut": True},
    {"k": "paiements", "t": "Paiements et solde", "sorte": "texte", "defaut": True},
    {"k": "preuve", "t": "Preuve d'exécution", "sous": "facture, PV de réception, photo", "sorte": "texte", "defaut": True},
)
ECRAN = "comptes"
VERSION_DU_CONTROLE = "comptes-ctl1-1"

PHRASES = {
    "bloc_travaux": "Travaux votés",
    "bloc_courantes": "Opérations courantes",
    "bloc_synthese": "Synthèse",
    "court_travaux": "Travaux",
    "court_courantes": "Courantes",
    "court_synthese": "Synthèse",
    "sens_depenses": "Dépenses",
    "autorise": "AG du {date}, résolution n° {rang}",
    "autorise_sans_date": "AG {ag}, résolution n° {rang}",
    "nom_du_pv": "nom tiré du procès-verbal",
    "vers_gouvernance": "n° {rang} du {date} dans la gouvernance",
    "vers_gouvernance_sans_date": "n° {rang} de l'AG {ag} dans la gouvernance",
    "sources_travaux": "résolutions adoptées des procès-verbaux",
    "aide_machine": "Ce que signale la machine, dans la ligne. Elle ne dit jamais « conforme ».",
    "aide_personne": "Ce que décide une personne, dans la marge. Une marge vide veut dire « pas encore examiné ».",
    "autorise_introuvable": "La décision qui l'a fait naître n'est plus lue dans le dossier",
    "autorise_sans_ancre": "Aucune décision ne l'ancre : opération nommée à partir de pièces",
    "vote_lu": "Voté : {montant}",
    "vote_non_lu": "Montant voté non lu",
    "vote_non_lu_alerte": "Montant voté non lu : le contrôle n'est pas possible",
    "comptes_absents": "Annexe absente : aucune annexe comptable n'est lue",
    "comptes_absents_alerte": "Aucune annexe lue : ce que le syndic a porté dans ses comptes ne peut pas être comparé",
    "paiements_non_lus": "Paiements et solde non lus",
    "paiements_non_lus_alerte": "Ni relevé ni état des dépenses lus : le solde de l'opération ne peut pas être calculé",
    "preuve_aucune": "Aucune facture rattachée",
    "sans_montant": "montant non lu",
    "paye_lu": "Payé : {montant}",
    "paye_sans_montant": "Payé : montant non lu",
    "factures_lu": "Factures ({n}) : {montant}",
    "factures_sans_montant": "Factures ({n}) : montant non lu",
    "factures_partiel": "Factures ({n}) : {montant}, montant non lu sur {m}",
    "comptes_lus": "Dans les comptes : {total}",
    "preuve_aucune_alerte": "Aucune facture ne prouve l'exécution de cette opération",
    "pas_de_ligne": "Aucune opération dans ce bloc pour cet exercice.",
    "pas_de_courante": "Aucun poste de budget n'est lu : rien ne fabrique d'opération courante d'après un nom.",
    "controle_etat_depenses": "État des dépenses : non fourni, la comparaison aux factures est impossible",
    "controle_annexes": "Annexes comptables : aucune n'est lue, aucun montant du syndic ne peut être contrôlé",
    "controle_etat_depenses_court": "état des dépenses non fourni",
    "controle_annexes_court": "annexes comptables non lues",
    "controles_un": "1 contrôle impossible sur tout l'exercice",
    "controles_n": "{n} contrôles impossibles sur tout l'exercice",
    "controles_demande": "Demander les pièces au syndic",
    "controles_demande_titre": "Ouvre la création d'une demande au syndic, pour réclamer les pièces qui manquent",
    "sans_nom": "{n} résolution(s) sans nom lisible",
    "sans_nom_titre": "Des résolutions de dépense adoptées n'ont pas de nom lisible dans le procès-verbal : aucune opération n'en naît, aucun nom n'est inventé",
    "synthese_montants":"Situation financière (annexe n° 1) : non lue. Aucune annexe n'est lue par CoproScope pour l'instant.",
}


def _phrase(cle: str, **donnees: Any) -> str:
    return PHRASES[cle].format(**donnees)


ANCIENS_LIENS = {("scope", "contrats"): BLOC_COURANTES, ("tab", "questions"): BLOC_SYNTHESE, ("status", "p1"): BLOC_TRAVAUX}


def bloc_d_un_ancien_lien(demande: dict[str, str]) -> str:
    if demande.get("bloc") in BLOCS:
        return ""
    return next((bloc for (nom, valeur), bloc in ANCIENS_LIENS.items() if demande.get(nom) == valeur), "")


def exercices_connus(instance: Any, annee: int) -> list[str]:
    sortie = {str(annee)}
    sortie.update(a["exercice"] for a in store.lire_table(instance, schema.TABLE_ACTES) if a.get("exercice"))
    sortie.update(o["exercice"] for o in operations.operations(instance) if o.get("exercice"))
    return sorted(sortie)


def exercice_choisi(instance: Any, annee: int, demande: str) -> str:
    return demande if demande in exercices_connus(instance, annee) else str(annee)


def _preuves(instance: Any, op_id: str, pieces: dict[str, Any]) -> list[dict[str, Any]]:
    sortie = []
    for l in liens.liens_en_vigueur(instance, vocabulaire.REL_RATTACHE):
        if l["target_kind"] != "operation" or l["target_id"] != op_id:
            continue
        doc = l["source_id"] if l["source_kind"] == "document" else ""
        cents = l.get("montant_centimes", "")
        centimes = int(cents) if cents.lstrip("-").isdigit() else None
        nom = pieces[doc].libelle if doc in pieces and pieces[doc].libelle else ""
        sortie.append({
            "source": l["source_id"], "doc": doc, "nom": nom or l["source_id"], "nature": l.get("nature_preuve", ""),
            "nature_mot": structure.MOTS_DES_NATURES.get(l.get("nature_preuve", ""), l.get("nature_preuve", "")),
            "sens": l.get("sens", ""), "centimes": centimes,
            "montant": euros(centimes / 100) if centimes is not None else _phrase("sans_montant"),
            "saisie": f"{centimes / 100:.2f}".replace(".", ",") if centimes is not None else "",
            "href": chemin_de_piece(doc) if doc and doc in pieces else "",
        })
    return sortie


def _empreinte(acte: dict[str, str] | None, preuves: list[dict[str, Any]]) -> str:
    base = json.dumps([acte.get("montant_autorise", "") if acte else "", sorted(p["source"] for p in preuves)])
    return hashlib.sha1(base.encode("utf-8"), usedforsecurity=False).hexdigest()[:16]


def _autorise(op: dict[str, str], acte: dict[str, str] | None) -> dict[str, str]:
    if op["ancre_kind"] != vocabulaire.ANCRE_RESOLUTION:
        return {"texte": _phrase("autorise_sans_ancre"), "acte_id": "", "lien": ""}
    if not acte:
        return {"texte": _phrase("autorise_introuvable"), "acte_id": "", "lien": ""}
    jour = date_lisible(acte.get("date_effet", ""))
    cle = "autorise" if jour else "autorise_sans_date"
    lien = "vers_gouvernance" if jour else "vers_gouvernance_sans_date"
    return {"texte": _phrase(cle, date=jour, ag=acte.get("ag_id", ""), rang=acte.get("numero", "")), "acte_id": acte["acte_id"],
            "lien": _phrase(lien, date=jour, ag=acte.get("ag_id", ""), rang=acte.get("numero", ""))}


def _texte_des_factures(factures: list[dict[str, Any]]) -> str:
    t = structure.total(factures)
    if not t["montant"]:
        return _phrase("factures_sans_montant", n=t["n"])
    if t["manquent"]:
        return _phrase("factures_partiel", n=t["n"], montant=t["montant"], m=t["manquent"])
    return _phrase("factures_lu", n=t["n"], montant=t["montant"])


def _textes_de_la_machine(preuves: list[dict[str, Any]], montant: str) -> tuple[dict[str, str], dict[str, tuple[dict[str, str], ...]], dict[str, list]]:
    alerte, incertain = cellule_commune.marque, cellule_commune.marque
    repartition = structure.repartir(preuves)
    depenses = {case: repartition.get(case, {}).get(vocabulaire.SENS_DEPENSE, []) for case in ("preuve", "comptes", "paiements")}
    comptes, releves, factures = depenses["comptes"], depenses["paiements"], depenses["preuve"]
    marques = {
        "vote": () if euros(montant) else (incertain("incertain", _phrase("vote_non_lu_alerte")),),
        "comptes": () if comptes else (incertain("incertain", _phrase("comptes_absents_alerte")),),
        "paiements": () if releves else (incertain("incertain", _phrase("paiements_non_lus_alerte")),),
        "preuve": () if factures else (alerte("manque", _phrase("preuve_aucune_alerte")),),
    }
    paye = structure.total(releves)["montant"]
    machine = {
        "vote": _phrase("vote_lu", montant=euros(montant)) if euros(montant) else _phrase("vote_non_lu"),
        "comptes": _phrase("comptes_lus", total=structure.total(comptes)["texte"]) if comptes else _phrase("comptes_absents"),
        "paiements": (_phrase("paye_lu", montant=paye) if paye else _phrase("paye_sans_montant")) if releves else _phrase("paiements_non_lus"),
        "preuve": _texte_des_factures(factures) if factures else _phrase("preuve_aucune"),
    }
    return machine, marques, depenses


def texte_de_la_machine(instance: Any, operation_id: str, controle: str) -> str | None:
    op = operations.operation(instance, operation_id)
    if op is None:
        return None
    acte = None
    if op["ancre_kind"] == vocabulaire.ANCRE_RESOLUTION:
        acte = next((a for a in store.lire_table(instance, schema.TABLE_ACTES) if a["acte_id"] == op["ancre_id"]), None)
    preuves = _preuves(instance, operation_id, acces_aux_pieces(instance))
    return _textes_de_la_machine(preuves, (acte or {}).get("montant_autorise", ""))[0].get(controle)


def sujet_connu(instance: Any, niveau: str, sujet_id: str) -> bool:
    if niveau in (vocabulaire.NIVEAU_OPERATION, vocabulaire.NIVEAU_CASE):
        return operations.operation(instance, sujet_id) is not None
    if niveau == vocabulaire.NIVEAU_CONTROLE:
        debut, _, cause = sujet_id.rpartition("-")
        exercice = debut[len("EXO-"):] if debut.startswith("EXO-") else ""
        return len(exercice) == 4 and exercice.isdigit() and cause in CODES_DE_CONTROLE
    return False


def _ligne(instance: Any, op: dict[str, str], actes: dict[str, dict[str, str]], retour: str, pieces: dict[str, Any]) -> dict[str, Any]:
    acte = actes.get(op["ancre_id"]) if op["ancre_kind"] == vocabulaire.ANCRE_RESOLUTION else None
    preuves = _preuves(instance, op["operation_id"], pieces)
    machine, marques, depenses = _textes_de_la_machine(preuves, (acte or {}).get("montant_autorise", ""))
    cellules = {
        k: cellule_commune.cellule(instance, vocabulaire.NIVEAU_CASE, op["operation_id"], k, machine[k], marques=marques[k],
                                   version_regle=VERSION_DU_CONTROLE)
        for k in machine
    }
    empreinte = _empreinte(acte, preuves)
    return {
        "id": op["operation_id"], "libelle": op["libelle"], "autorise": _autorise(op, acte), "origine_du_nom": _phrase("nom_du_pv") if acte else "", "sens": _phrase("sens_depenses"),
        "cellules": cellules, "preuves": preuves, "depenses": depenses, "suite": structure.suite(preuves), "retour": retour,
        "empreinte": empreinte,
        "marge": cellule_commune.marge_de_conclusion(
            instance, vocabulaire.NIVEAU_OPERATION, op["operation_id"], empreinte=empreinte),
        "alertes": sum(len(m) for m in marques.values()),
    }


def _controles_impossibles(instance: Any, annee: int, exercice: str) -> list[dict[str, Any]]:
    sortie: list[dict[str, Any]] = [{"code": CODE_ANNEXES, "phrase": _phrase("controle_annexes"), "court": _phrase("controle_annexes_court")}]
    try:
        brut = (instance.artifact("accounting_dir") / str(annee) / f"summary_{annee}.json").read_text(encoding="utf-8")
        lignes = json.loads(brut).get("expense_statement_line_count", 0)
    except (OSError, ValueError, KeyError):
        lignes = 0
    if not lignes:
        sortie.insert(0, {"code": CODE_ETAT_DES_DEPENSES, "phrase": _phrase("controle_etat_depenses"),
                          "court": _phrase("controle_etat_depenses_court")})
    for ligne in sortie:
        ligne["sujet_id"] = f"EXO-{exercice}-{ligne['code']}"
        ligne["marge"] = cellule_commune.marge_de_conclusion(instance, vocabulaire.NIVEAU_CONTROLE, ligne["sujet_id"])
    return sortie


def _demande(instance: Any) -> dict[str, Any]:
    from datetime import date

    from ..modules.tickets import vue_panier

    try:
        page = vue_panier.page_du_panier(instance, date.today())
    except (OSError, sqlite3.Error, ValueError) as erreur:
        logging.getLogger(__name__).warning("%s : %s", "panier_illisible", type(erreur).__name__)
        page = None
    n = page.nombre if page else 0
    return {"libelle": structure.mot("demande"), "n": n, "titre": structure.mot("demande_titre", n=n)}


def _aide() -> dict[str, Any]:
    signes = [(m[0], m[2]) for cle, m in cellule_commune.MARQUES.items() if cle in ("alerte", "incertain")]
    verdicts = [(cellule_commune.SIGNES_DES_VERDICTS[s][0], mot) for s, mot in cellule_commune.MOTS_DES_VERDICTS.items()]
    return {"signes": signes, "verdicts": verdicts, "phrase_machine": PHRASES["aide_machine"], "phrase_personne": PHRASES["aide_personne"]}


def construire(instance: Any, annee: int, demande: dict[str, str], retour: str) -> dict[str, Any]:
    sans_nom: list[str] = []
    operations.assurer_les_naissances(instance, ignorees=sans_nom)
    with lectures.une_lecture_par_table():
        return _construire(instance, annee, demande, retour, sans_nom)


def _construire(instance: Any, annee: int, demande: dict[str, str], retour: str, sans_nom: list[str]) -> dict[str, Any]:
    exercice = exercice_choisi(instance, annee, demande.get("exercice", ""))
    bloc = demande.get("bloc") if demande.get("bloc") in BLOCS else BLOC_TRAVAUX
    actes = {a["acte_id"]: a for a in store.lire_table(instance, schema.TABLE_ACTES)}
    pieces = acces_aux_pieces(instance)
    par_bloc = {
        b: [_ligne(instance, o, actes, retour, pieces) for o in operations.operations(instance, exercice, fondement=f)]
        for b, f in FONDEMENT_DU_BLOC.items()
    }
    impossibles = _controles_impossibles(instance, int(exercice) if exercice.isdigit() else annee, exercice)
    sans_verdict = sum(1 for i in impossibles if not i["marge"]["statut"])
    blocs = [
        {"cle": b, "mot": PHRASES["bloc_" + b], "court": PHRASES["court_" + b], "n": len(par_bloc.get(b, [])) if b != BLOC_SYNTHESE else len(impossibles),
         "alertes": sum(1 for l in par_bloc.get(b, []) if l["alertes"] and not l["marge"]["statut"]) if b != BLOC_SYNTHESE else sans_verdict,
         "actif": b == bloc}
        for b in BLOCS
    ]
    return {
        "exercice": exercice, "exercices": exercices_connus(instance, annee), "bloc": bloc, "blocs": blocs,
        "exercices_choix": [
            {"exercice": x, "actif": x == exercice, "href": f"/comptes?exercice={x}&bloc={bloc}"} for x in exercices_connus(instance, annee)
        ],
        "lignes": par_bloc.get(bloc, []), "colonnes": list(COLONNES), "ecran": ECRAN,
        "tete_bloc": {
            "titre": PHRASES["bloc_" + bloc], "sources": PHRASES["sources_travaux"] if bloc == BLOC_TRAVAUX else "",
            "sans_nom": _phrase("sans_nom", n=len(sans_nom)) if sans_nom and bloc == BLOC_TRAVAUX else "",
            "sans_nom_titre": PHRASES["sans_nom_titre"],
        },
        "phrase_vide": _phrase("pas_de_courante" if bloc == BLOC_COURANTES else "pas_de_ligne"),
        "synthese": {
            "montants": _phrase("synthese_montants"), "impossibles": impossibles,
            "titre": _phrase("controles_un" if len(impossibles) == 1 else "controles_n", n=len(impossibles)),
            "demande": PHRASES["controles_demande"], "demande_titre": PHRASES["controles_demande_titre"],
        },
        "aide": _aide(), "mots": structure.PHRASES, "choix_preuve": structure.choix(), "vue_piece": structure.VUE_DE_LA_PIECE, "vue_operation": structure.VUE_DE_L_OPERATION,
        "demande": _demande(instance), "rapport": {"libelle": structure.mot("rapport"), "titre": structure.mot("rapport_titre")},
    }
