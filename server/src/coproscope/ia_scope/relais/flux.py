# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field

MAX_EVENEMENT = 512 * 1024
MAX_REPONSE = 200 * 1024
MAX_TOTAL = 4 * 1024 * 1024
MAX_EVENEMENTS = 500

SYSTEME_CONNU: frozenset[str] = frozenset({"init", "ui_invalidate", "informational"})
CODE_DU_STATUT: dict[int, str] = {401: "connexion", 403: "connexion", 429: "plafond_fournisseur"}
TYPES_CONNUS: frozenset[str] = frozenset({"system", "assistant", "result"})
BLOCS_DE_PAROLE: frozenset[str] = frozenset({"text"})
BLOCS_IGNORES: frozenset[str] = frozenset({"thinking", "redacted_thinking"})
LISTES_FERMEES_DE_L_INIT: tuple[str, ...] = ("tools", "mcp_servers", "slash_commands", "skills")

_ETIQUETTE = re.compile(r"[A-Za-z0-9_./-]{1,40}")


class Arret(Exception):

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


def etiquette(valeur: object) -> str:
    return valeur if isinstance(valeur, str) and _ETIQUETTE.fullmatch(valeur) else "?"


def code_de_l_erreur(statut_de_l_api: object) -> str:
    if isinstance(statut_de_l_api, int) and not isinstance(statut_de_l_api, bool):
        return CODE_DU_STATUT.get(statut_de_l_api, "erreur_du_cli")
    return "erreur_du_cli"


def s_encode(texte: str) -> bool:
    try:
        texte.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _entier(valeur: object) -> int:
    return valeur if isinstance(valeur, int) and not isinstance(valeur, bool) and 0 <= valeur <= 10**9 else 0


def _cout(valeur: object) -> float | None:
    ok = isinstance(valeur, (int, float)) and not isinstance(valeur, bool) and math.isfinite(valeur) and 0 <= valeur <= 10_000
    return float(valeur) if ok else None


@dataclass
class Resultat:

    erreur: bool
    texte: str
    jetons_lus: int
    jetons_ecrits: int
    cout_usd: float | None
    statut_de_l_api: int | None


@dataclass
class Analyseur:
    total: int = 0
    evenements: int = 0
    textes: list[str] = field(default_factory=list)
    taille_du_texte: int = 0
    resultat: Resultat | None = None

    def texte_recu(self) -> str:
        return "".join(self.textes)

    def ligne(self, brut: bytes) -> list[str]:
        avant = len(self.textes)
        self.total += len(brut)
        self.evenements += 1
        if len(brut) > MAX_EVENEMENT or self.total > MAX_TOTAL or self.evenements > MAX_EVENEMENTS:
            raise Arret("trop_gros")
        if not brut.strip():
            return []
        try:
            evenement = json.loads(brut)
        except (ValueError, RecursionError):
            raise Arret("illisible") from None
        if not isinstance(evenement, dict):
            raise Arret("illisible")
        genre = evenement.get("type")
        if genre == "user":
            raise Arret("outil", "user")
        if not isinstance(genre, str) or genre not in TYPES_CONNUS:
            raise Arret("inconnu", etiquette(genre))
        if genre == "system":
            self._systeme(evenement)
        elif genre == "assistant":
            self._assistant(evenement)
        else:
            self._resultat(evenement)
        return self.textes[avant:]

    def _systeme(self, evenement: dict) -> None:
        sous = evenement.get("subtype")
        if sous == "api_retry":
            raise Arret(code_de_l_erreur(evenement.get("error_status")), "system/api_retry")
        if not isinstance(sous, str) or sous not in SYSTEME_CONNU:
            raise Arret("inconnu", "system/" + etiquette(sous))
        if sous == "init" and any(evenement.get(cle) != [] for cle in LISTES_FERMEES_DE_L_INIT):
            raise Arret("outil", "system/init")

    def _assistant(self, evenement: dict) -> None:
        if evenement.get("parent_tool_use_id") is not None:
            raise Arret("outil", "assistant/sous-agent")
        message = evenement.get("message")
        blocs = message.get("content") if isinstance(message, dict) else None
        if not isinstance(blocs, list):
            raise Arret("inconnu", "assistant/sans-blocs")
        nouveaux: list[str] = []
        for bloc in blocs:
            genre = bloc.get("type") if isinstance(bloc, dict) else None
            if isinstance(genre, str) and genre in BLOCS_IGNORES:
                continue
            if isinstance(genre, str) and genre in BLOCS_DE_PAROLE:
                texte = bloc.get("text")
                if not isinstance(texte, str):
                    raise Arret("inconnu", "assistant/text")
                if not s_encode(texte):
                    raise Arret("illisible", "assistant/text")
                if self.taille_du_texte + sum(len(t) for t in nouveaux) + len(texte) > MAX_REPONSE:
                    raise Arret("trop_gros")
                nouveaux.append(texte)
                continue
            raise Arret("outil" if isinstance(genre, str) and "tool" in genre.lower() else "inconnu",
                        "assistant/" + etiquette(genre))
        self.textes.extend(nouveaux)
        self.taille_du_texte += sum(len(t) for t in nouveaux)

    def _resultat(self, evenement: dict) -> None:
        if self.resultat is not None:
            return
        texte = evenement.get("result")
        texte = texte if isinstance(texte, str) else ""
        if len(texte) > MAX_REPONSE:
            raise Arret("trop_gros")
        usage = evenement.get("usage") if isinstance(evenement.get("usage"), dict) else {}
        statut = evenement.get("api_error_status")
        self.resultat = Resultat(
            erreur=evenement.get("is_error") is not False,
            texte=texte,
            jetons_lus=sum(_entier(usage.get(cle)) for cle in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
            jetons_ecrits=_entier(usage.get("output_tokens")),
            cout_usd=_cout(evenement.get("total_cost_usd")),
            statut_de_l_api=statut if isinstance(statut, int) and not isinstance(statut, bool) else None,
        )
