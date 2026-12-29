# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlencode

from ..modules.dossiers_de_decision import declaration as d
from ..modules.dossiers_de_decision import lecture as lec
from ..modules.dossiers_de_decision import vocabulaire as v
from . import _gouvernance_pieces_gestes as gestes
from ._controle_gouvernance_acces_piece import chemin_de_piece, date_lisible, nom_de_piece
from ._controle_gouvernance_vocabulaire import COURT_NON_RELIE

VUE = "pieces"
RACINE = "racine"

PHRASES = {
    "titre": "Les pièces des décisions",
    "phrase": "Un dossier par décision : la bonne pièce quand plusieurs se concurrencent, et les pièces qui vont ensemble. "
              "CoproScope propose ; rien n'est retenu sans vous.",
    "arbre": "Dossiers des décisions",
    "racine": "Toutes les décisions",
    "a_faire": "À faire",
    "rangement": "Rangement",
    "a_ranger": "Pièces à ranger",
    "corbeille": "Corbeille",
    "remonter": "↑ Remonter d'un niveau",
    "col_nom": "Nom",
    "col_date": "Date",
    "col_etat": "État",
    "col_gestes": "Gestes",
    "date_non_lue": "non lue",
    "dossier": "Dossier",
    "sans_titre": "Décision sans titre",
    "ag_titre": "AG du {date}",
    "ag_sans_date": "AG, date non lue",
    "attendues": "pièce attendue|pièces attendues",
    "p_gardees": "gardée|gardées",
    "complet": "Pièces au complet",
    "a_choisir": "{n} à choisir",
    "a_verifier": "{n} à vérifier",
    "manquante": "{n} manquante|{n} manquantes",
    "non_lue": "{n} non lue|{n} non lues",
    "non_lue_survol": "Quand cette pièce est attendue (ordre du jour, vote, délégation) n'est pas encore lu : rien n'est dit de sa présence.",
    "p_gardee": "✓ Gardée",
    "e_a_choisir": "À choisir",
    "suggeree": "Suggérée, à vérifier",
    "e_a_verifier": "À vérifier",
    "autre_version": "Autre version",
    "version_possible": "Version possible",
    "e_manquante": "Manquante",
    "e_non_lue": "Non lue",
    "aucune_piece": "Aucune pièce trouvée",
    "versions": "{n} versions pour une même pièce",
    "suggeree_par": "Suggérée par CoproScope",
    "non_lue_detail": "Pas encore lue : quand cette pièce est attendue ne se lit pas",
    "par_resolution": "Une pièce par résolution : aucune résolution n'est encore rattachée à ce dossier",
    "emetteur_non_lu": "émetteur non lu",
    "page": "{n} p.",
    "ecartee": "Écartée",
    "raison": "raison : {raison}",
    "pages_de": "Pages {pages} de {nom}",
    "doc_inconnu": "pièce absente du registre documentaire",
    "sans_dossier": "Sans dossier",
    "retiree_de": "Retirée de « {titre} »",
    "a_la_corbeille": "À la corbeille",
    "corbeille_detail": "le fichier d'origine n'est pas touché",
    "rien_ici": "Rien ici.",
    "aucune_decision": "Aucune décision ici.",
    "sans_ancres": "Aucune décision lue pour l'instant : la lecture des assemblées n'a pas encore posé de dossier.",
    "sans_registre": "Le registre des documents n'est pas lisible : le nom des pièces ne peut pas être lu.",
    "ag_annulee": "AG annulée",
    "resolutions_annulees": "Résolution {liste} annulée|Résolutions {liste} annulées",
    "phrase_ag_annulee": "Assemblée annulée en entier par le jugement{jour}",
    "phrase_resolutions_annulees": "Résolution {liste} annulée par le jugement{jour}|Résolutions {liste} annulées par le jugement{jour}",
    "du_jour": " du {jour}",
    "ouvrir_le_jugement": "Ouvrir le jugement",
    "jugement_vise": "Ce jugement vise l'",
    "jugement_vise_tout": " : elle est annulée en entier.",
    "jugement_vise_resolutions": " : résolution {liste} annulée.| : résolutions {liste} annulées.",
}
GROUPES = {
    d.TYPE_AG: "Assemblées générales",
    d.TYPE_CS: "Conseil syndical",
    d.TYPE_AUTRE: "Justice, administration, autre",
}
A_FAIRE = ((lec.A_CHOISIR, "À choisir"), (lec.A_VERIFIER, "À vérifier"), (lec.MANQUANTE, "Manquant"))


