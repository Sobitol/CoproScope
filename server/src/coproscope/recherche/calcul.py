# -*- coding: utf-8 -*-

from __future__ import annotations

import calendar
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import get_args

from ..core.reconnaissance_des_mots import (
    Candidat,
    Correspondance,
    Mode,
    Nature,
    Raison,
    SeuilDeDebut,
    jetons,
    jours_ecrits,
    lire_la_requete,
    reconnaitre,
    reconnaitre_un_mot,
)
from . import filtres as filtres_mod
from . import grammaire as g
from . import paliers
from . import signes as signes_mod
from .declarations import Source
from .index_memoire import IndexDeSource, Magasin

Retenue = tuple[Mode, tuple[Raison, ...]]
Retenues = dict[int, Retenue]
_NEUTRE: Retenue = (Mode.EXACT, ())


@dataclass
class _Cadre:

    index: IndexDeSource
    magasin: Magasin
    lecture: g.Lecture
    en_cours: bool
    jour: date
    univers: frozenset[int]
    seuil: SeuilDeDebut
    juges: int = 0
    coupes: bool = False
    source: Source = field(init=False)

    def __post_init__(self) -> None:
        self.source = self.index.source


def juger(index: IndexDeSource, magasin: Magasin, lecture: g.Lecture, en_cours_de_frappe: bool, univers: frozenset[int], jour: date,
          limite: int, seuil: SeuilDeDebut) -> tuple[tuple[Correspondance, ...], int, bool, int]:
    cadre = _Cadre(index, magasin, lecture, en_cours_de_frappe, jour, univers, seuil)
    retenues = _evaluer(cadre, lecture.arbre) if lecture.arbre is not None else None
    if retenues is None:
        return (), 0, cadre.coupes, cadre.juges
    rangees = sorted(retenues.items(), key=lambda paire: (_cle(cadre.source, *paire[1]), paire[0]))
    premieres = tuple(Correspondance(str(rang), palier, raisons) for rang, (palier, raisons) in rangees[:limite])
    return premieres, len(rangees), cadre.coupes, cadre.juges


def a_besoin_d_un_champ(arbre: g.Noeud | None, source: Source) -> str | None:
    exigees = arbre.elements if isinstance(arbre, g.Et) else (arbre,)
    for noeud in exigees:
        if isinstance(noeud, g.Depuis) and not any(c.nature is Nature.DATE for c in source.champs):
            return "une date"
        if isinstance(noeud, g.Signe) and _champ_du_signe(source, signes_mod.SIGNES[noeud.signe]) is None:
            return "le signe « " + noeud.signe + " »"
    return None


def _champ_du_signe(source: Source, ligne: signes_mod.Signe):
    if ligne.lire_par == signes_mod.PAR_NATURE:
        return next((c for c in source.champs if c.nature is ligne.nature), None)
    return next((c for c in source.champs_filtrables() if c.signe == ligne.signe), None)


def _cle(source: Source, palier: Mode, raisons: tuple[Raison, ...]) -> tuple[object, ...]:
    if not raisons:
        return (Mode.EXACT, (), 0, ())
    return paliers.clef_de_rang(Correspondance("", palier, raisons), source)


def _evaluer(c: _Cadre, noeud: g.Noeud) -> Retenues | None:
    if isinstance(noeud, g.Mots):
        return _mots(c, noeud.parts)
    if isinstance(noeud, g.Phrase):
        return _phrase(c, noeud)
    if isinstance(noeud, g.Depuis):
        return _depuis(c, noeud)
    if isinstance(noeud, g.Signe):
        return _signe(c, noeud)
    if isinstance(noeud, g.ValeurDeFiltre):
        return _valeur(c, noeud)
    if isinstance(noeud, g.Sans):
        exclus = _strict(c, noeud.element)
        return None if exclus is None else {rang: _NEUTRE for rang in c.univers if rang not in exclus}
    if isinstance(noeud, g.Ou):
        return _reunir(_evaluer(c, x) for x in noeud.elements)
    if isinstance(noeud, g.Et):
        return _croiser(c, noeud)
    raise TypeError(f"un morceau d'arbre sans calcul : {type(noeud).__name__} (une des formes de {get_args(g.Noeud)})")


def _strict(c: _Cadre, noeud: g.Noeud) -> set[int] | None:
    retenues = _evaluer(c, noeud)
    return None if retenues is None else {rang for rang, (palier, _) in retenues.items() if palier is not Mode.APPROCHANT}


def _reunir(morceaux) -> Retenues | None:
    reunies: Retenues | None = None
    for retenues in morceaux:
        if retenues is None:
            continue
        reunies = {} if reunies is None else reunies
        for rang, (palier, raisons) in retenues.items():
            actuelle = reunies.get(rang)
            if actuelle is None or (palier, sum(r.fautes for r in raisons)) < (actuelle[0], sum(r.fautes for r in actuelle[1])):
                reunies[rang] = (palier, raisons)
    return reunies


def _croiser(c: _Cadre, et: g.Et) -> Retenues | None:
    retenues: Retenues | None = None
    exclusions: list[g.Noeud] = []
    for noeud in et.elements:
        if isinstance(noeud, g.Sans):
            exclusions.append(noeud.element)
            continue
        morceau = _evaluer(c, noeud)
        if morceau is None:
            continue
        retenues = morceau if retenues is None else {
            rang: (max(retenues[rang][0], morceau[rang][0]), retenues[rang][1] + morceau[rang][1]) for rang in retenues.keys() & morceau.keys()}
    if not exclusions:
        return retenues
    retenues = {rang: _NEUTRE for rang in c.univers} if retenues is None else retenues
    for element in exclusions:
        exclus = _strict(c, element)
        if exclus:
            retenues = {rang: v for rang, v in retenues.items() if rang not in exclus}
    return retenues


