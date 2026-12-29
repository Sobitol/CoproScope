from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from .._controle_verdicts import empreinte_du_texte

ETABLI = "etabli"
A_REGARDER = "a_regarder"
RIEN_A_SIGNALER = "rien_a_signaler"
INAPPLICABLE = "inapplicable"
ETATS = (ETABLI, A_REGARDER, RIEN_A_SIGNALER, INAPPLICABLE)

PAS_ENCORE_LUE = "pas_encore_lue"
PAS_AU_DOSSIER = "pas_au_dossier"
CAUSES = (PAS_ENCORE_LUE, PAS_AU_DOSSIER)

TEXTE_DE_DROIT = "texte_de_droit"
REFERENCE_DATEE = "reference_datee"
ECART_ENTRE_PIECES = "ecart_entre_pieces"
ECART_DANS_UNE_PIECE = "ecart_dans_une_piece"
REGLE_DU_PRODUIT = "regle_du_produit"
GENRES_DE_FONDEMENT = (TEXTE_DE_DROIT, REFERENCE_DATEE, ECART_ENTRE_PIECES, ECART_DANS_UNE_PIECE, REGLE_DU_PRODUIT)
GENRES_A_CLE = (TEXTE_DE_DROIT, REFERENCE_DATEE)

CLE_HERITEE = "heritee"

_NOM = re.compile(r"[a-z0-9_]+(\.[a-z0-9_\-]+)*")


class FormeRefusee(ValueError):
    pass


def nom_valide(valeur: Any) -> bool:
    return isinstance(valeur, str) and _NOM.fullmatch(valeur) is not None


@dataclass(frozen=True, order=True)
class Sujet:
    genre: str
    identifiant: str

    def __post_init__(self) -> None:
        if not nom_valide(self.genre):
            raise FormeRefusee(f"genre de sujet refusé : {self.genre!r}")
        if not isinstance(self.identifiant, str) or not self.identifiant.strip():
            raise FormeRefusee(f"sujet « {self.genre} » sans identifiant")


@dataclass(frozen=True, order=True)
class Appui:

    piece: str
    page: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.piece, str) or not self.piece.strip():
            raise FormeRefusee("appui sans pièce")
        object.__setattr__(self, "page", "" if self.page is None else str(self.page))


def _nombre(valeur: Any) -> int | float:
    exact = Decimal(str(valeur))
    if not exact.is_finite():
        raise FormeRefusee("un nombre infini ou absent ne se lit pas")
    return int(exact) if exact == exact.to_integral_value() else round(float(exact), 6)


def _canonique(valeur: Any) -> Any:
    if valeur is None or isinstance(valeur, (str, bool)):
        return valeur
    if isinstance(valeur, (int, float, Decimal)):
        return _nombre(valeur)
    if isinstance(valeur, tuple):
        return tuple(_canonique(v) for v in valeur)
    raise FormeRefusee("ce n'est pas une valeur simple")


@dataclass(frozen=True)
class Phrase:

    cle: str
    donnees: tuple[tuple[str, Any], ...] = ()

    def __post_init__(self) -> None:
        if not nom_valide(self.cle):
            raise FormeRefusee("une phrase se désigne par la clé d'un modèle, pas par un texte composé")
        paires = tuple(sorted((tuple(p) for p in self.donnees), key=lambda p: p[0]))
        if len({nom for nom, _ in paires}) != len(paires):
            raise FormeRefusee(f"phrase « {self.cle} » : une donnée est posée deux fois")
        canoniques = []
        for nom, valeur in paires:
            try:
                canoniques.append((nom, _canonique(valeur)))
            except FormeRefusee as faute:
                raise FormeRefusee(f"phrase « {self.cle} » : la donnée « {nom} » n'est pas une valeur simple") from faute
        object.__setattr__(self, "donnees", tuple(canoniques))

    @classmethod
    def de(cls, modele: str, /, **donnees: Any) -> "Phrase":
        return cls(modele, tuple(donnees.items()))

    @classmethod
    def heritee_de(cls, texte: str, nominative: bool = False) -> "Phrase":
        return cls(CLE_HERITEE, (("texte", str(texte)), *((("nominative", True),) if nominative else ())))

    @property
    def nominative(self) -> bool:
        return dict(self.donnees).get("nominative") is True

    @property
    def heritee(self) -> bool:
        return self.cle == CLE_HERITEE


@dataclass(frozen=True, order=True)
class Entree:

    nom: str
    cause: str

    def __post_init__(self) -> None:
        if not nom_valide(self.nom):
            raise FormeRefusee(f"nom d'entrée refusé : {self.nom!r}")
        if self.cause not in CAUSES:
            raise FormeRefusee(f"entrée « {self.nom} » : cause inconnue {self.cause!r}")


@dataclass(frozen=True, order=True)
class Fondement:
    genre: str
    cle: str = ""

    def __post_init__(self) -> None:
        if self.genre not in GENRES_DE_FONDEMENT:
            raise FormeRefusee(f"genre de fondement inconnu : {self.genre!r}")
        if self.genre in GENRES_A_CLE and not self.cle:
            raise FormeRefusee(f"fondement « {self.genre} » sans clé de registre")
        if self.genre not in GENRES_A_CLE and self.cle:
            raise FormeRefusee(f"fondement « {self.genre} » : la clé {self.cle!r} n'est dans aucun registre")


