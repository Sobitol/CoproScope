# -*- coding: utf-8 -*-

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field

from ..core.reconnaissance_des_mots import plier
from . import signes as signes_mod

ET, OU, SANS, DEPUIS = "et", "ou", "sans", "depuis"
MOTS_DE_LA_GRAMMAIRE = (ET, OU, SANS, DEPUIS)
OPERATEURS_LUS = frozenset({"sans_ce_mot", "expression_exacte", "ou", "regrouper", "depuis_une_duree"})
UNITES_DE_DUREE = {
    "j": "jour", "jour": "jour", "jours": "jour", "semaine": "semaine", "semaines": "semaine", "mois": "mois",
    "an": "an", "ans": "an", "annee": "an", "annees": "an",
}
PARENTHESE_FERMEE_EN_FIN, PARENTHESE_EN_TROP, GUILLEMET_FERME_EN_FIN = "parenthese_fermee_en_fin", "parenthese_en_trop", "guillemet_ferme_en_fin"
SIGNE_PAS_LU, COMPARAISON_PAS_LUE, DUREE_PAS_LUE = "signe_pas_lu", "comparaison_pas_lue", "duree_pas_lue"

_MOT, _OUVRE, _FERME, _BARRE, _NON, _PHRASE, _ET, _OU, _SANS, _DEPUIS, _SIGNE, _PAS_LU, _IGNORE = (
    "mot", "(", ")", "|", "-", "phrase", "et", "ou", "sans", "depuis", "signe", "pas_lu", "ignore")
_SEPARATEURS_DE_BLOC = '()|"'
_DUREE = re.compile(r"(\d+)([^\W\d_]*)")


def mot_de_la_grammaire(bloc: str) -> str | None:
    if not bloc.isascii():
        return None
    forme = plier(bloc)
    return forme if forme in MOTS_DE_LA_GRAMMAIRE else None


@dataclass(frozen=True)
class Mots:

    parts: tuple[tuple[int, int], ...]

    @property
    def debut(self) -> int:
        return self.parts[0][0]

    @property
    def fin(self) -> int:
        return self.parts[-1][1]


@dataclass(frozen=True)
class Phrase:

    debut: int
    fin: int


@dataclass(frozen=True)
class Et:
    elements: tuple["Noeud", ...]


@dataclass(frozen=True)
class Ou:
    elements: tuple["Noeud", ...]


@dataclass(frozen=True)
class Sans:
    element: "Noeud"


@dataclass(frozen=True)
class Depuis:
    quantite: int
    unite: str
    debut: int
    fin: int


@dataclass(frozen=True)
class Signe:

    signe: str
    debut: int
    fin: int


@dataclass(frozen=True)
class ValeurDeFiltre:

    champ: str
    debut: int
    fin: int


Noeud = Mots | Phrase | Et | Ou | Sans | Depuis | Signe | ValeurDeFiltre


@dataclass(frozen=True)
class Dit:
    sorte: str
    debut: int
    fin: int
    a_venir: str = ""


@dataclass(frozen=True)
class Lecture:

    texte: str
    arbre: Noeud | None
    dits: tuple[Dit, ...]
    texte_des_mots: str
    texte_des_positifs: str
    simple: bool
    tete_libre: bool
    signes_lus: frozenset[str] = field(default_factory=frozenset)

    def en_json(self, convertir: Callable[[int], int], phrases: Mapping[str, str] | None = None) -> dict[str, object]:
        return {"arbre": _noeud_en_json(self.arbre, convertir, phrases or {}) if self.arbre is not None else None,
                "dits": [{"sorte": d.sorte, "debut": convertir(d.debut), "fin": convertir(d.fin), "a_venir": d.a_venir} for d in self.dits]}


def _entre_guillemets(texte: str) -> list[tuple[int, int]]:
    places, i = [], 0
    while (debut := texte.find('"', i)) != -1:
        fin = texte.find('"', debut + 1)
        fin_lue = len(texte) if fin == -1 else fin
        if debut == 0 or texte[debut - 1] != ":":
            places.append((debut + 1, fin_lue))
        i = fin_lue + 1
    return places