def _mots(c: _Cadre, parts: Sequence[tuple[int, int]]) -> Retenues | None:
    lue = lire_la_requete(g.copie(c.lecture.texte, parts), c.seuil)
    if not lue.termes:
        return None
    rangs = [rang for rang in c.magasin.rangs_candidats(c.index, lue, c.en_cours) if rang in c.univers]
    c.juges += len(rangs)
    reconnues = reconnaitre(lue, [c.index.candidat(rang) for rang in rangs], en_cours_de_frappe=c.en_cours)
    c.coupes = c.coupes or reconnues.approchants_coupes
    return {int(m.cle): (m.palier, m.raisons) for m in reconnues.correspondances}


def _phrase(c: _Cadre, phrase: g.Phrase) -> Retenues | None:
    parts = ((phrase.debut, phrase.fin),)
    retenues = _mots(c, parts)
    lue = lire_la_requete(g.copie(c.lecture.texte, parts), c.seuil)
    if not retenues or len(lue.termes) < 2:
        return retenues
    debut_permis = lue.debut_permis(c.en_cours)
    champs = [champ for champ in c.source.champs if champ.nature is not Nature.DATE]
    return {rang: v for rang, v in retenues.items() if any(
        _se_suivent(jetons(c.index.fiches[rang].valeurs.get(champ.nom), champ.nature, champ.nom), lue.termes, debut_permis, c.seuil)
        for champ in champs)}


def _se_suivent(formes: Sequence[str], termes: Sequence[str], debut_permis: bool, seuil: SeuilDeDebut) -> bool:
    n = len(termes)

    def est(terme: str, forme: str, debut: bool) -> bool:
        reconnu = reconnaitre_un_mot(terme, forme, Nature.TEXTE, debut_permis=debut, seuil=seuil)
        return reconnu is not None and reconnu.mode is not Mode.APPROCHANT

    return any(all(est(termes[k], formes[i + k], debut_permis and k == n - 1) for k in range(n)) for i in range(len(formes) - n + 1))


def _il_y_a(jour: date, quantite: int, unite: str) -> date:
    try:
        if unite in ("jour", "semaine"):
            return jour - timedelta(days=quantite * (7 if unite == "semaine" else 1))
        total = jour.year * 12 + jour.month - 1 - quantite * (12 if unite == "an" else 1)
        annee, mois = divmod(total, 12)
        return date(annee, mois + 1, min(jour.day, calendar.monthrange(annee, mois + 1)[1]))
    except (OverflowError, ValueError):
        return date.min


def _depuis(c: _Cadre, depuis: g.Depuis) -> Retenues:
    limite = _il_y_a(c.jour, depuis.quantite, depuis.unite)
    champs = [champ for champ in c.source.champs if champ.nature is Nature.DATE]
    retenues: Retenues = {}
    for rang in c.univers:
        valeurs = c.index.fiches[rang].valeurs
        if any(limite <= date.fromisoformat(jour) <= c.jour for champ in champs for jour in jours_ecrits(valeurs.get(champ.nom), Nature.DATE, champ.nom)):
            retenues[rang] = _NEUTRE
    return retenues


def _signe(c: _Cadre, signe: g.Signe) -> Retenues | None:
    ligne = signes_mod.SIGNES[signe.signe]
    champ = _champ_du_signe(c.source, ligne)
    if champ is None:
        return {}
    if ligne.lire_par == signes_mod.PAR_DECLARATION:
        gardes = filtres_mod.garder_les_rangs(c.index, sorted(c.univers), {champ.nom: [champ.valeur_du_signe]}, strict=True)
        return {rang: _NEUTRE for rang in gardes}
    return _par_nature(c, signe, ligne.nature)


def _par_nature(c: _Cadre, signe: g.Signe, nature: Nature | None) -> Retenues | None:
    parts = ((signe.debut + 1, signe.fin),)
    lue = lire_la_requete(g.copie(c.lecture.texte, parts), c.seuil)
    if not lue.termes:
        return None
    rangs = [rang for rang in c.magasin.rangs_candidats(c.index, lue, c.en_cours) if rang in c.univers]
    c.juges += len(rangs)
    candidats = [Candidat(str(rang), tuple(champ for champ in c.index.candidat(rang).champs if champ.nature is nature)) for rang in rangs]
    reconnues = reconnaitre(lue, candidats, en_cours_de_frappe=c.en_cours)
    c.coupes = c.coupes or reconnues.approchants_coupes
    return {int(m.cle): (m.palier, m.raisons) for m in reconnues.correspondances}


def _valeur(c: _Cadre, valeur: g.ValeurDeFiltre) -> Retenues:
    noms = {champ.nom for champ in (*c.source.champs, *c.source.facettes)}
    if valeur.champ not in noms:
        return {}
    gardes = filtres_mod.garder_les_rangs(c.index, sorted(c.univers), {valeur.champ: [c.lecture.texte[valeur.debut:valeur.fin]]}, strict=True)
    return {rang: _NEUTRE for rang in gardes}
