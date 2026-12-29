from __future__ import annotations

import hashlib
import secrets
from datetime import datetime
from typing import Any, Sequence

from . import _actes_schema as schema
from . import _actes_store as store
from . import _actes_vocabulaire as vocabulaire
from .tickets.schema import AUTEUR_PAR_DEFAUT

ORIGINE_HUMAINE = "CORRIGE_HUMAIN"
TEXTE_MAX = 2000


class VerdictRefuse(ValueError):
    pass


def _maintenant() -> datetime:
    return datetime.now().astimezone()


def construire_verdict(
    niveau: str,
    sujet_id: str,
    statut: str,
    *,
    controle: str = "",
    controle_version: str = "",
    exercice: str = "",
    empreinte: str = "",
    texte: str = "",
    auteur: str = "",
    maintenant: datetime | None = None,
) -> dict[str, str]:
    niveau = (niveau or "").strip().lower()
    sujet_id = (sujet_id or "").strip()
    statut = (statut or "").strip().lower()
    texte = (texte or "").strip()
    if niveau not in vocabulaire.NIVEAUX_SUJET:
        raise VerdictRefuse(
            f"Niveau {niveau!r} inconnu. Niveaux déclarés : {', '.join(vocabulaire.NIVEAUX_SUJET)}."
        )
    if not sujet_id:
        raise VerdictRefuse("Aucun sujet désigné : le verdict porterait sur rien. "
                            "Sans clé qui tient, l'objet n'est pas encore rattachable.")
    if statut not in vocabulaire.STATUTS_VERDICT:
        raise VerdictRefuse(
            f"Statut {statut!r} inconnu. Statuts déclarés : {', '.join(vocabulaire.STATUTS_VERDICT)}."
        )
    if len(texte) > TEXTE_MAX:
        raise VerdictRefuse(
            f"Texte de {len(texte)} caractères, maximum {TEXTE_MAX} : il serait tronqué en silence, donc refusé."
        )
    instant = maintenant or _maintenant()
    return {
        "trace_id": "TRACE-%s" % secrets.token_hex(5).upper(),
        "sujet_kind": niveau,
        "sujet_id": sujet_id,
        "verdict": "",
        "texte": texte,
        "auteur": (auteur or "").strip() or AUTEUR_PAR_DEFAUT,
        "constate_le": instant.date().isoformat(),
        "doc_id": "",
        "origine": ORIGINE_HUMAINE,
        "controle": (controle or "").strip(),
        "controle_version": (controle_version or "").strip(),
        "exercice": (exercice or "").strip(),
        "empreinte": (empreinte or "").strip(),
        "statut": statut,
        "ecrit_a": instant.isoformat(timespec="microseconds"),
    }


def ecrire_verdict(instance: Any, niveau: str, sujet_id: str, statut: str, **champs: Any) -> dict[str, str]:
    ligne = construire_verdict(niveau, sujet_id, statut, **champs)
    store.ecrire(instance, schema.TABLE_TRACES, [ligne], [])
    return ligne


def _cle_d_ordre(ligne: dict[str, str]) -> tuple[str, str]:
    return (ligne.get("ecrit_a") or ligne.get("constate_le") or "", ligne.get("trace_id") or "")


def historique(instance: Any, niveau: str, sujet_id: str, controle: str = "") -> list[dict[str, str]]:
    lignes = [
        l for l in store.lire_table(instance, schema.TABLE_TRACES)
        if l.get("statut")
        and l.get("sujet_kind") == niveau
        and l.get("sujet_id") == sujet_id
        and (l.get("controle") or "") == (controle or "")
    ]
    return sorted(lignes, key=_cle_d_ordre, reverse=True)


def conclusions_sans_statut(instance: Any, niveau: str, sujet_id: str) -> list[dict[str, str]]:
    return sorted(
        (l for l in store.lire_table(instance, schema.TABLE_TRACES)
         if not l.get("statut") and l.get("sujet_kind") == niveau and l.get("sujet_id") == sujet_id
         and (l.get("verdict") or l.get("texte"))),
        key=_cle_d_ordre, reverse=True,
    )


def en_vigueur(instance: Any, niveau: str, sujet_id: str, controle: str = "") -> dict[str, str] | None:
    lignes = historique(instance, niveau, sujet_id, controle)
    if not lignes or lignes[0]["statut"] == vocabulaire.STATUT_RETIRE:
        return None
    return lignes[0]


def empreinte_du_texte(texte: str) -> str:
    return hashlib.sha1((texte or "").strip().encode("utf-8"), usedforsecurity=False).hexdigest()[:16]


def est_a_revoir(verdict: dict[str, str] | None, empreinte_actuelle: str) -> bool:
    return bool(verdict and verdict.get("empreinte") and verdict["empreinte"] != empreinte_actuelle)


def verdicts_en_vigueur(
    instance: Any, niveau: str, sujets: Sequence[str] | None = None
) -> dict[tuple[str, str], dict[str, str]]:
    derniers: dict[tuple[str, str], dict[str, str]] = {}
    voulus = set(sujets) if sujets is not None else None
    for ligne in sorted(store.lire_table(instance, schema.TABLE_TRACES), key=_cle_d_ordre):
        if not ligne.get("statut") or ligne.get("sujet_kind") != niveau:
            continue
        if voulus is not None and ligne["sujet_id"] not in voulus:
            continue
        derniers[(ligne["sujet_id"], ligne.get("controle") or "")] = ligne
    return {c: l for c, l in derniers.items() if l["statut"] != vocabulaire.STATUT_RETIRE}
