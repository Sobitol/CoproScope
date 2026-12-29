# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import secrets
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse

from .commit_servi import dire_le_programme, lire_commit_servi

DOSSIER_ENV = "COPROSCOPE_REMARQUES_DIR"
NOM_DU_FICHIER = "remarques.jsonl"
LONGUEUR_MAX = 4000
DIT_GARDEE = "Remarque gardée sur ce poste"
DIT_VIDE = "Écrivez d'abord votre remarque."
DIT_TROP_LONGUE = "La remarque dépasse %d caractères : raccourcissez-la." % LONGUEUR_MAX
DIT_ECHEC = "La remarque n'a pas pu être gardée sur ce poste. Elle reste dans le champ : réessayez."
JETON_RETIRE = "[jeton retiré]"


class RemarqueNonGardee(RuntimeError):
    pass


def profil_du_poste() -> Path:
    base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    return Path(base) / "CoproScope" / "remarques"


def dossier_des_remarques(poste_reel: bool = False) -> Path | None:
    if os.environ.get(DOSSIER_ENV):
        return Path(os.environ[DOSSIER_ENV])
    return profil_du_poste() if poste_reel else None


def sans_jeton(texte: str, jeton: str) -> str:
    return texte.replace(jeton, JETON_RETIRE) if jeton and jeton in texte else texte


def adresse_sans_jeton(adresse: str, jeton: str = "") -> str:
    if not (adresse or "").strip():
        return ""
    morceaux = urlsplit(adresse.strip())
    chemin = morceaux.path if morceaux.path.startswith("/") else "/" + morceaux.path
    reste = [(k, v) for k, v in parse_qsl(morceaux.query, keep_blank_values=True) if k.lower() != "token"]
    return sans_jeton(chemin + ("?" + urlencode(reste) if reste else ""), jeton)[:500]


def ligne_de_remarque(texte: str, adresse: str, titre: str, jeton: str = "", programme: str = "") -> dict[str, str]:
    return {
        "id": secrets.token_hex(6),
        "heure": datetime.now().astimezone().isoformat(timespec="seconds"),
        "adresse": adresse_sans_jeton(adresse, jeton),
        "titre": sans_jeton(" ".join((titre or "").split()), jeton)[:200],
        "texte": sans_jeton(texte.strip(), jeton),
        "programme": programme,
    }


def _ajouter(chemin: Path, octets: bytes) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("ab") as fichier:
        fichier.write(octets)
        fichier.flush()
        os.fsync(fichier.fileno())


def garder(ligne: dict[str, str], dossier: Path | None = None, poste_reel: bool = False) -> Path:
    cible = dossier or dossier_des_remarques(poste_reel)
    if cible is None:
        raise RemarqueNonGardee(DIT_ECHEC)
    chemin = cible / NOM_DU_FICHIER
    octets = (json.dumps(ligne, ensure_ascii=False) + "\n").encode("utf-8")
    try:
        avant = chemin.stat().st_size if chemin.exists() else 0
        _ajouter(chemin, octets)
        apres = chemin.stat().st_size
    except OSError as exc:
        raise RemarqueNonGardee(DIT_ECHEC) from exc
    if apres - avant < len(octets):
        raise RemarqueNonGardee(DIT_ECHEC)
    return chemin


def register_remarques_routes(
    app: Any,
    require_token: Callable[[Request], None],
    token_value: Callable[[Request], str],
    poste_reel: bool = False,
) -> None:
    programme = dire_le_programme(lire_commit_servi())

    @app.post("/remarques")
    async def remarque_gardee(request: Request):
        require_token(request)
        formulaire = await request.form()
        texte = str(formulaire.get("texte") or "").strip()
        adresse, titre = str(formulaire.get("page_adresse") or ""), str(formulaire.get("page_titre") or "")
        veut_json = "application/json" in request.headers.get("accept", "")
        erreur, statut = "", 500
        if not texte:
            erreur, statut = DIT_VIDE, 422
        elif len(texte) > LONGUEUR_MAX:
            erreur, statut = DIT_TROP_LONGUE, 422
        else:
            try:
                garder(ligne_de_remarque(texte, adresse, titre, token_value(request), programme), poste_reel=poste_reel)
            except RemarqueNonGardee as exc:
                erreur = str(exc)
        if erreur and veut_json:
            return JSONResponse({"ok": False, "message": erreur}, status_code=statut)
        if erreur:
            raise HTTPException(status_code=statut, detail=erreur)
        if veut_json:
            return JSONResponse({"ok": True, "message": DIT_GARDEE})
        retour = adresse_sans_jeton(adresse)
        return RedirectResponse(retour if retour.startswith("/") and not retour.startswith("//") else "/", status_code=303)
