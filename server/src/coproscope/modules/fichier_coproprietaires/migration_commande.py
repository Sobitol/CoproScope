from __future__ import annotations

import sqlite3
from dataclasses import asdict
from pathlib import Path

from . import migration
from .import_commande import ROLES, ImportRefuse, chemin_du_registre

SORTIES = {"migre": 0, "essai": 0, "deja_a_jour": 0, "refuse": 3, "echange_a_controler": 3}


def _textes(valeur):
    if isinstance(valeur, str):
        yield valeur
    elif isinstance(valeur, dict):
        for v in valeur.values():
            yield from _textes(v)
    elif isinstance(valeur, (list, tuple)):
        for v in valeur:
            yield from _textes(v)


def lieux_lus(instance, registre):
    lieux = [Path(instance.instance_root).resolve(), Path(registre).parent.resolve()]
    for texte in _textes(instance.payload):
        try:
            lieu = instance.resolve_path(texte)
            if lieu is not None:
                lieux.append(lieu.resolve())
        except (OSError, ValueError):
            continue
    return lieux


def _statut(cr):
    codes = [r.code for r in cr.refus]
    if cr.echange:
        return "echange_a_controler" if codes else "migre"
    if codes == ["DEJA_A_JOUR"]:
        return "deja_a_jour"
    return "refuse" if codes else "essai"


def migrer_registre(instance, auteur, garde, *, essai=False):
    if auteur not in ROLES:
        raise ImportRefuse("rôle hors liste ; rôles admis : " + ", ".join(ROLES))
    chemin = chemin_du_registre(instance)
    if not chemin.is_file():
        raise ImportRefuse("aucun registre à migrer")
    g = Path(garde).resolve()
    if not g.is_dir():
        raise ImportRefuse("dossier de garde absent ; la commande ne le crée pas")
    if any(g == lieu or lieu in g.parents for lieu in lieux_lus(instance, chemin)):
        raise ImportRefuse("dossier de garde dans ce que lit le produit : l'instance, le dossier du registre ou un "
                           "chemin que déclare sa configuration")
    try:
        cr = migration.migrer(chemin, auteur, essai=essai, garde=g)
    except (sqlite3.Error, OSError) as erreur:
        raise ImportRefuse(f"registre indisponible ({type(erreur).__name__})") from None
    statut = _statut(cr)
    return SORTIES[statut], {"statut": statut, **asdict(cr)}
