# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import Mapping

from . import contenu, historique, schema
from .etats_elements import Lecture, lire
from .lecture import Ligne, Magasin

CASE = "Joindre l'historique de chaque ticket"
PHRASE = "Seuls les échanges et les pièces sont joints, sans ligne qui nomme un copropriétaire, et sans ligne annulée."

ECHANGE = "echange_note"
PIECES_JOINTES = ("piece_demandee", "piece_relancee", "piece_recue", "pas_la_bonne_piece")
PIECES_QUI_RESTENT_AU_CONSEIL = ("piece_creee", "piece_abandonnee")
RELATION_DE_LA_RECEPTION = "apporte_la_piece"
AUCUNE = "aucun échange ni aucune pièce à joindre."
INDENTATION = "  "


def types_de_pieces(types_de_ligne: tuple[str, ...] | list[str] = schema.TYPES_LIGNE) -> list[str]:
    return [t for t in types_de_ligne if "piece" in t]


def _categorie(ligne: Ligne, lecture: Lecture, role: str) -> str:
    return lecture.categories.get(lecture.partie(str(ligne.contenu.get(role, ""))), "")


RESUME_MAX = contenu.CLES_PAR_TYPE[ECHANGE]["resume"].longueur


def _resume_dit(ligne: Ligne) -> str:
    texte = " ".join(str(ligne.contenu.get("resume", "")).split())
    return texte if len(texte) <= RESUME_MAX else ""


def _echange_joint(ligne: Ligne, lecture: Lecture) -> str:
    if any(_categorie(ligne, lecture, role) in schema.CATEGORIES_NON_ATTENDUES for role in ("de", "a")):
        return ""
    dit = historique.resume_d_un_echange(ligne, lecture)
    resume = _resume_dit(ligne) if dit else ""
    return "%s : %s" % (dit, resume) if resume else dit


def _libelle_de_la_piece(lecture: Lecture, element_id: str) -> str:
    creation = next((l for l in lecture.lignes_de_l_element(element_id) if l.type == "piece_creee"), None)
    return str(creation.contenu.get("libelle", "")) if creation is not None else ""


def _dite(nature: str, libelle: str) -> str:
    return "%s (« %s »)" % (nature, libelle) if libelle else nature


def _jj_mm_aaaa(iso: str) -> str:
    return "%s/%s/%s" % (iso[8:10], iso[5:7], iso[:4]) if len(iso) >= 10 else ""


def lignes_jointes(magasin: Magasin, lecture: Lecture, lignes: tuple[historique.LigneHistorique, ...]) -> list[str]:
    pieces_recues = {str((e.decisif or {}).get("lien_id", "")): e.cible[1]
                     for e in lecture.liens_en_vigueur(RELATION_DE_LA_RECEPTION) if e.cible[0] == "piece"}
    avec_ligne = {l.element_id for l in lecture.lignes if l.type == "piece_recue"}
    jointes = []
    for l in lignes:
        if historique.est_retiree(l):
            continue
        dit = ""
        if l.type == ECHANGE:
            ecrite = magasin.ligne(l.cle)
            dit = _echange_joint(ecrite, lecture) if ecrite is not None else ""
        elif l.type in PIECES_JOINTES:
            ecrite = magasin.ligne(l.cle)
            dit = _dite(historique.RESUMES[l.type], _libelle_de_la_piece(lecture, ecrite.element_id) if ecrite is not None else "")
        elif l.nature == historique.NATURE_LIEN and pieces_recues.get(l.identifiant, "") not in avec_ligne | {""}:
            dit = _dite(historique.RESUMES_DES_LIENS[RELATION_DE_LA_RECEPTION],
                        _libelle_de_la_piece(lecture, pieces_recues[l.identifiant]))
        if dit:
            jointes.append("%s : %s" % (_jj_mm_aaaa(l.date), dit) if _jj_mm_aaaa(l.date) else dit)
    return jointes


def blocs(magasin: Magasin, tickets: Mapping[str, str]) -> dict[str, str]:
    if not tickets:
        return {}
    lecture = lire(magasin)
    historiques = historique.historiques_des_tickets(magasin)
    resultat = {}
    for ticket_id, numero in tickets.items():
        jointes = lignes_jointes(magasin, lecture, historiques.get(ticket_id, ()))
        if jointes:
            corps = "".join("%s- %s\n" % (INDENTATION, ligne) for ligne in jointes)
            resultat[ticket_id] = "%sHistorique du ticket %s :\n%s" % (INDENTATION, numero, corps)
        else:
            resultat[ticket_id] = "%sHistorique du ticket %s : %s\n" % (INDENTATION, numero, AUCUNE)
    return resultat
