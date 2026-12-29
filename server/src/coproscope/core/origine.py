from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from enum import Enum


class OrigineRefusee(ValueError):

    def __init__(self, regle: str, detail: str) -> None:
        super().__init__(f"{regle} : {detail}")
        self.regle = regle


class Affirmant(Enum):
    PIECE = "piece"
    PERSONNE = "personne"
    REGLE = "regle"
    ASSISTANT = "assistant"
    TIERS = "tiers"


class Etat(Enum):
    PROPOSE = "propose"
    RETENU = "retenu"
    CONTREDIT = "contredit"
    ANNULE = "annule"


ETAT_D_UNE_LECTURE = Etat.PROPOSE
RETIRES = (Etat.CONTREDIT, Etat.ANNULE)


class _Absent(Enum):
    NON_DIT = "non_dit"


NON_DIT = _Absent.NON_DIT
AUCUN_APPUI: tuple = ()

COLONNES_EN_BASE = ("affirmant", "moyen", "appuis", "regle", "valide_par", "valide_le", "etat")
_NON_DESIGNEE = "?"

MOYENS: dict[object, tuple[str, ...]] = {
    Affirmant.PIECE: ("lecture_automatique", "couche_de_texte", "ocr"),
    Affirmant.PERSONNE: ("saisie", "correction", "confirmation", "geste", "import_de_fichier"),
    Affirmant.REGLE: ("calcul", "rattachement_automatique", "declaration_initiale"),
    Affirmant.ASSISTANT: ("assistant_exterieur", "ia_scope"),
    Affirmant.TIERS: ("registre_public_des_coproprietes",),
    NON_DIT: ("import_de_fichier", "reprise_des_registres"),
}

PROPOSANTS = (Affirmant.REGLE, Affirmant.ASSISTANT)
REFAISABLES = (Affirmant.PIECE, *PROPOSANTS)

CLES_DE_PHRASE: dict[object, str] = {
    Affirmant.PIECE: "origine.lu_dans_la_piece",
    Affirmant.PERSONNE: "origine.declare_par_une_personne",
    Affirmant.REGLE: "origine.propose_par_une_regle",
    Affirmant.ASSISTANT: "origine.propose_par_l_assistant_accepte",
    Affirmant.TIERS: "origine.declare_par_un_tiers",
    NON_DIT: "origine.non_dite",
}

_PERSONNE_NON_DESIGNEE_EN_TEXTE = ("membre_non_designe",)
_IDENTIFIANT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}")


@dataclass(frozen=True)
class Appui:

    piece: str
    page: int | None = None
    endroit: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.piece, str) or not self.piece.strip():
            raise OrigineRefusee("appui_sans_piece", "un appui nomme une pièce")
        if self.page is not None and (not isinstance(self.page, int) or self.page < 1):
            raise OrigineRefusee("appui_page", "une page est un entier à partir de 1")


@dataclass(frozen=True)
class Validation:

    personne: str | None = None
    quand: str | None = None

    def __post_init__(self) -> None:
        if self.personne is not None and not (isinstance(self.personne, str) and _IDENTIFIANT.fullmatch(self.personne)
                                              and self.personne not in _PERSONNE_NON_DESIGNEE_EN_TEXTE):
            raise OrigineRefusee("personne_par_identifiant", "une personne se désigne par son identifiant, pas son nom")


def _assistant_sans_personne(o: "Origine") -> bool:
    v = o.validation
    return o.affirmant is Affirmant.ASSISTANT and not (isinstance(v, Validation) and v.personne is not None)


def _retenue_sans_personne(o: "Origine") -> bool:
    return o.affirmant in REFAISABLES and o.etat is Etat.RETENU and not isinstance(o.validation, Validation)


def _piece_sans_appui(o: "Origine") -> bool:
    return o.affirmant is Affirmant.PIECE and not o.appuis


def _retrait_sans_personne(o: "Origine") -> bool:
    return o.etat in RETIRES and not isinstance(o.validation, Validation)


def _personne_retenue_sans_validation(o: "Origine") -> bool:
    return o.affirmant is Affirmant.PERSONNE and o.etat is Etat.RETENU and not isinstance(o.validation, Validation)


