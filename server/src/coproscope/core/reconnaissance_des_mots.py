from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from datetime import date
from enum import IntEnum

from ._mots_plies import (
    LETTRES_SANS_DECOMPOSITION,
    decouper,
    distance_bornee,
    formes_des_unites,
    jours_des_unites,
    mots,
    plier,
    porte_un_chiffre,
    separe,
    singulier,
    termes_des_unites,
)
from ._natures_des_champs import (
    PERMISSIONS,
    Nature,
    Permissions,
    jour_declare,
    nombre_declare,
    permissions_de,
)
from ._valeurs_lues import ANNEE_MAX, ANNEE_MIN, formes_d_un_champ, formes_d_un_telephone, lectures_de_la_requete, rang_lu
from ._seuil_de_debut import (
    CARACTERES_MIN_POUR_UN_DEBUT_AVEC_CHIFFRE,
    LETTRES_MIN_POUR_UN_DEBUT,
    SEUIL_DE_R0,
    SeuilDeDebut,
)

__all__ = [
    "LETTRES_SANS_DECOMPOSITION", "distance_bornee", "mots", "plier",
    "LETTRES_MIN_POUR_UN_DEBUT", "CARACTERES_MIN_POUR_UN_DEBUT_AVEC_CHIFFRE", "SeuilDeDebut", "SEUIL_DE_R0",
    "Nature", "Permissions", "PERMISSIONS", "permissions_de", "Champ", "Candidat",
    "Mode", "Reconnu", "Raison", "Correspondance", "Reconnaissance", "reconnaitre_un_mot", "reconnaitre",
    "reconnaitre_un_mot_plie", "fautes_permises", "jetons", "jours_ecrits", "valeurs_ecrites", "rang_lu",
    "RequeteLue", "lire_la_requete",
]

LETTRES_MIN_POUR_UNE_FAUTE = 5
LETTRES_MIN_POUR_DEUX_FAUTES = 12
PALIERS_DE_FAUTES = ((LETTRES_MIN_POUR_UNE_FAUTE, 1), (LETTRES_MIN_POUR_DEUX_FAUTES, 2))
FAUTES_AU_PLUS = 2
APPROCHANTS_AU_PLUS = 5

LONGUEUR_MAXIMALE_REQUETE = 200
NOMBRE_MAXIMAL_TERMES = 8


def fautes_permises(longueur: int, fautes_au_plus: int = FAUTES_AU_PLUS) -> int:
    permises = 0
    for longueur_minimale, fautes in PALIERS_DE_FAUTES:
        if longueur >= longueur_minimale:
            permises = fautes
    return min(permises, fautes_au_plus)


@lru_cache(maxsize=32768)
def _unites_courtes(texte: str):
    return decouper(plier(texte))


def _unites_du_texte(texte: str):
    return _unites_courtes(texte) if len(texte) <= 256 else decouper(plier(texte))


def jetons(texte: object, nature: Nature, nom: str = "") -> tuple[str, ...]:
    permissions_de(nature, nom)
    if texte is None or (isinstance(texte, str) and not texte.strip()):
        return ()
    if nature is Nature.DATE:
        return (jour_declare(nom, texte).isoformat(),)
    if nature is Nature.NOMBRE:
        return (nombre_declare(nom, texte),)
    if not isinstance(texte, str):
        raise TypeError(f"champ « {nom} » : déclaré {nature.value}, sa valeur n'est pas un texte")
    if nature is Nature.TELEPHONE:
        return ()
    return formes_des_unites(_unites_du_texte(texte))


def jours_ecrits(texte: object, nature: Nature, nom: str = "") -> tuple[str, ...]:
    if nature is Nature.DATE:
        return jetons(texte, nature, nom)
    if (nature is Nature.NOMBRE or permissions_de(nature, nom).valeur_entiere or texte is None
            or (isinstance(texte, str) and not texte.strip())):
        return ()
    if not isinstance(texte, str):
        raise TypeError(f"champ « {nom} » : déclaré {nature.value}, sa valeur n'est pas un texte")
    return tuple(sorted({jour.isoformat() for _, _, jour in jours_des_unites(_unites_du_texte(texte))}))


