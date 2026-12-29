# -*- coding: utf-8 -*-
from __future__ import annotations

import datetime as dt
import secrets
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Iterator, Sequence

from ...vault import gouvernance_store
from .. import _ajout_seul as aj
from ..ancres import magasin as ancres_magasin
from ..ancres import schema as ancres_schema
from ..ancres import vocabulaire as ancres_v
from ..tickets.contenu import GesteRefuse
from ..tickets.schema import AUTEUR_PAR_DEFAUT
from . import declaration as d
from . import schema as s
from . import vocabulaire as v
from .etat import EtatDeLAttendue, rejouer


class ChoixRefuse(ValueError):
    pass


@dataclass(frozen=True)
class Passage:

    doc_id: str
    debut: int
    fin: int
    zone: str = ""


def _maintenant() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="microseconds")


@contextmanager
def ouvrir(instance: Any, *, ecrire: bool = True) -> Iterator[sqlite3.Connection | None]:
    try:
        chemin = gouvernance_store.store_path(instance)
    except gouvernance_store.GouvernanceStoreIndisponible:
        if ecrire:
            raise ChoixRefuse("le coffre local n'est pas déclaré : un dossier ne peut pas s'écrire") from None
        yield None
        return
    if not ecrire and not chemin.exists():
        yield None
        return
    with gouvernance_store.connexion(instance) as cx:
        if ecrire:
            s.assurer_tables(cx)
        elif not all(cx.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone()
                     for t in s.TABLES):
            yield None
            return
        yield cx


def _exiger_document(instance: Any, doc_id: str) -> None:
    from ..tickets import note as note_ticket
    try:
        note_ticket._exiger_document(instance, doc_id)
    except GesteRefuse as faute:
        raise ChoixRefuse(str(faute)) from faute


def _entier(valeur: Any, nom: str) -> int:
    try:
        entier = int(valeur)
    except (TypeError, ValueError):
        raise ChoixRefuse(f"La {nom} d'un passage est un numéro de page, jamais un mot.") from None
    if entier < 1:
        raise ChoixRefuse(f"La {nom} d'un passage est une page à partir de 1.")
    return entier


def passage(doc_id: str, debut: Any, fin: Any, zone: str = "") -> Passage:
    premiere, derniere = _entier(debut, "première page"), _entier(fin, "dernière page")
    if derniere < premiere:
        raise ChoixRefuse("Un passage ne se lit pas à l'envers : la dernière page vient après la première.")
    if not (doc_id or "").strip():
        raise ChoixRefuse("Un passage dit de quel document il est : sans document, il n'est pas écrit.")
    return Passage((doc_id or "").strip(), premiere, derniere, (zone or "").strip())


def type_et_nature(cx: sqlite3.Connection, dossier: str) -> tuple[str, str, bool]:
    objet = ancres_magasin.lire_objet(cx, dossier)
    if not objet:
        raise ChoixRefuse("Ce dossier n'a pas d'ancre : sans clé qui tient, il n'est pas encore rattachable.")
    if objet["genre_objet"] == ancres_v.GENRE_ASSEMBLEE:
        return d.TYPE_AG, "", False
    if objet["genre_objet"] == ancres_v.GENRE_DOSSIER:
        ligne = aj.ligne(cx.execute(f'SELECT * FROM "{s.TABLE_DOSSIERS}" WHERE dossier=?', (dossier,)).fetchone())
        if not ligne:
            raise ChoixRefuse("Ce dossier n'a pas de type : il ne se range pas encore.")
        return ligne["type"], ligne["nature"], True
    raise ChoixRefuse("Cette ancre n'est pas celle d'un dossier : un dossier est une assemblée ou un dossier créé par une personne.")


def type_et_nature_de(instance: Any, dossier: str) -> tuple[str, str, bool]:
    with ouvrir(instance, ecrire=False) as cx:
        if cx is None:
            raise ChoixRefuse("Aucun dossier n'a jamais été écrit : sans clé qui tient, il n'est pas encore rattachable.")
        return type_et_nature(cx, dossier)


def _verifier_attendue(cx: sqlite3.Connection, dossier: str, attendue: str) -> None:
    type_cle, nature_cle, creee = type_et_nature(cx, dossier)
    cle, _, qualifiant = (attendue or "").partition(":")
    try:
        piece = d.piece_attendue(type_cle, nature_cle, cle, creee_par_une_personne=creee)
    except KeyError as faute:
        raise ChoixRefuse(str(faute.args[0])) from faute
    if piece.par_resolution and not qualifiant:
        raise ChoixRefuse("Cette pièce attendue est une par résolution : dire laquelle (clé:ancre de la résolution).")
    if qualifiant and not piece.par_resolution:
        raise ChoixRefuse("Cette pièce attendue n'est pas une par résolution : pas de qualifiant.")
    if qualifiant:
        _exiger_une_resolution_de(cx, dossier, qualifiant)


