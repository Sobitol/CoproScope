from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from ...core.common import read_csv
from ...modules.fichier_coproprietaires import version_schema
from ...modules.fichier_coproprietaires.import_commande import ImportRefuse, chemin_du_registre
from ...modules.fichier_coproprietaires.registre import Registre


@dataclass(frozen=True)
class Connu:
    lu: bool
    raison: str | None = None
    cles: tuple = ()
    source_id: str | None = None


def documents_du_registre(instance) -> list[dict]:
    try:
        chemin = instance.register("documents")
    except KeyError:
        return []
    return read_csv(Path(chemin))[1]


def document(instance, doc_id: str) -> dict | None:
    return next((ligne for ligne in documents_du_registre(instance) if ligne.get("doc_id") == doc_id), None)


def texte_du_document(instance, ligne: dict) -> str | None:
    brut = (ligne.get("text_path") or "").strip()
    if not brut:
        return None
    chemin = instance.resolve_path(brut.replace("\\", "/"))
    if chemin is None or not Path(chemin).is_file():
        return None
    return Path(chemin).read_text(encoding="utf-8", errors="replace")


def lire_le_registre(instance, empreinte: str) -> Connu:
    try:
        chemin = chemin_du_registre(instance)
    except ImportRefuse:
        return Connu(False, "coffre_non_declare")
    if not chemin.exists():
        return Connu(False, "registre_absent")
    try:
        registre = Registre(chemin, lecture_seule=True)
    except version_schema.RegistreIncompatible as refus:
        return Connu(False, version_schema.raison_du_registre(refus))
    except sqlite3.Error:
        return Connu(False, "registre_illisible")
    try:
        tete = registre.tete()
        if tete is None:
            return Connu(True)
        K = {"K": tete["tx_id"]}
        libelles: dict[str, str] = {}
        for ligne in registre.db.execute(
                f"SELECT x.cle_repartition, x.libelle FROM cles_etats x WHERE {registre._valide('cles_etats')} "
                "ORDER BY x.ligne_id", K).fetchall():
            libelles[ligne[0]] = ligne[1]
        source = registre.db.execute(
            f"SELECT x.source_id FROM lectures_cles x WHERE x.empreinte_piece = :e AND {registre._valide('lectures_cles')} "
            "ORDER BY x.ligne_id LIMIT 1", {**K, "e": empreinte}).fetchone()
        return Connu(True, None, tuple(libelles.items()), source[0] if source else None)
    except sqlite3.Error:
        return Connu(False, "registre_illisible")
    finally:
        registre.db.close()
