from __future__ import annotations

import argparse
import http.client
import importlib.util
import os
import secrets
import sys
import threading
import time
import webbrowser
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Mapping, Sequence
from urllib.parse import quote

from . import executable_poste as poste
from .core.refus_d_ouverture import RefusDOuverture


DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
DEFAULT_YEAR = 2025
DISPLAY_WINDOW = "window"
DISPLAY_BROWSER = "browser"
DISPLAY_NONE = "none"
DISPLAY_MODES = {DISPLAY_WINDOW, DISPLAY_BROWSER, DISPLAY_NONE}
ENV_INSTANCE_ROOT = "COPROSCOPE_INSTANCE_ROOT"
ENV_NO_BROWSER = "COPROSCOPE_NO_BROWSER"
ENV_PORT = "COPROSCOPE_UI_PORT"
ENV_TOKEN = "COPROSCOPE_UI_TOKEN"
ENV_UI_MODE = "COPROSCOPE_UI_MODE"
ENV_OPEN_BROWSER = "COPROSCOPE_OPEN_BROWSER"
ENV_LAUNCHER_LOG = "COPROSCOPE_LAUNCHER_LOG"

CODE_DOSSIER_INTROUVABLE = 2
CODE_SERVEUR_PAS_PRET = 3
CODE_PORT_OCCUPE = 4
CODE_FENETRE_IMPOSSIBLE = 5
CODE_DEMARRAGE_IMPOSSIBLE = 6

BORNE_DEMARRAGE = 300.0
DELAI_CONNEXION = 0.5
DELAI_REPONSE = 5.0
DELAI_SECOND_LANCEMENT = 2.0

TEXTE_INTROUVABLE = (
    "Le dossier de cette copropriété est introuvable.\n\n"
    "Vérifiez qu'il n'a pas été déplacé ou renommé, puis relancez CoproScope."
)
TEXTE_DEMARRAGE = (
    "CoproScope n'a pas pu démarrer.\n\n"
    "Redémarrez l'ordinateur, puis relancez CoproScope. "
    "Si cela recommence, prévenez la personne qui vous a remis CoproScope."
)
TEXTE_FENETRE = "La fenêtre de CoproScope n'a pas pu s'ouvrir. Prévenez la personne qui vous a remis CoproScope."
TEXTE_EN_COURS = (
    "CoproScope est déjà en train de s'ouvrir. "
    "Si rien ne vient d'ici cinq minutes, redémarrez l'ordinateur."
)
TEXTE_NAVIGATEUR = "CoproScope est ouvert dans votre navigateur. Pour le fermer, cliquez sur OK."
TEXTE_DEJA_OUVERT = "CoproScope est déjà ouvert pour cette copropriété."

_afficher_message = poste.afficher_message
_ramener_mes_fenetres = poste.ramener_mes_fenetres
_composant_present = poste.webview2_present


class PanneDuLanceur(Exception):
    def __init__(self, genre: str, code: int, erreur: BaseException | None = None) -> None:
        super().__init__(genre)
        self.genre = genre
        self.code = code
        self.erreur = erreur


@dataclass(frozen=True)
class LauncherConfig:
    instance_root: Path
    year: int
    host: str
    port: int
    token: str
    display_mode: str
    port_impose: bool = False

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/?token={quote(self.token)}"

    @property
    def health_url(self) -> str:
        return f"http://{self.host}:{self.port}/health"

    @property
    def open_browser(self) -> bool:
        return self.display_mode == DISPLAY_BROWSER

    @property
    def open_window(self) -> bool:
        return self.display_mode == DISPLAY_WINDOW


def _truthy(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _env_int(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name)
    if raw in (None, ""):
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_display_mode(env: Mapping[str, str]) -> str:
    raw = str(env.get(ENV_UI_MODE) or "").strip().lower()
    if raw in DISPLAY_MODES:
        return raw
    if _truthy(env.get(ENV_NO_BROWSER)):
        return DISPLAY_NONE
    if _truthy(env.get(ENV_OPEN_BROWSER)):
        return DISPLAY_BROWSER
    return DISPLAY_WINDOW


def _launcher_log(message: str) -> None:
    raw_path = str(os.environ.get(ENV_LAUNCHER_LOG) or "").strip()
    if not raw_path:
        return
    try:
        log_path = Path(raw_path).expanduser()
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"{message}\n")
    except OSError:
        return