def masquer_les_guillemets(texte: str) -> str:
    caracteres = list(texte)
    for debut, fin in _entre_guillemets(texte):
        caracteres[debut:fin] = "x" * (fin - debut)
    return "".join(caracteres)


def rendre_les_guillemets(restant: str, tapee: str) -> str:
    caracteres = list(restant)
    for debut, fin in _entre_guillemets(tapee):
        caracteres[debut:fin] = tapee[debut:fin]
    return "".join(caracteres)


def copie(texte: str, places: Iterable[tuple[int, int]]) -> str:
    caracteres = [" "] * len(texte)
    for debut, fin in places:
        caracteres[debut:fin] = texte[debut:fin]
    return "".join(caracteres)


def _noeud_en_json(noeud: Noeud, c: Callable[[int], int], phrases: Mapping[str, str]) -> dict[str, object]:
    if isinstance(noeud, Mots):
        return {"genre": "mots", "places": [[c(d), c(f)] for d, f in noeud.parts]}
    if isinstance(noeud, Phrase):
        return {"genre": "phrase", "debut": c(noeud.debut), "fin": c(noeud.fin)}
    if isinstance(noeud, (Et, Ou)):
        return {"genre": "et" if isinstance(noeud, Et) else "ou", "elements": [_noeud_en_json(e, c, phrases) for e in noeud.elements]}
    if isinstance(noeud, Sans):
        return {"genre": "sans", "element": _noeud_en_json(noeud.element, c, phrases)}
    if isinstance(noeud, Depuis):
        return {"genre": "depuis", "quantite": noeud.quantite, "unite": noeud.unite}
    if isinstance(noeud, Signe):
        return {"genre": "signe", "signe": noeud.signe, "seul": signes_mod.SIGNES[noeud.signe].seul, "debut": c(noeud.debut), "fin": c(noeud.fin),
                "phrase": phrases.get(noeud.signe, "")}
    return {"genre": "valeur", "champ": noeud.champ, "debut": c(noeud.debut), "fin": c(noeud.fin)}


def _porte_un_mot(bloc: str, ligne: signes_mod.Signe, lu: bool) -> bool:
    if ligne.seul:
        return bloc == ligne.signe or not lu
    if ligne.genre == signes_mod.OPERATEUR:
        return len(bloc) == 1 or bloc[1].isalpha()
    return True


def _jetons(texte: str, lus: frozenset[str]) -> tuple[list[tuple[str, int, int]], list[Dit]]:
    jetons: list[tuple[str, int, int]] = []
    dits: list[Dit] = []
    n, i = len(texte), 0
    while i < n:
        c = texte[i]
        if c.isspace():
            i += 1
        elif c in "()|":
            jetons.append(({"(": _OUVRE, ")": _FERME, "|": _BARRE}[c], i, i + 1))
            i += 1
        elif c == '"':
            j = texte.find('"', i + 1)
            if j == -1:
                dits.append(Dit(GUILLEMET_FERME_EN_FIN, i, i + 1))
                jetons.append((_PHRASE, i + 1, n))
                i = n
            else:
                jetons.append((_PHRASE, i + 1, j))
                i = j + 1
        elif c == "-" and (i == 0 or texte[i - 1].isspace() or texte[i - 1] in "(|") and (i + 1 == n or texte[i + 1].isspace() or texte[i + 1].isalpha() or texte[i + 1] in '"('):
            jetons.append((_IGNORE if i + 1 == n or texte[i + 1].isspace() else _NON, i, i + 1))
            i += 1
        else:
            j = i
            while j < n and not texte[j].isspace() and texte[j] not in _SEPARATEURS_DE_BLOC:
                j += 1
            _un_bloc(texte[i:j], i, j, lus, jetons, dits)
            i = j
    return jetons, dits


