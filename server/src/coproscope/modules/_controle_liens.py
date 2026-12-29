from __future__ import annotations

import secrets
from datetime import datetime
from typing import Any

from . import _actes_schema as schema
from . import _actes_store as store
from . import _actes_vocabulaire as v
from .tickets.schema import AUTEUR_PAR_DEFAUT

ORIGINE_HUMAINE = "CORRIGE_HUMAIN"
RELATIONS_DES_GESTES = v.relations_de(v.ECRIVAIN_GESTES_HUMAINS)
CIBLES_DE_L_ANNULATION = (v.KIND_ASSEMBLEE, v.KIND_RESOLUTION)


class LienRefuse(ValueError):
    pass


def _maintenant() -> datetime:
    return datetime.now().astimezone()


def _couple(ligne: dict[str, str]) -> tuple[str, str, str, str, str]:
    return (ligne["source_kind"], ligne["source_id"], ligne["relation"], ligne["target_kind"], ligne["target_id"])


def _ordre(ligne: dict[str, str]) -> tuple[str, str]:
    return (ligne.get("ecrit_a") or ligne.get("constate_le") or "", ligne.get("lien_id") or "")


def _centimes(valeur: Any) -> str:
    if valeur in ("", None):
        return ""
    try:
        entier = int(valeur)
    except (TypeError, ValueError):
        raise LienRefuse("Le montant d'un rattachement s'écrit en centimes entiers : jamais un décimal ni un mot.") from None
    return str(entier)


def poser(
    instance: Any,
    relation: str,
    source: tuple[str, str],
    cible: tuple[str, str],
    *,
    provenance: str = v.PROV_POSE,
    sens: str = "",
    nature_preuve: str = "",
    montant_centimes: Any = "",
    motif: str = "",
    auteur: str = "",
    maintenant: datetime | None = None,
) -> dict[str, str]:
    if relation not in RELATIONS_DES_GESTES:
        raise LienRefuse(f"Relation {relation!r} : aucun geste humain ne l'écrit. Possibles : {', '.join(RELATIONS_DES_GESTES)}.")
    if provenance not in v.PROVENANCES:
        raise LienRefuse(f"Provenance {provenance!r} inconnue.")
    (source_kind, source_id), (target_kind, target_id) = source, cible
    if not (source_id or "").strip() or not (target_id or "").strip():
        raise LienRefuse("Sans clé qui tient, l'objet n'est pas encore rattachable : aucun lien n'est écrit.")
    if source_kind not in v.KINDS or target_kind not in v.KINDS:
        raise LienRefuse(f"Genre d'extrémité inconnu. Déclarés : {', '.join(v.KINDS)}.")
    if relation == v.REL_ANNULE and (source_kind != v.KIND_DOSSIER or target_kind not in CIBLES_DE_L_ANNULATION):
        raise LienRefuse("Un lien d'annulation part du dossier d'un jugement et vise l'assemblée ou une résolution.")
    if relation == v.REL_RATTACHE:
        if target_kind != v.KIND_OPERATION:
            raise LienRefuse("Un rattachement vise une opération des comptes.")
        if provenance in (v.PROV_POSE, v.PROV_CONFIRME) and not (sens and nature_preuve):
            raise LienRefuse("Un rattachement dit son sens (dépense ou recette) et la nature de sa preuve.")
        if provenance in (v.PROV_POSE, v.PROV_CONFIRME) and sens in v.SENS and nature_preuve in v.SENS_ADMIS_PAR_NATURE \
                and sens not in v.SENS_ADMIS_PAR_NATURE[nature_preuve]:
            admis = " ou ".join("une dépense" if s == v.SENS_DEPENSE else "une recette" for s in v.SENS_ADMIS_PAR_NATURE[nature_preuve])
            raise LienRefuse(f"Cette nature de pièce ne peut dire que {admis} : le sens choisi ne lui convient pas, rien n'a été écrit.")
    instant = maintenant or _maintenant()
    ligne = {
        "lien_id": "LIEN-%s" % secrets.token_hex(6).upper(),
        "source_kind": source_kind, "source_id": source_id.strip(),
        "relation": relation,
        "target_kind": target_kind, "target_id": target_id.strip(),
        "provenance": provenance,
        "motif": (motif or "").strip(),
        "constate_le": instant.date().isoformat(),
        "auteur": (auteur or "").strip() or AUTEUR_PAR_DEFAUT,
        "doc_id": "",
        "origine": ORIGINE_HUMAINE,
        "sens": sens, "nature_preuve": nature_preuve,
        "montant_centimes": _centimes(montant_centimes),
        "ecrit_a": instant.isoformat(timespec="microseconds"),
    }
    store.ecrire(instance, schema.TABLE_LIENS, [ligne], [], relations=[relation])
    return ligne


def defaire(instance: Any, relation: str, source: tuple[str, str], cible: tuple[str, str], **champs: Any) -> dict[str, str]:
    en_vigueur = lien_en_vigueur(instance, relation, source, cible)
    if en_vigueur is None:
        raise LienRefuse("Aucun lien en vigueur à détacher sur ce couple.")
    return poser(instance, relation, source, cible, provenance=v.PROV_DEFAIT,
                 sens=en_vigueur.get("sens", ""), nature_preuve=en_vigueur.get("nature_preuve", ""),
                 montant_centimes=en_vigueur.get("montant_centimes", ""), **champs)


def refuser(instance: Any, relation: str, source: tuple[str, str], cible: tuple[str, str], **champs: Any) -> dict[str, str]:
    return poser(instance, relation, source, cible, provenance=v.PROV_REFUSE, **champs)


def _dernieres(instance: Any, relation: str) -> dict[tuple[str, str, str, str, str], dict[str, str]]:
    dernieres: dict[tuple[str, str, str, str, str], dict[str, str]] = {}
    lignes = [l for l in store.lire_table(instance, schema.TABLE_LIENS) if l.get("relation") == relation]
    for ligne in sorted(lignes, key=_ordre):
        dernieres[_couple(ligne)] = ligne
    return dernieres


def lien_en_vigueur(instance: Any, relation: str, source: tuple[str, str], cible: tuple[str, str]) -> dict[str, str] | None:
    ligne = _dernieres(instance, relation).get((source[0], source[1], relation, cible[0], cible[1]))
    if ligne is None or ligne["provenance"] in v.PROVENANCES_QUI_RETIRENT:
        return None
    return ligne


def liens_en_vigueur(instance: Any, relation: str) -> list[dict[str, str]]:
    return [l for l in _dernieres(instance, relation).values() if l["provenance"] not in v.PROVENANCES_QUI_RETIRENT]


def historique(instance: Any, relation: str, source: tuple[str, str], cible: tuple[str, str]) -> list[dict[str, str]]:
    couple = (source[0], source[1], relation, cible[0], cible[1])
    return sorted((l for l in store.lire_table(instance, schema.TABLE_LIENS)
                   if l.get("relation") == relation and _couple(l) == couple), key=_ordre, reverse=True)


def proposition_refusee(instance: Any, relation: str, source: tuple[str, str], cible: tuple[str, str]) -> bool:
    ligne = _dernieres(instance, relation).get((source[0], source[1], relation, cible[0], cible[1]))
    return bool(ligne and ligne["provenance"] == v.PROV_REFUSE)
