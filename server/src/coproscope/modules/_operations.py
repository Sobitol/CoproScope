# -*- coding: utf-8 -*-

from __future__ import annotations

import secrets
import threading
from datetime import datetime
from typing import Any

from . import _actes_schema as schema
from . import _actes_store as store
from . import _actes_vocabulaire as vocabulaire
from .tickets.schema import AUTEUR_DE_LA_DECLARATION, AUTEUR_PAR_DEFAUT

ORIGINE_HUMAINE = vocabulaire.ORIGINE_CORRIGE
LIBELLE_MAX = 300
_NAISSANCES = threading.Lock()


class OperationRefusee(ValueError):
    pass


def _maintenant() -> datetime:
    return datetime.now().astimezone()


def _ligne(
    operation_id: str, fondement: str, ancre_kind: str, ancre_id: str, libelle: str, exercice: str, etat: str,
    remplace: str, auteur: str, instant: datetime,
) -> dict[str, str]:
    return {
        "ligne_id": "OPL-%s" % secrets.token_hex(5).upper(), "operation_id": operation_id, "fondement": fondement,
        "ancre_kind": ancre_kind, "ancre_id": ancre_id, "libelle": libelle, "exercice": exercice, "etat": etat,
        "remplace": remplace, "constate_le": instant.date().isoformat(), "ecrit_a": instant.isoformat(timespec="microseconds"),
        "auteur": auteur, "doc_id": "", "origine": ORIGINE_HUMAINE,
    }


def _verifier_le_libelle(libelle: str) -> str:
    libelle = (libelle or "").strip()
    if not libelle:
        raise OperationRefusee("Une opération sans nom n'est pas écrite.")
    if len(libelle) > LIBELLE_MAX:
        raise OperationRefusee(f"Nom de {len(libelle)} caractères, maximum {LIBELLE_MAX} : refusé, jamais tronqué.")
    return libelle


def lignes(instance: Any) -> list[dict[str, str]]:
    return store.lire_table(instance, schema.TABLE_OPERATIONS)


def _ecrire(instance: Any, ligne: dict[str, str]) -> dict[str, str]:
    store.ecrire(instance, schema.TABLE_OPERATIONS, [ligne], [])
    return ligne


