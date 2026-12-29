# -*- coding: utf-8 -*-
from __future__ import annotations

import functools
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import unquote

from .sorties_du_poste import _DISQUE_LONG, est_a_distance

LECTURE, ECRITURE, LISTE = "lecture_hors_dossier", "ecriture_hors_dossier", "liste_hors_dossier"
CONNEXION, PROGRAMME, ILLISIBLE = "connexion", "programme", "chemin_illisible"

PAR_PYTHON = "ouvre par Python, que le crochet entend"
PAR_PASSAGE = "code C : son chemin passe par `verifier_ouverture`"
HORS_SERVEUR = "aucun outil du serveur ne l'atteint, ou le serveur la refuse"

_ECRITURES = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
_SUR_DES_CHEMINS = {
    "os.mkdir": ((0, ECRITURE),), "os.remove": ((0, ECRITURE),), "os.rmdir": ((0, ECRITURE),),
    "os.rename": ((0, ECRITURE), (1, ECRITURE)), "os.link": ((0, ECRITURE), (1, ECRITURE)),
    "os.symlink": ((0, ECRITURE), (1, ECRITURE)), "os.chmod": ((0, ECRITURE),), "os.chown": ((0, ECRITURE),),
    "os.utime": ((0, ECRITURE),), "os.truncate": ((0, ECRITURE),), "os.listdir": ((0, LISTE),),
    "os.scandir": ((0, LISTE),), "_winapi.CopyFile2": ((0, LECTURE), (1, ECRITURE)),
    "_winapi.CreateJunction": ((0, ECRITURE), (1, ECRITURE)),
}
_CONNEXIONS = ("socket.connect", "socket.bind", "socket.getaddrinfo", "socket.gethostby", "socket.getnameinfo",
               "socket.send", "http.client.", "urllib.Request", "ftplib.", "smtplib.", "imaplib.", "poplib.", "nntplib.",
               "telnetlib.")
_AUTRES_LANCEMENTS = ("os.system", "os.startfile", "os.exec", "os.spawn", "os.posix_spawn", "os.fork")


class RefusDeLEnceinte(PermissionError):
    pass


ACTIVE = True
_EN_COURS: "list[_Appel]" = []
_DANS_LE_CROCHET = threading.local()


def _appel_garde() -> "_Appel | None":
    return next(reversed(_EN_COURS), None) if ACTIVE else None


def _reel(chemin: object) -> str | None:
    try:
        texte = _DISQUE_LONG.sub("", os.fsdecode(os.fspath(chemin)))
        if est_a_distance(texte):
            return None
        return os.path.normcase(os.path.realpath(texte))
    except (OSError, TypeError, ValueError):
        return None


def _sous(chemin: str, racines: tuple[str, ...]) -> bool:
    return any(chemin == racine or chemin.startswith(racine.rstrip(os.sep) + os.sep) for racine in racines)


def _chemin_d_une_adresse(texte: str) -> str | None:
    adresse, _, mode = texte.rpartition("?mode=")
    if mode not in ("ro", "rw", "rwc") or not adresse.startswith("file:///"):
        return None
    chemin = unquote(adresse[len("file:///"):])
    if os.name != "nt":
        chemin = "/" + chemin
    if est_a_distance(chemin):
        return None
    try:
        return chemin if f"{Path(chemin).resolve().as_uri()}?mode={mode}" == texte else None
    except (OSError, ValueError):
        return None


def _racines_du_programme(dossier: str) -> tuple[str, ...]:
    ici = _reel(os.getcwd())
    entrees = [_reel(entree) for entree in sys.path if entree]
    candidates = [_reel(p) for p in (sys.prefix, sys.base_prefix, sys.exec_prefix, Path(__file__).parents[1])]
    candidates += [entree for entree in entrees if entree != ici]
    proteges = (_reel(Path.home()), dossier)
    return tuple({c for c in candidates if c and not any(p and _sous(p, (c,)) for p in proteges)})