def _exiger_une_resolution_de(cx: sqlite3.Connection, dossier: str, qualifiant: str) -> None:
    objet = ancres_magasin.lire_objet(cx, qualifiant)
    if objet.get("genre_objet") != ancres_v.GENRE_RESOLUTION:
        raise ChoixRefuse("Ce qualifiant n'est pas l'ancre d'une résolution connue : une pièce par résolution dit laquelle.")
    if objet.get("cle", "").partition("|")[0] != dossier:
        raise ChoixRefuse("Cette résolution n'est pas celle de l'assemblée de ce dossier.")


def _verifier_la_raison(raison: str, raison_suggeree: str) -> str:
    raison = (raison or "").strip()
    if len(raison) > v.RAISON_MAX:
        raise ChoixRefuse(f"Raison de {len(raison)} caractères, maximum {v.RAISON_MAX} : refusée, jamais tronquée.")
    if raison_suggeree and raison_suggeree not in v.RAISONS_DE_SUGGESTION:
        raise ChoixRefuse(f"Raison {raison_suggeree!r} inconnue. Déclarées : {', '.join(v.RAISONS_DE_SUGGESTION)}.")
    return raison


def creer_dossier(instance: Any, type_cle: str, nature_cle: str, *, titre: str = "", auteur: str = "") -> dict[str, str]:
    try:
        d.type_de(type_cle)
        nature = d.nature_de_dossier(nature_cle)
    except KeyError as faute:
        raise ChoixRefuse(str(faute.args[0])) from faute
    if nature.type != type_cle:
        raise ChoixRefuse(f"La nature {nature_cle!r} n'est pas une nature de « {d.TYPES[type_cle]} ».")
    titre = (titre or "").strip()
    if len(titre) > v.TITRE_MAX:
        raise ChoixRefuse(f"Titre de {len(titre)} caractères, maximum {v.TITRE_MAX} : refusé, jamais tronqué.")
    with ouvrir(instance) as cx, aj.transaction(cx):
        ancre = ancres_magasin.jeton(ancres_v.GENRE_DOSSIER)
        colonnes_ancre = ancres_schema.COLONNES[ancres_schema.TABLE_ANCRES]
        cx.execute(
            f'INSERT INTO "{ancres_schema.TABLE_ANCRES}" ({", ".join(colonnes_ancre)}) VALUES ({",".join("?" * len(colonnes_ancre))})',
            (ancre, ancres_v.GENRE_DOSSIER, ancre, "", ancres_v.PROVENANCE_PERSONNE, ancres_v.REGLE, ancres_magasin.maintenant()))
        ligne = {
            "dossier": ancre, "type": type_cle, "nature": nature_cle, "titre": titre, "origine": v.ORIGINE_HUMAINE,
            "auteur": (auteur or "").strip() or AUTEUR_PAR_DEFAUT, "regle": v.REGLE, "ecrit_a": _maintenant(),
        }
        cx.execute(f'INSERT INTO "{s.TABLE_DOSSIERS}" ({", ".join(s.COLONNES[s.TABLE_DOSSIERS])}) '
                   f'VALUES ({",".join("?" * len(s.COLONNES[s.TABLE_DOSSIERS]))})', tuple(ligne[c] for c in s.COLONNES[s.TABLE_DOSSIERS]))
        return ligne


def _lignes_de(cx: sqlite3.Connection, dossier: str, attendue: str) -> list[dict[str, str]]:
    return [aj.ligne(r) for r in cx.execute(
        f'SELECT * FROM "{s.TABLE_CHOIX}" WHERE dossier=? AND attendue=? ORDER BY rowid', (dossier, attendue))]


@dataclass(frozen=True)
class Etape:

    geste: str
    doc_id: str = ""
    un_passage: Passage | None = None
    raison_suggeree: str = ""
    raison: str = ""


def _inserer(cx: sqlite3.Connection, ligne: dict[str, str]) -> None:
    cx.execute(f'INSERT INTO "{s.TABLE_CHOIX}" ({", ".join(s.COLONNES[s.TABLE_CHOIX])}) '
               f'VALUES ({",".join("?" * len(s.COLONNES[s.TABLE_CHOIX]))})', tuple(ligne[c] for c in s.COLONNES[s.TABLE_CHOIX]))


