from __future__ import annotations

from collections import Counter
from typing import Any, Iterable, Mapping, Sequence

from ._extranet_schema import RUBRIQUE_PARCOURUE
from ._extranet_referentiel import (
    ATTENDU_DECLARE,
    ATTENDU_TEXTE,
    ATTENDUS_AVEC_RESERVE,
    ATTENDUS_NON_COMPTABLES,
    INDETERMINE,
    LISTE_MINIMALE,
    NON_PARCOURUE,
    NON_RATTACHE,
    NON_SERVI,
    SANS_OBJET,
    SERVI_EN_APPARENCE,
    Rubrique,
    dedupliquer,
    rubrique as _rubrique,
)

COMPTE_PARTAGE = "EMPLACEMENT_PARTAGE"
COMPTE_ATTRIBUABLE = "EMPLACEMENT_EXCLUSIF"
COMPTE_ABSENT = "AUCUN_EMPLACEMENT"
COMPTE_INCOMPLET = "COUVERTURE_INCOMPLETE"


def _qui_partage(
    rattachements: Mapping[str, Sequence[str]], codes: Sequence[str], sauf: str
) -> list[str]:
    voisines = []
    for identifiant, autres in rattachements.items():
        if identifiant == sauf:
            continue
        if any(c in codes for c in autres):
            voisines.append(identifiant)
    return voisines


def _emplacements_partages(rattachements: Mapping[str, Sequence[str]]) -> set[str]:
    compte: Counter[str] = Counter()
    for codes in rattachements.values():
        for code in set(codes):
            compte[code] += 1
    return {code for code, n in compte.items() if n > 1}


def _observation(rubriques: Iterable[Mapping[str, Any]]) -> dict[str, dict]:
    vu: dict[str, dict] = {}
    for r in rubriques:
        code = str(r.get("rubrique_code", "") or "").strip()
        if not code:
            continue
        if "etat" in r:
            parcourue = r.get("etat") == RUBRIQUE_PARCOURUE
            nb = int(r.get("nb_pieces") or 0)
        else:
            parcourue = bool(r.get("presente", False))
            pieces = r.get("pieces")
            if pieces is None:
                pieces = [l for l in (r.get("lignes") or []) if l.get("a_une_facture")]
            nb = len(pieces or [])
        vu[code] = {"parcourue": parcourue, "nb_pieces": nb}
    return vu


def _attendu_de(
    obligation: Rubrique, attendus: Mapping[str, int]
) -> tuple[int | None, str]:
    if obligation.attendu_source == ATTENDU_TEXTE and obligation.attendu is not None:
        return obligation.attendu, ATTENDU_TEXTE
    if obligation.attendu_source in ATTENDUS_NON_COMPTABLES:
        return None, obligation.attendu_source
    declare = attendus.get(obligation.identifiant)
    if declare is None or str(declare).strip() == "":
        return None, obligation.attendu_source
    try:
        return int(float(declare)), ATTENDU_DECLARE
    except (TypeError, ValueError):
        return None, obligation.attendu_source


