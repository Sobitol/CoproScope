# -*- coding: utf-8 -*-
from __future__ import annotations

import html as _html
import re
from dataclasses import dataclass
from typing import Any, Callable

ABSENTE, ILLISIBLE, VIDE, PRESENTE = "absente", "illisible", "vide", "presente"

INCONNU = "—"

MARQUE_ECRAN = "data-cs-ecran"


@dataclass(frozen=True)
class Source:

    etat: str
    lignes: tuple[Any, ...] = ()


@dataclass(frozen=True)
class Ecran:
    chemin: str
    nom: str
    lire: Callable[[Any], Source] | None
    absente: str


@dataclass(frozen=True)
class Etat:
    chemin: str
    nom: str
    en_pause: bool
    raison: str
    source: str = ""


EN_PAUSE_PAR_DECISION: dict[str, str] = {}


def ecrans() -> tuple[Ecran, ...]:
    from .contractops_view import lire_source as contrats
    from .incidentops_view import lire_source as incidents
    from .pieces_source import lire_source as pieces

    return (
        Ecran("/pieces?proof=missing", "Pièces manquantes", pieces,
              "Pas encore branché sur votre copropriété : aucune liste de pièces attendues n'y a encore été saisie "
              "ni importée."),
        Ecran("/travaux", "Travaux suivis", None,
              "Pas encore branché : CoproScope ne sait pas encore lire les travaux de votre copropriété."),
        Ecran("/incidents", "Incidents et sinistres", incidents,
              "Pas encore branché : CoproScope n'a trouvé aucun registre des incidents pour votre copropriété."),
        Ecran("/contrats", "Contrats et obligations", contrats,
              "Pas encore branché : CoproScope n'a encore tiré aucune synthèse des contrats de vos documents."),
    )


def etats(instance: Any) -> dict[str, Etat]:
    sortie: dict[str, Etat] = {}
    for ecran in ecrans():
        if ecran.chemin in EN_PAUSE_PAR_DECISION:
            sortie[ecran.chemin] = Etat(ecran.chemin, ecran.nom, True, EN_PAUSE_PAR_DECISION[ecran.chemin], "decision")
            continue
        etat = ecran.lire(instance).etat if ecran.lire is not None else ABSENTE
        if etat == ABSENTE:
            raison = ecran.absente
        elif etat == ILLISIBLE:
            raison = "Le fichier de cette page existe dans votre copropriété, mais CoproScope ne parvient pas à le lire."
        else:
            raison = ""
        sortie[ecran.chemin] = Etat(ecran.chemin, ecran.nom, bool(raison), raison, etat)
    return sortie


def couvre(ecran: str, chemin: str) -> bool:
    from urllib.parse import parse_qsl

    base, _, requete = chemin.split("#", 1)[0].partition("?")
    cible, _, attendus = ecran.partition("?")
    if not attendus:
        return base == cible or base.startswith(cible + "/")
    presents = set(parse_qsl(requete, keep_blank_values=True))
    return base == cible and set(parse_qsl(attendus, keep_blank_values=True)) <= presents


def en_pause(etats_: dict[str, Etat], chemin: str) -> Etat | None:
    for etat in etats_.values():
        if etat.en_pause and couvre(etat.chemin, chemin):
            return etat
    return None


_ANCRE = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.S | re.I)
_ATTRIBUT = re.compile(r"""\b(href|class|aria-label|aria-current)\s*=\s*(["'])(.*?)\2""", re.S | re.I)
_CACHE = re.compile(r"""<(\w+)\b[^>]*\baria-hidden\s*=\s*["']true["'][^>]*>.*?</\1\s*>""", re.S | re.I)


def griser_liens(html: str, etats_: dict[str, Etat]) -> tuple[str, int]:
    from ._parcours_liens import lien_interne

    compte = 0

    def remplacer(m: re.Match) -> str:
        nonlocal compte
        attributs = {nom.lower(): valeur for nom, _, valeur in _ATTRIBUT.findall(m.group(1))}
        interne = lien_interne(_html.unescape(attributs.get("href", "")))
        etat = en_pause(etats_, interne) if interne else None
        if etat is None:
            return m.group(0)
        compte += 1
        visible = _html.unescape(re.sub(r"<[^>]+>", " ", _CACHE.sub(" ", m.group(2))))
        nom = " ".join(visible.split()) or " ".join(_html.unescape(attributs.get("aria-label", "")).split()) or etat.nom
        return ancre_en_pause(attributs.get("class", ""), etat.chemin, nom, etat.raison, m.group(2),
                              attributs.get("aria-current"))

    return _ANCRE.sub(remplacer, html), compte


def ancre_en_pause(classe: str, chemin: str, nom: str, raison: str, contenu: str, courant: str | None = None) -> str:
    attribut_courant = ' aria-current="%s"' % _html.escape(courant) if courant is not None else ""
    return ('<a class="%s cs-en-pause" role="link" aria-disabled="true" tabindex="0"%s %s="%s" title="%s" aria-label="%s">'
            '%s</a>' % (_html.escape(classe), attribut_courant, MARQUE_ECRAN, _html.escape(chemin), _html.escape(raison),
                        _html.escape("%s, en pause. %s" % (nom, raison)), contenu))
