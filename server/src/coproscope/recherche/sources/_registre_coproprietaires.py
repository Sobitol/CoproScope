from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

from ...modules.fichier_coproprietaires.import_commande import ImportRefuse, chemin_du_registre
from ...modules.fichier_coproprietaires.registre import Registre
from .. import acces
from ..declarations import ABSENTE, ILLISIBLE, LUE, VIDE, Etat, Fiche
from ..lecteur import Lecteur
from ._aides import ERREURS_DE_LECTURE, empreinte_de_fichiers, raison_de

Fabrique = Callable[[Registre, str, int], list[Fiche]]


def chemin(instance: Any):
    try:
        fichier = chemin_du_registre(instance)
    except ImportRefuse:
        return None, Etat(ABSENTE, "le coffre local n'est pas déclaré : aucun registre des copropriétaires")
    if not fichier.exists():
        return None, Etat(ABSENTE, "aucun registre des copropriétaires dans le coffre")
    return fichier, None


def lire_le_registre(instance: Any, lecteur: Lecteur, fabriquer: Fabrique) -> tuple[Etat, list[Fiche]]:
    try:
        acces.exiger_une_regle(lecteur)
    except acces.AucuneRegleDAcces as erreur:
        return Etat(ILLISIBLE, str(erreur)), []
    fichier, absente = chemin(instance)
    if absente is not None:
        return absente, []
    try:
        registre = Registre(fichier, lecture_seule=True)
        try:
            tete = registre.tete()
            if tete is None:
                return Etat(VIDE), []
            fiches = fabriquer(registre, date.today().isoformat(), tete["tx_id"])
        finally:
            registre.db.close()
    except ERREURS_DE_LECTURE as erreur:
        return Etat(ILLISIBLE, raison_de(erreur)), []
    return (Etat(LUE), fiches) if fiches else (Etat(VIDE), [])


def empreinte(instance: Any) -> str:
    fichier, absente = chemin(instance)
    if absente is not None:
        return "absent"
    return empreinte_de_fichiers(fichier) + "|" + date.today().isoformat()