def ecrire_les_etapes(instance: Any, dossier: str, attendue: str, etapes: Sequence[Etape], *, auteur: str = "",
                      remettre: str = "") -> list[dict[str, str]]:
    etapes = list(etapes)
    if not etapes:
        raise ChoixRefuse("Aucun geste à écrire.")
    prepares: list[tuple[Etape, str, str]] = []
    for etape in etapes:
        raison = _verifier_la_raison(etape.raison, etape.raison_suggeree)
        doc_id = (etape.doc_id or "").strip()
        if etape.geste in v.GESTES_SUR_UNE_PIECE and not doc_id and etape.un_passage is None:
            raise ChoixRefuse("Aucune pièce désignée : un geste garde ou écarte un document ou un passage.")
        if etape.geste == v.GESTE_ECARTE and not (raison or etape.raison_suggeree):
            raise ChoixRefuse("Une pièce écartée dit pourquoi : la raison de CoproScope ou la vôtre.")
        for document in dict.fromkeys(x for x in (doc_id, etape.un_passage.doc_id if etape.un_passage else "") if x):
            _exiger_document(instance, document)
        prepares.append((etape, doc_id, raison))
    ecrit_a = _maintenant()
    with ouvrir(instance) as cx, aj.transaction(cx):
        _verifier_attendue(cx, dossier, attendue)
        avant = rejouer(_lignes_de(cx, dossier, attendue))
        precedente = avant.pile[-1]["choix_id"] if avant.pile else ""
        lignes: list[dict[str, str]] = []
        for etape, doc_id, raison in prepares:
            un_passage = etape.un_passage
            ligne = {
                "choix_id": "%s%s" % (v.PREFIXE_CHOIX, secrets.token_hex(6).upper()),
                "dossier": dossier, "attendue": attendue, "geste": etape.geste, "doc_id": doc_id,
                "passage_doc": un_passage.doc_id if un_passage else "",
                "page_debut": str(un_passage.debut) if un_passage else "",
                "page_fin": str(un_passage.fin) if un_passage else "",
                "zone": un_passage.zone if un_passage else "",
                "raison_suggeree": etape.raison_suggeree, "raison": raison, "designe": precedente,
                "origine": v.ORIGINE_HUMAINE, "auteur": (auteur or "").strip() or AUTEUR_PAR_DEFAUT, "regle": v.REGLE,
                "ecrit_a": ecrit_a,
            }
            _inserer(cx, ligne)
            lignes.append(ligne)
        if remettre and _derniere_ligne_de_retrait(cx, remettre, dossier).get("mouvement") == v.MOUVEMENT_RETIRE:
            _inserer_un_retrait(cx, remettre, dossier, v.MOUVEMENT_REMIS, "", auteur)
        return lignes


def _ecrire_choix(instance: Any, dossier: str, attendue: str, geste: str, *, doc_id: str = "", un_passage: Passage | None = None,
                  raison_suggeree: str = "", raison: str = "", auteur: str = "") -> dict[str, str]:
    return ecrire_les_etapes(instance, dossier, attendue, [Etape(geste, doc_id, un_passage, raison_suggeree, raison)], auteur=auteur)[0]


def garder(instance: Any, dossier: str, attendue: str, *, doc_id: str = "", un_passage: Passage | None = None,
           raison_suggeree: str = "", auteur: str = "") -> dict[str, str]:
    return _ecrire_choix(instance, dossier, attendue, v.GESTE_GARDE, doc_id=doc_id, un_passage=un_passage,
                         raison_suggeree=raison_suggeree, auteur=auteur)


def ecarter(instance: Any, dossier: str, attendue: str, doc_id: str, *, raison_suggeree: str = "", raison: str = "",
            auteur: str = "") -> dict[str, str]:
    return _ecrire_choix(instance, dossier, attendue, v.GESTE_ECARTE, doc_id=doc_id, raison_suggeree=raison_suggeree,
                         raison=raison, auteur=auteur)


def repondre_au_doublon(instance: Any, dossier: str, attendue: str, *, meme_piece: bool, doc_id: str, un_passage: Passage,
                        auteur: str = "") -> dict[str, str]:
    geste = v.GESTE_MEME_PIECE if meme_piece else v.GESTE_PIECES_DISTINCTES
    return _ecrire_choix(instance, dossier, attendue, geste, doc_id=doc_id, un_passage=un_passage, auteur=auteur)


