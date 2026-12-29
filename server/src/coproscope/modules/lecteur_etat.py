# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from ..core.common import read_csv

ETAT_AFFICHABLE = "affichable"
ETAT_INTROUVABLE = "introuvable"
ETAT_ILLISIBLE = "illisible"
ETAT_FORMAT = "format"
ETAT_MOTEUR_ABSENT = "moteur_absent"
ETAT_ZONE_RESTREINTE = "zone_restreinte"

MOTIFS: dict[str, str] = {
    "": "",
    "fichier_absent": "Le fichier de cette pièce n'est plus à l'endroit où il avait été rangé.",
    "hors_inventaire": "Le fichier de cette pièce est rangé hors des dossiers que CoproScope parcourt.",
    "protege": "Ce fichier est protégé par un mot de passe.",
    "abime": "Ce fichier semble abîmé ou incomplet.",
    "vide": "Ce fichier est vide.",
    "sans_pages": "Cette pièce n'est ni un PDF ni une image : elle n'a pas de pages à montrer.",
    "moteur_absent": "Le moteur de lecture des PDF n'est pas installé sur ce poste.",
    "zone_restreinte": "Cette pièce est rangée dans une zone déclarée restreinte.",
}

EMPREINTE_CONFORME = "conforme"
EMPREINTE_A_VERIFIER = "a_verifier"
EMPREINTE_NON_VERIFIEE = "non_verifiee"

ECHELLES: tuple[float, ...] = (1.0, 1.5, 2.0, 3.0)
ECHELLE_PAR_DEFAUT = 1.5


class PieceInconnue(LookupError):
    pass


class PieceNonAffichable(LookupError):

    def __init__(self, raison: str) -> None:
        super().__init__(MOTIFS.get(raison) or "Cette pièce ne s'affiche pas.")
        self.raison = raison


@dataclass(frozen=True)
class Page:

    numero: int
    largeur: float
    hauteur: float


@dataclass(frozen=True)
class Lecture:

    doc_id: str
    etat: str
    raison: str
    pages: tuple[Page, ...]
    pages_connues: int
    empreinte: str
    nombre_de_pages: int = 0

    @property
    def motif(self) -> str:
        return MOTIFS.get(self.raison, "")


def decrire(instance: Any, doc_id: str, *, avec_pages: bool = True) -> Lecture:
    lignes = _lignes_du_registre(instance, doc_id)
    if not lignes:
        raise PieceInconnue(doc_id)
    lectures = [_decrire_ligne(instance, doc_id, ligne, avec_pages) for ligne in lignes]
    return next((lecture for lecture in lectures if lecture.etat == ETAT_AFFICHABLE), lectures[0])


def _fichier_affichable(instance: Any, doc_id: str) -> tuple[Any, Path]:
    lignes = _lignes_du_registre(instance, doc_id)
    if not lignes:
        raise PieceInconnue(doc_id)
    refus = ""
    for ligne in lignes:
        chemin, _, raison = _fichier_de_la_piece(instance, ligne)
        if chemin is None:
            refus = refus or raison
            continue
        pymupdf = _moteur()
        if pymupdf is None:
            raise PieceNonAffichable("moteur_absent")
        etat, raison, _, _ = _examiner(pymupdf, chemin, avec_pages=False)
        if etat == ETAT_AFFICHABLE:
            return pymupdf, chemin
        refus = refus or raison
    raise PieceNonAffichable(refus)


def _lignes_du_registre(instance: Any, doc_id: str) -> list[Mapping[str, str]]:
    identifiant = str(doc_id or "").strip()
    if not identifiant:
        return []
    try:
        _, lignes = read_csv(instance.register("documents"))
    except KeyError:
        return []
    return [ligne for ligne in lignes if ligne.get("doc_id") == identifiant]


def _fichier_de_la_piece(instance: Any, ligne: Mapping[str, str]) -> tuple[Path | None, str, str]:
    brut = str(ligne.get("original_path") or "").strip().replace("\\", "/")
    if not brut or "\x00" in brut:
        return None, ETAT_INTROUVABLE, "fichier_absent"
    try:
        chemin = (_espace_de_travail(instance) / brut).resolve()
    except (OSError, ValueError):
        return None, ETAT_INTROUVABLE, "fichier_absent"
    if any(_sous(chemin, racine) for racine in _racines_restreintes(instance)):
        return None, ETAT_ZONE_RESTREINTE, "zone_restreinte"
    if not _que_l_inventaire_parcourt(instance, chemin):
        return None, ETAT_INTROUVABLE, "hors_inventaire"
    try:
        present = chemin.is_file()
    except OSError:
        present = False
    if not present:
        return None, ETAT_INTROUVABLE, "fichier_absent"
    return chemin, ETAT_AFFICHABLE, ""


def _espace_de_travail(instance: Any) -> Path:
    try:
        return instance.root("workspace").resolve()
    except KeyError:
        return instance.instance_root.resolve()


def _que_l_inventaire_parcourt(instance: Any, chemin: Path) -> bool:
    from . import docuscope

    try:
        racines = docuscope._configured_inventory_roots(instance, docuscope._raw_roots(instance))
        ecartes = docuscope._protected_roots(instance)
    except KeyError:
        return False
    return any(
        _sous(chemin, Path(racine).resolve()) and not docuscope._is_protected(chemin, racine, ecartes)
        for racine in racines
    )