def etat_par_obligation(
    releve: Mapping[str, Any],
    *,
    rattachements: Mapping[str, Sequence[str]] | None = None,
    attendus: Mapping[str, int] | None = None,
    sans_objet: Iterable[str] = (),
) -> list[dict[str, Any]]:
    rattachements = dict(rattachements or {})
    attendus = dict(attendus or {})
    dispenses = set()
    for identifiant in sans_objet:
        _rubrique(identifiant)
        dispenses.add(identifiant)
    vu = _observation(releve.get("rubriques") or ())
    partages = _emplacements_partages(rattachements)

    sortie: list[dict[str, Any]] = []
    for obligation in LISTE_MINIMALE:
        ligne: dict[str, Any] = {
            "identifiant": obligation.identifiant,
            "college": obligation.college,
            "intitule": obligation.intitule,
            "fondement": obligation.citation(),
            "reste_a_verifier": obligation.critere_complementaire,
            "emplacements": list(rattachements.get(obligation.identifiant, ())),
        }

        if obligation.identifiant in dispenses:
            ligne["etat"] = SANS_OBJET
            sortie.append(ligne)
            continue

        codes = []
        for brut in ligne["emplacements"]:
            propre = str(brut or "").strip()
            if propre and propre not in codes:
                codes.append(propre)
        ligne["emplacements"] = codes
        if not codes:
            ligne["etat"] = NON_RATTACHE
            ligne["compte"] = COMPTE_ABSENT
            sortie.append(ligne)
            continue

        parcourus = [c for c in codes if vu.get(c, {}).get("parcourue")]
        if not parcourus:
            ligne["etat"] = NON_PARCOURUE
            ligne["compte"] = COMPTE_ABSENT
            sortie.append(ligne)
            continue

        observe = sum(vu[c]["nb_pieces"] for c in parcourus)
        ligne["observe"] = observe
        ligne["emplacements_parcourus"] = parcourus
        if len(parcourus) < len(codes):
            ligne["emplacements_non_parcourus"] = [c for c in codes if c not in parcourus]

        partage = any(c in partages for c in parcourus)
        incomplet = len(parcourus) < len(codes)
        if partage:
            ligne["compte"] = COMPTE_PARTAGE
        elif incomplet:
            ligne["compte"] = COMPTE_INCOMPLET
        else:
            ligne["compte"] = COMPTE_ATTRIBUABLE
        ligne["etat"] = SERVI_EN_APPARENCE if observe else NON_SERVI
        if obligation.condition:
            ligne["condition"] = obligation.condition

        attendu, origine = _attendu_de(obligation, attendus)
        if attendu is not None:
            ligne["attendu"] = attendu
            ligne["attendu_source"] = origine
            if ligne["compte"] == COMPTE_ATTRIBUABLE:
                ligne["ecart"] = max(0, attendu - observe)
                reserve = ATTENDUS_AVEC_RESERVE.get(obligation.attendu_source)
                if reserve:
                    ligne["reserve_sur_le_compte"] = reserve
            elif partage:
                voisines = _qui_partage(
                    rattachements, parcourus, obligation.identifiant
                )
                noms = [_rubrique(v).intitule for v in voisines]
                ligne["partage_avec"] = voisines
                detail = (
                    " Cette rubrique sert aussi: " + "; ".join(noms) + "."
                    if noms else ""
                )
                ligne["ecart_non_calculable"] = (
                    f"On ne peut pas dire combien des {observe} pieces vues "
                    f"relevent de cette obligation." + detail
                )
            else:
                manquants = ", ".join(c for c in codes if c not in parcourus)
                ligne["ecart_non_calculable"] = (
                    "Une partie des emplacements n'a pas ete parcourue "
                    f"({manquants}): le compte observe est incomplet."
                )
        sortie.append(ligne)
    return sortie


def manques(etats: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    candidats = set()
    for e in etats:
        if e.get("condition") and not e.get("observe", 0):
            continue
        if e.get("ecart", 0) > 0:
            candidats.add(e["identifiant"])
            continue
        if e.get("etat") != NON_SERVI:
            continue
        attendu = e.get("attendu")
        if attendu is not None:
            if attendu <= e.get("observe", 0):
                continue
            candidats.add(e["identifiant"])
            continue
        if e.get("condition"):
            continue
        candidats.add(e["identifiant"])
    gardes = dedupliquer(candidats)
    return [e for e in etats if e["identifiant"] in gardes]


def resume(etats: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    par_etat: Counter[str] = Counter(e.get("etat", INDETERMINE) for e in etats)
    return {
        "obligations": len(etats),
        "par_etat": dict(par_etat),
        "manques": len(manques(etats)),
        "non_rattachees": par_etat.get(NON_RATTACHE, 0),
        "non_parcourues": par_etat.get(NON_PARCOURUE, 0),
    }