def defaire(instance: Any, dossier: str, attendue: str, *, auteur: str = "") -> dict[str, str]:
    with ouvrir(instance) as cx, aj.transaction(cx):
        _verifier_attendue(cx, dossier, attendue)
        avant = rejouer(_lignes_de(cx, dossier, attendue))
        if not avant.pile:
            raise ChoixRefuse("Aucun geste à défaire sur cette pièce attendue.")
        ligne = {c: "" for c in s.COLONNES[s.TABLE_CHOIX]}
        ligne.update(
            choix_id="%s%s" % (v.PREFIXE_CHOIX, secrets.token_hex(6).upper()), dossier=dossier, attendue=attendue,
            geste=v.GESTE_DEFAIT, designe=avant.pile[-1]["choix_id"], origine=v.ORIGINE_HUMAINE,
            auteur=(auteur or "").strip() or AUTEUR_PAR_DEFAUT, regle=v.REGLE, ecrit_a=_maintenant())
        cx.execute(f'INSERT INTO "{s.TABLE_CHOIX}" ({", ".join(s.COLONNES[s.TABLE_CHOIX])}) '
                   f'VALUES ({",".join("?" * len(s.COLONNES[s.TABLE_CHOIX]))})', tuple(ligne[c] for c in s.COLONNES[s.TABLE_CHOIX]))
        return ligne


REFUS_GESTE_DEPASSE = "Ce geste est déjà défait, ou un autre a été fait depuis : rien n'a changé."


def _reperes(cx: sqlite3.Connection, dossier: str, attendue: str) -> tuple[str, str]:
    pile = rejouer(_lignes_de(cx, dossier, attendue)).pile
    retrait = aj.ligne(cx.execute(f'SELECT * FROM "{s.TABLE_RETRAITS}" WHERE dossier=? ORDER BY rowid DESC LIMIT 1', (dossier,)).fetchone())
    return (pile[-1]["choix_id"] if pile else ""), retrait.get("retrait_id", "")


def reperes(instance: Any, dossier: str, attendue: str) -> tuple[str, str]:
    with ouvrir(instance, ecrire=False) as cx:
        return _reperes(cx, dossier, attendue) if cx is not None else ("", "")


def _exiger_le_dernier(cx: sqlite3.Connection, dossier: str, attendue: str, si_dernier: tuple[str, str] | None) -> None:
    if si_dernier is not None and si_dernier != _reperes(cx, dossier, attendue):
        raise ChoixRefuse(REFUS_GESTE_DEPASSE)


def defaire_le_geste(instance: Any, dossier: str, attendue: str, *, auteur: str = "", retirer_a_nouveau: str = "",
                     si_dernier: tuple[str, str] | None = None) -> list[dict[str, str]]:
    with ouvrir(instance) as cx, aj.transaction(cx):
        _verifier_attendue(cx, dossier, attendue)
        _exiger_le_dernier(cx, dossier, attendue, si_dernier)
        pile = rejouer(_lignes_de(cx, dossier, attendue)).pile
        if not pile:
            raise ChoixRefuse("Aucun geste à défaire sur cette pièce attendue.")
        du_geste = [l for l in pile if l["designe"] == pile[-1]["designe"]]
        if retirer_a_nouveau and not any(l["geste"] == v.GESTE_GARDE and l["doc_id"] == retirer_a_nouveau for l in du_geste):
            raise ChoixRefuse("Ce n'est plus le dernier geste de cette pièce attendue : rien n'est défait.")
        ecrit_a, ecrites = _maintenant(), []
        for cible in reversed(du_geste):
            ligne = {c: "" for c in s.COLONNES[s.TABLE_CHOIX]}
            ligne.update(
                choix_id="%s%s" % (v.PREFIXE_CHOIX, secrets.token_hex(6).upper()), dossier=dossier, attendue=attendue,
                geste=v.GESTE_DEFAIT, designe=cible["choix_id"], origine=v.ORIGINE_HUMAINE,
                auteur=(auteur or "").strip() or AUTEUR_PAR_DEFAUT, regle=v.REGLE, ecrit_a=ecrit_a)
            _inserer(cx, ligne)
            ecrites.append(ligne)
        if retirer_a_nouveau and _derniere_ligne_de_retrait(cx, retirer_a_nouveau, dossier).get("mouvement") == v.MOUVEMENT_REMIS:
            avant = aj.ligne(cx.execute(f'SELECT * FROM "{s.TABLE_RETRAITS}" WHERE doc_id=? AND dossier=? AND mouvement=? ORDER BY rowid DESC LIMIT 1',
                                        (retirer_a_nouveau, dossier, v.MOUVEMENT_RETIRE)).fetchone())
            _inserer_un_retrait(cx, retirer_a_nouveau, dossier, v.MOUVEMENT_RETIRE, avant.get("raison", ""), auteur)
        return ecrites


