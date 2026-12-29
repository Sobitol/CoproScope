# -*- coding: utf-8 -*-

from __future__ import annotations

import hashlib
from typing import Any

from ..modules import _actes_vocabulaire as vocabulaire
from ..modules._actes_seuils_normes import NORME_CONCURRENCE, NORME_CONSULTATION_CS
from . import _cellule_controle as cellule_commune
from . import _gouvernance_tableau_liens as liens_lus
from ._controle_gouvernance_acces_piece import date_lisible
from ._controle_gouvernance_franchissement import FRANCHI, NON_COMPARABLE
from ._controle_gouvernance_vocabulaire import euros, pire_statut

ECRAN = "gouvernance"
NIVEAU = vocabulaire.NIVEAU_ACTE
VUE_PIECES = "pieces"
VUE_TABLEAU = "tableau"

GROUPES: tuple[tuple[str, str, str, bool, tuple[tuple[str, str, str], ...]], ...] = (
    ("decision", "Instance", "categorie", False, (
        ("resolution", "Résolution", "texte"), ("seuil", "Seuil", "texte"),
        ("avis", "Avis du conseil", "texte"), ("concurrence", "Mise en concurrence", "texte"))),
    ("pieces", "Devis ou annexe", "texte", False, (("devis", "Devis", "texte"), ("annexe", "Annexe", "texte"))),
    ("montant", "Montant", "montant", True, (("prevu", "Prévu", "montant"), ("paye", "Payé", "montant"))),
    ("preuve", "Preuve d'exécution", "texte", False, (("execution", "Factures et comptes", "texte"), ("ticket", "Ticket", "texte"))),
)
PARTIES = tuple(p[0] for g in GROUPES for p in g[4])
PARTIES_A_CELLULE = ("resolution", "seuil", "avis", "concurrence", "devis", "annexe", "execution")
PARTIE_DU_CONSTAT = {
    "acte_sans_fondement": "resolution", "urgence_jamais_portee": "resolution", "issue_non_enoncee": "resolution",
    "majorite_non_enoncee": "resolution", "type_non_reconnu": "resolution", "issue_non_lue_a_relire": "resolution",
    "rejetee": "resolution", "pas_de_vote": "resolution", "delegation_expiree": "resolution", "plafond_depasse": "resolution",
    "avis_manquant": "avis", "avis_sans_exigence": "avis", "montant_divergent": "paye",
    "acte_sans_execution": "", "obligation_non_tenue": "execution",
    "adoptee": "",
}

PHRASES = {
    "marge": "Ma conclusion",
    "vue_pieces": "Pièces des décisions",
    "vue_pieces_court": "Pièces",
    "vue_tableau": "Tableau détaillé",
    "vue_tableau_court": "Tableau",
    "seuil_franchi": "Seuil franchi",
    "concurrence_obligatoire": "Mise en concurrence obligatoire",
    "avis_manquant": "Avis du conseil manquant",
    "devis_manquant": "Devis manquant",
    "devis_exige": "Aucun devis n'est rattaché, alors que le montant de cette décision dépasse le seuil de mise en concurrence.",
    "non_compare": "Non comparé : le montant de la décision ou celui du seuil n'est pas lu",
    "non_lu": "non lu",
    "aucun_montant": "Aucun montant lu sur la pièce",
    "aucun_paiement": "Aucune dépense rattachée par CoproScope",
    "copies": "Cette ligne n'est pas seule sur ce rang : {total} décisions s'appellent « {rang} », {dont}. Rien ne permet de dire si c'est le même procès-verbal relu ou des assemblées différentes, et CoproScope ne choisit pas.",
    "copies_une": "dont une venue d'une assemblée dont la date n'a pas été lue",
    "copies_n": "dont {n} venues d'assemblées dont la date n'a pas été lue",
    "piece_hors_registre": "Pas de lien : pièce absente du registre documentaire.",
    "ticket_non_lu": "Les tickets ne sont pas lisibles : on ne sait pas si un ticket suit cette décision",
    "aucun_ticket": "aucun ticket de suivi",
    "aucun_ticket_titre": "Aucun ticket ne cite cette décision",
    "ticket_ouvert": "ouvert",
    "ticket_clos": "clos",
    "ouvrir_le_ticket": "Ouvrir le ticket",
    "vers_comptes": "Ouvrir Comptes, travaux votés de l'exercice {exercice}",
    "decisions": "décision",
    "vide": "Aucune décision n'est versée dans le modèle.",
    "triees": "triées par",
    "source": "Source",
    "ag_du": "AG du {jour}",
    "resolution_n": "résolution n° {rang}",
    "resolution_sans_numero": "résolution sans numéro lu",
    "retrait": "Cette partie n'a pas de lieu dans le tableau",
}

