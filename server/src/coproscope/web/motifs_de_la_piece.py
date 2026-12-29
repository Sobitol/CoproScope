# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from functools import lru_cache
from typing import Mapping

from ..core._marqueurs_de_chemin import CONFIGURATION_LIVREE, marque_dans
from ..core.privacy import TEXT_DIRECT_IDENTIFIER_CATEGORIES, detect_privacy_signals

MOTS_DES_IDENTIFIANTS = {
    "IBAN": "un IBAN",
    "EMAIL": "une adresse électronique",
    "PHONE": "un numéro de téléphone",
    "LOT": "un numéro de lot",
    "ACCOUNT_INDIVIDUAL": "un compte individuel",
    "PERSON_NAME": "un nom de personne",
    "SECURITY_SECRET": "un code d'accès",
    "SIRET": "un numéro SIRET",
}
MOT_PAR_DEFAUT = "une donnée personnelle"

_DOSSIERS_LARGES = ("diffusable", "communicable", "public", "publication", "livrables_coproprietaires")
_FORMES_LIMITEES = {"metadata_only", "aggregation_required"}


@lru_cache(maxsize=1)
def _marqueurs_de_chemin() -> tuple[str, ...]:
    from ..core.privacy import ACCESS_RANK, load_privacy_rules, normalize_college

    regles = load_privacy_rules(CONFIGURATION_LIVREE)
    defaut = ACCESS_RANK[normalize_college(regles.get("default_college"), default="C2_Coproprietaires")]
    marqueurs = [
        str(marqueur).lower()
        for regle in regles.get("path_rules", [])
        if ACCESS_RANK[normalize_college(regle.get("raw_max_college"), default="C2_Coproprietaires")] > defaut
        or regle.get("publication_form") in _FORMES_LIMITEES
        for marqueur in regle.get("markers", [])
    ]
    return tuple(dict.fromkeys([*marqueurs, *_DOSSIERS_LARGES]))


def _lisible(marqueur: str) -> str:
    return marqueur.replace("_", " ").strip()


def _mot_du_signal(categorie: str, valeur: str) -> str:
    if categorie in TEXT_DIRECT_IDENTIFIER_CATEGORIES or categorie in MOTS_DES_IDENTIFIANTS or re.search(r"\d", valeur):
        return MOTS_DES_IDENTIFIANTS.get(categorie, MOT_PAR_DEFAUT)
    return valeur.lower()


def _signaux(texte: str) -> list[tuple[str, str, str]]:
    vus: dict[str, tuple[str, str]] = {}
    for signal in detect_privacy_signals(texte.replace("_", " ")):
        vus.setdefault(signal.category, (_mot_du_signal(signal.category, signal.value), signal.value))
    return [(categorie, mot, valeur) for categorie, (mot, valeur) in vus.items()]


BLOCAGE, REVUE, RESTE = 0, 1, 2


@lru_cache(maxsize=1024)
def _rang_du_texte(texte: str) -> int:
    from ..core.privacy import build_access_policy
    from ..modules.privacyops import _recommandation_de_la_machine

    verdict = build_access_policy({"file_name": texte, "original_path": texte}, "", CONFIGURATION_LIVREE)
    if _recommandation_de_la_machine(verdict)[0] == "BLOQUE":
        return BLOCAGE
    return REVUE if verdict.get("review_required") else RESTE


def _rang_de_categorie(categorie: str) -> int:
    from ..core.privacy import CRITICAL_CATEGORIES, CS_BLOCK_CATEGORIES

    return BLOCAGE if categorie in CS_BLOCK_CATEGORIES else REVUE if categorie in CRITICAL_CATEGORIES else RESTE


def _categories_du_controle(row: Mapping[str, str]) -> list[str]:
    return [morceau.split(":", 1)[0] for morceau in (row.get("screening_signals") or "").split(";") if morceau]


_EN_LIGNE = {"dossier": "dossier « {} »", "nom": "{} (d'après le nom du fichier)", "texte": "{} dans le peu de texte lu"}
_GROUPE = {"dossier": "d'après le dossier", "nom": "d'après le nom du fichier", "texte": "dans le peu de texte lu"}


def _motifs(row: Mapping[str, str]) -> list[tuple[str, str]]:
    chemin = (row.get("original_path") or "").replace("\\", "/")
    dossiers = [segment for segment in chemin.split("/")[:-1] if segment]
    nom = row.get("file_name") or (chemin.split("/")[-1] if chemin else "")
    nom = nom.rsplit(".", 1)[0] if "." in nom else nom
    rangs: dict[tuple[str, str], int] = {}

    def ajouter(source: str, mot: str, rang: int) -> None:
        rangs[(source, mot)] = min(rang, rangs.get((source, mot), RESTE))

    expliquees: set[str] = set()
    marqueurs = _marqueurs_de_chemin()
    for source, texte in [*(("dossier", segment) for segment in dossiers), ("nom", nom)]:
        for marqueur in marqueurs:
            if marque_dans(marqueur, texte):
                ajouter(source, _lisible(marqueur), _rang_du_texte(marqueur))
        for categorie, mot, valeur in _signaux(texte):
            expliquees.add(categorie)
            ajouter(source, mot, _rang_du_texte(valeur))
    for categorie in _categories_du_controle(row):
        if categorie not in expliquees:
            expliquees.add(categorie)
            ajouter("texte", MOTS_DES_IDENTIFIANTS.get(categorie, _mot_de_categorie(categorie)),
                    _rang_de_categorie(categorie))
    return [motif for motif, _rang in sorted(rangs.items(), key=lambda item: item[1])]


def motifs_de_la_piece(row: Mapping[str, str]) -> list[str]:
    return [_EN_LIGNE[source].format(mot) for source, mot in _motifs(row)]


def motifs_groupes(row: Mapping[str, str]) -> list[str]:
    groupes: dict[str, list[str]] = {}
    for source, mot in _motifs(row):
        groupes.setdefault(source, []).append(f"« {mot} »" if source == "dossier" else mot)
    return [f"{_GROUPE[source]} : {', '.join(mots)}" for source, mots in groupes.items()]


def _mot_de_categorie(categorie: str) -> str:
    from ..core.privacy import REGEX_RULES

    for nom, _motif, raison, _confiance in REGEX_RULES:
        if nom == categorie and raison:
            return "un signal « " + raison.replace("_", " ") + " »"
    return MOT_PAR_DEFAUT