def _un_bloc(bloc: str, i: int, j: int, lus: frozenset[str], jetons: list[tuple[str, int, int]], dits: list[Dit]) -> None:
    ligne = signes_mod.SIGNES.get(bloc[0])
    if ligne is not None and _porte_un_mot(bloc, ligne, bloc[0] in lus):
        if ligne.signe not in lus:
            jetons.append((_PAS_LU, i, j))
            dits.append(Dit(COMPARAISON_PAS_LUE if ligne.genre == signes_mod.COMPARAISON else SIGNE_PAS_LU, i, j, ligne.a_venir))
        elif ligne.lire_par == signes_mod.ET_EXPLICITE:
            jetons.append((_ET, i, i + 1))
            jetons.append((_MOT, i + 1, j))
        else:
            jetons.append((_SIGNE, i, j))
        return
    mot = mot_de_la_grammaire(bloc)
    jetons.append(({ET: _ET, OU: _OU, SANS: _SANS, DEPUIS: _DEPUIS}[mot] if mot else _MOT, i, j))


class _Analyse:
    def __init__(self, texte: str, jetons: list[tuple[str, int, int]], dits: list[Dit],
                 valeur_de_filtre: Callable[[str], str | None] | None) -> None:
        self.texte, self.j, self.dits, self.valeur_de_filtre, self.i = texte, jetons, dits, valeur_de_filtre, 0

    def sorte(self, decalage: int = 0) -> str | None:
        return self.j[self.i + decalage][0] if self.i + decalage < len(self.j) else None

    def racine(self) -> Noeud | None:
        elements: list[Noeud] = []
        while self.i < len(self.j):
            if self.sorte() == _FERME:
                self.dits.append(Dit(PARENTHESE_EN_TROP, self.j[self.i][1], self.j[self.i][2]))
                self.i += 1
                continue
            x = self.ou()
            if x is not None:
                elements.append(x)
        return _et(elements)

    def expression(self) -> Noeud | None:
        elements: list[Noeud] = []
        while self.i < len(self.j) and self.sorte() != _FERME:
            x = self.ou()
            if x is not None:
                elements.append(x)
        return _et(elements)

    def ou(self) -> Noeud | None:
        elements: list[Noeud] = []
        premier = self.un()
        if premier is not None:
            elements.append(premier)
        while self.sorte() in (_BARRE, _OU):
            self.i += 1
            if self.i < len(self.j) and self.sorte() not in (_FERME, _BARRE, _OU):
                suivant = self.un()
                if suivant is not None:
                    elements.append(suivant)
        return _ou(elements)

    def un(self) -> Noeud | None:
        sorte = self.sorte()
        debut, fin = self.j[self.i][1], self.j[self.i][2]
        if sorte == _FERME:
            return None
        self.i += 1
        if sorte == _NON:
            x = self.un() if self.i < len(self.j) and self.sorte() != _FERME else None
            return Sans(x) if x is not None else None
        if sorte == _OUVRE:
            dedans = self.expression()
            if self.sorte() == _FERME:
                self.i += 1
            else:
                self.dits.append(Dit(PARENTHESE_FERMEE_EN_FIN, debut, fin))
            return dedans
        if sorte == _PHRASE:
            return Phrase(debut, fin) if self.texte[debut:fin].strip() else None
        if sorte == _SIGNE:
            return Signe(self.texte[debut], debut, fin)
        if sorte == _SANS:
            return self._sans(debut, fin)
        if sorte == _DEPUIS:
            return self._depuis(debut, fin)
        if sorte in (_MOT,):
            return Mots(((debut, fin),))
        return None

    def _sans(self, debut: int, fin: int) -> Noeud | None:
        if self.i >= len(self.j):
            return None
        if self.sorte() == _MOT and self.valeur_de_filtre is not None:
            d, f = self.j[self.i][1], self.j[self.i][2]
            champ = self.valeur_de_filtre(self.texte[d:f])
            if champ:
                self.i += 1
                return Sans(ValeurDeFiltre(champ, d, f))
        return Mots(((debut, fin),))

    def _depuis(self, debut: int, fin: int) -> Noeud | None:
        if self.i >= len(self.j):
            return None
        if self.sorte() != _MOT:
            return Mots(((debut, fin),))
        d1, f1 = self.j[self.i][1], self.j[self.i][2]
        lu = _DUREE.fullmatch(plier(self.texte[d1:f1]))
        if lu is None:
            return Mots(((debut, fin),))
        unite, derniers, fin_de_duree, mot_final = None, 1, f1, lu.group(2)
        if mot_final:
            unite = UNITES_DE_DUREE.get(mot_final)
        elif self.sorte(1) == _MOT:
            d2, f2 = self.j[self.i + 1][1], self.j[self.i + 1][2]
            mot_final = plier(self.texte[d2:f2])
            unite, derniers, fin_de_duree = UNITES_DE_DUREE.get(mot_final), 2, f2
        if unite is not None:
            self.i += derniers
            return Depuis(int(lu.group(1)), unite, debut, fin_de_duree)
        if self.i + derniers >= len(self.j) and (not mot_final or any(u.startswith(mot_final) for u in UNITES_DE_DUREE)):
            self.i += derniers
            return None
        self.dits.append(Dit(DUREE_PAS_LUE, debut, fin_de_duree))
        return Mots(((debut, fin),))