def valeurs_ecrites(texte: object, nature: Nature, nom: str = "") -> tuple[str, ...]:
    permissions = permissions_de(nature, nom)
    if texte is None or (isinstance(texte, str) and not texte.strip()) or nature is Nature.NOMBRE:
        return ()
    if nature is Nature.DATE:
        return formes_d_un_champ((), (jour_declare(nom, texte),))
    if not isinstance(texte, str):
        raise TypeError(f"champ « {nom} » : déclaré {nature.value}, sa valeur n'est pas un texte")
    unites = _unites_du_texte(texte)
    if permissions.valeur_entiere:
        formes = formes_d_un_telephone(unites)
        if not formes:
            raise ValueError(f"champ « {nom} » : déclaré {nature.value}, sa valeur ne se lit pas comme un numéro")
        return formes
    return formes_d_un_champ(unites, (jour for _, _, jour in jours_des_unites(unites)),
                             ordinaux_irreguliers=permissions.ordinaux_irreguliers)


def _preparer(nom: str, nature: Nature, valeur: object) -> tuple[tuple[str, ...], frozenset[str]]:
    formes = jetons(valeur, nature, nom)
    valeurs = frozenset(jours_ecrits(valeur, nature, nom)) | frozenset(valeurs_ecrites(valeur, nature, nom))
    return (() if permissions_de(nature, nom).valeur_entiere else formes), valeurs


@dataclass(frozen=True)
class Champ:

    nom: str
    nature: Nature
    valeur: object = field(repr=False)
    _mots: tuple[str, ...] = field(init=False, repr=False, compare=False, default=())
    _jours: frozenset[str] = field(init=False, repr=False, compare=False, default=frozenset())

    def __post_init__(self) -> None:
        permissions_de(self.nature, self.nom)
        formes, jours = _preparer(self.nom, self.nature, self.valeur)
        object.__setattr__(self, "_mots", formes)
        object.__setattr__(self, "_jours", jours)

    @classmethod
    def deja_plie(cls, nom: str, nature: Nature, formes: Iterable[str], jours: Iterable[str]) -> "Champ":
        champ = object.__new__(cls)
        object.__setattr__(champ, "nom", nom)
        object.__setattr__(champ, "nature", nature)
        object.__setattr__(champ, "valeur", None)
        object.__setattr__(champ, "_mots", () if permissions_de(nature, nom).valeur_entiere else tuple(formes))
        object.__setattr__(champ, "_jours", frozenset(jours))
        return champ


@dataclass(frozen=True)
class Candidat:

    cle: str
    champs: tuple[Champ, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "champs", tuple(self.champs))


class Mode(IntEnum):

    EXACT = 0
    PLURIEL = 1
    DEBUT_DE_MOT = 2
    APPROCHANT = 3


@dataclass(frozen=True)
class Reconnu:

    mode: Mode
    fautes: int = 0


@dataclass(frozen=True)
class Raison:

    rang_du_terme: int
    champ: str
    mode: Mode
    fautes: int


@dataclass(frozen=True)
class Correspondance:

    cle: str
    palier: Mode
    raisons: tuple[Raison, ...]


@dataclass(frozen=True)
class Reconnaissance:

    correspondances: tuple[Correspondance, ...]
    nombre_de_termes: int
    tronquee: bool
    approchants_coupes: bool = False


_EXACT = Reconnu(Mode.EXACT)
_PLURIEL = Reconnu(Mode.PLURIEL)
_DEBUT = Reconnu(Mode.DEBUT_DE_MOT)


def _reconnaitre_un_mot(
    terme: str, mot: str, nature: Nature, permissions: Permissions,
    debut_permis: bool, approche_permise: bool, fautes_au_plus: int, seuil: SeuilDeDebut,
) -> Reconnu | None:
    if nature is Nature.NOMBRE and terme.isdecimal():
        terme = str(int(terme))
    if terme == mot:
        return _EXACT
    if permissions.pluriel and singulier(terme) == singulier(mot):
        return _PLURIEL
    if debut_permis and permissions.debut_de_mot and len(terme) >= seuil.longueur_min(terme):
        if mot.startswith(terme):
            return _DEBUT
    if approche_permise and permissions.fautes and not porte_un_chiffre(terme) and not porte_un_chiffre(mot):
        borne = fautes_permises(min(len(terme), len(mot)), fautes_au_plus)
        if borne:
            fautes = distance_bornee(terme, mot, borne)
            if fautes <= borne:
                return Reconnu(Mode.APPROCHANT, fautes)
    return None