def _racines_restreintes(instance: Any) -> list[Path]:
    try:
        return [Path(racine).resolve() for racine in instance.root_list("restricted")]
    except KeyError:
        return []


def _sous(chemin: Path, racine: Path) -> bool:
    try:
        chemin.relative_to(racine)
    except ValueError:
        return False
    return True


def _moteur() -> Any:
    try:
        import pymupdf
    except ImportError:
        return None
    return pymupdf


def _decrire_ligne(instance: Any, doc_id: str, ligne: Mapping[str, str], avec_pages: bool = True) -> Lecture:
    pages_connues = _entier_positif(ligne.get("page_count"))
    chemin, etat, raison = _fichier_de_la_piece(instance, ligne)
    if chemin is None:
        return Lecture(doc_id, etat, raison, (), pages_connues, EMPREINTE_NON_VERIFIEE)
    empreinte = (
        _etat_de_l_empreinte(chemin, str(ligne.get("sha256") or "")) if avec_pages else EMPREINTE_NON_VERIFIEE
    )
    pymupdf = _moteur()
    if pymupdf is None:
        return Lecture(doc_id, ETAT_MOTEUR_ABSENT, "moteur_absent", (), pages_connues, empreinte)
    etat, raison, pages, nombre = _examiner(pymupdf, chemin, avec_pages=avec_pages)
    return Lecture(doc_id, etat, raison, pages, pages_connues, empreinte, nombre)


def _erreurs_du_moteur(pymupdf: Any) -> tuple[type[BaseException], ...]:
    bas_niveau = getattr(getattr(pymupdf, "mupdf", None), "FzErrorBase", None)
    return (RuntimeError, ValueError, OSError) + ((bas_niveau,) if isinstance(bas_niveau, type) else ())


def _examiner(
    pymupdf: Any, chemin: Path, *, avec_pages: bool = True
) -> tuple[str, str, tuple[Page, ...], int]:
    erreurs = _erreurs_du_moteur(pymupdf)
    try:
        document = pymupdf.open(str(chemin))
    except erreurs:
        return _refus_d_ouverture(chemin)
    try:
        if document.needs_pass:
            return ETAT_ILLISIBLE, "protege", (), 0
        if document.is_reflowable:
            return ETAT_FORMAT, "sans_pages", (), 0
        nombre = int(document.page_count)
        pages = tuple(
            Page(indice + 1, float(document[indice].rect.width), float(document[indice].rect.height))
            for indice in range(nombre if avec_pages else 0)
        )
    except erreurs:
        return ETAT_ILLISIBLE, "abime", (), 0
    finally:
        document.close()
    if nombre < 1:
        return _refus_d_ouverture(chemin)
    return ETAT_AFFICHABLE, "", pages, nombre


def _refus_d_ouverture(chemin: Path) -> tuple[str, str, tuple[Page, ...], int]:
    try:
        with chemin.open("rb") as flux:
            tete = flux.read(1024)
    except OSError:
        return ETAT_INTROUVABLE, "fichier_absent", (), 0
    if not tete:
        return ETAT_ILLISIBLE, "vide", (), 0
    if b"%PDF-" in tete:
        return ETAT_ILLISIBLE, "abime", (), 0
    return ETAT_FORMAT, "sans_pages", (), 0


_EMPREINTES: dict[tuple[str, int, int], str] = {}
_EMPREINTES_MAX = 256


def _etat_de_l_empreinte(chemin: Path, attendue: str) -> str:
    attendue = attendue.strip().lower().removeprefix("sha256:")
    if not attendue:
        return EMPREINTE_NON_VERIFIEE
    try:
        infos = chemin.stat()
        cle = (str(chemin), int(infos.st_size), int(infos.st_mtime_ns))
        reelle = _EMPREINTES.get(cle)
        if reelle is None:
            condense = hashlib.sha256()
            with chemin.open("rb") as flux:
                for bloc in iter(lambda: flux.read(1024 * 1024), b""):
                    condense.update(bloc)
            reelle = condense.hexdigest()
            if len(_EMPREINTES) >= _EMPREINTES_MAX:
                _EMPREINTES.clear()
            _EMPREINTES[cle] = reelle
    except OSError:
        return EMPREINTE_NON_VERIFIEE
    return EMPREINTE_CONFORME if reelle == attendue else EMPREINTE_A_VERIFIER


def _entier_positif(valeur: Any) -> int:
    try:
        entier = int(str(valeur or "").strip())
    except (TypeError, ValueError):
        return 0
    return entier if entier > 0 else 0


__all__ = [
    "ECHELLES",
    "ECHELLE_PAR_DEFAUT",
    "EMPREINTE_A_VERIFIER",
    "EMPREINTE_CONFORME",
    "EMPREINTE_NON_VERIFIEE",
    "ETAT_AFFICHABLE",
    "ETAT_FORMAT",
    "ETAT_ILLISIBLE",
    "ETAT_INTROUVABLE",
    "ETAT_MOTEUR_ABSENT",
    "ETAT_ZONE_RESTREINTE",
    "Lecture",
    "MOTIFS",
    "Page",
    "PieceInconnue",
    "PieceNonAffichable",
    "decrire",
]