REFUS = {
    "personne_retenue_sans_validation": (_personne_retenue_sans_validation,
                                         "« déclaré par une personne » et retenu : une personne l'a validé"),
    "retrait_sans_personne": (_retrait_sans_personne, "contredire ou annuler est le geste d'une personne"),
    "piece_sans_appui": (_piece_sans_appui, "« lu dans la pièce » exige la pièce"),
    "assistant_sans_personne": (_assistant_sans_personne, "ce qui vient d'un assistant porte la personne, désignée, qui l'a accepté"),
    "proposition_retenue_sans_personne": (_retenue_sans_personne, "une proposition ne devient retenue que par une personne"),
}


def epargnee_par_une_relecture(affirmant: object, validation: object) -> bool:
    return not (affirmant in REFAISABLES and validation is None)


def peut_fonder_un_calcul(affirmant: object, appuis: object, etat: object) -> bool:
    if etat in RETIRES:
        return False
    if appuis is NON_DIT:
        raise OrigineRefusee("appui_non_dit", "l'appui se lit dans la ligne avant de répondre")
    if affirmant is Affirmant.ASSISTANT and etat is not Etat.RETENU:
        return False
    return bool(appuis)


def _verifier_la_regle(affirmant: object, regle: str) -> None:
    if regle and not _IDENTIFIANT.fullmatch(regle):
        raise OrigineRefusee("regle_par_identifiant", "une règle se nomme par son identifiant")
    if affirmant is Affirmant.REGLE and not regle:
        raise OrigineRefusee("regle_non_nommee", "ce qu'une règle a calculé nomme la règle")


def _reecrit(dit: object, donne: object) -> bool:
    return donne is not None and dit is not NON_DIT and dit != donne


class _Lisible:

    affirmant: object
    validation: object
    appuis: object

    protegee = NON_DIT

    @property
    def epargnee_par_une_relecture(self) -> bool:
        if self.protegee is not NON_DIT:
            return self.protegee
        return epargnee_par_une_relecture(self.affirmant, self.validation)

    @property
    def peut_fonder_un_calcul(self) -> bool:
        return peut_fonder_un_calcul(self.affirmant, self.appuis, self.etat)

    @property
    def cle_de_phrase(self) -> str:
        return CLES_DE_PHRASE[self.affirmant]


@dataclass(frozen=True, kw_only=True)
class Origine(_Lisible):

    affirmant: Affirmant
    moyen: str
    appuis: tuple[Appui, ...]
    validation: Validation | None
    etat: Etat
    regle: str

    def __post_init__(self) -> None:
        if not isinstance(self.affirmant, Affirmant):
            raise OrigineRefusee("affirmant_inconnu", "un affirmant de la liste est attendu")
        if not isinstance(self.etat, Etat):
            raise OrigineRefusee("etat_inconnu", "un état de la liste est attendu")
        if self.moyen not in MOYENS[self.affirmant]:
            raise OrigineRefusee("moyen_hors_liste", f"moyen non déclaré pour {self.affirmant.value}")
        if not (isinstance(self.appuis, tuple) and all(isinstance(a, Appui) for a in self.appuis)):
            raise OrigineRefusee("appui_non_dit", "des appuis ou AUCUN_APPUI, jamais sous-entendus")
        _verifier_la_regle(self.affirmant, self.regle)
        if not (self.validation is None or isinstance(self.validation, Validation)):
            raise OrigineRefusee("validation_non_dite", "une personne, ou personne")
        for regle, (interdit, phrase) in REFUS.items():
            if interdit(self):
                raise OrigineRefusee(regle, phrase)

    def retenir(self, validation: Validation) -> "Origine":
        if not isinstance(validation, Validation):
            raise OrigineRefusee("proposition_retenue_sans_personne", "il faut une personne")
        if self.etat is not Etat.PROPOSE:
            raise OrigineRefusee("retenir_une_proposition", "seule une proposition se retient")
        return replace(self, etat=Etat.RETENU, validation=validation)


