from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path

from ...vault import gouvernance_store
from . import import_ecriture
from .import_lecture import RAISONS

REGISTRE = "fichier_coproprietaires.sqlite3"
ROLES = ("conseil_syndical", "syndic_benevole", "syndic", "coproprietaire")


class ImportRefuse(Exception):
    pass


def chemin_du_registre(instance):
    try:
        return gouvernance_store.store_path(instance).parent / REGISTRE
    except gouvernance_store.GouvernanceStoreIndisponible:
        raise ImportRefuse("coffre local non déclaré (settings.vault.local_root)") from None


def _lire(fichier):
    try:
        return Path(fichier).read_bytes()
    except FileNotFoundError:
        raise ImportRefuse("fichier introuvable") from None
    except OSError as erreur:
        raise ImportRefuse(f"fichier illisible ({type(erreur).__name__})") from None


def importer_fichier(instance, fichier, auteur, *, essai=False):
    if auteur not in ROLES:
        raise ImportRefuse("rôle hors liste ; rôles admis : " + ", ".join(ROLES))
    chemin = chemin_du_registre(instance)
    contenu = _lire(fichier)
    try:
        if essai and not chemin.exists():
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as dossier:
                cr = import_ecriture.importer(Path(dossier) / REGISTRE, contenu, auteur,
                                              instance_id=instance.instance_id, lieu=Path(dossier), essai=True)
        else:
            chemin.parent.mkdir(parents=True, exist_ok=True)
            cr = import_ecriture.importer(chemin, contenu, auteur, instance_id=instance.instance_id,
                                          lieu=chemin.parent.resolve(), essai=essai)
    except (sqlite3.Error, OSError) as erreur:
        from .version_schema import raison_du_registre
        raise ImportRefuse(raison_du_registre(erreur)) from None
    return cr.code, compte_rendu(cr)


def compte_rendu(cr):
    if not cr.lisible:
        return {"essai": cr.essai, "statut": "illisible", "raison": cr.raison}
    statut = "refuse" if cr.refus else "ecrit" if cr.ecrit else "essai" if cr.essai else "rien_a_ecrire"
    return {
        "essai": cr.essai, "statut": statut, "lues": cr.lues,
        **{nom: dict(getattr(cr, nom)) for nom in ("ecrites", "mises_a_jour", "deja_vues", "fusionnees", "incompletes",
                                                    "cascade", "apres_refus", "valeurs_nouvelles")},
        **{nom: {f"{sorte}.{champ}": n for (sorte, champ), n in sorted(getattr(cr, nom).items())}
           for nom in ("absences", "identites_non_gardees")},
        "refusees": len(cr.refus),
        "refus": [{"ligne": r.ligne, "raison": r.raison, "libelle": RAISONS[r.raison],
                   **({"champ": r.champ} if r.champ else {}), **({"texte": r.texte} if r.texte else {})}
                  for r in cr.refus],
        "controles_apres": cr.controles,
        "anomalies_de_chaine": cr.anomalies_de_chaine,
        "transaction": cr.tx,
        "tete": cr.tete,
    }
