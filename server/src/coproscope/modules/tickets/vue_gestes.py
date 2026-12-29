# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Callable, Mapping

from . import (attentes, contenu, etats, gestes, gestes_cloture, gestes_liens, gestes_pieces, gestes_relance, historique,
               lecture, schema)
from .contenu import GesteRefuse
from .gestes import Fait
from .vue_retraits import ecarter_le_document, remettre, retirer_lien, retirer_piece

AUTEUR = schema.AUTEUR_PAR_DEFAUT
OBJET_MAX = contenu.CLES_PAR_TYPE["ouverture"]["objet"].longueur
NOTE_MAX = contenu.CLES_PAR_TYPE["note"]["texte"].longueur
DESCRIPTION_MAX = contenu.CLES_PAR_TYPE["description"]["texte"].longueur


@dataclass(frozen=True)
class Choix:
    cle: str
    libelle: str
    intensite: str = ""


@dataclass(frozen=True)
class Champ:
    cle: str
    libelle: str
    genre: str
    requis: bool = False
    borne: int = 0
    choix: tuple[Choix, ...] = ()
    aide: str = ""
    defaut: str = ""

    @property
    def borne_dite(self) -> str:
        return "%d caractères au plus" % self.borne


@dataclass(frozen=True)
class Fenetre:
    cle: str
    titre: str
    question: str
    champs: tuple[Champ, ...]
    bouton: str


NIVEAUX = tuple(Choix("" if n == schema.SANS_NIVEAU else n, schema.LIBELLES_NIVEAUX[n],
                      {"urgent": "plein", "moyennement_urgent": "clair", "pas_urgent": "filet"}.get(n, "aucune"))
                for n in schema.ORDRE_DES_NIVEAUX)
TYPES = (Choix("", schema.LIBELLES_TYPES[schema.SANS_TYPE]),
         *(Choix(t, schema.LIBELLES_TYPES[t]) for t in schema.TYPES_TICKET))

CREATION = Fenetre(
    "creer", "Nouveau ticket", "De quoi s'agit-il ?",
    (Champ("objet", "Objet", "texte", requis=True, borne=OBJET_MAX),
     Champ("type", "Type", "choix", choix=TYPES, aide="facultatif"),
     Champ("niveau", "Niveau d'urgence", "choix", choix=NIVEAUX, aide="facultatif, selon le conseil"),
     Champ("jusqu_au", "Urgence jusqu'au", "date", aide="facultatif"),
     Champ("description", "Description, en détail", "long", borne=DESCRIPTION_MAX,
           aide="facultatif : ce qui se passe, où, depuis quand, qui l'a signalé")),
    "Créer le ticket")

def lire(champ: Champ, formulaire: Mapping[str, str]) -> str:
    valeur = str(formulaire.get(champ.cle, "")).strip()
    if champ.requis and not valeur:
        raise GesteRefuse("%s : à remplir" % champ.libelle)
    if champ.borne and len(valeur) > champ.borne:
        raise GesteRefuse("%s : %d caractères au plus" % (champ.libelle, champ.borne))
    if champ.genre == "choix" and valeur and valeur not in {c.cle for c in champ.choix}:
        raise GesteRefuse("%s : choix inconnu" % champ.libelle)
    if champ.genre == "date" and valeur:
        try:
            datetime.strptime(valeur, "%Y-%m-%d")
        except ValueError:
            raise GesteRefuse("%s : date attendue (jour, mois, année)" % champ.libelle) from None
    return valeur


def valeurs(fenetre: "Fenetre", formulaire: Mapping[str, str]) -> dict[str, str]:
    return {c.cle: lire(c, formulaire) for c in fenetre.champs}


