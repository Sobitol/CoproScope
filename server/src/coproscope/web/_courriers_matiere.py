# -*- coding: utf-8 -*-

from __future__ import annotations

import csv
import unicodedata
from pathlib import Path
from typing import Any

__all__ = [
    "CHAINE_NON_PASSEE",
    "PRET",
    "RIEN_A_DEMANDER",
    "matiere_de_courriers",
]

CHAINE_NON_PASSEE = "chaine_non_passee"
RIEN_A_DEMANDER = "rien_a_demander"
PRET = "pret"

RAPPORT_DEMANDES = "pieces_a_demander.csv"
RAPPORT_COMPLETUDE = "matrice_completude_documentaire.csv"

_MOTS_PREUVE_ENVOI = ("preuve", "accuse")


def _lignes(chemin: Path) -> list[dict[str, str]]:
    if not chemin.exists() or not chemin.is_file():
        return []
    with chemin.open("r", encoding="utf-8-sig", newline="") as flux:
        return [dict(ligne) for ligne in csv.DictReader(flux)]


def _dossier_rapports(instance: Any | None) -> Path | None:
    if instance is None:
        return None
    try:
        return Path(instance.artifact("reports_dir"))
    except (AttributeError, KeyError, TypeError, ValueError, OSError):
        return None


def _texte(valeur: Any) -> str:
    return str(valeur or "").strip()


def _sans_accent(brut: str) -> str:
    decompose = unicodedata.normalize("NFD", str(brut or "").lower())
    return "".join(c for c in decompose if unicodedata.category(c) != "Mn")


def _brouillon(ligne: dict[str, str], rang: int) -> dict[str, str]:
    statut = _texte(ligne.get("status"))
    return {
        "id": _texte(ligne.get("request_id")) or "DEM-%02d" % rang,
        "subject": _texte(ligne.get("subject")) or "Sujet non lu",
        "piece": _texte(ligne.get("expected_piece")),
        "reason": _texte(ligne.get("reason")),
        "priority": _texte(ligne.get("priority")),
        "status": statut,
        "mandate": _texte(ligne.get("suggested_diligence")),
    }


def matiere_de_courriers(instance: Any | None) -> dict[str, Any]:
    vide = {
        "etat": CHAINE_NON_PASSEE,
        "message": "Les rapports de la chaîne n'ont pas encore été produits "
                   "pour cette copropriété.",
        "action": "Lancez le traitement des documents : c'est lui qui calcule "
                  "les pièces à demander.",
        "brouillons": [], "compte": 0, "haute_priorite": 0,
        "preuves_attendues": [],
    }
    dossier = _dossier_rapports(instance)
    if dossier is None or not dossier.exists():
        return vide

    demandes = _lignes(dossier / RAPPORT_DEMANDES)
    if not demandes:
        return {
            "etat": RIEN_A_DEMANDER,
            "message": "Aucune pièce n'est à demander au syndic aujourd'hui.",
            "action": "Rien à écrire de ce côté. Cette page se remplira si un "
                      "contrôle trouve une pièce manquante.",
            "brouillons": [], "compte": 0, "haute_priorite": 0,
            "preuves_attendues": [],
        }

    brouillons = [_brouillon(l, n) for n, l in enumerate(demandes, start=1)]
    brouillons.sort(key=lambda b: b["priority"] != "P1")

    preuves = [
        {
            "id": _texte(l.get("proof_id")),
            "label": _texte(l.get("expected_label")),
            "status": _texte(l.get("status")),
            "criticality": _texte(l.get("criticality")),
            "reason": _texte(l.get("reason")),
            "rattaches": len([d for d in _texte(l.get("matched_doc_ids")).split(";") if d.strip()]),
        }
        for l in _lignes(dossier / RAPPORT_COMPLETUDE)
        if all(mot in _sans_accent(l.get("expected_label"))
               for mot in _MOTS_PREUVE_ENVOI)
    ]

    return {
        "etat": PRET,
        "message": "",
        "action": "",
        "brouillons": brouillons,
        "compte": len(brouillons),
        "haute_priorite": len([b for b in brouillons if b["priority"] == "P1"]),
        "preuves_attendues": preuves,
    }
