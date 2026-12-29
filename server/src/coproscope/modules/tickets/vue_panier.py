# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Any, Mapping

from . import lecture, panier, schema, vue_historique_joint
from .contenu import GesteRefuse
from .gestes import AUTEUR, Fait
from .vue_gestes import LIBELLES_CANAUX, MOT_DU_MOYEN, NOTE, lire

PREFIXE_PIECE, PREFIXE_RELANCE = "piece_", "relance_"
NOM = "Pièces à demander au syndic"
NOM_ACCESSIBLE = NOM + ", depuis les tickets"
PHRASE = ("Pour l'instant, ce panier ne reçoit que les pièces demandées depuis les tickets. Les pièces manquantes relevées "
          "ailleurs dans CoproScope n'y sont pas encore : voir")
LIEN_PIECES_MANQUANTES = "Pièces manquantes"
ADRESSE_PIECES_MANQUANTES = "/pieces?proof=missing"
VIDE = "Le panier est vide : rien à demander au syndic pour l'instant."
ENTETE = "Bonjour,\n\nLe conseil syndical vous adresse la demande suivante.\n\nNouvelles demandes :\n"
PIED = "\nMerci de nous transmettre ces éléments.\n\nLe conseil syndical"
TEXTE_D_UNE_RELANCE_SANS_PIECE = "Relance : où en est l'intervention ?"
CANAL_PAR_DEFAUT = "courriel"
RIEN_COCHE = "Panier : cochez au moins une ligne avant de noter l'envoi"
JOUR = "{jour}"
CANAUX_DU_PANIER = tuple((c, LIBELLES_CANAUX[c]) for c in ("courriel", "courrier", "recommande", "extranet", "depot", "autre"))


def jj_mm_aaaa(iso: str) -> str:
    return "%s/%s/%s" % (iso[8:10], iso[5:7], iso[:4]) if len(iso) >= 10 else ""


@dataclass(frozen=True)
class LigneDuPanier:
    champ: str
    genre: str
    ticket_id: str
    numero: str
    objet: str
    libelle: str
    texte: str
    ecrira: str
    au_panier_le_iso: str = ""
    au_panier_le: str = ""
    historique: str = ""


@dataclass(frozen=True)
class PagePanier:
    lignes: tuple[LigneDuPanier, ...]
    retirees: tuple[str, ...]
    source: str
    nom: str = NOM
    nom_accessible: str = NOM_ACCESSIBLE
    phrase: str = PHRASE
    lien_pieces_manquantes: str = LIEN_PIECES_MANQUANTES
    adresse_pieces_manquantes: str = ADRESSE_PIECES_MANQUANTES
    vide_dit: str = VIDE
    entete: str = ENTETE
    pied: str = PIED
    canal_par_defaut: str = CANAL_PAR_DEFAUT
    aujourdhui: str = ""
    jeton_du_jour: str = JOUR
    canaux: tuple[tuple[str, str], ...] = CANAUX_DU_PANIER
    mot_du_moyen: str = MOT_DU_MOYEN
    joindre: str = vue_historique_joint.CASE
    joindre_dit: str = vue_historique_joint.PHRASE

    @property
    def nombre(self) -> int:
        return len(self.lignes)


def _dans_le_ticket(numero: str, objet: str) -> str:
    return "ticket %s, %s" % (numero, objet)


def _ligne_de_piece(p: panier.PieceAEnvoyer) -> LigneDuPanier:
    return LigneDuPanier(PREFIXE_PIECE + p.piece_id, "piece", p.ticket_id, p.numero, p.objet, p.libelle,
                         "- %s (%s)" % (p.libelle, _dans_le_ticket(p.numero, p.objet)),
                         "ticket %s : « %s » devient « demandée le %s »" % (p.numero, p.libelle, JOUR),
                         p.au_panier_depuis, jj_mm_aaaa(p.au_panier_depuis))


def _ligne_de_relance(r: panier.RelanceAuPanier) -> LigneDuPanier:
    if r.attend_une_intervention:
        quoi = TEXTE_D_UNE_RELANCE_SANS_PIECE
    else:
        quoi = "Relance : %s" % ", ".join(libelle for _, libelle in r.pieces)
    return LigneDuPanier(PREFIXE_RELANCE + r.ligne_id, "relance", r.ticket_id, r.numero, r.objet, quoi,
                         "- %s (%s)" % (quoi, _dans_le_ticket(r.numero, r.objet)),
                         "ticket %s : la relance est notée comme partie le %s" % (r.numero, JOUR),
                         r.au_panier_depuis, jj_mm_aaaa(r.au_panier_depuis))


def _retiree(r: panier.RelanceRetiree) -> str:
    return "Retirée : plus rien à relancer sur le ticket %s · %s." % (r.numero, r.objet)


def page_du_panier(instance: Any, aujourdhui: date) -> PagePanier | None:
    magasin = lecture.lire(instance) if instance is not None else lecture.Magasin(lecture.MAGASIN_ABSENT)
    if magasin.etat == lecture.MAGASIN_ABSENT:
        return None
    contenu = panier.lire_le_panier(magasin, aujourdhui)
    lignes = tuple(_ligne_de_piece(p) for p in contenu.pieces) + tuple(_ligne_de_relance(r) for r in contenu.relances)
    blocs = vue_historique_joint.blocs(magasin, {l.ticket_id: l.numero for l in lignes})
    lignes = tuple(replace(l, historique=blocs.get(l.ticket_id, "")) for l in lignes)
    return PagePanier(lignes, tuple(_retiree(r) for r in contenu.retirees), contenu.source,
                      aujourdhui=jj_mm_aaaa(aujourdhui.isoformat()))


def _cochees(formulaire: Mapping[str, str], prefixe: str) -> list[str]:
    return [cle[len(prefixe):] for cle, valeur in formulaire.items()
            if cle.startswith(prefixe) and len(cle) > len(prefixe) and str(valeur).strip() == "1"]


def partir(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    pieces, relances = _cochees(formulaire, PREFIXE_PIECE), _cochees(formulaire, PREFIXE_RELANCE)
    if not pieces and not relances:
        raise GesteRefuse(RIEN_COCHE)
    canal = str(formulaire.get("canal", "")).strip() or CANAL_PAR_DEFAUT
    if canal not in schema.CANAUX:
        raise GesteRefuse("Panier : le moyen d'envoi est inconnu")
    date_fait = lire(NOTE.champs[1], formulaire)
    panier.partir(instance, pieces=pieces, relances=relances, canal=canal, maintenant=maintenant, auteur=auteur,
                  date_fait=date_fait)
    return Fait()
