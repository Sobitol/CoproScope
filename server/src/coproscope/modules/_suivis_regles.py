# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Callable, Iterable, Mapping, Sequence

VOUS = "vous"
SYNDIC = "syndic"
DEMANDEURS = frozenset({"copropriétaire", "occupant"})
NOUVELLES = frozenset({"reponse", "piece", "intervention", "assurance", "depense", "annonce"})
REGLE_COMMUNE = frozenset({"piece", "intervention"})
LIVRABLES_ATTENDUS: dict[str, frozenset[str]] = {
    "probleme": REGLE_COMMUNE,
    "demande": REGLE_COMMUNE,
    "question": REGLE_COMMUNE | {"reponse"},
    "fichier": REGLE_COMMUNE,
    "intervention": REGLE_COMMUNE,
}


@dataclass(frozen=True)
class EtatSuivi:

    suivi_id: str
    titre: str
    famille: str
    nature: str
    lieu: str
    urgent: bool
    ouvert_le: str
    ouvert: bool
    clos_le: str
    motif: str
    balle: str | None
    balle_depuis: str
    silence_depart: str
    attente_jours: int | None
    demandeur: str
    demandeur_depuis: str
    resolu_le: str
    signalements: tuple[dict[str, Any], ...]
    evenements: tuple[Mapping[str, str], ...]


def _jours(aujourdhui: date, jour: str) -> int:
    return max(0, (aujourdhui - date.fromisoformat(jour)).days)


def deriver(
    suivi: Mapping[str, str], evenements: Sequence[Mapping[str, str]], aujourdhui: date
) -> EtatSuivi:
    livrables = LIVRABLES_ATTENDUS.get(suivi.get("famille", ""), REGLE_COMMUNE)
    balle: str | None = None
    depuis = ouvert_le = clos_le = motif = resolu_le = ""
    clos = False
    signalements: list[dict[str, Any]] = []
    for ev in evenements:
        type_, acteur, jour = ev["type"], ev["acteur"], ev["date"]
        if type_ == "ouverture":
            ouvert_le = ouvert_le or jour
            balle, depuis = VOUS, jour
        if type_ in ("ouverture", "signalement"):
            signalements.append(
                {"date": jour, "acteur": acteur, "demandeur": acteur in DEMANDEURS, "repondu": ""}
            )
        elif type_ == "transmission" or (type_ == "relance" and acteur == VOUS):
            if not clos and balle != SYNDIC:
                balle, depuis = SYNDIC, jour
        elif type_ in livrables and acteur != VOUS:
            if not clos and balle != VOUS:
                balle, depuis = VOUS, jour
        elif type_ == "constat":
            resolu_le = jour
            if not clos and balle != VOUS:
                balle, depuis = VOUS, jour
        elif type_ == "reponse_demandeur":
            for signalement in signalements:
                if signalement["demandeur"] and signalement["date"] <= jour:
                    signalement["repondu"] = jour
        elif type_ == "cloture":
            clos, clos_le, motif = True, jour, ev.get("resume", "")
            balle, depuis = None, ""
        elif type_ == "reouverture":
            clos, clos_le, motif = False, "", ""
            balle, depuis = VOUS, jour
    silence_depart = ""
    attente: int | None = None
    if balle == SYNDIC:
        nouvelles = [
            ev["date"] for ev in evenements
            if ev["type"] in NOUVELLES and ev["acteur"] != VOUS and ev["date"] >= depuis
        ]
        silence_depart = max(nouvelles) if nouvelles else depuis
        attente = _jours(aujourdhui, silence_depart)
    elif balle == VOUS:
        attente = _jours(aujourdhui, depuis)
    en_attente = [
        s for s in signalements
        if s["demandeur"] and (not s["repondu"] or (resolu_le and s["repondu"] < resolu_le))
    ]
    if not any(s["demandeur"] for s in signalements):
        demandeur = ""
    else:
        demandeur = "attend" if en_attente else "repondu"
    return EtatSuivi(
        suivi_id=suivi["suivi_id"],
        titre=suivi.get("titre", ""),
        famille=suivi.get("famille", ""),
        nature=suivi.get("nature", ""),
        lieu=suivi.get("lieu", ""),
        urgent=suivi.get("urgent", "") == "1",
        ouvert_le=ouvert_le,
        ouvert=not clos,
        clos_le=clos_le,
        motif=motif,
        balle=balle,
        balle_depuis=depuis,
        silence_depart=silence_depart,
        attente_jours=attente,
        demandeur=demandeur,
        demandeur_depuis=min((s["date"] for s in en_attente), default=""),
        resolu_le=resolu_le,
        signalements=tuple(signalements),
        evenements=tuple(evenements),
    )


def deriver_tout(
    suivis: Iterable[Mapping[str, str]],
    evenements: Iterable[Mapping[str, str]],
    aujourdhui: date,
) -> list[EtatSuivi]:
    par_suivi: dict[str, list[Mapping[str, str]]] = {}
    for ev in evenements:
        par_suivi.setdefault(ev["suivi_id"], []).append(ev)
    return [
        deriver(suivi, par_suivi.get(suivi["suivi_id"], []), aujourdhui) for suivi in suivis
    ]


BOITES: tuple[tuple[str, str, Callable[[EtatSuivi], bool]], ...] = (
    ("a_faire", "À faire", lambda e: e.ouvert and e.balle == VOUS),
    ("syndic", "En attente du syndic", lambda e: e.ouvert and e.balle == SYNDIC),
    ("demandeur", "Un demandeur attend", lambda e: e.ouvert and e.demandeur == "attend"),
    ("ouverts", "Ouverts", lambda e: e.ouvert),
    ("clos", "Clos", lambda e: not e.ouvert),
    ("tous", "Tous", lambda e: True),
)
CLES_BOITES = tuple(cle for cle, _, _ in BOITES)
BOITE_PAR_DEFAUT = "a_faire"


def filtrer(etats: Iterable[EtatSuivi], boite: str) -> list[EtatSuivi]:
    predicat = next(p for cle, _, p in BOITES if cle == boite)
    return ordonner(e for e in etats if predicat(e))


def compter(etats: Sequence[EtatSuivi]) -> dict[str, int]:
    return {cle: len(filtrer(etats, cle)) for cle in CLES_BOITES}


def ordonner(etats: Iterable[EtatSuivi]) -> list[EtatSuivi]:
    return sorted(
        etats,
        key=lambda e: (
            0 if e.urgent and e.ouvert else 1,
            -(e.attente_jours if e.attente_jours is not None else -1),
            e.suivi_id,
        ),
    )
