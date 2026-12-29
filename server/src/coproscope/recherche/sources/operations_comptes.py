from __future__ import annotations

from typing import Any

from ...core.reconnaissance_des_mots import Nature
from ...modules import _operations as operations
from ...vault import gouvernance_store
from .. import acces
from ..declarations import ABSENTE, ILLISIBLE, LUE, VIDE, ChampDeclare, Etat, Fiche, Source
from ..lecteur import Lecteur
from ._aides import ERREURS_DE_LECTURE, empreinte_de_fichiers, raison_de

CHAMPS = (
    ChampDeclare("nom", Nature.TEXTE, poids=4),
    ChampDeclare("exercice", Nature.TEXTE, poids=1),
)


def lire(instance: Any, lecteur: Lecteur) -> tuple[Etat, list[Fiche]]:
    try:
        acces.exiger_une_regle(lecteur)
    except acces.AucuneRegleDAcces as erreur:
        return Etat(ILLISIBLE, str(erreur)), []
    try:
        gouvernance_store.store_path(instance)
    except gouvernance_store.GouvernanceStoreIndisponible:
        return Etat(ABSENTE, "le coffre local n'est pas déclaré : aucune opération des comptes"), []
    try:
        lignes = operations.operations(instance)
    except ERREURS_DE_LECTURE as erreur:
        return Etat(ILLISIBLE, raison_de(erreur)), []
    if not lignes:
        return Etat(VIDE), []
    fiches = [
        Fiche(cle=o["operation_id"], libelle=o["libelle"], detail=f"exercice {o['exercice']}" if o.get("exercice") else "", lien="",
              valeurs={"nom": o["libelle"], "exercice": o.get("exercice", "")})
        for o in sorted(lignes, key=lambda x: (x.get("ecrit_a", ""), x["operation_id"]), reverse=True)
    ]
    return Etat(LUE), fiches


def empreinte(instance: Any) -> str:
    try:
        chemin = gouvernance_store.store_path(instance)
    except gouvernance_store.GouvernanceStoreIndisponible:
        return "absent"
    return empreinte_de_fichiers(chemin, chemin.with_name(chemin.name + "-wal"))


SOURCE = Source(
    cle="operations_comptes", type="operation", titre="Opérations des comptes", nom_du_type="Opération", champs=CHAMPS, lire=lire, empreinte=empreinte,
)