def _ensure_standard_streams() -> None:
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def _runtime_roots(cwd: Path, bundle_root: Path | None = None) -> list[Path]:
    roots = [cwd]
    if bundle_root is not None:
        roots.append(bundle_root)
    if hasattr(sys, "_MEIPASS"):
        roots.append(Path(getattr(sys, "_MEIPASS")))
    try:
        roots.append(Path(__file__).resolve().parents[3])
    except IndexError:
        pass
    roots.append(Path(sys.executable).resolve().parent)
    deduped: list[Path] = []
    for root in roots:
        if root not in deduped:
            deduped.append(root)
    return deduped


def discover_default_instance_root(
    env: Mapping[str, str] | None = None,
    *,
    cwd: Path | None = None,
    bundle_root: Path | None = None,
) -> Path:
    env = os.environ if env is None else env
    explicit = str(env.get(ENV_INSTANCE_ROOT) or "").strip()
    if explicit:
        return Path(explicit).expanduser()

    current = cwd or Path.cwd()
    for root in _runtime_roots(current, bundle_root=bundle_root):
        candidate = root / "examples" / "synthetic_copro"
        if (candidate / "instance.yml").exists():
            return candidate
    return current / "examples" / "synthetic_copro"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="CoproScope",
        description="Lanceur local CoproScope pour executable Windows.",
    )
    parser.add_argument("--instance-root", help="Dossier d'instance a ouvrir.")
    parser.add_argument("--year", type=int, default=DEFAULT_YEAR, help="Exercice affiche.")
    parser.add_argument("--host", default=DEFAULT_HOST, help="Adresse locale d'ecoute.")
    parser.add_argument("--port", type=int, help="Port local. Defaut: 8765.")
    parser.add_argument("--token", help="Jeton local de session. Genere si absent.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--window", action="store_const", const=DISPLAY_WINDOW, dest="display_mode", help="Ouvrir une fenetre CoproScope.")
    mode.add_argument("--browser", action="store_const", const=DISPLAY_BROWSER, dest="display_mode", help="Ouvrir dans le navigateur par defaut.")
    mode.add_argument("--no-browser", action="store_const", const=DISPLAY_NONE, dest="display_mode", help="Ne pas ouvrir d'interface.")
    return parser


def config_from_args(
    argv: Sequence[str],
    env: Mapping[str, str] | None = None,
    *,
    cwd: Path | None = None,
    bundle_root: Path | None = None,
) -> LauncherConfig:
    env = os.environ if env is None else env
    args = build_parser().parse_args(list(argv))
    instance_root = Path(args.instance_root).expanduser() if args.instance_root else discover_default_instance_root(env, cwd=cwd, bundle_root=bundle_root)
    port = args.port if args.port is not None else _env_int(env, ENV_PORT, 0)
    port_impose = port > 0
    if not port_impose:
        port = DEFAULT_PORT
    token = args.token or env.get(ENV_TOKEN) or secrets.token_urlsafe(24)
    display_mode = args.display_mode or _env_display_mode(env)
    return LauncherConfig(
        instance_root=instance_root,
        year=args.year,
        host=args.host,
        port=port,
        token=token,
        display_mode=display_mode,
        port_impose=port_impose,
    )


def _pywebview_available() -> bool:
    return importlib.util.find_spec("webview") is not None


def _open_pywebview_window(title: str, url: str) -> None:
    import webview

    fenetre = webview.create_window(title, url, width=1280, height=820, min_size=(980, 640))
    fenetre.events.shown += lambda: _launcher_log("desktop window shown")
    webview.start()
    if not fenetre.events.shown.is_set():
        raise RuntimeError("window closed without ever being shown")


def _sonder_sante(config: LauncherConfig) -> int | None:
    connexion = http.client.HTTPConnection(config.host, config.port, timeout=DELAI_CONNEXION)
    try:
        connexion.connect()
        connexion.sock.settimeout(DELAI_REPONSE)
        connexion.request("GET", "/health")
        return connexion.getresponse().status
    except (ConnectionError, TimeoutError):
        return None
    finally:
        connexion.close()


def _wait_for_server(
    config: LauncherConfig,
    vivant: Callable[[], bool] = lambda: True,
    timeout_seconds: float = BORNE_DEMARRAGE,
) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if not vivant():
            return False
        statut = _sonder_sante(config)
        if statut == 200:
            if poste.ecoute_ici(config.host, config.port):
                return True
        elif statut is not None:
            raise RuntimeError(f"health status {statut}")
        time.sleep(0.2)
    return False


def _serve_kwargs(config: LauncherConfig) -> dict[str, object]:
    return {
        "host": config.host,
        "port": config.port,
        "access_token": config.token,
        "unsafe_lan": False,
    }


def _serve_blocking(config: LauncherConfig, instance: object, serve_func: Callable[..., object]) -> None:
    serve_func(instance, config.year, **_serve_kwargs(config))


