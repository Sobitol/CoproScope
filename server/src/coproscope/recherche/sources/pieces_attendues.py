from __future__ import annotations

from pathlib import Path
from typing import Any

from ...core.reconnaissance_des_mots import Nature
from ...vault.public_read_models import (
    PublicReadModelUnavailable,
    public_reconstruction_db_path,
    read_public_missing_pieces_v1,
)
from ...web.refus_des_regles import ALERTE_COURTE, marque_des_regles, regles_lisibles
from .. import acces
from ..declarations import ABSENTE, ILLISIBLE, LUE, VIDE, ChampDeclare, Etat, Fiche, Source
from ..lecteur import Lecteur
from . import _aides

SANS_PLAFOND = 1_000_000
LIEN = "/pieces?proof=missing"

CHAMPS = (
    ChampDeclare("libellé", Nature.TEXTE, poids=3),
    ChampDeclare("rubrique", Nature.TEXTE, poids=2),
    ChampDeclare("motif", Nature.TEXTE, poids=1),
)


def _chemin_de_la_projection(instance: Any) -> Path | None:
    try:
        return public_reconstruction_db_path(instance)
    except _aides.ERREURS_DE_LECTURE:
        return None


def lire(instance: Any, lecteur: Lecteur) -> tuple[Etat, list[Fiche]]:
    try:
        acces.exiger_une_regle(lecteur)
    except acces.AucuneRegleDAcces as erreur:
        return Etat(ILLISIBLE, str(erreur)), []
    if not regles_lisibles(instance):
        return Etat(ILLISIBLE, ALERTE_COURTE), []
    chemin = _chemin_de_la_projection(instance)
    if chemin is None:
        return Etat(ABSENTE, "aucun coffre local ni base de projection déclarés"), []
    if not Path(chemin).exists():
        return Etat(ABSENTE, "la base de projection n'existe pas encore"), []
    try:
        lignes = read_public_missing_pieces_v1(chemin, limit=SANS_PLAFOND)
    except (PublicReadModelUnavailable, *_aides.ERREURS_DE_LECTURE) as erreur:
        return Etat(ILLISIBLE, _aides.raison_de(erreur)), []
    if not lignes:
        return Etat(VIDE), []
    fiches = [
        Fiche(
            cle=str(ligne["item_id"]),
            libelle=str(ligne.get("expected_piece") or "Pièce attendue"),
            detail=str(ligne.get("rubric_label") or ""),
            lien=LIEN,
            valeurs={"libellé": ligne.get("expected_piece"), "rubrique": ligne.get("rubric_label"), "motif": ligne.get("reason")},
        )
        for ligne in lignes
        if str(ligne.get("item_id") or "").strip()
    ]
    return Etat(LUE if fiches else VIDE), fiches


def empreinte(instance: Any) -> str:
    chemin = _chemin_de_la_projection(instance)
    if chemin is None:
        return "absent" + marque_des_regles(instance)
    return _aides.empreinte_de_fichiers(chemin, Path(f"{chemin}-wal")) + marque_des_regles(instance)


SOURCE = Source(
    cle="pieces_attendues", type="piece_attendue", titre="Pièces attendues", nom_du_type="Pièce attendue",
    champs=CHAMPS, lire=lire, empreinte=empreinte,
)