def _en_vigueur_par_id(toutes: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    derniere: dict[str, dict[str, str]] = {}
    for l in sorted(toutes, key=lambda x: (x.get("ecrit_a") or x.get("constate_le") or "", x["ligne_id"])):
        derniere[l["operation_id"]] = l
    return derniere


def operations(instance: Any, exercice: str | None = None, *, fondement: str | None = None) -> list[dict[str, str]]:
    sortie = [
        l for l in _en_vigueur_par_id(lignes(instance)).values()
        if l["etat"] == vocabulaire.ETAT_OPERATION_EN_VIGUEUR
        and (exercice is None or l["exercice"] == exercice)
        and (fondement is None or l["fondement"] == fondement)
    ]
    return sorted(sortie, key=lambda l: (l["ecrit_a"], l["operation_id"]))


def operation(instance: Any, operation_id: str) -> dict[str, str] | None:
    derniere = _en_vigueur_par_id(lignes(instance)).get(operation_id)
    return derniere if derniere and derniere["etat"] == vocabulaire.ETAT_OPERATION_EN_VIGUEUR else None


def une_resolution_de_depense_adoptee(acte: dict[str, str]) -> bool:
    return (
        acte.get("nature") == vocabulaire.NATURE_RESOLUTION_AG
        and acte.get("portee") == vocabulaire.PORTEE_ENGAGEMENT_DEPENSE
        and acte.get("resultat") == vocabulaire.RESULTAT_ADOPTEE
    )


def naitre_d_une_resolution(instance: Any, acte: dict[str, str], *, maintenant: datetime | None = None) -> dict[str, str] | None:
    if not une_resolution_de_depense_adoptee(acte):
        raise OperationRefusee("Seule une résolution de dépense adoptée fait naître une opération de travaux votés.")
    deja = any(
        l["ancre_kind"] == vocabulaire.ANCRE_RESOLUTION and l["ancre_id"] == acte["acte_id"] for l in lignes(instance)
    )
    if deja:
        return None
    libelle = _verifier_le_libelle(acte.get("objet", ""))
    return _ecrire(instance, _ligne(
        "OP-%s" % secrets.token_hex(5).upper(), vocabulaire.FONDEMENT_TRAVAUX_VOTES, vocabulaire.ANCRE_RESOLUTION,
        acte["acte_id"], libelle, acte.get("exercice", ""), vocabulaire.ETAT_OPERATION_EN_VIGUEUR, "",
        AUTEUR_DE_LA_DECLARATION, maintenant or _maintenant(),
    ))


def assurer_les_naissances(
    instance: Any, *, maintenant: datetime | None = None, ignorees: list[str] | None = None
) -> int:
    n = 0
    with _NAISSANCES:
        nees = {l["ancre_id"] for l in lignes(instance) if l["ancre_kind"] == vocabulaire.ANCRE_RESOLUTION}
        for acte in store.lire_table(instance, schema.TABLE_ACTES):
            if not une_resolution_de_depense_adoptee(acte) or acte["acte_id"] in nees:
                continue
            try:
                if naitre_d_une_resolution(instance, acte, maintenant=maintenant):
                    n += 1
                    nees.add(acte["acte_id"])
            except OperationRefusee:
                if ignorees is not None:
                    ignorees.append(acte.get("acte_id", ""))
    return n


def nommer(
    instance: Any, libelle: str, exercice: str, *, auteur: str = "", maintenant: datetime | None = None
) -> dict[str, str]:
    return _ecrire(instance, _ligne(
        "OP-%s" % secrets.token_hex(5).upper(), vocabulaire.FONDEMENT_A_CLASSER, vocabulaire.ANCRE_PIECES, "",
        _verifier_le_libelle(libelle), (exercice or "").strip(), vocabulaire.ETAT_OPERATION_EN_VIGUEUR, "",
        (auteur or "").strip() or AUTEUR_PAR_DEFAUT, maintenant or _maintenant(),
    ))


def _suite(instance: Any, operation_id: str, **changement: str) -> dict[str, str]:
    avant = _en_vigueur_par_id(lignes(instance)).get(operation_id)
    if not avant:
        raise OperationRefusee(f"Opération {operation_id!r} inconnue : sans clé qui tient, rien ne s'écrit.")
    if avant["etat"] != vocabulaire.ETAT_OPERATION_EN_VIGUEUR and "etat" not in changement:
        raise OperationRefusee("Cette opération est retirée : on ne change que ce qui est en vigueur.")
    auteur = changement.pop("auteur", "") or AUTEUR_PAR_DEFAUT
    maintenant = _maintenant()
    nouvelle = {**avant, **changement, "ligne_id": "OPL-%s" % secrets.token_hex(5).upper(), "remplace": avant["ligne_id"],
                "constate_le": maintenant.date().isoformat(), "ecrit_a": maintenant.isoformat(timespec="microseconds"), "auteur": auteur,
                "origine": ORIGINE_HUMAINE, "doc_id": ""}
    return _ecrire(instance, nouvelle)


def renommer(instance: Any, operation_id: str, libelle: str, *, auteur: str = "") -> dict[str, str]:
    return _suite(instance, operation_id, libelle=_verifier_le_libelle(libelle), auteur=auteur)


def reclasser(instance: Any, operation_id: str, fondement: str, *, auteur: str = "") -> dict[str, str]:
    if fondement not in vocabulaire.FONDEMENTS:
        raise OperationRefusee(f"Fondement {fondement!r} inconnu. Fondements déclarés : {', '.join(vocabulaire.FONDEMENTS)}.")
    return _suite(instance, operation_id, fondement=fondement, auteur=auteur)


def retirer(instance: Any, operation_id: str, *, auteur: str = "") -> dict[str, str]:
    return _suite(instance, operation_id, etat=vocabulaire.ETAT_OPERATION_RETIREE, auteur=auteur)
