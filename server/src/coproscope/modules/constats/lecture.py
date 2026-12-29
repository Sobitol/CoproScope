from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, Callable

from . import registre
from .forme import INAPPLICABLE, Constat, Entree, FormeRefusee, Phrase, Sujet

SUJETS_GENERAUX = ("copropriete", "exercice")
_PARTAGE: ContextVar[dict[str, Any] | None] = ContextVar("constats_partage", default=None)


def une_fois(cle: str, fabriquer: Callable[[], Any]) -> Any:
    partage = _PARTAGE.get()
    if partage is None:
        return fabriquer()
    if cle not in partage:
        partage[cle] = fabriquer()
    return partage[cle]


class ResultatRefuse(FormeRefusee):
    pass


class ListeVideSansMot(ResultatRefuse):
    pass


class IdentiteDouble(FormeRefusee):
    pass


@dataclass(frozen=True)
class Tu:

    raison: Phrase
    manquantes: tuple[Entree, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.raison, Phrase):
            raise FormeRefusee("un contrôle ne se tait pas sans raison")
        object.__setattr__(self, "manquantes", tuple(sorted(set(self.manquantes))))


@dataclass(frozen=True)
class ControleTu:
    controle: str
    raison: Phrase
    manquantes: tuple[Entree, ...] = ()


@dataclass(frozen=True)
class Panne:
    controle: str
    genre: str
    nature: str


@dataclass(frozen=True)
class Lecture:
    constats: tuple[Constat, ...]
    tus: tuple[ControleTu, ...]
    pannes: tuple[Panne, ...]
    controles: tuple[str, ...]
    hors_filtre: tuple[str, ...] = ()
    questions: tuple[tuple[str, str], ...] = ()

    @property
    def phrases_heritees(self) -> int:
        return sum(c.phrases_heritees for c in self.constats)


def _verifier_un_constat(controle: registre.Controle, constat: Any) -> None:
    if not isinstance(constat, Constat) or constat.controle != controle.cle:
        raise ResultatRefuse(f"{controle.cle} : un résultat n'est pas un constat de ce contrôle")
    if not set(constat.fondement) <= set(controle.fondement):
        raise ResultatRefuse(f"{controle.cle} : un fondement non déclaré")
    if not {e.nom for e in constat.entrees_manquantes} <= set(controle.entrees):
        raise ResultatRefuse(f"{controle.cle} : une entrée manquante non déclarée")
    if not set(constat.preuve) <= set(controle.entrees):
        raise ResultatRefuse(f"{controle.cle} : une preuve sur une entrée non déclarée")


def _verifier(controle: registre.Controle, rendu: Any) -> Tu | list[Constat]:
    if isinstance(rendu, Tu):
        if not {e.nom for e in rendu.manquantes} <= set(controle.entrees):
            raise ResultatRefuse(f"{controle.cle} : un silence cite une entrée non déclarée")
        return rendu
    constats = list(rendu)
    if not constats:
        raise ListeVideSansMot(controle.cle)
    for constat in constats:
        _verifier_un_constat(controle, constat)
    refuser_les_doubles(constats)
    return constats


def refuser_les_doubles(constats: list[Constat]) -> None:
    vus: dict[tuple[str, Sujet], Constat] = {}
    for constat in constats:
        if constat.identite in vus:
            premier = vus[constat.identite]
            raise IdentiteDouble(
                f"deux constats de même identité ({constat.controle}, {constat.sujet.genre}, "
                f"{constat.sujet.identifiant}) : « {premier.phrase.cle} » et « {constat.phrase.cle} »"
            )
        vus[constat.identite] = constat


def _charger(question: str | None, pannes: list[Panne]) -> list[registre.Controle]:
    origines: dict[str, str] = {}
    trouves: list[registre.Controle] = []
    for chemin in registre.modules_de_controle():
        try:
            trouves.extend(registre.du_module(chemin, origines))
        except Exception as erreur:
            pannes.append(Panne(chemin.rsplit(".", 1)[-1], type(erreur).__name__, "controle_en_panne"))
    return sorted((c for c in trouves if question in (None, c.question) or c.toute_question), key=lambda c: c.cle)


def _passe(constat: Constat, annee: str | None, voulu: Sujet | None) -> bool:
    if annee is not None and constat.exercices and annee not in constat.exercices:
        return False
    if voulu is None or constat.sujet == voulu:
        return True
    return constat.etat == INAPPLICABLE and constat.sujet.genre in SUJETS_GENERAUX


def lire(
    instance: Any,
    exercice: str | int | None = None,
    sujet: Sujet | tuple[str, str] | None = None,
    question: str | None = None,
) -> Lecture:
    if question is not None and question not in registre.QUESTIONS:
        raise FormeRefusee(f"question inconnue : {question!r}")
    annee = None if exercice is None else str(exercice)
    voulu = Sujet(*sujet) if isinstance(sujet, tuple) else sujet
    retenus: list[Constat] = []
    tus: list[ControleTu] = []
    pannes: list[Panne] = []
    hors_filtre: list[str] = []
    jeton = _PARTAGE.set({})
    try:
        interroges = _charger(question, pannes)
        for controle in interroges:
            try:
                rendu = _verifier(controle, controle.lire(instance, annee))
            except Exception as erreur:
                pannes.append(Panne(controle.cle, type(erreur).__name__, "controle_en_panne"))
                continue
            if isinstance(rendu, Tu):
                tus.append(ControleTu(controle.cle, rendu.raison, rendu.manquantes))
                continue
            passants = [c for c in rendu if _passe(c, annee, voulu)]
            if not passants:
                hors_filtre.append(controle.cle)
            retenus.extend(passants)
    finally:
        _PARTAGE.reset(jeton)
    return Lecture(
        constats=tuple(sorted(retenus, key=lambda c: c.identite)),
        tus=tuple(tus),
        pannes=tuple(pannes),
        controles=tuple(c.cle for c in interroges),
        hors_filtre=tuple(hors_filtre),
        questions=tuple((c.cle, c.question) for c in interroges),
    )