def _montant(valeur: Any) -> int | float | None:
    if valeur is None:
        return None
    return _nombre(Decimal(str(_nombre(valeur))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _lisible_phrase(phrase: Phrase) -> list[Any]:
    return [phrase.cle, [list(p) for p in phrase.donnees]]


def _lisible_appuis(appuis: tuple[Appui, ...]) -> list[list[str]]:
    return [[a.piece, a.page] for a in appuis]


def _texte(objet: Any) -> str:
    return json.dumps(objet, ensure_ascii=False, sort_keys=True)


@dataclass(frozen=True)
class Occurrence:

    phrase: Phrase
    appuis: tuple[Appui, ...] = ()
    montant_en_jeu: float | None = None
    echeance: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.phrase, Phrase):
            raise FormeRefusee("occurrence sans phrase")
        object.__setattr__(self, "appuis", tuple(sorted(set(self.appuis))))
        object.__setattr__(self, "montant_en_jeu", _montant(self.montant_en_jeu))

    def lisible(self) -> list[Any]:
        return [_lisible_phrase(self.phrase), _lisible_appuis(self.appuis), self.montant_en_jeu, self.echeance]


@dataclass(frozen=True)
class Constat:

    controle: str
    sujet: Sujet
    etat: str
    phrase: Phrase
    fondement: tuple[Fondement, ...]
    exercices: tuple[str, ...] = ()
    appuis: tuple[Appui, ...] = ()
    montant_en_jeu: float | None = None
    echeance: str = ""
    entrees_manquantes: tuple[Entree, ...] = ()
    ne_prouve_pas: tuple[Phrase, ...] = ()
    occurrences: tuple[Occurrence, ...] = ()
    preuve: tuple[str, ...] = ()
    empreinte: str = field(init=False, default="")

    def __post_init__(self) -> None:
        nom = self._verifier_la_forme()
        self._ranger(nom)
        self._verifier_les_manques(nom)
        self._verifier_l_etabli(nom)
        object.__setattr__(self, "empreinte", self._empreinte())

    def _verifier_la_forme(self) -> str:
        if not nom_valide(self.controle):
            raise FormeRefusee(f"clé de contrôle refusée : {self.controle!r}")
        if not isinstance(self.sujet, Sujet) or not isinstance(self.phrase, Phrase):
            raise FormeRefusee(f"{self.controle} : sujet ou phrase absent")
        nom = f"{self.controle} sur {self.sujet}"
        if self.etat not in ETATS:
            raise FormeRefusee(f"{nom} : état inconnu {self.etat!r}")
        if isinstance(self.exercices, str):
            raise FormeRefusee(f"{nom} : « exercices » est une suite, pas un texte")
        return nom

    def _ranger(self, nom: str) -> None:
        occurrences = tuple(sorted(self.occurrences, key=lambda o: _texte(o.lisible())))
        poses = {
            "occurrences": occurrences,
            "exercices": tuple(sorted({str(e) for e in self.exercices if str(e)})),
            "appuis": tuple(sorted(set(self.appuis).union(*(o.appuis for o in occurrences)))),
            "fondement": tuple(sorted(set(self.fondement))),
            "entrees_manquantes": tuple(sorted(set(self.entrees_manquantes))),
            "montant_en_jeu": _montant(self.montant_en_jeu),
        }
        for attribut, valeur in poses.items():
            object.__setattr__(self, attribut, valeur)

    def _verifier_l_etabli(self, nom: str) -> None:
        if self.etat != ETABLI:
            return
        if not self.appuis:
            raise FormeRefusee(f"{nom} : « établi » sans aucun appui, or sans pièce rien n'est établi")
        if all(f.genre == REGLE_DU_PRODUIT for f in self.fondement):
            raise FormeRefusee(f"{nom} : une règle du produit ne s'oppose à personne, jamais « établi »")
        deux_pieces = len({a.piece for a in self.appuis}) >= 2
        if not deux_pieces and any(x.genre == ECART_ENTRE_PIECES for x in self.fondement):
            raise FormeRefusee(f"{nom} : un écart entre deux pièces n'est établi qu'avec deux pièces")
        if self.entrees_manquantes:
            raise FormeRefusee(f"{nom} : une entrée manque, rien n'est « établi »")

    def _verifier_les_manques(self, nom: str) -> None:
        if not self.fondement:
            raise FormeRefusee(f"{nom} : aucun fondement")
        if self.etat == INAPPLICABLE and not self.entrees_manquantes:
            raise FormeRefusee(f"{nom} : « inapplicable » doit nommer l'entrée qui manque")
        if self.etat == RIEN_A_SIGNALER and self.entrees_manquantes:
            raise FormeRefusee(f"{nom} : une entrée manque, ce n'est pas « rien à signaler »")
        if self.etat == RIEN_A_SIGNALER and not self.preuve:
            raise FormeRefusee(f"{nom} : « rien à signaler » avec rien de lu")

    def _empreinte(self) -> str:
        lu = [
            self.etat, _lisible_phrase(self.phrase), _lisible_appuis(self.appuis), self.montant_en_jeu, self.echeance,
            [[e.nom, e.cause] for e in self.entrees_manquantes], [o.lisible() for o in self.occurrences],
        ]
        return empreinte_du_texte(_texte(lu))

    @property
    def identite(self) -> tuple[str, Sujet]:
        return (self.controle, self.sujet)

    def _phrases(self) -> tuple[Phrase, ...]:
        return (self.phrase, *(o.phrase for o in self.occurrences), *self.ne_prouve_pas)

    @property
    def phrases_heritees(self) -> int:
        return sum(p.heritee for p in self._phrases())

    @property
    def nominatif(self) -> bool:
        return any(p.nominative for p in self._phrases())
