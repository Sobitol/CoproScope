from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from ..core.common import InstanceConfig
from . import zone_synchronisee
from ._lecture_mots_modele import SUFFIXE_DES_MOTS

DOSSIER_DES_PAGES = "rendered_pages"

ZONE_SYNCHRONISEE = "zone_synchronisee"
ZONE_DE_SORTIE = "zone_de_sortie"
LIEU_DECLARE = "lieu_declare"

PHRASES = {
    ZONE_SYNCHRONISEE: "il est dans un dossier synchronisé, ou sur un volume qui n'est pas un disque local",
    ZONE_DE_SORTIE: "il est dans la zone de sortie de l'instance, celle que le produit publie",
    LIEU_DECLARE: "il est dans un lieu que la configuration de l'instance déclare pour autre chose",
}


class DossierDeLectureRefuse(RuntimeError):

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(f"Dossier de lecture refusé ({code}) : {PHRASES.get(code, 'raison inconnue')}.")


@dataclass(frozen=True)
class Forme:

    nom: str
    suite: str
    sous_dossier: str = ""
    ecrite_par: str = ""

    def reconnait(self, relatif: str, doc_id: str) -> bool:
        morceaux = PurePosixPath(relatif.replace("\\", "/")).parts
        attendu = (self.sous_dossier,) if self.sous_dossier else ()
        if len(morceaux) != len(attendu) + 1 or morceaux[: len(attendu)] != attendu:
            return False
        return re.fullmatch(re.escape(doc_id) + self.suite, morceaux[-1]) is not None


FORMES: tuple[Forme, ...] = (
    Forme("texte_lu", r"\.ocr\.txt", ecrite_par="docai.run_ocr : le texte d'une pièce lue"),
    Forme("mots_lus", r"\." + re.escape(SUFFIXE_DES_MOTS), ecrite_par="carte_des_mots.ecrire_les_mots : la carte des mots"),
    Forme("page_rendue", r"\.p\d{3,}\.png", DOSSIER_DES_PAGES, "docai._pages_a_lire : l'image d'une page de PDF"),
    Forme("structure_docling", r"\.docling\.md", ecrite_par="docai.enrich : la structure rendue par Docling"),
    Forme("mise_en_page", r"\.layout\.json", ecrite_par="docai.enrich : la mise en page, mode local_heavy"),
    Forme("revue_vision", r"\.qwen_vl\.review\.json", ecrite_par="docai.enrich : la revue par la vision, mode local_heavy"),
)


def forme_de_l_ecriture(relatif: str, doc_id: str) -> str:
    return next((forme.nom for forme in FORMES if forme.reconnait(relatif, doc_id)), "")


def dossier_de_lecture(instance: InstanceConfig) -> Path:
    return instance.artifact("docai_dir")


def _textes(valeur: Any) -> Iterator[str]:
    if isinstance(valeur, str):
        yield valeur
    elif isinstance(valeur, dict):
        for enfant in valeur.values():
            yield from _textes(enfant)
    elif isinstance(valeur, (list, tuple)):
        for enfant in valeur:
            yield from _textes(enfant)


def _lieux_declares(instance: InstanceConfig) -> list[Path]:
    lieux: list[Path] = []
    for texte in _textes(instance.payload):
        try:
            lieu = instance.resolve_path(texte)
            if lieu is not None:
                lieux.append(lieu.resolve())
        except (OSError, ValueError):
            continue
    return lieux


def _est_sous(chemin: Path, lieu: Path, *, strictement: bool = False) -> bool:
    return lieu in chemin.parents or (not strictement and chemin == lieu)


def raison_du_refus(instance: InstanceConfig) -> str:
    dossier = dossier_de_lecture(instance).resolve()
    if zone_synchronisee.raison_de_refus(dossier):
        return ZONE_SYNCHRONISEE
    try:
        travail: Path | None = instance.root("staging").resolve()
    except (KeyError, TypeError, ValueError):
        travail = None
    try:
        sortie: Path | None = instance.root("outputs").resolve()
    except (KeyError, TypeError, ValueError):
        sortie = None
    if sortie is not None and _est_sous(dossier, sortie):
        return ZONE_DE_SORTIE
    contenants = {instance.instance_root.resolve()}
    if travail is not None:
        contenants |= {travail, *travail.parents}
    for lieu in _lieux_declares(instance):
        if lieu not in contenants and _est_sous(dossier, lieu, strictement=True):
            return LIEU_DECLARE
    return ""


def dossier_ouvert_a_l_ecriture(instance: InstanceConfig) -> Path:
    code = raison_du_refus(instance)
    if code:
        raise DossierDeLectureRefuse(code)
    return dossier_de_lecture(instance)
