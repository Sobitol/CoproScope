from __future__ import annotations

import hashlib
import os
import secrets
import shutil
import sqlite3
import tempfile
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager, suppress
from pathlib import Path

from ...core import verrou_entre_programmes
from .. import zone_synchronisee
from . import version_schema
from .registre import Registre

REPARE = "REPARE"
REPARE_ORIGINAL_GARDE = "REPARE_ORIGINAL_GARDE"
JOURNAL_SANS_EFFET = "JOURNAL_SANS_EFFET"
OCCUPE = "OCCUPE"
HORS_DU_POSTE = "HORS_DU_POSTE"
AUTRE_LIGNEE = "AUTRE_LIGNEE"
NON_REPARABLE = "NON_REPARABLE"

_PREFIXE = ".reprise-"
_ATTENTE = 1.0
_FAUTES = (OSError, sqlite3.Error, ValueError, TypeError, LookupError)
_TENUE = {"SQLITE_BUSY", "SQLITE_LOCKED"}


def journal_de(base: Path) -> Path:
    return base.with_name(base.name + "-journal")


def _restes(registre: Path) -> list[Path]:
    return sorted(registre.parent.glob(f"{_PREFIXE}*"))


def a_reprendre(registre: Path) -> bool:
    return journal_de(registre).is_file() or bool(_restes(registre))


def reprendre(registre: Path, garde: Path | None) -> str | None:
    if zone_synchronisee.raison_de_refus(registre.parent):
        return HORS_DU_POSTE
    try:
        with verrou_entre_programmes.tenir(f"{registre}-reprise", 0):
            for reste in _restes(registre):
                shutil.rmtree(reste, ignore_errors=True)
            return _reprendre(registre, garde) if journal_de(registre).is_file() else None
    except verrou_entre_programmes.Occupe:
        return OCCUPE
    except _FAUTES as faute:
        if getattr(faute, "sqlite_errorname", "") in _TENUE:
            return OCCUPE
        return NON_REPARABLE


def _reprendre(registre: Path, garde: Path | None) -> str | None:
    if not _a_reparer(registre):
        return _retirer_un_journal_sans_effet(registre)
    with tempfile.TemporaryDirectory(prefix=_PREFIXE, dir=registre.parent, ignore_cleanup_errors=True) as dossier:
        seule, reparee = Path(dossier) / "seule", Path(dossier) / "reparee"
        shutil.copyfile(registre, seule)
        shutil.copyfile(registre, reparee)
        shutil.copyfile(journal_de(registre), journal_de(reparee))
        juste, entiere = _reparee_et_juste(reparee), _entiere(seule)
        if not juste:
            return AUTRE_LIGNEE if entiere else NON_REPARABLE
        a_garder = entiere and _empreinte(seule) != _empreinte(reparee)
        if a_garder:
            if not _meme_lignee(reparee, seule):
                return AUTRE_LIGNEE
            if garde is None or zone_synchronisee.raison_de_refus(garde.parent):
                return HORS_DU_POSTE
            with _original_garde(registre, garde):
                _reparer(registre)
            return REPARE_ORIGINAL_GARDE
    _reparer(registre)
    return REPARE


def _meme_lignee(avant: Path, ecrite: Path) -> bool:
    (origine, faites), (autre, presentes) = _histoire(avant), _histoire(ecrite)
    return origine == autre and faites <= presentes and len(presentes - faites) <= 1


def _histoire(base: Path) -> tuple[tuple, set[tuple]]:
    with closing(_lecture(base)) as db:
        origine = (version_schema.empreinte_schema(db), *db.execute("SELECT empreinte FROM racine").fetchall())
        return origine, set(db.execute("SELECT tx_id, empreinte FROM transactions WHERE empreinte IS NOT NULL"))


@contextmanager
def _original_garde(registre: Path, garde: Path) -> Iterator[None]:
    nom = f"{registre.name}.avant_reprise.{time.strftime('%Y%m%d-%H%M%S', time.gmtime())}.{secrets.token_hex(4)}"
    paires = ((registre, garde / f"{nom}.ancien"), (journal_de(registre), garde / f"{nom}.journal_a_part"))
    copiees = reparee = False
    neuve = not garde.exists()
    garde.mkdir(exist_ok=True)
    try:
        for source, depot in paires:
            with source.open("rb") as entree, depot.open("xb") as sortie:
                shutil.copyfileobj(entree, sortie)
                sortie.flush()
                os.fsync(sortie.fileno())
            if _empreinte(source) != _empreinte(depot):
                raise OSError("copie de garde différente de l'original")
        copiees = True
        yield
        reparee = True
    finally:
        if not reparee and (not copiees or _inchange(paires)):
            for _, depot in paires:
                depot.unlink(missing_ok=True)
            if neuve:
                with suppress(OSError):
                    garde.rmdir()


def _inchange(paires: tuple[tuple[Path, Path], ...]) -> bool:
    try:
        return all(_empreinte(source) == _empreinte(depot) for source, depot in paires)
    except OSError:
        return False


def _lecture(base: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{base.resolve().as_uri()}?mode=ro", uri=True)


def _a_reparer(base: Path) -> bool:
    try:
        with closing(_lecture(base)) as db:
            db.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except sqlite3.OperationalError as faute:
        if faute.sqlite_errorname == "SQLITE_READONLY_ROLLBACK":
            return True
        raise
    return False


def _reparer(base: Path) -> None:
    with closing(_ecriture(base)) as db:
        db.execute("BEGIN EXCLUSIVE")
        db.execute("ROLLBACK")


def _ecriture(base: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{base.resolve().as_uri()}?mode=rw", uri=True, timeout=_ATTENTE, isolation_level=None)


def _retirer_un_journal_sans_effet(base: Path) -> str | None:
    journal = journal_de(base)
    with closing(_ecriture(base)) as db:
        db.execute("BEGIN EXCLUSIVE")
        try:
            if not journal.is_file():
                return None
            with journal.open("rb") as flux:
                if flux.read(1) not in (b"", b"\x00"):
                    return NON_REPARABLE
            journal.unlink()
        finally:
            db.execute("ROLLBACK")
    return JOURNAL_SANS_EFFET


def _entiere(base: Path) -> bool:
    try:
        with closing(_lecture(base)) as db:
            return (db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                    and db.execute("PRAGMA foreign_key_check").fetchone() is None)
    except _FAUTES:
        return False


def _reparee_et_juste(copie: Path) -> bool:
    try:
        _reparer(copie)
        if journal_de(copie).exists() or not _entiere(copie):
            return False
        with closing(_lecture(copie)) as db:
            version, empreinte = version_schema.version(db)
        if version is None or empreinte != version_schema.empreinte_du_code():
            return version is not None
        registre = Registre(copie, lecture_seule=True)
        try:
            return not registre.verifier()
        finally:
            registre.db.close()
    except _FAUTES:
        return False


def _empreinte(base: Path) -> str:
    return hashlib.sha256(base.read_bytes()).hexdigest()