def etat_de_l_attendue(instance: Any, dossier: str, attendue: str) -> EtatDeLAttendue:
    with ouvrir(instance, ecrire=False) as cx:
        return rejouer(_lignes_de(cx, dossier, attendue)) if cx is not None else EtatDeLAttendue()


def _derniere_ligne_de_retrait(cx: sqlite3.Connection, doc_id: str, dossier: str) -> dict[str, str]:
    return aj.ligne(cx.execute(
        f'SELECT * FROM "{s.TABLE_RETRAITS}" WHERE doc_id=? AND dossier=? ORDER BY rowid DESC LIMIT 1',
        (doc_id, dossier)).fetchone())


def _mouvement_de_retrait(instance: Any, doc_id: str, dossier: str, mouvement: str, raison: str, auteur: str,
                          attendue: str = "", si_dernier: tuple[str, str] | None = None) -> dict[str, str]:
    doc_id, raison = (doc_id or "").strip(), (raison or "").strip()
    if len(raison) > v.RAISON_MAX:
        raise ChoixRefuse(f"Raison de {len(raison)} caractères, maximum {v.RAISON_MAX} : refusée, jamais tronquée.")
    if not doc_id:
        raise ChoixRefuse("Aucune pièce désignée : sans identifiant, rien n'est retiré.")
    if mouvement == v.MOUVEMENT_RETIRE:
        _exiger_document(instance, doc_id)
    with ouvrir(instance) as cx, aj.transaction(cx):
        type_et_nature(cx, dossier)
        _exiger_le_dernier(cx, dossier, attendue, si_dernier)
        retiree = _derniere_ligne_de_retrait(cx, doc_id, dossier).get("mouvement") == v.MOUVEMENT_RETIRE
        if mouvement == v.MOUVEMENT_RETIRE and retiree:
            raise ChoixRefuse("Cette pièce est déjà retirée de ce dossier.")
        if mouvement == v.MOUVEMENT_REMIS and not retiree:
            raise ChoixRefuse("Cette pièce n'est pas retirée de ce dossier : rien à remettre.")
        return _inserer_un_retrait(cx, doc_id, dossier, mouvement, raison, auteur)


def _inserer_un_retrait(cx: sqlite3.Connection, doc_id: str, dossier: str, mouvement: str, raison: str, auteur: str) -> dict[str, str]:
    ligne = {
        "retrait_id": "%s%s" % (v.PREFIXE_RETRAIT, secrets.token_hex(6).upper()), "doc_id": doc_id, "dossier": dossier,
        "mouvement": mouvement, "raison": raison, "origine": v.ORIGINE_HUMAINE,
        "auteur": (auteur or "").strip() or AUTEUR_PAR_DEFAUT, "regle": v.REGLE, "ecrit_a": _maintenant(),
    }
    cx.execute(f'INSERT INTO "{s.TABLE_RETRAITS}" ({", ".join(s.COLONNES[s.TABLE_RETRAITS])}) '
               f'VALUES ({",".join("?" * len(s.COLONNES[s.TABLE_RETRAITS]))})', tuple(ligne[c] for c in s.COLONNES[s.TABLE_RETRAITS]))
    return ligne


def retirer_du_dossier(instance: Any, doc_id: str, dossier: str, *, raison: str = "", auteur: str = "") -> dict[str, str]:
    return _mouvement_de_retrait(instance, doc_id, dossier, v.MOUVEMENT_RETIRE, raison, auteur)


def remettre_dans_le_dossier(instance: Any, doc_id: str, dossier: str, *, raison: str = "", auteur: str = "",
                             attendue: str = "", si_dernier: tuple[str, str] | None = None) -> dict[str, str]:
    return _mouvement_de_retrait(instance, doc_id, dossier, v.MOUVEMENT_REMIS, raison, auteur, attendue, si_dernier)


def retiree_du_dossier(instance: Any, doc_id: str, dossier: str) -> bool:
    with ouvrir(instance, ecrire=False) as cx:
        if cx is None:
            return False
        return _derniere_ligne_de_retrait(cx, (doc_id or "").strip(), dossier).get("mouvement") == v.MOUVEMENT_RETIRE