class _Appel:
    def __init__(self, dossier: Path, temporaire: str) -> None:
        self.dossier = _reel(dossier)
        self.ouverts = (self.dossier, _reel(temporaire))
        self.programme = _racines_du_programme(self.dossier)
        self.entrees = tuple(filter(None, (_reel(entree or ".") for entree in sys.path)))
        trouve = shutil.which("tesseract")
        self.tesseract = _reel(trouve) if trouve else None
        self.lancement_admis = False
        self.commande: str | None = None
        self.refus: list[str] = []

    def chemin(self, chemin: object, geste: str) -> str | None:
        if isinstance(chemin, int):
            return None
        if isinstance(chemin, str) and chemin.lower() in ("nul", os.devnull.lower()):
            return None
        reel = _reel("." if chemin is None else chemin)
        if reel is None:
            return ILLISIBLE
        if _sous(reel, self.ouverts):
            return None
        if geste == LECTURE and _sous(reel, self.programme):
            return None
        if geste == LISTE and (reel in self.entrees or _sous(reel, self.programme)):
            return None
        return geste

    def annoncer(self, liste: list[str]) -> str | None:
        self.commande = None
        if not liste or self.tesseract is None or _reel(liste[0]) != self.tesseract:
            return PROGRAMME
        chemins = [a for a in liste[1:] if os.sep in a or "/" in a or os.path.exists(a)]
        if any(not _sous(_reel(a) or "", self.ouverts) for a in chemins):
            return PROGRAMME
        self.commande = subprocess.list2cmdline(liste)
        return None

    def _lancement(self, arguments: tuple) -> str | None:
        executable, argv, dossier_courant = arguments[0], arguments[1], arguments[2]
        attendue, self.commande = self.commande, None
        texte = argv if isinstance(argv, str) else subprocess.list2cmdline(argv)
        if attendue is None or texte != attendue:
            return PROGRAMME
        if executable is not None and _reel(executable) != self.tesseract:
            return PROGRAMME
        if dossier_courant is not None and not _sous(_reel(dossier_courant) or "", self.ouverts):
            return PROGRAMME
        self.lancement_admis = True
        return None

    def _ouverture(self, arguments: tuple) -> str | None:
        chemin, mode, drapeaux = arguments[0], arguments[1], arguments[2]
        ecrit = bool(set(mode or "") & set("wax+")) or bool(isinstance(drapeaux, int) and drapeaux & _ECRITURES)
        return self.chemin(chemin, ECRITURE if ecrit else LECTURE)

    def _base(self, arguments: tuple) -> str | None:
        base = os.fsdecode(arguments[0])
        if base in ("", ":memory:"):
            return None
        if base.startswith("file:"):
            base = _chemin_d_une_adresse(base)
            if base is None:
                return ILLISIBLE
        return self.chemin(base, ECRITURE)

    def juger(self, evenement: str, arguments: tuple) -> str | None:
        if evenement == "open":
            return self._ouverture(arguments)
        if evenement in _SUR_DES_CHEMINS:
            motifs = (self.chemin(arguments[rang], geste) for rang, geste in _SUR_DES_CHEMINS[evenement])
            return next((motif for motif in motifs if motif), None)
        if evenement == "sqlite3.connect":
            return self._base(arguments)
        if evenement == "subprocess.Popen":
            return self._lancement(arguments)
        if evenement == "_winapi.CreateProcess":
            admis, self.lancement_admis = self.lancement_admis, False
            return None if admis else PROGRAMME
        if evenement.startswith(_AUTRES_LANCEMENTS):
            return PROGRAMME
        return CONNEXION if evenement.startswith(_CONNEXIONS) else None

    def refuser(self, motif: str, chemin: object = None) -> None:
        cache = motif == ECRITURE and chemin is not None and "__pycache__" in str(chemin)
        if not (cache and _sous(_reel(chemin) or "", self.programme)):
            self.refus.append(motif)
        raise RefusDeLEnceinte(motif)


def _crochet(evenement: str, arguments: tuple) -> None:
    if not _EN_COURS or getattr(_DANS_LE_CROCHET, "oui", False):
        return
    appel = _appel_garde()
    if appel is None:
        return
    _DANS_LE_CROCHET.oui = True
    try:
        motif = appel.juger(evenement, arguments)
        if motif:
            appel.refuser(motif, arguments[0] if arguments else None)
    finally:
        _DANS_LE_CROCHET.oui = False


def verifier_ouverture(chemin: object, ecriture: bool = False) -> None:
    appel = _appel_garde()
    if appel is None:
        return
    motif = appel.chemin(chemin, ECRITURE if ecriture else LECTURE)
    if motif:
        appel.refuser(motif, chemin)


def annoncer_un_lancement(liste: list[str]) -> None:
    appel = _appel_garde()
    if appel is None:
        return
    motif = appel.annoncer(liste)
    if motif:
        appel.refuser(motif)


def _garder(objet: object, nom: str, chemin_de, ecriture: bool = False) -> None:
    vrai = getattr(objet, nom)

    @functools.wraps(vrai)
    def garde(*args, **kwargs):
        chemin = chemin_de(args, kwargs)
        if isinstance(chemin, (str, bytes, os.PathLike)) and str(chemin) not in ("", ":memory:"):
            verifier_ouverture(chemin, ecriture)
        return vrai(*args, **kwargs)

    setattr(objet, nom, garde)


def _argument(rang: int, cle: str):
    return lambda args, kwargs: args[rang] if len(args) > rang else kwargs.get(cle)


def _image(args, kwargs):
    if len(args) == 2 and not kwargs:
        return args[1]
    return kwargs.get("filename")


def _document(args, kwargs):
    flux = args[2] if len(args) > 2 else kwargs.get("stream")
    return None if flux is not None else _argument(1, "filename")(args, kwargs)


@functools.cache
def _poser() -> None:
    try:
        import pymupdf
    except ImportError:
        pass
    else:
        _garder(pymupdf.Document, "__init__", _document)
        _garder(pymupdf.Document, "save", _argument(1, "filename"), ecriture=True)
        _garder(pymupdf.Pixmap, "__init__", _image)
        _garder(pymupdf.Pixmap, "save", _argument(1, "filename"), ecriture=True)
    try:
        import duckdb
    except ImportError:
        pass
    else:
        _garder(duckdb, "connect", _argument(0, "database"), ecriture=True)
    sys.addaudithook(_crochet)


@contextmanager
def enceinte(dossier: Path) -> Iterator[None]:
    _poser()
    temporaire = tempfile.mkdtemp(prefix="coproscope_appel_")
    ancien, tempfile.tempdir = tempfile.tempdir, temporaire
    appel = _Appel(dossier, temporaire)
    _EN_COURS.append(appel)
    try:
        yield
    finally:
        _EN_COURS.remove(appel)
        tempfile.tempdir = ancien
        shutil.rmtree(temporaire, ignore_errors=True)
    if appel.refus:
        raise RefusDeLEnceinte(appel.refus[0])


BIBLIOTHEQUES = {
    "fitz": PAR_PASSAGE, "pymupdf": PAR_PASSAGE, "duckdb": PAR_PASSAGE,
    **dict.fromkeys(("PIL", "pypdf", "docx", "openpyxl", "yaml", "defusedxml", "cryptography", "jinja2", "markupsafe"),
                    PAR_PYTHON),
    **dict.fromkeys(("docling", "rapidocr", "torch", "transformers", "fastapi", "starlette", "uvicorn", "webview",
                     "google", "google_auth_oauthlib", "googleapiclient"), HORS_SERVEUR),
}