def reconnaitre_un_mot_plie(
    terme: str, mot: str, nature: Nature, *,
    debut_permis: bool = False, approche_permise: bool = False, fautes_au_plus: int = FAUTES_AU_PLUS,
    seuil: SeuilDeDebut = SEUIL_DE_R0,
) -> Reconnu | None:
    permissions = permissions_de(nature)
    if permissions.valeur_entiere:
        raise ValueError(f"la nature « {nature.value} » se compare entière, pas mot à mot : passer par reconnaitre()")
    return _reconnaitre_un_mot(terme, mot, nature, permissions, debut_permis, approche_permise, fautes_au_plus, seuil)


def reconnaitre_un_mot(
    terme: str, mot: str, nature: Nature, *,
    debut_permis: bool = False, approche_permise: bool = False, fautes_au_plus: int = FAUTES_AU_PLUS,
    seuil: SeuilDeDebut = SEUIL_DE_R0,
) -> Reconnu | None:
    permissions = permissions_de(nature)
    if permissions.valeur_entiere:
        raise ValueError(f"la nature « {nature.value} » se compare entière, pas mot à mot : passer par reconnaitre()")
    return _reconnaitre_un_mot(
        plier(terme), plier(mot), nature, permissions, debut_permis, approche_permise, fautes_au_plus, seuil
    )


@dataclass(frozen=True)
class RequeteLue:

    termes: tuple[str, ...]
    dates: tuple[tuple[frozenset[int], date], ...]
    tronquee: bool
    dernier_complet: bool
    seuil: SeuilDeDebut = SEUIL_DE_R0
    valeurs: tuple[tuple[frozenset[int], str], ...] = ()

    @property
    def rangs_de_date(self) -> frozenset[int]:
        return frozenset(rang for rangs, _ in self.dates for rang in rangs)

    def debut_permis(self, en_cours_de_frappe: bool) -> bool:
        return en_cours_de_frappe and not self.tronquee and not self.dernier_complet

    def termes_a_comparer(self, en_cours_de_frappe: bool) -> tuple[tuple[int, str, bool], ...]:
        dernier, de_date, debut = len(self.termes) - 1, self.rangs_de_date, self.debut_permis(en_cours_de_frappe)
        return tuple((rang, terme, debut and rang == dernier) for rang, terme in enumerate(self.termes)
                     if rang not in de_date)


def lire_la_requete(requete: object, seuil: SeuilDeDebut = SEUIL_DE_R0) -> RequeteLue:
    texte = "" if requete is None else str(requete)
    coupee = len(texte) > LONGUEUR_MAXIMALE_REQUETE
    plie = plier(texte[:LONGUEUR_MAXIMALE_REQUETE])
    unites = decouper(plie)
    paires = termes_des_unites(unites)
    if len(paires) > NOMBRE_MAXIMAL_TERMES:
        paires, coupee = paires[:NOMBRE_MAXIMAL_TERMES], True
    rangs_par_unite: dict[int, list[int]] = {}
    for rang, (_, unite) in enumerate(paires):
        rangs_par_unite.setdefault(unite, []).append(rang)
    dates = []
    for premiere, derniere, jour in jours_des_unites(unites):
        if all(unite in rangs_par_unite for unite in range(premiere, derniere + 1)):
            rangs = frozenset(rang for unite in range(premiere, derniere + 1) for rang in rangs_par_unite[unite])
            dates.append((rangs, jour))
    termes = tuple(terme for terme, _ in paires)
    lues = []
    for lecture in lectures_de_la_requete(unites):
        unites_lues = range(lecture.premiere, lecture.derniere + 1)
        if all(unite in rangs_par_unite for unite in unites_lues):
            lues.append((frozenset(rang for unite in unites_lues for rang in rangs_par_unite[unite]), lecture.forme))
    dates = [(rangs, jour) for rangs, jour in dates
             if ANNEE_MIN <= jour.year <= ANNEE_MAX or not any(rangs < rangs_lus for rangs_lus, _ in lues)]
    rangs_de_date = {rang for rangs, _ in dates for rang in rangs}
    valeurs = tuple((rangs, forme) for rangs, forme in lues if not rangs & rangs_de_date)
    return RequeteLue(termes, tuple(dates), coupee, not plie or separe(plie[-1]), seuil, valeurs)


