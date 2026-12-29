# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Motif:
    statut: int
    phrase: str


REFUS: dict[str, Motif] = {
    "lecteur": Motif(403, "Ce poste n'ouvre pas le panneau de l'IA à cette personne."),
    "eteint": Motif(403, "Le relais de l'IA est éteint : il ne s'allume que par un geste dans le produit."),
    "instance": Motif(403, "Cette copropriété n'est pas déclarée inventée : le relais ne lui envoie rien."),
    "environnement": Motif(403, "Ce poste porte une variable qui ferait passer le relais par une clé ou un autre service : il refuse de partir."),
    "vide": Motif(400, "La question est vide."),
    "taille": Motif(413, "La question dépasse la longueur permise."),
    "forme": Motif(400, "La demande ne se lit pas."),
    "liste": Motif(400, "Ce modèle ou cet effort n'est pas dans la liste fermée du relais."),
    "geste": Motif(403, "Ce choix coûte plus que le choix par défaut : il se confirme d'abord par un geste dans le panneau."),
    "plafond": Motif(429, "Le plafond de questions est atteint."),
    "occupe": Motif(409, "Une question est déjà en cours."),
    "lieu": Motif(503, "Le dossier du relais sur ce poste n'est pas utilisable."),
    "cli": Motif(503, "Le programme d'IA n'est pas installé sur ce poste."),
    "conversation": Motif(404, "Cette conversation n'existe pas."),
    "releve": Motif(503, "Le relevé n'a pas pu être écrit : rien n'est parti."),
    "lancement": Motif(503, "Le programme d'IA n'a pas pu démarrer."),
    "groupe": Motif(503, "Le système a refusé de grouper le programme d'IA : rien n'a tourné."),
}

ARRETS: dict[str, str] = {
    "outil": "Le moteur veut un outil, et aucun outil n'est permis.",
    "inconnu": "Le programme d'IA a rendu un message que le relais ne connaît pas.",
    "trop_gros": "La réponse dépasse la taille permise.",
    "illisible": "Le programme d'IA a rendu une ligne illisible.",
    "delai": "Pas de réponse dans le délai.",
    "sortie": "Le programme d'IA n'a rien répondu.",
    "envoi_interrompu": "La question n'est pas partie en entier : le programme d'IA n'a pas tout lu.",
    "inattendu": "Une panne imprévue du relais a interrompu la question.",
    "erreur_du_cli": "Le programme d'IA a rendu une erreur.",
    "connexion": "La connexion du programme d'IA est à refaire.",
    "plafond_fournisseur": "Le fournisseur du moteur a atteint sa limite d'usage.",
    "page_partie": "La page s'est fermée avant la fin de la réponse.",
    "coupe": "Réponse coupée.",
}

CODES_DE_REFUS: frozenset[str] = frozenset(REFUS)
CODES_D_ARRET: frozenset[str] = frozenset(ARRETS)


def phrase(code: str) -> str:
    if code in REFUS:
        return REFUS[code].phrase
    return ARRETS.get(code, "?")


def statut(code: str) -> int:
    return REFUS[code].statut if code in REFUS else 500


def catalogue() -> dict[str, dict[str, str]]:
    return {"refus": {c: m.phrase for c, m in REFUS.items()}, "arrets": dict(ARRETS)}
