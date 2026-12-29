# -*- coding: utf-8 -*-

from __future__ import annotations

import re
from typing import Any

from ._date_candidats import (
    ROLE_DATE,
    annonce_une_emission,
    candidats_du_texte,
    compte_par_role,
    normalise,
    ordre_du_document,
    role_du_candidat,
)

__all__ = [
    "SOURCE_ABSENTE",
    "SOURCE_NOM_DE_FICHIER",
    "SOURCE_TEXTE",
    "date_du_document",
    "SOURCE_AMBIGU",
    "date_lisible_dans",
    "lire_date",
]

SOURCE_TEXTE = "texte"
SOURCE_NOM_DE_FICHIER = "nom_de_fichier"
SOURCE_ABSENTE = ""

_MOTIF = re.compile(r"(20\d{2})[-_. ](0[1-9]|1[0-2])(?:[-_. ](0[1-9]|[12]\d|3[01]))?")


def date_lisible_dans(valeur: str) -> str:
    trouve = _MOTIF.search(str(valeur or ""))
    if not trouve:
        return ""
    annee, mois, jour = trouve.groups()
    return f"{annee}-{mois}-{jour}" if jour else f"{annee}-{mois}"


ZONE_TITRE = 400

ZONE_ENTETE = 1200

SOURCE_AMBIGU = "ambigu"


def lire_date(texte: str, nom_de_fichier: str = "") -> dict[str, Any]:
    brut = str(texte or "")
    normal = normalise(brut)
    tous = candidats_du_texte(normal)
    ecartes = compte_par_role(normal, tous)
    retenus = [c for c in tous if role_du_candidat(normal, c) == ROLE_DATE]
    hypotheses: list[str] = []

    if not retenus:
        depuis_nom = date_lisible_dans(nom_de_fichier)
        return {
            "valeur": depuis_nom,
            "source": SOURCE_NOM_DE_FICHIER if depuis_nom else SOURCE_ABSENTE,
            "chaine": depuis_nom,
            "granularite": "jour" if len(depuis_nom) == 10 else ("mois" if depuis_nom else ""),
            "role_ecartes": {k: v for k, v in ecartes.items() if k != ROLE_DATE},
            "hypotheses": hypotheses,
            "candidats": [],
        }

    ordre = ordre_du_document(retenus)
    if ordre == "presume":
        hypotheses.append(
            "aucune date du document ne tranche l'ordre jour/mois: convention francaise presumee"
        )

    annonces = [c for c in retenus if annonce_une_emission(normal, c)]
    titre = [c for c in retenus if c.debut < ZONE_TITRE]
    en_tete = [c for c in retenus if c.debut < ZONE_ENTETE]
    prefere = titre or annonces or en_tete or retenus

    du_nom = date_lisible_dans(nom_de_fichier)
    if du_nom:
        corrobores = [c for c in prefere if c.valeur == du_nom]
        if corrobores:
            prefere = corrobores

    valeurs = {c.valeur for c in prefere}
    if len(valeurs) > 1:
        return {
            "valeur": "",
            "source": SOURCE_AMBIGU,
            "chaine": "",
            "granularite": "",
            "role_ecartes": {k: v for k, v in ecartes.items() if k != ROLE_DATE},
            "hypotheses": hypotheses,
            "candidats": [{"valeur": c.valeur, "chaine": brut[c.debut:c.fin]} for c in prefere[:6]],
        }

    choisi = prefere[0]
    return {
        "valeur": choisi.valeur,
        "source": SOURCE_TEXTE,
        "chaine": brut[choisi.debut:choisi.fin],
        "granularite": choisi.granularite,
        "role_ecartes": {k: v for k, v in ecartes.items() if k != ROLE_DATE},
        "hypotheses": hypotheses,
        "candidats": [],
    }


def date_du_document(texte: str, nom_de_fichier: str) -> tuple[str, str]:
    lecture = lire_date(texte, nom_de_fichier)
    if lecture["source"] == SOURCE_AMBIGU:
        return "", SOURCE_ABSENTE
    return lecture["valeur"], lecture["source"]


def note_de_date(date: str, source: str, chemin_de_rangement: str) -> str:
    du_rangement = date_lisible_dans(chemin_de_rangement)
    if date:
        if not du_rangement or du_rangement == date:
            return ""
        return (
            f"Date {date} lue dans le {source}; le dossier de rangement en porte "
            f"une autre ({du_rangement}), non retenue: un dossier decrit un "
            f"classement, pas un document."
        )
    if du_rangement:
        return (
            f"Aucune date lisible dans le document ni dans son nom. Le dossier de "
            f"rangement porte {du_rangement}, non retenue: un dossier decrit un "
            f"classement, pas un document."
        )
    return (
        "Aucune date lisible dans le document, dans son nom ni dans son dossier "
        "de rangement. La date reste a etablir a la main: une cellule vide sans "
        "cette phrase se lirait comme une date non cherchee."
    )


def applique_date(row: dict[str, Any], texte: str) -> tuple[str, str]:
    date, source = date_du_document(texte, str(row.get("file_name") or ""))
    return date, source