def _plur(modele: str, n: int, **plus: Any) -> str:
    formes = modele.split("|")
    return formes[0 if n <= 1 else min(1, len(formes) - 1)].format(n=n, **plus)


def _adresse(noeud: str = RACINE) -> str:
    return "/controle-gouvernance?" + urlencode({"vue": VUE, **({"noeud": noeud} if noeud != RACINE else {})})


def _titre_du_dossier(dos: lec.Dossier) -> str:
    if dos.titre:
        return dos.titre
    if dos.type == d.TYPE_AG:
        return PHRASES["ag_titre"].format(date=date_lisible(dos.date)) if dos.date else PHRASES["ag_sans_date"]
    return PHRASES["sans_titre"]


def _date(valeur: str) -> str:
    return date_lisible(valeur) if valeur else PHRASES["date_non_lue"]


def _noeud(params: dict[str, Any], lecture: lec.Lecture) -> str:
    brut = str(params.get("noeud") or RACINE)
    genre, _, cle = brut.partition(":")
    if brut in ("ranger", "corbeille", RACINE):
        return brut
    if genre == "type" and cle in d.TYPES:
        return brut
    if genre == "afaire" and cle in lec.A_FAIRE:
        return brut
    if genre == "dossier" and any(dos.ancre == cle for dos in lecture.dossiers):
        return brut
    return RACINE


def _tri(dossiers: list[lec.Dossier]) -> list[lec.Dossier]:
    return sorted(dossiers, key=lambda x: (not x.date, "".join(chr(0x10FFFF - ord(c)) for c in x.date), x.ancre))


def _numeros(numeros: tuple[str, ...]) -> str:
    return ", ".join(numeros)


