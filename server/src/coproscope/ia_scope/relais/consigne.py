# -*- coding: utf-8 -*-
from __future__ import annotations

CONSIGNE = (
    "Tu réponds à une question sur une copropriété INVENTÉE. Tu n'as aucun outil, aucun fichier et aucun dépôt : "
    "le dossier de travail est vide et n'est pas un dépôt. Réponds en français, brièvement, sans inventer de source."
)

ESPACE_DE_LARGEUR_NULLE = "​"


def neutraliser(texte: str) -> str:
    return texte.replace("@", "@" + ESPACE_DE_LARGEUR_NULLE)


def corps_envoye(texte: str) -> bytes:
    return neutraliser(texte).encode("utf-8")
