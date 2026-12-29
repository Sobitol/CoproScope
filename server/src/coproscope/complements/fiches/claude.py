# -*- coding: utf-8 -*-
from __future__ import annotations

from ...ia_scope.relais.lancement import trouver_le_cli
from ..fiche import ABSENT, INUTILISABLE, PRESENT, RAISON_RECHERCHE_REFUSEE, Commande, Contexte, Etat, Fiche


def reconnaitre(contexte: Contexte) -> Etat:
    try:
        trouve = trouver_le_cli(contexte.env)
    except OSError:
        return Etat(INUTILISABLE, raison=RAISON_RECHERCHE_REFUSEE)
    return Etat(PRESENT, version="non lue") if trouve else Etat(ABSENT)


FICHE = Fiche(
    identifiant="claude",
    nom="Assistant Claude",
    phrase="Poser vos questions à un assistant. Il faut un abonnement Claude payant.",
    editeur="Anthropic",
    licence="Tous droits réservés, conditions commerciales d'Anthropic",
    source="https://code.claude.com/docs/en/setup",
    poids="environ 330 Mo sur le disque par version, et il en garde plusieurs",
    reconnaitre=reconnaitre,
    voie=Commande(("powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                   "irm https://claude.ai/install.ps1 | iex")),
)