def _serve_in_background(
    config: LauncherConfig,
    instance: object,
    serve_func: Callable[..., object],
    erreurs: list[BaseException],
) -> threading.Thread:
    def target() -> None:
        try:
            _serve_blocking(config, instance, serve_func)
        finally:
            erreur = sys.exc_info()[1]
            if erreur is not None:
                erreurs.append(erreur)
                _launcher_log(f"server failed: {type(erreur).__name__}")

    thread = threading.Thread(target=target, name="CoproScope UI server", daemon=True)
    thread.start()
    return thread


def _run_cli_with_args(cli_args: Sequence[str]) -> int:
    from .cli import main as cli_main

    previous_argv = sys.argv[:]
    try:
        sys.argv = [previous_argv[0], *cli_args]
        return int(cli_main())
    finally:
        sys.argv = previous_argv


def _texte_de_panne(genre: str, erreur: BaseException | None) -> str:
    if isinstance(erreur, RefusDOuverture) and type(erreur).PHRASE:
        return type(erreur).PHRASE
    if genre == "dossier introuvable":
        return TEXTE_INTROUVABLE
    if genre == "fenêtre":
        return TEXTE_FENETRE
    if genre == "ouverture en cours":
        return TEXTE_EN_COURS
    return TEXTE_DEMARRAGE


def _signaler_panne(genre: str, erreur: BaseException | None, config: LauncherConfig | None) -> None:
    _launcher_log(f"failure {genre}" + ("" if erreur is None else f": {type(erreur).__name__}"))
    texte = _texte_de_panne(genre, erreur)
    try:
        print(texte, flush=True)
    except (OSError, ValueError):
        pass
    if config is None or config.display_mode != DISPLAY_NONE:
        _afficher_message(texte)


def run_launcher(
    config: LauncherConfig,
    *,
    load_instance_func: Callable[[str | None, str | None], object] | None = None,
    serve_func: Callable[..., object] | None = None,
    open_browser_func: Callable[[str], object] | None = None,
    open_window_func: Callable[[str, str], object] | None = None,
    wait_for_server_func: Callable[[LauncherConfig], bool] | None = None,
) -> int:
    _ensure_standard_streams()
    _launcher_log(f"instance_root={config.instance_root}")
    occupations: list[poste.Occupation] = []
    etape = ["démarrage", CODE_DEMARRAGE_IMPOSSIBLE]
    try:
        return _lancer(
            config,
            occupations,
            etape,
            load_instance_func,
            serve_func,
            open_browser_func or webbrowser.open,
            open_window_func,
            wait_for_server_func,
        )
    except PanneDuLanceur as panne:
        genre, code, erreur = panne.genre, panne.code, panne.erreur
    except BaseException as exc:
        if isinstance(exc, KeyboardInterrupt):
            raise
        genre, code, erreur = str(etape[0]), int(etape[1]), exc
        _launcher_log(f"launch interrupted during {genre}")
    finally:
        for occupation in occupations:
            occupation.lacher()
    _signaler_panne(genre, erreur, config)
    return code


def _choisir_port(config: LauncherConfig, occupation: poste.Occupation) -> LauncherConfig:
    if occupation.reserver_port(config.host, config.port):
        return config
    if not config.port_impose:
        for _ in range(20):
            port = poste.port_du_systeme(config.host)
            if occupation.reserver_port(config.host, port):
                return replace(config, port=port)
    raise PanneDuLanceur("port occupé", CODE_PORT_OCCUPE)


def _second_lancement(occupation: poste.Occupation) -> int:
    _launcher_log("instance already open, signalling and leaving")
    if not occupation.signaler(DELAI_SECOND_LANCEMENT):
        raise PanneDuLanceur("ouverture en cours", 0)
    print(TEXTE_DEJA_OUVERT)
    return 0


def _importer(
    load_instance_func: Callable[[str | None, str | None], object] | None,
    serve_func: Callable[..., object] | None,
) -> tuple[Callable[[str | None, str | None], object], Callable[..., object]]:
    if load_instance_func is None:
        _launcher_log("importing ouvrir")
        from .core.ouverture import ouvrir as load_instance_func
        _launcher_log("imported ouvrir")
    if serve_func is None:
        _launcher_log("importing serve")
        from .web.app import serve as serve_func
        _launcher_log("imported serve")
    return load_instance_func, serve_func


def _mode_possible(display_mode: str, open_window_func: Callable[[str, str], object] | None) -> str:
    if display_mode != DISPLAY_WINDOW or open_window_func is not None:
        return display_mode
    if not _pywebview_available():
        _launcher_log("pywebview missing, falling back to browser mode")
        return DISPLAY_BROWSER
    if not _composant_present():
        _launcher_log("webview2 missing, falling back to browser mode")
        return DISPLAY_BROWSER
    return display_mode