POINT_DU_STATUT = {
    "disponible": "disponible", "confirmer": "a-confirmer", "manquante": "manquante",
    "non_recherchee": "aucun", "non_applicable": "sans-objet",
}
CONCLUSIONS_RESULTAT = {"REJETEE": "rejetee", "PAS_DE_VOTE": "pas-de-vote"}
TOUJOURS_EXIGEES = ("resolution", "annexe")
EXIGEE_PAR = {"avis": "seuil", "devis": "concurrence"}
NORME_QUI_EXIGE = {"avis": NORME_CONSULTATION_CS.prefixe, "devis": NORME_CONCURRENCE.prefixe}


def cles() -> tuple[str, ...]:
    return ("marge",) + tuple(g[0] for g in GROUPES) + PARTIES


def colonnes() -> list[dict[str, Any]]:
    marge = {"k": "marge", "t": PHRASES["marge"], "sorte": "texte", "defaut": True}
    return [marge] + [{"k": cle, "t": titre, "sorte": sorte, "defaut": True, "cote": cote,
                       "parties": [{"k": pk, "t": pt, "sorte": ps, "defaut": True} for pk, pt, ps in parties]}
                      for cle, titre, sorte, cote, parties in GROUPES]


def _bulles_par_partie(ligne: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    par: dict[str, list[dict[str, Any]]] = {}
    for bulle in ligne["fonde"]:
        par.setdefault(bulle.get("partie", ""), []).append(bulle)
        for sous in bulle.get("sous", []):
            par.setdefault(sous.get("partie", ""), []).append(sous)
    for bulle in ligne["seuil"]:
        norme = bulle.get("norme", "")
        if norme == "seuil_concurrence":
            par.setdefault("concurrence", []).append(bulle)
        elif norme == "":
            par.setdefault("seuil", []).append(bulle)
            par.setdefault("concurrence", []).append(bulle)
        else:
            par.setdefault("seuil", []).append(bulle)
    par["execution"] = list(ligne["execution"])
    return par


def _nom_de_la_piece(citation: dict[str, Any], diagnostic: dict[str, Any]) -> str:
    doc = citation.get("doc_id") or ""
    acces = (diagnostic.get("acces") or {}).get(doc) if doc else None
    connu = (diagnostic.get("pieces") or {}).get(doc, "") if doc else ""
    return connu or (acces.get("libelle") if isinstance(acces, dict) else getattr(acces, "libelle", "")) or ("cette pièce" if doc else "pièce non identifiée")


def _source(bulle: dict[str, Any], diagnostic: dict[str, Any]) -> dict[str, str] | None:
    citation = bulle.get("citation")
    if not citation:
        return None
    doc = citation.get("doc_id") or ""
    ouvre = bool(doc and (diagnostic.get("acces") or {}).get(doc) and citation.get("href"))
    reserve = []
    if not citation.get("situe"):
        reserve.append("L'endroit exact dans la pièce n'a pas été noté.")
    if doc and not ouvre:
        reserve.append(PHRASES["piece_hors_registre"])
    if citation.get("concurrentes", 0) > 1:
        reserve.append(f"1 assertion sur {citation['concurrentes']} : l'écran montre la plus probante, il ne tranche pas entre elles.")
    return {"nom": _nom_de_la_piece(citation, diagnostic), "situe": str(citation.get("situe_lisible", citation.get("situe")) or ""),
            "href": citation["href"] if ouvre else "", "titre": " ".join(reserve)}


def _declenche(ligne: dict[str, Any], partie: str, bulle: dict[str, Any], bulles: dict[str, list[dict[str, Any]]]) -> tuple[str, str]:
    if bulle.get("franchissement") != FRANCHI:
        return "", ""
    if partie == "seuil":
        manque = any(b["statut"] == "manquante" for b in bulles.get("avis", []))
        return PHRASES["seuil_franchi"], PHRASES["avis_manquant"] if manque else ""
    if partie == "concurrence":
        manque = any(b["statut"] == "manquante" for b in bulles.get("devis", []))
        return PHRASES["concurrence_obligatoire"], PHRASES["devis_manquant"] if manque else ""
    return "", ""


def marques_de(ligne: dict[str, Any], partie: str, bulle: dict[str, Any] | None, declenche: str) -> tuple[dict[str, str], ...]:
    sortie = []
    if declenche:
        sortie.append(cellule_commune.marque("declenche", declenche))
    if bulle and bulle.get("franchissement") == NON_COMPARABLE:
        sortie.append(cellule_commune.marque("non_compare", PHRASES["non_compare"]))
    for signal in ligne.get("signaux", []):
        if PARTIE_DU_CONSTAT.get(signal["cle"]) == partie and signal["signe"] in ("!", "?"):
            genre = "alerte" if signal["signe"] == "!" else "incertain"
            sortie.append(cellule_commune.marque(genre, f"{signal['titre']} : {signal['geste']}"))
    return tuple(sortie)


def _texte(bulles: list[dict[str, Any]]) -> str:
    return " · ".join(dict.fromkeys(t for t in (b.get("reponse") or b.get("texte") for b in bulles) if t))


def _exigee(partie: str, bulles: dict[str, list[dict[str, Any]]]) -> bool:
    if partie in TOUJOURS_EXIGEES:
        return True
    norme = NORME_QUI_EXIGE.get(partie)
    return any(b.get("norme") == norme and b.get("franchissement") == FRANCHI for b in bulles.get(EXIGEE_PAR.get(partie, ""), []))


def _detail(bulles: list[dict[str, Any]]) -> str:
    morceaux = []
    for b in bulles:
        libelle = "" if b.get("etat_de_l_outil") else b.get("statut_libelle", "")
        morceaux.append(" — ".join(m for m in (libelle, b.get("detail", "")) if m))
        if b.get("legifrance"):
            morceaux.append(b["legifrance"])
    return " ".join(m for m in morceaux if m).replace("**", "")


def _en_tete(ligne: dict[str, Any]) -> tuple[str, str]:
    if ligne.get("nature") != "RESOLUTION_AG":
        return ligne["source"], ligne["titre"]
    date, numero = date_lisible(ligne.get("date_effet")), ligne.get("numero")
    return (PHRASES["ag_du"].format(jour=date) if date else ligne["source"],
            PHRASES["resolution_n"].format(rang=numero) if numero else PHRASES["resolution_sans_numero"])


def textes_des_parties(ligne: dict[str, Any]) -> dict[str, str]:
    bulles = _bulles_par_partie(ligne)
    return {p: _texte(bulles.get(p, [])) for p in PARTIES_A_CELLULE}


def _empreinte(textes: dict[str, str]) -> str:
    return hashlib.sha256("|".join(f"{p}={textes[p]}" for p in PARTIES_A_CELLULE).encode("utf-8")).hexdigest()[:16]


def _autres_sources(bulles: list[dict[str, Any]], diagnostic: dict[str, Any]) -> list[dict[str, str]]:
    vues = {(s["nom"], s["situe"]) for s in [_source(bulles[0], diagnostic)] if s} if bulles else set()
    sortie = []
    for bulle in bulles[1:]:
        source = _source(bulle, diagnostic)
        if source and (source["nom"], source["situe"]) not in vues:
            vues.add((source["nom"], source["situe"]))
            sortie.append(source)
    return sortie


def _partie(instance: Any, ligne: dict[str, Any], partie: str, bulles: dict[str, list[dict[str, Any]]], diagnostic: dict[str, Any]) -> dict[str, Any]:
    mes = bulles.get(partie, [])
    premiere = mes[0] if mes else None
    declenche, manque = ("", "")
    if premiere is not None:
        declenche, manque = _declenche(ligne, partie, premiere, bulles)
    texte = _texte(mes) or PHRASES["non_lu"]
    classe = POINT_DU_STATUT.get(pire_statut([{**b, "sous": ()} for b in mes]), "aucun") if mes else "aucun"
    if partie == "resolution":
        classe = CONCLUSIONS_RESULTAT.get(ligne["resultat"], classe)
    cellule = cellule_commune.cellule(
        instance, NIVEAU, ligne["id"], partie, _texte(mes),
        marques=marques_de(ligne, partie, premiere, declenche)) if mes else None
    exigee = classe == "manquante" and _exigee(partie, bulles)
    survol = [{**b, "detail": PHRASES["devis_exige"]} if b["statut"] == "manquante" else b for b in mes] if exigee and partie == "devis" else mes
    return {
        "cle": partie, "point": classe, "exigee": exigee, "declenche": declenche, "manque": manque, "texte": texte, "cellule": cellule,
        "titre": _detail(survol), "source": _source(premiere, diagnostic) if premiere else None, "val": texte,
        "autres_sources": _autres_sources(mes, diagnostic), "absente": not mes,
        "nom_des_bulles": " · ".join(b["texte"] for b in mes if b.get("texte")) or PHRASES["non_lu"],
    }


def _exercice_de(href: str) -> str:
    return href.partition("exercice=")[2].partition("&")[0]


def _partie_ticket(tickets: dict[str, list[dict[str, Any]]] | None, acte_id: str) -> dict[str, Any]:
    base = {"cle": "ticket", "cellule": None, "source": None, "autres_sources": [], "declenche": "", "manque": "", "tickets": []}
    if tickets is None:
        return {**base, "point": "aucun", "texte": PHRASES["non_lu"], "titre": PHRASES["ticket_non_lu"], "val": PHRASES["non_lu"]}
    liste = tickets.get(acte_id, [])
    if not liste:
        return {**base, "point": "aucun", "texte": PHRASES["aucun_ticket"], "titre": PHRASES["aucun_ticket_titre"], "val": "aucun"}
    ouvert = any(t["ouvert"] for t in liste)
    return {**base, "point": "a-confirmer" if ouvert else "disponible", "texte": "", "titre": "", "val": "ouvert" if ouvert else "clos",
            "tickets": [{**t, "etat": PHRASES["ticket_ouvert"] if t["ouvert"] else PHRASES["ticket_clos"], "titre": PHRASES["ouvrir_le_ticket"]} for t in liste]}


def _copies(ligne: dict[str, Any]) -> str:
    c = ligne.get("copies")
    if not c:
        return ""
    dont = PHRASES["copies_une"] if c["sans_date"] == 1 else PHRASES["copies_n"].format(n=c["sans_date"])
    return PHRASES["copies"].format(total=c["total"], rang=c["rang"], dont=dont)


def _partie_montant(ligne: dict[str, Any], partie: str) -> dict[str, Any]:
    if partie == "prevu":
        lu = ligne["montant"]["etat"] != "absent"
        return {"cle": partie, "texte": ligne["montant"]["valeur"] if lu else PHRASES["non_lu"],
                "titre": ligne["montant"]["lu_sur"] if lu else PHRASES["aucun_montant"], "tri": ligne["montant_valeur"] if lu else -1, "lu": lu}
    paye = ligne.get("paye")
    lu = paye is not None and bool(ligne.get("depenses_rattachees"))
    return {"cle": partie, "texte": euros(paye) if lu else PHRASES["non_lu"], "titre": "" if lu else PHRASES["aucun_paiement"],
            "tri": paye if lu else -1, "lu": lu}


def construire(instance: Any, controle: dict[str, Any]) -> dict[str, Any]:
    diagnostic = controle["diagnostic"]
    lignes = []
    tickets, operations_lues = liens_lus.tickets_des_decisions(instance), liens_lus.operations_des_decisions(instance)
    for l in controle["lignes"]:
        bulles = _bulles_par_partie(l)
        parties = {p: _partie(instance, l, p, bulles, diagnostic) for p in PARTIES_A_CELLULE}
        parties["prevu"], parties["paye"] = _partie_montant(l, "prevu"), _partie_montant(l, "paye")
        parties["ticket"] = _partie_ticket(tickets, l["id"])
        parties["execution"]["comptes"] = [{**o, "titre": o["nom"] + " — " + PHRASES["vers_comptes"].format(exercice=_exercice_de(o["href"]))}
                                           for o in (operations_lues or {}).get(l["id"], [])]
        marge = cellule_commune.marge_de_conclusion(instance, NIVEAU, l["id"], "", empreinte=_empreinte(textes_des_parties(l)),
                                                    lignes_d_avant=l["conclusions_d_avant"])
        source, titre = _en_tete(l)
        lignes.append({
            "id": l["id"], "titre": titre, "source": source, "objet": l["objet"], "parties": parties, "marge": marge, "copies": _copies(l),
            "empreinte": _empreinte(textes_des_parties(l)), "exercice": l["exercice"],
        })
    return {"lignes": lignes, "colonnes": colonnes(), "n": len(lignes), "total": controle["total"], "mots": PHRASES}


def _ligne_de(instance: Any, acte_id: str) -> dict[str, Any] | None:
    from .controle_gouvernance_view import _charger

    return next((l for l in _charger(instance)[1] if l["id"] == acte_id), None)


def sujet_connu(instance: Any, acte_id: str) -> bool:
    return _ligne_de(instance, acte_id) is not None


def texte_de_la_machine(instance: Any, acte_id: str, controle: str) -> str | None:
    ligne = _ligne_de(instance, acte_id)
    return textes_des_parties(ligne).get(controle) if ligne else None


def aide() -> dict[str, Any]:
    from .comptes_controle_modele import PHRASES as MOTS_COMPTES

    marques = [(m[0], m[2]) for cle, m in cellule_commune.MARQUES.items() if cle in ("declenche", "alerte", "incertain", "non_compare")]
    verdicts = [(cellule_commune.SIGNES_DES_VERDICTS[s][0], mot) for s, mot in cellule_commune.MOTS_DES_VERDICTS.items()]
    return {"signes": marques, "verdicts": verdicts, "phrase_machine": MOTS_COMPTES["aide_machine"], "phrase_personne": MOTS_COMPTES["aide_personne"]}
