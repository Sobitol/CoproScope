from __future__ import annotations

import ctypes
import hashlib
import os
import platform
import socket
import sys
import threading
from pathlib import Path
from typing import Callable

NOM_VERROU_OUVERT = r"Local\CoproScope.Ouvert"
PREFIXE_VERROU_COPRO = r"Local\CoproScope.Copro."
PREFIXE_REVENIR = r"Local\CoproScope.Revenir."
PREFIXE_REPONDU = r"Local\CoproScope.Repondu."
PREFIXE_VERROU_PORT = r"Local\CoproScope.Port."

ATTENTION = 0x30 | 0x10000 | 0x40000
INFORMATION = 0x40 | 0x10000

CLE_DOTNET = r"SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full"
DOTNET_MINIMUM = 394802
WEBVIEW2_MINIMUM = 86
CLES_WEBVIEW2 = (
    "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}",
    "{2CD8A007-E189-409D-A2C8-9AF4EF3C72AA}",
    "{0D50BFEC-CD6A-4F9A-964C-C7416E3ACB10}",
    "{65C35B14-6C1D-4122-AC46-7148CC9D6497}",
)

_WINDOWS = sys.platform == "win32"
_DEJA_LA = {5, 183}


def _noyau():
    from ctypes import wintypes

    noyau = ctypes.WinDLL("kernel32", use_last_error=True)
    for nom, arguments, retour in (
        ("CreateMutexW", [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE),
        ("CreateEventW", [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE),
        ("SetEvent", [wintypes.HANDLE], wintypes.BOOL),
        ("ResetEvent", [wintypes.HANDLE], wintypes.BOOL),
        ("WaitForSingleObject", [wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD),
        ("CloseHandle", [wintypes.HANDLE], wintypes.BOOL),
    ):
        fonction = getattr(noyau, nom)
        fonction.argtypes, fonction.restype = arguments, retour
    return noyau


def _creer_verrou(nom: str) -> tuple[int | None, bool]:
    if not _WINDOWS:
        return None, False
    poignee = _noyau().CreateMutexW(None, False, nom)
    return poignee, ctypes.get_last_error() in _DEJA_LA


def _fermer(poignee: int | None) -> None:
    if poignee:
        _noyau().CloseHandle(poignee)


def empreinte(dossier: Path) -> str:
    chemin = os.path.normcase(str(Path(dossier).resolve()))
    return hashlib.sha256(chemin.encode("utf-8")).hexdigest()[:32]


class Occupation:

    def __init__(self, dossier: Path) -> None:
        marque = empreinte(dossier)
        self._ouvert, _ = _creer_verrou(NOM_VERROU_OUVERT)
        self._copro, self.deja_ouverte = _creer_verrou(PREFIXE_VERROU_COPRO + marque)
        self._revenir = _noyau().CreateEventW(None, False, False, PREFIXE_REVENIR + marque) if _WINDOWS else None
        self._repondu = _noyau().CreateEventW(None, False, False, PREFIXE_REPONDU + marque) if _WINDOWS else None
        self._port: int | None = None
        self._arret = threading.Event()
        self._ecoute: threading.Thread | None = None

    def signaler(self, attente: float) -> bool:
        if not self._revenir:
            return True
        noyau = _noyau()
        noyau.ResetEvent(self._repondu)
        ctypes.WinDLL("user32").AllowSetForegroundWindow(-1)
        noyau.SetEvent(self._revenir)
        if noyau.WaitForSingleObject(self._repondu, int(attente * 1000)) == 0:
            return True
        noyau.ResetEvent(self._revenir)
        return False

    def ecouter(self, action: Callable[[], object]) -> None:
        if not self._revenir:
            return
        noyau = _noyau()
        noyau.ResetEvent(self._revenir)

        def guetter() -> None:
            while not self._arret.is_set():
                if noyau.WaitForSingleObject(self._revenir, 200) == 0 and not self._arret.is_set():
                    if action() is not False:
                        noyau.SetEvent(self._repondu)

        self._ecoute = threading.Thread(target=guetter, name="CoproScope second lancement", daemon=True)
        self._ecoute.start()

    def reserver_port(self, hote: str, port: int) -> bool:
        if not port_libre(hote, port):
            return False
        poignee, deja = _creer_verrou(PREFIXE_VERROU_PORT + str(port))
        if deja:
            _fermer(poignee)
            return False
        self._port = poignee
        return True

    def lacher(self) -> None:
        self._arret.set()
        if self._ecoute is not None:
            self._ecoute.join(timeout=2.0)
        for poignee in (self._port, self._revenir, self._repondu, self._copro, self._ouvert):
            _fermer(poignee)
        self._port = self._revenir = self._repondu = self._copro = self._ouvert = None


def _ecouteurs(port: int, famille: int) -> list[tuple[bytes, int]]:
    mots, adresse, place_port, place_pid = (6, slice(1, 2), 2, 5) if famille == socket.AF_INET else (14, slice(0, 4), 5, 13)
    table = ctypes.WinDLL("iphlpapi").GetExtendedTcpTable
    taille = ctypes.c_ulong(0)
    table(None, ctypes.byref(taille), False, int(famille), 3, 0)
    for _ in range(5):
        tampon = ctypes.create_string_buffer(taille.value + 4096)
        taille = ctypes.c_ulong(len(tampon))
        if table(tampon, ctypes.byref(taille), False, int(famille), 3, 0) == 0:
            break
    else:
        raise OSError("table des prises illisible")
    valeurs = (ctypes.c_uint32 * (len(tampon) // 4)).from_buffer(tampon)
    trouvees = []
    for rang in range(valeurs[0]):
        ligne = valeurs[1 + rang * mots : 1 + (rang + 1) * mots]
        if socket.ntohs(ligne[place_port] & 0xFFFF) == port:
            trouvees.append((b"".join(v.to_bytes(4, "little") for v in ligne[adresse]), ligne[place_pid]))
    return trouvees


def _adresses(hote: str, port: int) -> list[tuple]:
    return socket.getaddrinfo(hote, port, type=socket.SOCK_STREAM)


def port_libre(hote: str, port: int) -> bool:
    try:
        for famille, genre, protocole, _, adresse in _adresses(hote, port):
            if _WINDOWS and _ecouteurs(port, famille):
                return False
            with socket.socket(famille, genre, protocole) as prise:
                prise.bind(adresse)
    except OSError:
        return False
    return True


def port_du_systeme(hote: str) -> int:
    famille, genre, protocole, _, adresse = _adresses(hote, 0)[0]
    with socket.socket(famille, genre, protocole) as prise:
        prise.bind(adresse)
        return int(prise.getsockname()[1])


def ecoute_ici(hote: str, port: int) -> bool:
    if not _WINDOWS:
        return True
    famille, _, _, _, adresse = _adresses(hote, port)[0]
    visee = socket.inet_pton(famille, adresse[0])
    prises = _ecouteurs(port, famille)
    exactes = [pid for lue, pid in prises if lue == visee] or [pid for lue, pid in prises if not any(lue)]
    return os.getpid() in exactes


def afficher_message(texte: str, style: int = ATTENTION) -> bool:
    if not _WINDOWS:
        return False
    return bool(ctypes.WinDLL("user32").MessageBoxW(None, texte, "CoproScope", style))


def ramener_mes_fenetres() -> bool:
    if not _WINDOWS:
        return False
    from ctypes import wintypes

    ecran = ctypes.WinDLL("user32")
    rappel = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    trouvees: list[int] = []

    def une_fenetre(fenetre: int, _: int) -> bool:
        processus = wintypes.DWORD()
        ecran.GetWindowThreadProcessId(wintypes.HWND(fenetre), ctypes.byref(processus))
        if processus.value == os.getpid() and ecran.IsWindowVisible(wintypes.HWND(fenetre)):
            if ecran.IsIconic(wintypes.HWND(fenetre)):
                ecran.ShowWindow(wintypes.HWND(fenetre), 9)
            ecran.SetForegroundWindow(wintypes.HWND(fenetre))
            trouvees.append(fenetre)
        return True

    ecran.EnumWindows(rappel(une_fenetre), 0)
    return bool(trouvees)


def _lire_registre(ruche: int, chemin: str, nom: str) -> str:
    import winreg

    try:
        with winreg.OpenKey(ruche, chemin) as cle:
            return str(winreg.QueryValueEx(cle, nom)[0])
    except OSError:
        return "0"


def _premier_nombre(texte: str) -> int | None:
    try:
        return int(texte.split(".")[0])
    except ValueError:
        return None


def webview2_present() -> bool:
    if not _WINDOWS:
        return True
    import winreg

    if (_premier_nombre(_lire_registre(winreg.HKEY_LOCAL_MACHINE, CLE_DOTNET, "Release")) or 0) < DOTNET_MINIMUM:
        return False
    for identifiant in CLES_WEBVIEW2:
        for ruche in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            vue = "" if platform.machine() == "x86" or ruche == winreg.HKEY_CURRENT_USER else "WOW6432Node\\"
            chemin = rf"SOFTWARE\{vue}Microsoft\EdgeUpdate\Clients\{identifiant}"
            version = _premier_nombre(_lire_registre(ruche, chemin, "pv"))
            if version is None:
                return False
            if version >= WEBVIEW2_MINIMUM:
                return True
    return False