def _demarrer_le_serveur(
    config: LauncherConfig,
    instance: object,
    serve_func: Callable[..., object],
    erreurs: list[BaseException],
    wait_for_server_func: Callable[[LauncherConfig], bool] | None,
) -> threading.Thread:
    server_thread = _serve_in_background(config, instance, serve_func, erreurs)
    if wait_for_server_func is not None:
        ready = wait_for_server_func(config)
    else:
        ready = _wait_for_server(config, server_thread.is_alive)
    if not ready:
        _launcher_log("server did not become ready")
        raise PanneDuLanceur("serveur", CODE_SERVEUR_PAS_PRET, erreurs[0] if erreurs else None)
    return server_thread


def _au_navigateur(
    config: LauncherConfig,
    server_thread: threading.Thread,
    erreurs: list[BaseException],
    open_browser_func: Callable[[str], object],
) -> None:
    open_browser_func(config.url)
    reponses: list[object] = []

    def boite() -> None:
        reponses.append(_afficher_message(TEXTE_NAVIGATEUR, poste.INFORMATION))

    threading.Thread(target=boite, name="CoproScope boîte du navigateur", daemon=True).start()
    while server_thread.is_alive() and (not reponses or reponses[0] is False):
        server_thread.join(0.2)
    if erreurs:
        raise PanneDuLanceur("serveur", CODE_SERVEUR_PAS_PRET, erreurs[0])
    _launcher_log("serve returned" if not server_thread.is_alive() else "closed from the message box")


def _dans_la_fenetre(
    config: LauncherConfig,
    server_thread: threading.Thread,
    open_window_func: Callable[[str, str], object] | None,
) -> None:
    (open_window_func or _open_pywebview_window)("CoproScope", config.url)
    _launcher_log(f"window closed; server_thread_alive={server_thread.is_alive()}")


def _lancer(
    config: LauncherConfig,
    occupations: list[poste.Occupation],
    etape: list[object],
    load_instance_func: Callable[[str | None, str | None], object] | None,
    serve_func: Callable[..., object] | None,
    open_browser_func: Callable[[str], object],
    open_window_func: Callable[[str, str], object] | None,
    wait_for_server_func: Callable[[LauncherConfig], bool] | None,
) -> int:
    if not (config.instance_root / "instance.yml").exists():
        _launcher_log("missing instance.yml")
        raise PanneDuLanceur("dossier introuvable", CODE_DOSSIER_INTROUVABLE)

    occupation = poste.Occupation(config.instance_root)
    occupations.append(occupation)
    if occupation.deja_ouverte:
        return _second_lancement(occupation)

    load_instance_func, serve_func = _importer(load_instance_func, serve_func)
    _launcher_log("loading instance")
    instance = load_instance_func(None, str(config.instance_root))
    config = _choisir_port(config, occupation)
    _launcher_log(f"serving {config.host}:{config.port}")
    print("CoproScope demarre en local sur cet ordinateur.")
    print(f"Adresse locale: {config.url}")
    display_mode = _mode_possible(config.display_mode, open_window_func)

    etape[:] = ["serveur", CODE_SERVEUR_PAS_PRET]
    if display_mode == DISPLAY_NONE:
        _serve_blocking(config, instance, serve_func)
        _launcher_log("serve returned")
        return 0

    _launcher_log(f"starting background server for {display_mode}")
    erreurs: list[BaseException] = []
    server_thread = _demarrer_le_serveur(config, instance, serve_func, erreurs, wait_for_server_func)
    if display_mode == DISPLAY_BROWSER:
        occupation.ecouter(lambda: open_browser_func(config.url))
        _au_navigateur(config, server_thread, erreurs, open_browser_func)
    else:
        occupation.ecouter(_ramener_mes_fenetres)
        _launcher_log("opening desktop window")
        etape[:] = ["fenêtre", CODE_FENETRE_IMPOSSIBLE]
        _dans_la_fenetre(config, server_thread, open_window_func)
    return 0


def main(
    argv: Sequence[str] | None = None,
    *,
    runner: Callable[[Sequence[str]], int] | None = None,
) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["cli"]:
        return (runner or _run_cli_with_args)(args[1:])
    _ensure_standard_streams()
    try:
        config = config_from_args(args)
    except (OSError, ValueError, RuntimeError) as exc:
        _signaler_panne("démarrage", exc, None)
        return CODE_DEMARRAGE_IMPOSSIBLE
    return run_launcher(config)


if __name__ == "__main__":
    raise SystemExit(main())
