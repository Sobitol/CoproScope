from __future__ import annotations

import sqlite3
from contextlib import closing, suppress
from pathlib import Path

from . import Tenu

AUTEUR = "mise à niveau de CoproScope"
SUFFIXE_DE_GARDE = " - copie avant mise à niveau"
_TENU = {"REGISTRE_OCCUPE", "FICHIER_ANNEXE"}


class NonMisANiveau(RuntimeError):
    pass


def _registre(instance) -> Path | None:
    from ...modules.fichier_coproprietaires.import_commande import ImportRefuse, chemin_du_registre

    try:
        chemin = chemin_du_registre(instance)
    except ImportRefuse:
        return None
    return chemin if chemin.is_file() else None


def en_retard(instance) -> bool:
    from ...modules.fichier_coproprietaires import version_schema

    chemin = _registre(instance)
    if chemin is None:
        return False
    try:
        with closing(sqlite3.connect(f"{chemin.resolve().as_uri()}?mode=ro", uri=True)) as base:
            version, _ = version_schema.version(base)
    except sqlite3.Error:
        return False
    return version is not None and version < version_schema.VERSIONS.get(version_schema.empreinte_du_code(), 0)


def coupe(instance) -> bool:
    from ...modules.fichier_coproprietaires import reprise

    chemin = _registre(instance)
    return chemin is not None and reprise.a_reprendre(chemin)


def reprendre(instance) -> str | None:
    from ...modules.fichier_coproprietaires import reprise

    chemin = _registre(instance)
    if chemin is None:
        return None
    return reprise.reprendre(chemin, dossier_de_garde(instance) if _garde_hors_de_ce_qui_se_lit(instance, chemin) else None)


def dossier_de_garde(instance) -> Path:
    racine = Path(instance.instance_root).resolve()
    return racine.with_name(racine.name + SUFFIXE_DE_GARDE)


def _garde_hors_de_ce_qui_se_lit(instance, chemin: Path) -> bool:
    from ...modules.fichier_coproprietaires.migration_commande import lieux_lus

    garde = dossier_de_garde(instance)
    return not any(garde == lieu or lieu in garde.parents for lieu in lieux_lus(instance, chemin))


def mettre_a_niveau(instance) -> None:
    from ...modules.fichier_coproprietaires import migration

    chemin, garde = _registre(instance), dossier_de_garde(instance)
    if chemin is None:
        return
    if not _garde_hors_de_ce_qui_se_lit(instance, chemin):
        raise NonMisANiveau("GARDE_DANS_CE_QUE_LIT_LE_PRODUIT")
    garde.mkdir(exist_ok=True)
    try:
        codes = {refus.code for refus in migration.migrer(chemin, AUTEUR, garde=garde).refus} - {"DEJA_A_JOUR"}
    finally:
        with suppress(OSError):
            garde.rmdir()
    if codes and codes <= _TENU:
        raise Tenu
    if codes:
        raise NonMisANiveau(", ".join(sorted(codes)))
