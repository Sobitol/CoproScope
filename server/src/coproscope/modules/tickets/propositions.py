# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable, Mapping

from .etats import EtatTicket, Etats, calculer
from .gestes import geste
from .liens import portant_un_geste

AUTEUR_REGLE = "regle"
REGLES = ("meme_personne", "meme_lot", "meme_batiment")


@dataclass(frozen=True)
class Candidat:
    source: str
    relation: str
    cible: str
    preuve: str


@dataclass(frozen=True)
class Passage:
    regle: str
    passage_id: str
    proposes: int
    deja_tranches: int
    fichier_non_lu: bool = False
    batiments_sans_distinction: int = 0


def _lots(etat: EtatTicket) -> set[str]:
    return set(etat.lots) | {lot for s in etat.signalements for lot in s.lots}


def _paires(ouverts: list[EtatTicket], cle: Any) -> Iterable[tuple[EtatTicket, EtatTicket, str]]:
    for i, recent in enumerate(ouverts):
        for ancien in ouverts[:i]:
            communs = sorted(cle(recent) & cle(ancien))
            if communs:
                yield recent, ancien, communs[0]


def candidats(
    etats: Etats, regle: str, *, batiments: Mapping[str, str] | None = None
) -> list[Candidat]:
    ouverts = sorted(
        (t for t in etats.tickets if t.ouvert and not t.regroupe_dans),
        key=lambda t: (t.ouvert_le, t.numero),
    )
    if regle == "meme_personne":
        def personnes(t: EtatTicket) -> set[str]:
            return {s.personne for s in t.signalements if s.personne}
        return [Candidat(r.ticket_id, "lie_a", a.ticket_id, "meme_personne:" + p)
                for r, a, p in _paires(ouverts, personnes)]
    if regle == "meme_lot":
        return [Candidat(r.ticket_id, "lie_a", a.ticket_id, "meme_lot:" + lot)
                for r, a, lot in _paires(ouverts, _lots)]
    if regle == "meme_batiment":
        if batiments is None:
            return []
        distinctifs = set(batiments.values()) - set(sans_distinction(batiments))
        def batiments_de(t: EtatTicket) -> set[str]:
            return {batiments[lot] for lot in _lots(t) if batiments.get(lot) in distinctifs}
        return [Candidat(r.ticket_id, "lie_a", a.ticket_id, "meme_batiment:" + b)
                for r, a, b in _paires(ouverts, batiments_de)]
    raise ValueError("règle inconnue : %s" % regle)


def sans_distinction(batiments: Mapping[str, str]) -> tuple[str, ...]:
    lots = set(batiments)
    return tuple(sorted(b for b in set(batiments.values()) if b and {l for l, x in batiments.items() if x == b} == lots))


def passer(
    instance: Any, regle: str, *, maintenant: datetime, batiments: Mapping[str, str] | None = None,
) -> Passage:
    if regle not in REGLES:
        raise ValueError("règle inconnue : %s" % regle)
    with geste(instance, maintenant, AUTEUR_REGLE) as (ecrivain, magasin):
        etats = calculer(magasin, ecrivain.aujourdhui)
        tranches = portant_un_geste(magasin.liens)
        tous = candidats(etats, regle, batiments=batiments)
        retenus = [
            c for c in tous
            if ("ticket", c.source, c.relation, "ticket", c.cible) not in tranches
        ]
        passage_id = ecrivain.ligne("passage_de_regle", {"regle": regle, "proposes": len(retenus)})
        for candidat in retenus:
            ecrivain.lien(
                ("ticket", candidat.source), candidat.relation, ("ticket", candidat.cible),
                provenance="propose", regle=regle, passage_id=passage_id, preuve=candidat.preuve,
            )
    return Passage(regle, passage_id, len(retenus), len(tous) - len(retenus),
                   fichier_non_lu=regle == "meme_batiment" and batiments is None,
                   batiments_sans_distinction=len(sans_distinction(batiments)) if regle == "meme_batiment"
                   and batiments is not None else 0)


def passer_tout(instance: Any, *, maintenant: datetime, batiments: Mapping[str, str] | None = None) -> tuple[Passage, ...]:
    return tuple(passer(instance, regle, maintenant=maintenant, batiments=batiments) for regle in REGLES)


def dernier_passage(magasin: Any) -> str:
    return max((l.date_fait for l in magasin.journal if l.type == "passage_de_regle"), default="")