@dataclass(frozen=True)
class _Regles:
    termes: tuple[str, ...]
    valeurs: tuple[tuple[frozenset[int], str], ...]
    a_comparer: tuple[tuple[int, str, bool], ...]
    fautes_au_plus: int
    seuil: SeuilDeDebut


def _meilleures_raisons(candidat: Candidat, regles: _Regles, memoire: dict) -> list[Raison | None]:
    meilleures: list[Raison | None] = [None] * len(regles.termes)

    def proposer(rang: int, champ: Champ, reconnu: Reconnu) -> None:
        actuelle = meilleures[rang]
        if actuelle is None or (reconnu.mode, reconnu.fautes) < (actuelle.mode, actuelle.fautes):
            meilleures[rang] = Raison(rang, champ.nom, reconnu.mode, reconnu.fautes)

    for champ in candidat.champs:
        permissions = permissions_de(champ.nature, champ.nom)
        for rangs, forme in regles.valeurs:
            if forme in champ._jours:
                for rang in rangs:
                    proposer(rang, champ, _EXACT)
        if permissions.valeur_entiere:
            continue
        for rang, terme, debut_permis in regles.a_comparer:
            for mot in champ._mots:
                cle = (terme, mot, champ.nature, debut_permis)
                if cle not in memoire:
                    memoire[cle] = _reconnaitre_un_mot(
                        terme, mot, champ.nature, permissions, debut_permis, True, regles.fautes_au_plus, regles.seuil
                    )
                if memoire[cle] is not None:
                    proposer(rang, champ, memoire[cle])
    return meilleures


def reconnaitre(
    requete: str | RequeteLue | None, candidats: Iterable[Candidat], *,
    en_cours_de_frappe: bool = False, fautes_au_plus: int = FAUTES_AU_PLUS, seuil: SeuilDeDebut | None = None,
) -> Reconnaissance:
    if isinstance(requete, RequeteLue):
        if seuil is not None:
            raise ValueError("une requête déjà lue porte son seuil de début de mot : n'en donner qu'un")
        lue = requete
    else:
        lue = lire_la_requete(requete, SEUIL_DE_R0 if seuil is None else seuil)
    termes, tronquee = lue.termes, lue.tronquee
    if not termes:
        return Reconnaissance((), 0, tronquee)
    candidats = tuple(candidats)
    regles = _Regles(
        termes=termes,
        valeurs=tuple((rangs, jour.isoformat()) for rangs, jour in lue.dates) + lue.valeurs,
        a_comparer=lue.termes_a_comparer(en_cours_de_frappe),
        fautes_au_plus=fautes_au_plus,
        seuil=lue.seuil,
    )
    memoire: dict = {}
    meilleures = [_meilleures_raisons(candidat, regles, memoire) for candidat in candidats]
    retenues: list[tuple[tuple[object, ...], Correspondance]] = []
    for rang, (candidat, raisons) in enumerate(zip(candidats, meilleures)):
        if any(raison is None for raison in raisons):
            continue
        completes = tuple(raison for raison in raisons if raison is not None)
        modes = tuple(sorted((raison.mode for raison in completes), reverse=True))
        cle_de_tri = (modes[0], modes, sum(raison.fautes for raison in completes), rang)
        retenues.append((cle_de_tri, Correspondance(candidat.cle, modes[0], completes)))
    retenues.sort(key=lambda paire: paire[0])
    gardees, approchantes = [], 0
    for _, correspondance in retenues:
        if correspondance.palier is Mode.APPROCHANT:
            approchantes += 1
            if approchantes > APPROCHANTS_AU_PLUS:
                continue
        gardees.append(correspondance)
    return Reconnaissance(tuple(gardees), len(termes), tronquee, approchantes > APPROCHANTS_AU_PLUS)