def _et(elements: list[Noeud]) -> Noeud | None:
    plats: list[Noeud] = []
    for x in elements:
        plats.extend(x.elements if isinstance(x, Et) else (x,))
    fusion: list[Noeud] = []
    for x in plats:
        if isinstance(x, Mots) and fusion and isinstance(fusion[-1], Mots):
            fusion[-1] = Mots(fusion[-1].parts + x.parts)
        else:
            fusion.append(x)
    if not fusion:
        return None
    return fusion[0] if len(fusion) == 1 else Et(tuple(fusion))


def _ou(elements: list[Noeud]) -> Noeud | None:
    plats: list[Noeud] = []
    for x in elements:
        plats.extend(x.elements if isinstance(x, Ou) else (x,))
    if not plats:
        return None
    return plats[0] if len(plats) == 1 else Ou(tuple(plats))


def _places(noeud: Noeud | None, sous_sans: bool, tous: list[tuple[int, int]], positifs: list[tuple[int, int]]) -> None:
    if noeud is None:
        return
    if isinstance(noeud, (Et, Ou)):
        for x in noeud.elements:
            _places(x, sous_sans, tous, positifs)
    elif isinstance(noeud, Sans):
        _places(noeud.element, True, tous, positifs)
    elif isinstance(noeud, Mots):
        tous.extend(noeud.parts)
        if not sous_sans:
            positifs.extend(noeud.parts)
    elif isinstance(noeud, (Phrase, ValeurDeFiltre)):
        tous.append((noeud.debut, noeud.fin))
        if not sous_sans and isinstance(noeud, Phrase):
            positifs.append((noeud.debut, noeud.fin))


def lire(texte: str, *, lus: frozenset[str] = frozenset(), valeur_de_filtre: Callable[[str], str | None] | None = None) -> Lecture:
    jetons, dits = _jetons(texte, lus)
    arbre = _Analyse(texte, jetons, dits, valeur_de_filtre).racine()
    tous: list[tuple[int, int]] = []
    positifs: list[tuple[int, int]] = []
    _places(arbre, False, tous, positifs)
    simple = not dits and (arbre is None or isinstance(arbre, Mots)) and copie(texte, tous).split() == texte.split()
    premier = arbre if isinstance(arbre, Mots) else (arbre.elements[0] if isinstance(arbre, Et) else None)
    return Lecture(
        texte=texte, arbre=arbre, dits=tuple(dits), texte_des_mots=copie(texte, tous), texte_des_positifs=copie(texte, positifs),
        simple=simple, tete_libre=isinstance(premier, Mots), signes_lus=lus,
    )
