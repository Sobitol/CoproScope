# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

PRESENT = "present"
ABSENT = "absent"
INUTILISABLE = "inutilisable"

RAISON_FICHE_ILLISIBLE = "fiche_illisible"
RAISON_FICHIER_MANQUANT = "fichier_manquant"
RAISON_FICHIER_DIFFERENT = "fichier_different"
RAISON_RECHERCHE_REFUSEE = "recherche_refusee"
RAISONS = (RAISON_FICHE_ILLISIBLE, RAISON_FICHIER_MANQUANT, RAISON_FICHIER_DIFFERENT, RAISON_RECHERCHE_REFUSEE)

IDENTIFIANT = re.compile(r"[a-z][a-z0-9-]{0,39}")


@dataclass(frozen=True)
class Etat:
    genre: str
    version: str = ""
    raison: str = ""


@dataclass(frozen=True)
class Contexte:

    dossier_livre: Path | None = None
    dossier_ajouts: Path | None = None
    env: Mapping[str, str] | None = None


@dataclass(frozen=True)
class Commande:
    arguments: tuple[str, ...]
    delai: float = 900.0


@dataclass(frozen=True)
class Archive:
    adresse: str
    taille: int
    sha256: str
    taille_ouverte_max: int
    delai: float = 900.0


@dataclass(frozen=True)
class AVenir:
    phrase: str


@dataclass(frozen=True)
class Fiche:
    identifiant: str
    nom: str
    phrase: str
    editeur: str
    licence: str
    source: str
    poids: str
    reconnaitre: Callable[[Contexte], Etat]
    voie: Commande | Archive | AVenir
    dossier: str = ""

    def __post_init__(self) -> None:
        if not IDENTIFIANT.fullmatch(self.identifiant) or (self.dossier and not IDENTIFIANT.fullmatch(self.dossier)):
            raise ValueError("identifiant de complément refusé")
        if not isinstance(self.voie, (Commande, Archive, AVenir)):
            raise ValueError(f"complément « {self.identifiant} » : voie d'ajout inconnue")
        if isinstance(self.voie, Commande) and not isinstance(self.voie.arguments, tuple):
            raise ValueError(f"complément « {self.identifiant} » : la commande est un tuple d'arguments")
