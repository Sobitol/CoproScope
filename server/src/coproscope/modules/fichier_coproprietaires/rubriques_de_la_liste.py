from __future__ import annotations

from dataclasses import dataclass, field, replace

from .._fichier_coproprietaires_sources import SOURCES
from .import_lecture import PAR_NATURE
from .silences import CAUSES

FONDEMENT = SOURCES["d67.32"]
NATURES = tuple(PAR_NATURE)
DROITS = ("usufruit", "nue_propriete", "usage", "habitation")
MANDATS = ("tuteur", "curateur", "mandataire_commun", "liquidateur", "mandataire_special",
           "mandataire_protection_future", "mandataire_ad_hoc", "administrateur_legal", "mandataire_posthume")
_TEXTES = ("nom", "prenoms", "domicile", "courriel", "forme", "denomination", "siege", "representant")
PORTABLES = frozenset(("lots",) + _TEXTES + DROITS + ("tutelle", "curatelle", "mandataire"))
CAUSE_D_UNE_CASE_VIDE = "piece_muette"
ORIGINE_DES_COMPTES = "regle_du_logiciel"
MARQUE_JAMAIS_VERS_UNE_IA = "ne part jamais vers une IA"
_DIT = "{libelle} : dit pour {dit} sur {sur}."
_CASE_VIDE = "{libelle} : dit pour {dit} sur {sur} ; case vide pour {vides} ({raison})."
_ABSENTE = "{libelle} : la liste n'a pas cette rubrique (0 sur {sur})."
_A_DEMANDER = " À demander au syndic."
_SELON_UNE = "{libelle} : dit pour 1 personne."
_SELON_PLUSIEURS = "{libelle} : dit pour {dit} personnes."
_NATURES = "Nature (personne ou société) non établie pour {non_etablies} sur {personnes}."


def _textes_fermes(valeurs, liste_fermee=None):
    return isinstance(valeurs, tuple) and all(isinstance(v, str) for v in valeurs) \
        and (liste_fermee is None or set(valeurs) <= set(liste_fermee))


@dataclass(frozen=True)
class PersonneDeLaListe:

    nature: str | None = field(default=None, repr=False)
    lots: tuple[str, ...] = field(default=(), repr=False)
    nom: str = field(default="", repr=False)
    prenoms: str = field(default="", repr=False)
    domicile: str = field(default="", repr=False)
    courriel: str = field(default="", repr=False)
    forme: str = field(default="", repr=False)
    denomination: str = field(default="", repr=False)
    siege: str = field(default="", repr=False)
    representant: str = field(default="", repr=False)
    droits: tuple[str, ...] = field(default=(), repr=False)
    mandats: tuple[str, ...] = field(default=(), repr=False)

    def __post_init__(self):
        if self.nature is not None and self.nature not in NATURES:
            raise ValueError("nature hors de la liste du registre")
        if not all(isinstance(getattr(self, c), str) for c in _TEXTES):
            raise ValueError("un champ de texte n'est pas un texte")
        if not _textes_fermes(self.lots):
            raise ValueError("lots : une suite de textes est attendue")
        if not _textes_fermes(self.droits, DROITS):
            raise ValueError("droits hors de la liste fermée")
        if not _textes_fermes(self.mandats, MANDATS):
            raise ValueError("mandats hors de la liste fermée")


@dataclass(frozen=True)
class EntreeDeLaListe:

    personnes: tuple[PersonneDeLaListe, ...] = field(default=(), repr=False)
    rubriques_portees: frozenset[str] = field(default=frozenset(), repr=False)

    def __post_init__(self):
        if not isinstance(self.personnes, tuple) or not all(isinstance(p, PersonneDeLaListe) for p in self.personnes):
            raise ValueError("personnes : une suite de personnes de la liste est attendue")
        if not set(self.rubriques_portees) <= PORTABLES:
            raise ValueError("rubrique portée hors de la liste fermée")


CHAQUE_PERSONNE, SOCIETES, SELON_LES_CAS = "chaque_personne", "societes", "selon_les_cas"
_TOUS = frozenset((None,) + NATURES)


@dataclass(frozen=True)
class Rubrique:

    cle: str
    libelle: str
    groupe: str
    natures: frozenset = _TOUS
    champ: str = ""
    valeurs: frozenset = frozenset()
    reservee_au_conseil: bool = False
    jamais_vers_une_ia: bool = False
    a_demander: bool = True

    def dite_par(self, p: PersonneDeLaListe) -> bool:
        if self.valeurs:
            return bool(self.valeurs & (set(p.droits) | set(p.mandats)))
        v = getattr(p, self.champ)
        return any(x.strip() for x in v) if isinstance(v, tuple) else bool(v.strip())