def _pastilles_d_annulation(annulations: list[lec.Annulation]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for a in annulations:
        texte = PHRASES["ag_annulee"] if a.tout else _plur(PHRASES["resolutions_annulees"], len(a.resolutions), liste=_numeros(a.resolutions))
        out.append({"classe": "e-annul", "texte": texte, "titre": ""})
    return out


def _sous_condition(a: d.PieceAttendue) -> bool:
    return a.quand != d.QUAND_TOUJOURS or a.par_resolution


def _pastilles(dos: lec.Dossier, annulations: list[lec.Annulation] | None = None) -> list[dict[str, str]]:
    c = dos.compte()
    out: list[dict[str, str]] = _pastilles_d_annulation(annulations or [])
    if c[lec.A_CHOISIR]:
        out.append({"classe": "e-verif", "texte": PHRASES["a_choisir"].format(n=c[lec.A_CHOISIR]), "titre": ""})
    if c[lec.A_VERIFIER]:
        out.append({"classe": "e-propose", "texte": PHRASES["a_verifier"].format(n=c[lec.A_VERIFIER]), "titre": ""})
    if c[lec.MANQUANTE]:
        out.append({"classe": "e-manque", "texte": _plur(PHRASES["manquante"], c[lec.MANQUANTE]), "titre": ""})
    if not out and dos.places and c[lec.GARDEE] == len(dos.places):
        out.append({"classe": "e-rien", "texte": PHRASES["complet"], "titre": ""})
    elif not out and c[lec.NON_ETABLIE]:
        sous_condition = any(p.etat == lec.NON_ETABLIE and _sous_condition(p.attendue) for p in dos.places)
        out.append({"classe": "e-rien", "texte": _plur(PHRASES["non_lue"], c[lec.NON_ETABLIE]), "titre": PHRASES["non_lue_survol"] if sous_condition else ""})
    return out


def _ligne_de_dossier(dos: lec.Dossier, annulations: list[lec.Annulation] | None = None) -> dict[str, Any]:
    c = dos.compte()
    nature = d.nature_de_dossier(dos.nature).libelle.split(" · ")[0] if dos.nature else ""
    morceaux = [PHRASES["dossier"], d.TYPES[dos.type]] + ([nature] if nature else [])
    morceaux.append(_attendues(len(dos.places), c[lec.GARDEE]))
    return {"genre": "dossier", "titre": _titre_du_dossier(dos), "href": _adresse("dossier:" + dos.ancre), "l2": " · ".join(morceaux),
            "date": _date(dos.date), "pastilles": _pastilles(dos, annulations)}


def _attendues(n: int, g: int) -> str:
    return f"{n} {_plur(PHRASES['attendues'], n)}, {g} {_plur(PHRASES['p_gardees'], g)}"


def _libelle_piece(p: lec.Piece) -> str:
    return nom_de_piece(p.ligne) or p.doc_id


def _l2_piece(p: lec.Piece, avant: str = "") -> str:
    morceaux = [avant] if avant else []
    if p.pages.isdigit():
        morceaux.append(PHRASES["page"].format(n=p.pages))
    morceaux.append(p.emetteur or PHRASES["emetteur_non_lu"])
    return " · ".join(morceaux)


def _le_menu(p: lec.Piece, dossier: str, a: d.PieceAttendue | None) -> dict[str, Any]:
    detail = " · ".join([PHRASES["page"].format(n=p.pages)] * bool(p.pages.isdigit()) + [_date(p.date)])
    declaree = d.nature_de_piece(a.nature) if a is not None and a.nature else None
    nature = declaree.libelle if declaree else ""
    identifiant = "gp-m-" + re.sub(r"[^A-Za-z0-9_-]", "-", f"{p.doc_id}-{a.cle if a is not None else ''}")
    return gestes.menu(identifiant, _libelle_piece(p), detail, dossier, a.cle if a is not None else "", p.doc_id, nature, a.libelle if a is not None else "",
                       bool(declaree and declaree.feminin))


def _loi(a: d.PieceAttendue) -> dict[str, str] | None:
    if not a.groupe:
        return None
    return {"texte": d.PHRASE_DU_GROUPE[a.groupe], "survol": d.fondement(a)}


def _ligne_de_piece(p: lec.Piece, **champs: Any) -> dict[str, Any]:
    return {"genre": "piece", "icone": "document", "titre": _libelle_piece(p), "href": chemin_de_piece(p.doc_id),
            "date": _date(p.date), "prof": 0, "classe": "", "loi": None, **champs}


def _le_tiroir(place: lec.Place, dossier: str, titre_du_dossier: str) -> dict[str, Any]:
    sugg = place.suggestion.doc_id if place.suggestion else ""
    rang = sorted(place.presentes, key=lambda p: p.doc_id != sugg)
    pieces = [{"nom": _libelle_piece(p), "doc": p.doc_id, "pages": p.pages if p.pages.isdigit() else "", "suggeree": p.doc_id == sugg} for p in rang]
    titre = gestes.GESTES["comparer_titre"].format(attendue=place.attendue.libelle, n=len(rang), dossier=titre_du_dossier)
    return gestes.comparer("gp-c-" + re.sub(r"[^A-Za-z0-9_-]", "-", f"{dossier}-{place.attendue.cle}"), titre, dossier, place.attendue.cle, pieces,
                           v.RAISON_ECARTEE_PAR_DEFAUT)


def _la_recherche(place: lec.Place, dossier: str, titre_du_dossier: str, *, classe: str, bouton: str) -> dict[str, Any] | None:
    a = place.attendue
    if not d.nature_filtrable(a):
        return None
    nature = d.nature_de_piece(a.nature)
    return gestes.recherche("gp-r-" + re.sub(r"[^A-Za-z0-9_-]", "-", f"{dossier}-{a.cle}"), "gouvernance.piece." + a.nature, nature.libelle, a.libelle,
                            titre_du_dossier, dossier, a.cle, geste_bouton=bouton, classe=classe, remplace=bool(place.gardee or place.presentes))


def _lignes_de_la_place(place: lec.Place, prof: int, dossier: str, titre_du_dossier: str = "") -> list[dict[str, Any]]:
    a = place.attendue
    loi = _loi(a)
    if place.etat == lec.GARDEE:
        if place.gardee is None:
            return [{"genre": "piece", "icone": "autre", "titre": a.libelle, "href": "", "l2": PHRASES["doc_inconnu"], "date": "", "prof": prof,
                     "classe": "", "loi": loi, "etat": {"classe": "e-ok", "texte": PHRASES["p_gardee"]}}]
        g = place.gardee
        if place.passage:
            titre = a.libelle
            l2 = PHRASES["pages_de"].format(pages=place.passage, nom=_libelle_piece(g))
            ligne = _ligne_de_piece(g, icone="pages", titre=titre, href=chemin_de_piece(g.doc_id, place.passage.split("-")[0]), l2=l2, date="")
        else:
            ligne = _ligne_de_piece(g, l2=_l2_piece(g, a.libelle))
        lignes = [{**ligne, "prof": prof, "loi": loi, "etat": {"classe": "e-ok", "texte": PHRASES["p_gardee"]},
                   "gestes": [x for x in (_la_recherche(place, dossier, titre_du_dossier, classe="mini", bouton=gestes.GESTES["changer"]),
                                          None if place.passage else _le_menu(g, dossier, a)) if x]}]
    elif place.etat in (lec.A_CHOISIR, lec.A_VERIFIER):
        lignes = []
        if place.etat == lec.A_CHOISIR:
            lignes.append({"genre": "piece", "icone": "pile", "titre": a.libelle, "gras": True, "href": "", "date": "", "prof": prof, "classe": "",
                           "l2": PHRASES["versions"].format(n=len(place.presentes)), "loi": loi,
                           "etat": {"classe": "e-verif", "texte": PHRASES["e_a_choisir"]},
                           "gestes": [_le_tiroir(place, dossier, titre_du_dossier)]})
        sugg = place.suggestion
        for p in place.presentes:
            if sugg and sugg.doc_id == p.doc_id:
                etat = {"classe": "e-propose", "texte": PHRASES["suggeree"] if place.etat == lec.A_VERIFIER else PHRASES["suggeree_par"],
                        "pourquoi": sugg.phrase}
            elif place.etat == lec.A_VERIFIER:
                etat = {"classe": "e-propose", "texte": PHRASES["e_a_verifier"]}
            else:
                etat = {"classe": "e-verif", "texte": PHRASES["autre_version"] if sugg else PHRASES["version_possible"]}
            profp = prof + (1 if place.etat == lec.A_CHOISIR else 0)
            avant = a.libelle if place.etat == lec.A_VERIFIER else ""
            lignes.append(_ligne_de_piece(p, prof=profp, l2=_l2_piece(p, avant), loi=loi if place.etat == lec.A_VERIFIER else None, etat=etat,
                                          gestes=gestes.gestes_d_une_piece(
                                              place.etat, dossier, a.cle, p.doc_id, _le_menu(p, dossier, a),
                                              _la_recherche(place, dossier, titre_du_dossier, classe="mini", bouton=gestes.GESTES["changer"]))))
    elif place.etat == lec.MANQUANTE:
        dite = PHRASES["retiree_de"].format(titre=titre_du_dossier) if place.retirees else PHRASES["aucune_piece"]
        lignes = [{"genre": "piece", "icone": "autre", "titre": a.libelle, "href": "", "l2": dite, "date": "", "prof": prof,
                   "classe": "gp-manquante", "loi": loi, "etat": {"classe": "e-manque", "texte": PHRASES["e_manquante"]},
                   "gestes": [x for x in (_la_recherche(place, dossier, titre_du_dossier, classe="bouton", bouton=gestes.GESTES["chercher"]),) if x]}]
    elif not _sous_condition(a):
        dite = PHRASES["retiree_de"].format(titre=titre_du_dossier) if place.retirees else COURT_NON_RELIE
        lignes = [{"genre": "piece", "icone": "autre", "titre": a.libelle, "href": "", "l2": dite, "date": "", "prof": prof,
                   "classe": "gp-non-lue", "loi": loi, "etat": {"classe": "e-rien", "texte": PHRASES["e_non_lue"]},
                   "gestes": [x for x in (_la_recherche(place, dossier, titre_du_dossier, classe="bouton", bouton=gestes.GESTES["chercher"]),) if x]}]
    else:
        detail = PHRASES["par_resolution"] if a.par_resolution else PHRASES["non_lue_detail"]
        lignes = [{"genre": "piece", "icone": "autre", "titre": a.libelle, "href": "", "l2": detail, "date": "", "prof": prof,
                   "classe": "gp-non-lue", "loi": loi, "etat": {"classe": "e-rien", "texte": PHRASES["e_non_lue"], "pourquoi": PHRASES["non_lue_survol"]}}]
    for p, raison in place.ecartees:
        lignes.append(_ligne_de_piece(p, prof=prof + 1, classe="gp-ecartee", l2=_l2_piece(p, PHRASES["raison"].format(raison=raison) if raison else ""),
                                      etat={"classe": "e-rien", "texte": PHRASES["ecartee"]}, gestes=gestes.geste_d_une_ecartee(dossier, a.cle, p.doc_id)))
    if place.gardee_perdue is not None:
        perdue = place.gardee_perdue
        mention = PHRASES["a_la_corbeille"] if place.gardee_perdue_motif == lec.MOTIF_CORBEILLE else PHRASES["retiree_de"].format(titre=titre_du_dossier)
        lignes.append(_ligne_de_piece(perdue, prof=prof + 1, classe="gp-ecartee", l2=_l2_piece(perdue, ""), etat={"classe": "e-rien", "texte": mention}))
    return lignes


def _lignes_du_dossier(dos: lec.Dossier) -> list[dict[str, Any]]:
    lignes: list[dict[str, Any]] = []
    racines = [p for p in dos.places if not p.attendue.sous]
    for place in racines:
        lignes += _lignes_de_la_place(place, 0, dos.ancre, _titre_du_dossier(dos))
        for enfant in (p for p in dos.places if p.attendue.sous == place.attendue.cle):
            lignes += _lignes_de_la_place(enfant, 1, dos.ancre, _titre_du_dossier(dos))
    return lignes


def _arbre(lecture: lec.Lecture, noeud: str) -> list[dict[str, Any]]:
    genre, _, cle = noeud.partition(":")
    dossier_ouvert = next((dos for dos in lecture.dossiers if genre == "dossier" and dos.ancre == cle), None)
    type_ouvert = cle if genre == "type" else (dossier_ouvert.type if dossier_ouvert else "")

    def n(href_noeud: str, icone: str, libelle: str, compte: int | None, niveau: int) -> dict[str, Any]:
        return {"icone": icone, "libelle": libelle, "compte": compte, "niveau": niveau, "href": _adresse(href_noeud), "courant": noeud == href_noeud}

    noeuds = [n(RACINE, "dossier-ouvert", PHRASES["racine"], len(lecture.dossiers), 0)]
    for type_cle, groupe in GROUPES.items():
        de_ce_type = _tri([dos for dos in lecture.dossiers if dos.type == type_cle])
        noeuds.append(n("type:" + type_cle, "dossier-ouvert" if type_ouvert == type_cle else "dossier", groupe, len(de_ce_type), 1))
        if type_ouvert == type_cle:
            noeuds += [n("dossier:" + dos.ancre, "dossier", _titre_du_dossier(dos), None, 2) for dos in de_ce_type]
    noeuds.append({"titre": PHRASES["a_faire"]})
    for etat, mot in A_FAIRE:
        noeuds.append(n("afaire:" + etat, "autre", mot, sum(1 for dos in lecture.dossiers if dos.compte()[etat]), 1))
    noeuds.append({"titre": PHRASES["rangement"]})
    noeuds.append(n("ranger", "dossier", PHRASES["a_ranger"], len(lecture.a_ranger), 1))
    noeuds.append(n("corbeille", "dossier", PHRASES["corbeille"], len(lecture.corbeille), 1))
    return noeuds


def _chemin(lecture: lec.Lecture, noeud: str) -> tuple[list[dict[str, str]], str]:
    genre, _, cle = noeud.partition(":")
    fil = [{"libelle": PHRASES["racine"], "href": _adresse()}]
    haut = ""
    if genre == "type":
        fil.append({"libelle": GROUPES[cle], "href": ""})
    elif genre == "dossier":
        dos = next(x for x in lecture.dossiers if x.ancre == cle)
        fil += [{"libelle": GROUPES[dos.type], "href": _adresse("type:" + dos.type)}, {"libelle": _titre_du_dossier(dos), "href": ""}]
        haut = _adresse("type:" + dos.type)
    elif genre == "afaire":
        fil.append({"libelle": dict(A_FAIRE)[cle], "href": ""})
    elif noeud in ("ranger", "corbeille"):
        fil.append({"libelle": PHRASES["a_ranger"] if noeud == "ranger" else PHRASES["corbeille"], "href": ""})
    if noeud != RACINE and not haut:
        haut = _adresse()
    return fil, haut


def _lignes_a_ranger(lecture: lec.Lecture) -> list[dict[str, Any]]:
    titres = {dos.ancre: _titre_du_dossier(dos) for dos in lecture.dossiers}
    lignes = []
    for r in lecture.a_ranger:
        detail = PHRASES["retiree_de"].format(titre=titres.get(r.retiree_de, "")) + (" · " + PHRASES["raison"].format(raison=r.raison) if r.raison else "") \
            if r.retiree_de else ""
        lignes.append(_ligne_de_piece(r.piece, l2=_l2_piece(r.piece, detail), etat={"classe": "e-verif", "texte": PHRASES["sans_dossier"]},
                                      gestes=[x for x in (_le_menu(r.piece, "", None),) if x]))
    return lignes


def _lignes_corbeille(lecture: lec.Lecture) -> list[dict[str, Any]]:
    return [_ligne_de_piece(p, classe="gp-ecartee", l2=_l2_piece(p, PHRASES["corbeille_detail"]), etat={"classe": "e-rien", "texte": PHRASES["a_la_corbeille"]})
            for p in lecture.corbeille]


def _bannieres(dos: lec.Dossier, lecture: lec.Lecture) -> list[dict[str, Any]]:
    titres = {x.ancre: _titre_du_dossier(x) for x in lecture.dossiers}
    out: list[dict[str, Any]] = []
    for a in (a for a in lecture.annulations if a.cible == dos.ancre):
        date = PHRASES["du_jour"].format(jour=date_lisible(a.date)) if a.date else ""
        phrase = PHRASES["phrase_ag_annulee"].format(jour=date) if a.tout else _plur(
            PHRASES["phrase_resolutions_annulees"], len(a.resolutions), liste=_numeros(a.resolutions), jour=date)
        out.append({"classe": "annul", "texte": phrase + ".", "lien": {"texte": PHRASES["ouvrir_le_jugement"], "href": chemin_de_piece(a.piece.doc_id)} if a.piece else None})
    for a in (a for a in lecture.annulations if a.jugement == dos.ancre):
        suite = PHRASES["jugement_vise_tout"] if a.tout else _plur(PHRASES["jugement_vise_resolutions"], len(a.resolutions), liste=_numeros(a.resolutions))
        out.append({"classe": "info", "texte": PHRASES["jugement_vise"], "lien": {"texte": titres.get(a.cible, ""), "href": _adresse("dossier:" + a.cible)}, "apres": suite})
    return out


def construire(instance: Any, params: dict[str, Any]) -> dict[str, Any]:
    lecture = lec.lire(instance)
    bannieres: list[dict[str, Any]] = []
    noeud = _noeud(params, lecture)
    genre, _, cle = noeud.partition(":")
    if genre == "dossier":
        dos = next(x for x in lecture.dossiers if x.ancre == cle)
        lignes, forme = _lignes_du_dossier(dos), "piece"
        bannieres = _bannieres(dos, lecture)
    elif noeud == "ranger":
        lignes, forme = _lignes_a_ranger(lecture), "piece"
    elif noeud == "corbeille":
        lignes, forme = _lignes_corbeille(lecture), "piece"
    else:
        dossiers = list(lecture.dossiers)
        if genre == "type":
            dossiers = [x for x in dossiers if x.type == cle]
        elif genre == "afaire":
            dossiers = [x for x in dossiers if x.compte()[cle]]
        lignes, forme = [_ligne_de_dossier(x, [a for a in lecture.annulations if a.cible == x.ancre]) for x in _tri(dossiers)], "dossier"
    fil, haut = _chemin(lecture, noeud)
    vide = ""
    if not lignes:
        vide = PHRASES["sans_ancres"] if lecture.sans_ancres and forme == "dossier" else (
            PHRASES["aucune_decision"] if forme == "dossier" else PHRASES["rien_ici"])
    return {"noeud": noeud, "arbre": _arbre(lecture, noeud), "fil": fil, "haut": haut, "lignes": lignes, "vide": vide,
            "avertissement": PHRASES["sans_registre"] if lecture.sans_registre else "", "annonce": _annonce(params, lecture), "bannieres": bannieres}


def _annonce(params: dict[str, Any], lecture: lec.Lecture) -> dict[str, Any] | None:
    titres = {p.doc_id: _libelle_piece(p) for p in (*lecture.corbeille, *(r.piece for r in lecture.a_ranger),
              *(x for dos in lecture.dossiers for pl in dos.places for x in (*pl.presentes, *(e for e, _ in pl.ecartees), *([pl.gardee] if pl.gardee else []))))}
    roles = {(dos.ancre, pl.attendue.cle): pl.attendue.libelle for dos in lecture.dossiers for pl in dos.places}
    return gestes.annonce(params, titres, roles)