def creer(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    v = valeurs(CREATION, formulaire)
    return gestes.ouvrir(instance, v["objet"], v["type"], maintenant=maintenant, auteur=auteur,
                         niveau=v["niveau"], jusqu_au=v["jusqu_au"], description=v["description"])


NOTE = Fenetre(
    "note", "Ajouter ce qui s'est passé", "Qu'est-il arrivé, ou qu'avez-vous constaté ?",
    (Champ("texte", "Ce qui s'est passé", "long", requis=True, borne=NOTE_MAX),
     Champ("date", "Le", "date", aide="facultatif : le jour du fait, s'il n'est pas aujourd'hui")),
    "Ajouter")
PIECE = Fenetre(
    "piece", "Ajouter une pièce", "Quelle pièce manque, ou est demandée ?",
    (Champ("libelle", "La pièce", "texte", requis=True, borne=contenu.CLES_PAR_TYPE["piece_creee"]["libelle"].longueur),
     Champ("demandee_a", "Demandée à", "liste", aide="facultatif")),
    "Ajouter la pièce")
LIEN = Fenetre(
    "lien", "Ajouter un lien", "Avec quel autre ticket ce ticket est-il lié ?",
    (Champ("autre", "L'autre ticket", "liste", requis=True),),
    "Relier")


def fenetre_avec(fenetre: Fenetre, cle: str, choix: tuple[Choix, ...]) -> Fenetre:
    return replace(fenetre, champs=tuple(replace(c, choix=choix) if c.cle == cle else c for c in fenetre.champs))


def _ticket(formulaire: Mapping[str, str]) -> str:
    ticket = str(formulaire.get("ticket", "")).strip()
    if not ticket:
        raise GesteRefuse("Ticket : à préciser")
    return ticket


def noter(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    from . import vue_note

    return vue_note.noter(instance, formulaire, maintenant=maintenant, auteur=auteur)


def piece(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    v = valeurs(PIECE, formulaire)
    return gestes_pieces.creer_piece(instance, _ticket(formulaire), v["libelle"], maintenant=maintenant, auteur=auteur,
                                     demandee_a=v["demandee_a"])


def lier(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    v = valeurs(LIEN, formulaire)
    if v["autre"] == _ticket(formulaire):
        raise GesteRefuse("Lien : un ticket ne se relie pas à lui-même")
    return gestes_liens.relier(instance, _ticket(formulaire), "lie_a", v["autre"], maintenant=maintenant,
                               auteur=auteur)


LIBELLES_CANAUX = {"courriel": "Courriel", "appel": "Téléphone", "courrier": "Courrier", "recommande": "Lettre recommandée",
                   "extranet": "Extranet du syndic", "depot": "Remise en main propre", "reunion": "De vive voix (réunion)",
                   "visite": "De vive voix (visite)", "autre": "Autre", "inconnu": "Je ne sais plus"}
MOT_DU_MOYEN = "Envoyée par"
RELANCE = Fenetre(
    "relance", "Noter une relance au syndic", "Qu'avez-vous envoyé au syndic, et qu'en attendez-vous ?",
    (Champ("canal", MOT_DU_MOYEN, "choix", requis=True, choix=tuple(Choix(c, LIBELLES_CANAUX[c]) for c in schema.CANAUX),
           defaut="courriel"),
     Champ("attendu", "Vous attendez", "choix",
           choix=(Choix("", "Rien de précis"), *(Choix(a, attentes.LIBELLES_ATTENDUS[a]) for a in schema.ATTENDUS))),
     Champ("resume", "En deux mots", "long", borne=contenu.CLES_PAR_TYPE["echange_note"]["resume"].longueur,
           aide="facultatif")),
    "Noter la relance")
CLORE = Fenetre(
    "clore", "Clore le ticket", "Pourquoi ce ticket est-il clos ?",
    (Champ("motif", "Motif", "choix", requis=True,
           choix=tuple(Choix(m, historique.MOTIFS_DITS[m].capitalize()) for m in gestes_cloture.MOTIFS_D_UN_GESTE),
           defaut=gestes_cloture.MOTIFS_D_UN_GESTE[0]),
     Champ("texte", "Un mot de plus", "long", borne=contenu.CLES_PAR_TYPE["cloture"]["texte"].longueur, aide="facultatif")),
    "Clore le ticket")
ROUVRIR = Fenetre(
    "rouvrir", "Rouvrir le ticket", "Pourquoi le rouvrir ?",
    (Champ("raison", "Raison", "long", requis=True, borne=contenu.CLES_PAR_TYPE["reouverture"]["raison"].longueur),),
    "Rouvrir le ticket")


def relancer(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    v = valeurs(RELANCE, formulaire)
    ticket = _ticket(formulaire)
    if lecture.lire(instance).etat == lecture.MAGASIN_ABSENT:
        raise GesteRefuse("Le coffre local de cette copropriété n'est pas déclaré : rien n'a été noté")
    with gestes.geste_avec_roles(instance, maintenant, auteur) as (ecrivain, magasin, roles):
        return gestes.ecrire_echange(
            ecrivain, magasin, ticket, de=roles[attentes.CONSEIL], a=roles[attentes.SYNDIC], canal=v["canal"],
            resume=v["resume"], attendu=v["attendu"])


def clore(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    v = valeurs(CLORE, formulaire)
    return gestes_cloture.clore(instance, _ticket(formulaire), v["motif"], maintenant=maintenant, auteur=auteur,
                                texte=v["texte"])


def rouvrir(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    v = valeurs(ROUVRIR, formulaire)
    return gestes_cloture.rouvrir(instance, _ticket(formulaire), v["raison"], maintenant=maintenant, auteur=auteur)


DESCRIPTION = Fenetre(
    "description", "Décrire le ticket", "Qu'est-ce qui se passe, où, depuis quand ?",
    (Champ("texte", "Description", "long", borne=DESCRIPTION_MAX, aide="facultatif : un champ vide retire la description"),),
    "Enregistrer")
OBJET = Fenetre("objet", "Corriger l'objet", "Quel est le bon objet ?",
                (Champ("objet", "Objet", "texte", requis=True, borne=OBJET_MAX),), "Corriger")
TYPE = Fenetre("type", "Changer le type", "De quel type est ce ticket ?",
               (Champ("type", "Type", "choix", choix=TYPES),), "Enregistrer")
URGENCE = Fenetre("urgence", "Changer l'urgence", "Quel niveau d'urgence donne le conseil ?",
                  (Champ("niveau", "Niveau d'urgence", "choix", choix=NIVEAUX, aide="« Sans niveau » retire le niveau"),
                   Champ("jusqu_au", "Urgence jusqu'au", "date", aide="facultatif")), "Enregistrer")
CHARGE = Fenetre("charge", "Prendre en charge", "Voulez-vous vous occuper de ce ticket ?", (), "Je m'en occupe")
ORIGINES = ("fixée par le conseil", "promise par le syndic", "décidée en assemblée")
ECHEANCE = Fenetre("echeance", "Ajouter une date limite", "Quelle date limite, et d'où vient-elle ?",
                   (Champ("date", "Date limite", "date", requis=True),
                    Champ("origine", "D'où vient cette date", "choix", requis=True,
                          choix=tuple(Choix(o, o.capitalize()) for o in ORIGINES), defaut=ORIGINES[0])),
                   "Ajouter la date")
ACTION = Fenetre("action", "Noter une chose à faire", "Qu'y a-t-il à faire, et pour quand ?",
                 (Champ("texte", "À faire", "texte", requis=True,
                        borne=contenu.CLES_PAR_TYPE["prochaine_action"]["texte"].longueur),
                  Champ("date", "Pour le", "date", aide="facultatif")), "Noter")


def corriger_objet(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    v = valeurs(OBJET, formulaire)
    return gestes.corriger_objet(instance, _ticket(formulaire), v["objet"], maintenant=maintenant, auteur=auteur)


def decrire(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    v = valeurs(DESCRIPTION, formulaire)
    return gestes.decrire(instance, _ticket(formulaire), v["texte"], maintenant=maintenant, auteur=auteur)


def changer_type(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    v = valeurs(TYPE, formulaire)
    return gestes.changer_type(instance, _ticket(formulaire), v["type"], maintenant=maintenant, auteur=auteur)


def changer_urgence(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime,
                    auteur: str = AUTEUR) -> Fait:
    v = valeurs(URGENCE, formulaire)
    if not v["niveau"]:
        if v["jusqu_au"]:
            raise GesteRefuse("Urgence jusqu'au : une fin demande un niveau")
        return gestes_pieces.lever_urgence(instance, _ticket(formulaire), maintenant=maintenant, auteur=auteur)
    return gestes_pieces.declarer_urgence(instance, _ticket(formulaire), niveau=v["niveau"], jusqu_au=v["jusqu_au"],
                                          maintenant=maintenant, auteur=auteur)


def prendre_en_charge(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime,
                      auteur: str = AUTEUR) -> Fait:
    return gestes_pieces.prendre_en_charge(instance, _ticket(formulaire), maintenant=maintenant, auteur=auteur)


def ajouter_echeance(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime,
                     auteur: str = AUTEUR) -> Fait:
    v = valeurs(ECHEANCE, formulaire)
    return gestes_pieces.ecrire_echeance(instance, _ticket(formulaire), v["date"], v["origine"], maintenant=maintenant,
                                         auteur=auteur)


def noter_action(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    v = valeurs(ACTION, formulaire)
    return gestes_pieces.ecrire_prochaine_action(instance, _ticket(formulaire), v["texte"], maintenant=maintenant,
                                                 auteur=auteur, date=v["date"])


ANNULER = Fenetre("annuler", "Retirer une ligne", "Retirer cette ligne de l'historique ?", (), "Retirer la ligne")
ENVOI_PIECE = Fenetre(
    "piece_envoi", "Demander ou relancer une pièce", "Comment l'avez-vous demandée ?",
    (Champ("canal", MOT_DU_MOYEN, "choix", requis=True, choix=RELANCE.champs[0].choix, defaut="courriel"),
     Champ("resume", "En deux mots", "long", borne=RELANCE.champs[2].borne, aide="facultatif")), "Noter")
REGROUPER = Fenetre("regrouper", "Fondre dans un autre ticket", "Dans quel ticket ce sujet est-il déjà suivi ?",
                    (Champ("dans", "Le ticket qui garde le sujet", "liste", requis=True),), "Fondre")


def annuler(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    ligne = str(formulaire.get("ligne", "")).strip()
    if not ligne:
        raise GesteRefuse("Ligne : à préciser")
    return gestes_liens.annuler_ligne(instance, ligne, maintenant=maintenant, auteur=auteur)


def envoi_piece(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    v = valeurs(ENVOI_PIECE, formulaire)
    ticket, piece_id = _ticket(formulaire), str(formulaire.get("piece", "")).strip()
    if not piece_id:
        raise GesteRefuse("Pièce : à préciser")
    magasin = lecture.lire(instance)
    calcul = etats.calculer(magasin, maintenant.date())
    etat = calcul.ticket(ticket)
    piece = next((p for p in (etat.pieces if etat else ()) if p.element_id == piece_id), None)
    if piece is None:
        raise GesteRefuse("Pièce : elle n'est pas dans ce ticket")
    if piece.etat not in schema.PIECES_DUES:
        raise GesteRefuse("Pièce : elle n'est plus à demander")
    with gestes.geste_avec_roles(instance, maintenant, auteur) as (ecrivain, dans_la_transaction, roles):
        echange = gestes.ecrire_echange(
            ecrivain, dans_la_transaction, ticket, de=roles[attentes.CONSEIL],
            a=piece.demandee_a or roles[attentes.SYNDIC], canal=v["canal"], resume=v["resume"], attendu="piece")
    agir = gestes_pieces.demander_piece if piece.etat == "a_demander" else gestes_pieces.relancer_piece
    agir(instance, piece_id, par_ligne=echange.ligne_id, maintenant=maintenant, auteur=auteur)
    return Fait(ligne_id=echange.ligne_id, ticket_id=ticket, element_id=piece_id)


def relancer_le_syndic(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime,
                       auteur: str = AUTEUR) -> Fait:
    return gestes_relance.preparer_relance(instance, _ticket(formulaire), maintenant=maintenant, auteur=auteur)


def cocher_tache(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    ticket, etape = _ticket(formulaire), str(formulaire.get("etape", "")).strip()
    vers = str(formulaire.get("vers", "faite")).strip() or "faite"
    if not etape:
        raise GesteRefuse("Tâche : à préciser")
    if vers not in ("faite", "ouverte"):
        raise GesteRefuse("Tâche : l'état demandé est inconnu")
    etat = etats.calculer(lecture.lire(instance), maintenant.date()).ticket(ticket)
    courante = next((e for e in (etat.etapes if etat else ()) if e.element_id == etape), None)
    if courante is None:
        raise GesteRefuse("Tâche : elle n'est pas dans ce ticket")
    if vers == "ouverte":
        if not courante.franchie_le or not courante.franchie_par_ligne:
            raise GesteRefuse("Tâche : elle n'est pas cochée")
        return gestes_liens.annuler_ligne(instance, courante.franchie_par_ligne, maintenant=maintenant, auteur=auteur)
    if courante.franchie_le:
        raise GesteRefuse("Tâche : elle est déjà cochée")
    return gestes_pieces.franchir_etape(instance, etape, maintenant=maintenant, auteur=auteur)


def panier_partir(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    from . import vue_panier

    return vue_panier.partir(instance, formulaire, maintenant=maintenant, auteur=auteur)


def fondre(instance: Any, formulaire: Mapping[str, str], *, maintenant: datetime, auteur: str = AUTEUR) -> Fait:
    v = valeurs(REGROUPER, formulaire)
    return gestes_cloture.regrouper(instance, _ticket(formulaire), v["dans"], maintenant=maintenant, auteur=auteur)


FENETRES: dict[str, Fenetre] = {f.cle: f for f in (CREATION, NOTE, PIECE, LIEN, RELANCE, CLORE, ROUVRIR, OBJET, DESCRIPTION, TYPE, URGENCE, CHARGE,
                                                     ECHEANCE, ACTION, ANNULER, ENVOI_PIECE, REGROUPER)}
GESTES: dict[str, Callable[..., Fait]] = {"creer": creer, "note": noter, "piece": piece, "lien": lier,
                                       "relance": relancer, "clore": clore, "rouvrir": rouvrir,
                                       "objet": corriger_objet, "description": decrire, "type": changer_type, "urgence": changer_urgence,
                                       "charge": prendre_en_charge, "echeance": ajouter_echeance, "action": noter_action,
                                       "annuler": annuler, "piece_envoi": envoi_piece, "regrouper": fondre,
                                       "relancer_le_syndic": relancer_le_syndic, "tache": cocher_tache,
                                       "panier": panier_partir,
                                       "retirer_lien": retirer_lien, "retirer_piece": retirer_piece,
                                       "ecarter_document": ecarter_le_document, "remettre": remettre}
GESTES_DIRECTS = ("relancer_le_syndic", "tache", "retirer_lien", "retirer_piece", "ecarter_document", "remettre")
FENETRE_DU_GESTE: dict[str, str] = {cle: cle for cle in GESTES}
ONGLET_DU_GESTE: dict[str, str] = {"note": "historique", "piece": "pieces", "lien": "liens", "relance": "historique",
                                "clore": "historique", "rouvrir": "historique", "objet": "historique", "description": "historique",
                                "type": "historique", "urgence": "historique", "charge": "charge",
                                "echeance": "historique", "action": "historique",
                                "annuler": "historique", "piece_envoi": "pieces", "regrouper": "historique",
                                "relancer_le_syndic": "historique", "tache": "historique", "panier": "historique",
                                "retirer_lien": "liens", "retirer_piece": "pieces", "ecarter_document": "pieces",
                                "remettre": "historique"}
FOCUS_APRES_LE_GESTE: dict[str, str] = {"retirer_lien": "ajouter-lien", "retirer_piece": "ajouter-piece",
                                        "ecarter_document": "ajouter-piece"}


def focus_apres(geste: str) -> str:
    cible = FOCUS_APRES_LE_GESTE.get(geste, "")
    return "#" + cible if cible else ""


def suite_du_geste(geste: str, fait: Fait, retour: str) -> str:
    if geste == "creer":
        return "/tickets?fiche=%s" % fait.ticket_id
    onglet = ONGLET_DU_GESTE.get(geste)
    if onglet and retour.startswith("/tickets?fiche="):
        return "%s&onglet=%s" % (retour.split("&onglet=")[0], onglet)
    return retour
