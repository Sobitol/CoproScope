from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import date
from typing import Any

from ..modules import actes_autorisation as A
from ..vault import gouvernance_store
from . import _ecrans_promesses as _promesses
from ._controle_gouvernance_acces_piece import acces_aux_pieces

COFFRE_ABSENT = "coffre_absent"
COFFRE_VIDE = "coffre_vide"
MODELE_NON_ALIMENTE = "modele_non_alimente"
MODELE_VIDE = "modele_vide"
PRET = "pret"

TABLE_CONVOCATIONS = "convocations"


def _compter(chemin: Any, table: str) -> int | None:
    with closing(gouvernance_store._connect(chemin)) as cx:
        try:
            return int(cx.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0])
        except sqlite3.OperationalError:
            return None


def _date_lisible(brut: str) -> str:
    try:
        return date.fromisoformat(str(brut)).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return ""


def nommer_pieces(chemin: Any) -> dict[str, str]:
    with closing(gouvernance_store._connect(chemin)) as cx:
        try:
            lignes = cx.execute(
                f'SELECT doc_id, ag_date, sous_points, origine '
                f'FROM "{TABLE_CONVOCATIONS}" ORDER BY origine'
            ).fetchall()
        except sqlite3.OperationalError:
            return {}

    noms: dict[str, str] = {}
    for ligne in lignes:
        doc_id = str(ligne[0] or "")
        if not doc_id or doc_id in noms:
            continue
        jour = _date_lisible(str(ligne[1] or ""))
        brut = str(ligne[1] or "").strip()
        if jour:
            nom = f"convocation du {jour}"
        elif brut:
            nom = "document dont la date n'a pas pu être lue"
        else:
            nom = "document non daté"
        try:
            lu = int(str(ligne[2] or "0") or 0)
        except ValueError:
            lu = 0
        noms[doc_id] = nom if lu > 0 else nom + ", dont rien n'a été lu"
    return noms


def diagnostiquer(instance: Any) -> dict[str, Any]:
    try:
        chemin = gouvernance_store.store_path(instance)
    except gouvernance_store.GouvernanceStoreIndisponible:
        return {
            "etat": COFFRE_ABSENT,
            "titre": "Le coffre local n'est pas configuré pour cette copropriété.",
            "corps": "Sans coffre local, aucune lecture n'est conservée : l'écran n'a rien à "
                     "montrer, et ce n'est pas un constat sur la copropriété.",
            "geste": "Déclarez « settings.vault.local_root » dans instance.yml, puis redéposez "
                     "un procès-verbal.",
            "resolutions": 0,
            "actes": 0,
            "pieces": {},
            "acces": {},
        }
    if not chemin.exists():
        return {
            "etat": COFFRE_VIDE,
            "titre": "Aucun procès-verbal n'a encore été déposé.",
            "corps": "Le coffre local est déclaré mais vide. C'est le procès-verbal de la "
                     "dernière assemblée qui pose le mandat : sans lui, il n'y a rien à "
                     "contrôler.",
            "geste": "Déposez le procès-verbal de la dernière assemblée.",
            "resolutions": 0,
            "actes": 0,
            "pieces": {},
            "acces": {},
        }

    resolutions = _compter(chemin, gouvernance_store.TABLE_RESOLUTIONS) or 0
    actes = _compter(chemin, A.TABLE_ACTES)
    pieces = nommer_pieces(chemin)
    acces = acces_aux_pieces(instance)

    if actes is None:
        return {
            "etat": MODELE_NON_ALIMENTE,
            "titre": "Le modèle relationnel n'a jamais été alimenté sur cette copropriété.",
            "corps": _corps_non_alimente(resolutions),
            "geste": "Exigence back : écrire le versement du registre des résolutions vers "
                     "« actes_autorisation », avec la portée, le résultat et le montant "
                     "effectif. Tant qu'il n'existe pas, cet écran n'a aucun acte à lire.",
            "resolutions": resolutions,
            "actes": 0,
            "pieces": pieces,
            "acces": acces,
        }
    if not actes:
        return {
            "etat": MODELE_VIDE,
            "titre": "Le modèle relationnel existe et ne contient aucun acte.",
            "corps": _corps_non_alimente(resolutions),
            "geste": "Vérifiez qu'un procès-verbal lisible a été déposé, puis relancez la "
                     "lecture. Si le registre porte des résolutions et le modèle aucun acte, "
                     "c'est le versement entre les deux qui manque.",
            "resolutions": resolutions,
            "actes": 0,
            "pieces": pieces,
            "acces": acces,
        }
    return {
        "etat": PRET,
        "titre": "",
        "corps": "",
        "geste": "",
        "resolutions": resolutions,
        "actes": actes,
        "pieces": pieces,
        "acces": acces,
    }


def _corps_non_alimente(resolutions: int) -> str:
    if resolutions:
        return (
            f"{resolutions} résolutions ont été lues et rangées dans le registre, et "
            "aucune n'a été versée dans le modèle relationnel qui porte les contrôles. "
            "Ce n'est donc pas « aucune rupture » : c'est « aucune lecture à contrôler ». "
            "Les deux se ressemblent à l'écran et ne veulent pas du tout dire la même chose."
        )
    return (
        "Aucune résolution n'est lue au registre, et aucun acte n'est versé dans le "
        "modèle relationnel. Un procès-verbal a peut-être été déposé sans couche texte "
        "lisible : rien n'en a été lu, et rien ne lui est attribué ici."
    )


EXIGENCES_BACK: tuple[tuple[str, str], ...] = (
    ("Lire le montant de chaque décision",
     "La comparaison au seuil se fait depuis le 2026-09-10, mais elle demande deux "
     "montants. Celui de la décision n'est pas toujours lisible : les lignes soumises à "
     "un seuil qui ne le portent pas disent qu'elles ne savent pas, au lieu de conclure "
     "qu'aucune obligation ne s'applique."),
    ("Grouper les factures en marchés",
     "La ligne doit être le marché, pas la facture isolée. L'objet « marché » et sa clé de "
     "regroupement n'existent pas : cinq factures d'entretien produiraient cinq constats."),
    ("Nommer l'auteur d'une conclusion",
     "La conclusion d'un contrôle s'enregistre depuis le 2026-09-09, mais sa colonne "
     "« auteur » reste vide par décision : on ne sait donc pas QUI a conclu, et deux "
     "conclusions successives sur la même ligne sont indiscernables de ce côté. "
     "Voir « RM-2026-0161 »."),
    ("Deux états de résultat qui manquent au modèle",
     "Marquée adoptée sans atteindre la majorité — il faut stocker les voix comptées et la "
     "majorité requise. Et demandée, jamais mise à l'ordre du jour — il faut enregistrer les "
     "demandes d'inscription des copropriétaires, objet qui n'existe pas."),
) + _promesses.exigences()