@dataclass(frozen=True, kw_only=True)
class OrigineLue(_Lisible):

    affirmant: object
    moyen: object
    etat: object
    validation: object
    absence: str = ""
    endroit: str = ""
    appuis: object = NON_DIT
    protegee: object = NON_DIT

    def __post_init__(self) -> None:
        if not (self.affirmant is NON_DIT or isinstance(self.affirmant, Affirmant)):
            raise OrigineRefusee("affirmant_inconnu", "un affirmant de la liste, ou NON_DIT")
        if not (self.moyen is NON_DIT or self.moyen in MOYENS[self.affirmant]):
            raise OrigineRefusee("moyen_hors_liste", "moyen non déclaré pour cet affirmant")
        if not (self.etat is NON_DIT or isinstance(self.etat, Etat)):
            raise OrigineRefusee("etat_inconnu", "un état de la liste, ou NON_DIT")

    @property
    def peut_fonder_un_calcul(self) -> bool:
        return not self.absence and peut_fonder_un_calcul(self.affirmant, self.appuis, self.etat)

    @property
    def cle_de_phrase(self) -> str:
        return f"origine.valeur.{self.absence.lower()}" if self.absence else CLES_DE_PHRASE[self.affirmant]

    def origine(self, *, moyen: str | None = None, appuis: object = None, validation: object = None,
                etat: Etat | None = None, regle: str = "") -> Origine:
        if self.absence:
            raise OrigineRefusee("valeur_absente", "une valeur absente ou illisible n'a pas d'origine à écrire")
        for nom, dit, donne in (("moyen", self.moyen, moyen), ("etat", self.etat, etat)):
            if _reecrit(dit, donne):
                raise OrigineRefusee("axe_deja_dit", f"{nom} est déjà dit par l'ancienne valeur")
        non_designee = isinstance(self.validation, Validation) and self.validation.personne is None
        if validation is not None and self.validation is not NON_DIT and not non_designee:
            raise OrigineRefusee("axe_deja_dit", "l'ancienne valeur dit déjà qui a validé, ou que personne ne l'a fait")
        if isinstance(appuis, tuple) and self.endroit:
            appuis = tuple(a if a.endroit else replace(a, endroit=self.endroit) for a in appuis)
        return Origine(
            affirmant=self.affirmant,
            moyen=self.moyen if self.moyen is not NON_DIT else (moyen or ""),
            appuis=self.appuis if appuis is None else appuis,
            validation=self.validation if validation is None else validation,
            etat=self.etat if self.etat is not NON_DIT else etat,
            regle=regle,
        )


def vers_ligne(origine: Origine) -> dict[str, str]:
    qui = origine.validation
    return {
        "affirmant": origine.affirmant.value,
        "moyen": origine.moyen,
        "appuis": json.dumps([[a.piece, a.page, a.endroit] for a in origine.appuis], ensure_ascii=False),
        "regle": origine.regle,
        "valide_par": "" if qui is None else qui.personne or _NON_DESIGNEE,
        "valide_le": "" if qui is None else qui.quand or "",
        "etat": origine.etat.value,
    }


def _colonnes_lues(ligne) -> dict[str, str]:
    try:
        lues = {colonne: ligne[colonne] or "" for colonne in COLONNES_EN_BASE}
    except (KeyError, IndexError):
        raise OrigineRefusee("colonne_absente", "la ligne ne porte pas toutes les colonnes d'origine") from None
    if not any(lues.values()):
        raise OrigineRefusee("ligne_sans_origine", "ligne écrite avant les colonnes d'origine")
    return lues


def depuis_ligne(ligne) -> Origine:
    ligne = _colonnes_lues(ligne)
    try:
        affirmant, etat = Affirmant(ligne["affirmant"]), Etat(ligne["etat"])
        appuis = tuple(Appui(piece, page, endroit) for piece, page, endroit in json.loads(ligne["appuis"]))
    except (KeyError, TypeError, ValueError) as faute:
        if isinstance(faute, OrigineRefusee):
            raise
        raise OrigineRefusee("ligne_illisible", "les colonnes d'origine ne se relisent pas") from None
    par = ligne["valide_par"]
    validation = Validation(None if par == _NON_DESIGNEE else par, ligne["valide_le"] or None) if par else None
    return Origine(affirmant=affirmant, moyen=ligne["moyen"], appuis=appuis, validation=validation, etat=etat,
                   regle=ligne["regle"])
