from __future__ import annotations

import inspect
import logging
import sqlite3
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ..core.reconnaissance_des_mots import Nature, mots, permissions_de
from . import signes
from .lecteur import Lecteur

ERREURS_DE_LECTURE = (OSError, ValueError, TypeError, LookupError, RuntimeError, sqlite3.Error, UnicodeError)


JOURNAL = logging.getLogger("coproscope.recherche")


def raison_de(erreur: BaseException) -> str:
    JOURNAL.warning("lecture ou index en échec : %s : %s", type(erreur).__name__, erreur)
    return f"{type(erreur).__name__} : la lecture a échoué (le détail est au journal du serveur)"


LUE, VIDE, ABSENTE, ILLISIBLE = "lue", "vide", "absente", "illisible"
ETATS = (LUE, VIDE, ABSENTE, ILLISIBLE)


class SourceInvalide(ValueError):
    pass


@dataclass(frozen=True)
class Etat:

    code: str
    raison: str = ""

    def __post_init__(self) -> None:
        if self.code not in ETATS:
            raise ValueError(f"état de source inconnu : {self.code!r}")


@dataclass(frozen=True)
class ChampDeclare:

    nom: str
    nature: Nature
    poids: int = 1
    rendu: bool = True
    filtrable: bool = False
    est_un_nom: bool = False
    signe: str = ""
    valeur_du_signe: str = ""
    phrases: tuple[tuple[str, str], ...] = ()
    autres_noms: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        permissions_de(self.nature, self.nom)
        if not self.nom.strip():
            raise SourceInvalide("un champ sans nom")


@dataclass(frozen=True)
class Fiche:

    cle: str
    libelle: str
    detail: str
    lien: str
    valeurs: Mapping[str, object] = field(repr=False)


LireUneSource = Callable[[Any, Lecteur], "tuple[Etat, Sequence[Fiche]]"]


def verifier_les_champs(source: "Source") -> None:
    nom = source.cle
    noms = [champ.nom for champ in (*source.champs, *source.facettes)]
    if len(set(noms)) != len(noms):
        raise SourceInvalide(f"source « {nom} » : deux champs portent le même nom")
    for champ in (*source.champs, *source.facettes):
        if champ.filtrable and not champ.rendu:
            raise SourceInvalide(
                f"source « {nom} » : le champ « {champ.nom} » est filtrable et n'est pas rendu ; "
                f"un filtre sur une valeur que l'écran ne montre jamais la ferait deviner")
    for facette in source.facettes:
        if not facette.filtrable:
            raise SourceInvalide(f"source « {nom} » : la facette « {facette.nom} » se filtre par son mot-clé ; elle doit être filtrable")
    for champ in (*source.champs, *source.facettes):
        if champ.signe:
            ligne = signes.SIGNES.get(champ.signe)
            if ligne is None or ligne.lire_par != signes.PAR_DECLARATION:
                raise SourceInvalide(f"source « {nom} » : le champ « {champ.nom} » déclare le signe « {champ.signe} », que la barre ne lit pas par déclaration")
            if not champ.filtrable:
                raise SourceInvalide(f"source « {nom} » : le champ « {champ.nom} » déclare un signe et n'est pas filtrable ; un signe raccourcit un filtre")
        _verifier_les_phrases(nom, champ)
    for abreviation in source.abreviations:
        if not isinstance(abreviation, str) or len(mots(abreviation)) != 1 or any(c.isspace() for c in abreviation):
            raise SourceInvalide(f"source « {nom} » : l'abréviation {abreviation!r} n'est pas un seul mot")


def _verifier_les_phrases(source: str, champ: ChampDeclare) -> None:
    ou = f"source « {source} » : le champ « {champ.nom} »"
    valeurs_declarees = {valeur for valeur, _ in champ.phrases}
    for valeur, autre in champ.autres_noms:
        if not str(valeur).strip() or not str(autre).strip() or (champ.phrases and valeur not in valeurs_declarees):
            raise SourceInvalide(f"{ou} déclare un autre nom {autre!r} pour la valeur {valeur!r} : une valeur et un nom non vides, la valeur étant l'une de ses valeurs déclarées")
    if not champ.phrases:
        if champ.valeur_du_signe:
            raise SourceInvalide(f"{ou} pose la valeur « {champ.valeur_du_signe} » par un signe : il répond à une question, il déclare donc les phrases de ses deux valeurs")
        return
    valeurs = [valeur for valeur, _ in champ.phrases]
    dites = [phrase for _, phrase in champ.phrases]
    if len(champ.phrases) != 2 or len(set(valeurs)) != 2 or len(set(dites)) != 2 or not all(v.strip() for v in valeurs) or not all(p.strip() for p in dites):
        raise SourceInvalide(f"{ou} déclare des phrases qui ne sont pas deux valeurs distinctes, chacune avec sa phrase : {list(champ.phrases)!r}")
    if champ.valeur_du_signe and champ.valeur_du_signe not in valeurs:
        raise SourceInvalide(f"{ou} pose la valeur « {champ.valeur_du_signe} », qui n'est pas l'une de ses deux valeurs déclarées {valeurs!r}")


def _nombre_de_parametres(fonction: Callable[..., object]) -> int | None:
    try:
        parametres = inspect.signature(fonction).parameters.values()
    except (TypeError, ValueError):
        return None
    return sum(1 for p in parametres if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD))


@dataclass(frozen=True)
class Source:

    cle: str
    type: str
    titre: str
    nom_du_type: str
    champs: tuple[ChampDeclare, ...]
    lire: LireUneSource
    empreinte: Callable[[Any], str]
    facettes: tuple[ChampDeclare, ...] = ()
    abreviations: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        nom = self.cle or "(sans clé)"
        for attribut in ("cle", "type", "titre", "nom_du_type"):
            if not str(getattr(self, attribut) or "").strip():
                raise SourceInvalide(f"source « {nom} » : « {attribut} » est vide")
        object.__setattr__(self, "champs", tuple(self.champs))
        object.__setattr__(self, "facettes", tuple(self.facettes))
        object.__setattr__(self, "abreviations", tuple(self.abreviations))
        if not self.champs:
            raise SourceInvalide(f"source « {nom} » : aucun champ déclaré")
        verifier_les_champs(self)
        for attribut, attendus in (("lire", 2), ("empreinte", 1)):
            fonction = getattr(self, attribut)
            if not callable(fonction):
                raise SourceInvalide(f"source « {nom} » : « {attribut} » manque ; une source sans lire(instance, lecteur) ne se charge pas")
            if _nombre_de_parametres(fonction) != attendus:
                raise SourceInvalide(f"source « {nom} » : « {attribut} » doit prendre {attendus} paramètre(s) positionnel(s)")

    def champ(self, nom: str) -> ChampDeclare:
        return next(champ for champ in (*self.champs, *self.facettes) if champ.nom == nom)

    def champs_filtrables(self) -> tuple[ChampDeclare, ...]:
        return tuple(champ for champ in (*self.champs, *self.facettes) if champ.filtrable)