def _champ(cle, libelle, groupe=CHAQUE_PERSONNE, natures=_TOUS, a_demander=True):
    return Rubrique(cle, libelle, groupe, frozenset(natures), champ=cle, a_demander=a_demander)


def _cas(cle, libelle, *valeurs, conseil=False):
    return Rubrique(cle, libelle, SELON_LES_CAS, valeurs=frozenset(valeurs or (cle,)),
                    reservee_au_conseil=conseil, jamais_vers_une_ia=conseil, a_demander=False)


_SOCIETE = ("morale",)
RUBRIQUES: tuple[Rubrique, ...] = (
    _champ("lots", "Lots"),
    _champ("nom", "Nom", natures=(None, "physique")),
    _champ("prenoms", "Prénoms", natures=("physique",)),
    _champ("domicile", "Domicile réel ou élu"),
    _champ("courriel", "Adresse électronique", a_demander=False),
    _champ("forme", "Forme de la société", SOCIETES, _SOCIETE),
    _champ("denomination", "Dénomination", SOCIETES, _SOCIETE),
    _champ("siege", "Siège", SOCIETES, _SOCIETE),
    _champ("representant", "Organe qui la représente", SOCIETES, _SOCIETE),
    _cas("usufruit", "Usufruit"),
    _cas("nue_propriete", "Nue-propriété"),
    _cas("usage", "Droit d'usage"),
    _cas("habitation", "Droit d'habitation"),
    _cas("tutelle", "Tutelle", "tuteur", conseil=True),
    _cas("curatelle", "Curatelle", "curateur", conseil=True),
    _cas("mandataire", "Mandataire ou administrateur légal",
         *(m for m in MANDATS if m not in ("tuteur", "curateur")), conseil=True),
)


@dataclass(frozen=True)
class Compte:

    rubrique: str
    libelle: str
    groupe: str
    dit: int
    sur: int | None
    colonne_absente: bool = False
    cases_vides: int = 0
    a_demander: bool = False
    reservee_au_conseil: bool = False
    jamais_vers_une_ia: bool = False

    @property
    def marque(self) -> str:
        return MARQUE_JAMAIS_VERS_UNE_IA if self.jamais_vers_une_ia else ""

    @property
    def phrase(self) -> str:
        if self.sur is None:
            return (_SELON_UNE if self.dit == 1 else _SELON_PLUSIEURS).format(libelle=self.libelle, dit=self.dit)
        if self.colonne_absente:
            return _ABSENTE.format(libelle=self.libelle, sur=self.sur) + (_A_DEMANDER if self.a_demander else "")
        modele = _CASE_VIDE if self.cases_vides else _DIT
        return modele.format(libelle=self.libelle, dit=self.dit, sur=self.sur, vides=self.cases_vides,
                             raison=CAUSES[CAUSE_D_UNE_CASE_VIDE])


@dataclass(frozen=True)
class Rubriques:
    personnes: int
    natures_non_etablies: int
    chaque_personne: tuple[Compte, ...]
    societes: tuple[Compte, ...]
    selon_les_cas: tuple[Compte, ...]

    @property
    def phrase_des_natures(self) -> str:
        if not self.natures_non_etablies:
            return ""
        return _NATURES.format(non_etablies=self.natures_non_etablies, personnes=self.personnes)

    def sans_ce_qui_ne_part_jamais(self) -> "Rubriques":
        return replace(self, selon_les_cas=tuple(c for c in self.selon_les_cas if not c.jamais_vers_une_ia))


def _compter(rubrique: Rubrique, entree: EntreeDeLaListe) -> Compte | None:
    concernees = [p for p in entree.personnes if p.nature in rubrique.natures]
    dit = sum(rubrique.dite_par(p) for p in concernees)
    selon = rubrique.groupe == SELON_LES_CAS
    if not (dit if selon else concernees):
        return None
    sur = None if selon else len(concernees)
    absente = not selon and rubrique.cle not in entree.rubriques_portees \
        and not any(rubrique.dite_par(p) for p in entree.personnes)
    return Compte(rubrique.cle, rubrique.libelle, rubrique.groupe, dit, sur, absente,
                  0 if selon or absente else sur - dit, absente and rubrique.a_demander,
                  rubrique.reservee_au_conseil, rubrique.jamais_vers_une_ia)


def rubriques(entree: EntreeDeLaListe, *, pour_le_conseil: bool = False) -> Rubriques:
    comptes = [c for c in (_compter(x, entree) for x in RUBRIQUES if pour_le_conseil or not x.reservee_au_conseil) if c]
    par_groupe = {g: tuple(c for c in comptes if c.groupe == g) for g in (CHAQUE_PERSONNE, SOCIETES, SELON_LES_CAS)}
    non_etablies = sum(p.nature is None for p in entree.personnes)
    return Rubriques(len(entree.personnes), non_etablies, **par_groupe)
