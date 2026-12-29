from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

from .. import zone_synchronisee
from . import export_ecriture, export_regles
from .export_registre import Lecteur
from .import_commande import ImportRefuse, chemin_du_registre
from .migration_commande import lieux_lus
from .registre import Registre
from .version_schema import raison_du_registre


class ExportRefuse(ImportRefuse):
    pass


def lieux_de_l_application() -> list[Path]:
    import coproscope
    paquet = Path(coproscope.__file__).resolve().parent
    depot = next((a for a in paquet.parents if (a / ".git").exists()), paquet.parent)
    lieux = [paquet, depot]
    if getattr(sys, "frozen", False):
        lieux.append(Path(sys.executable).resolve().parent)
    return lieux


def _dans(chemin: Path, lieux) -> bool:
    return any(chemin == lieu or lieu in chemin.parents for lieu in lieux)


def _sortie(instance, registre: Path, sortie) -> Path:
    try:
        chemin = Path(sortie).expanduser().resolve()
    except (OSError, ValueError):
        raise ExportRefuse("fichier de sortie : chemin illisible") from None
    if chemin.exists():
        raise ExportRefuse("fichier de sortie déjà présent : jamais d'écrasement")
    if not chemin.parent.is_dir():
        raise ExportRefuse("fichier de sortie : le dossier n'existe pas (la commande ne crée aucun dossier)")
    if _dans(chemin, lieux_de_l_application()):
        raise ExportRefuse("fichier de sortie dans le dépôt du produit ou le dossier de l'application : il porte des noms en clair")
    if _dans(chemin, lieux_lus(instance, registre)):
        raise ExportRefuse("fichier de sortie dans l'instance lue : la source du registre ne s'écrit pas")
    if zone_synchronisee.raison_de_refus(chemin.parent):
        raise ExportRefuse("fichier de sortie en zone synchronisée ou sur un volume qui n'est pas un disque local : il porte des noms en clair")
    return chemin


def _regles(exclusions):
    if exclusions is None:
        return []
    chemin = Path(exclusions).expanduser().resolve()
    if _dans(chemin, lieux_de_l_application()):
        raise ExportRefuse("fichier de règles dans le dépôt du produit : les règles sont des données de l'instance")
    try:
        return export_regles.lire(chemin)
    except export_regles.RegleRefusee as erreur:
        raise ExportRefuse(str(erreur)) from None


def _lire_le_registre(chemin: Path):
    if not chemin.is_file():
        raise ExportRefuse("registre absent : rien à exporter")
    try:
        R = Registre(chemin, lecture_seule=True)
    except (sqlite3.Error, OSError) as erreur:
        raise ExportRefuse(raison_du_registre(erreur)) from None
    rendu = False
    try:
        anomalies = R.verifier()
        if anomalies:
            raise ExportRefuse(f"chaîne du registre rompue ({len(anomalies)} anomalie(s)) : export refusé")
        tete = R.tete()
        if tete is None:
            raise ExportRefuse("registre sans transaction : rien à exporter")
        lecteur = Lecteur(R, tete["tx_id"])
        noeuds = lecteur.lire()
        rendu = True
        return noeuds, lecteur, R
    except sqlite3.Error as erreur:
        raise ExportRefuse(raison_du_registre(erreur)) from None
    finally:
        if not rendu:
            R.db.close()


def _ecrire(chemin: Path, contenu: bytes):
    cree = fini = False
    try:
        with open(chemin, "xb") as f:
            cree = True
            f.write(contenu)
            f.flush()
            os.fsync(f.fileno())
            fini = True
    except FileExistsError:
        raise ExportRefuse("fichier de sortie déjà présent : jamais d'écrasement") from None
    except OSError as erreur:
        raise ExportRefuse(f"fichier de sortie impossible à écrire ({type(erreur).__name__})") from None
    finally:
        if cree and not fini:
            chemin.unlink(missing_ok=True)


def exporter_fichier(instance, sortie, exclusions=None):
    registre = chemin_du_registre(instance)
    regles = _regles(exclusions)
    chemin = _sortie(instance, registre, sortie)
    noeuds, lecteur, R = _lire_le_registre(registre)
    try:
        try:
            contenu, ecrits, par_regle, cr = export_ecriture.construire(noeuds, regles)
        except export_ecriture.ExportEchoue as erreur:
            raise ExportRefuse(str(erreur)) from None
        rapport = export_ecriture.compte_rendu(lecteur, noeuds, regles, par_regle, ecrits, cr, True)
    finally:
        R.db.close()
    _ecrire(chemin, contenu)
    return 0, rapport
