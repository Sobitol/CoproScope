from __future__ import annotations

import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from coproscope.plugins.catalog import PluginManifest

from . import fiche as grammaire
from .dossier import NOM_DU_FICHIER
from .empreinte import empreinte_de_la_fiche
from .porte import Porte, decouvrir_portes
from .refus import FICHE, Refus

DOSSIER = "dossier"
GREFFONS_MAX = 100
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


@dataclass(frozen=True)
class GreffonLu:

    plugin_id: str
    dossier: str
    manifeste: PluginManifest
    empreinte: str


@dataclass(frozen=True)
class GreffonRefuse:

    designation: str
    refus: tuple[Refus, ...]
    plugin_id: str | None = None

    def phrases(self) -> tuple[str, ...]:
        return tuple(r.dire(self.designation) for r in self.refus)


@dataclass(frozen=True)
class Chargement:

    dossier: Path | None
    lu: bool
    lus: tuple[GreffonLu, ...]
    refuses: tuple[GreffonRefuse, ...]


def designation_du_dossier(nom: str, rang: int) -> str:
    if len(nom) <= grammaire.IDENTIFIANT_MAX and grammaire.FORME_D_UN_IDENTIFIANT.fullmatch(nom):
        return nom
    return f"dossier n°{rang}"


def _est_un_lien(chemin: Path | str) -> bool:
    try:
        info = os.lstat(chemin)
    except OSError:
        return True
    if stat.S_ISLNK(info.st_mode):
        return True
    return bool(getattr(info, "st_file_attributes", 0) & _REPARSE_POINT)


def _lire_les_octets(fiche: Path) -> tuple[bytes | None, tuple[Refus, ...]]:
    try:
        os.lstat(fiche)
        if _est_un_lien(fiche) or not stat.S_ISREG(os.lstat(fiche).st_mode):
            return None, (Refus(FICHE, "fiche_non_ordinaire"),)
        with open(fiche, "rb") as flux:
            octets = flux.read(grammaire.TAILLE_MAXIMALE_EN_OCTETS + 1)
    except FileNotFoundError:
        return None, (Refus(FICHE, "fiche_absente"),)
    except OSError:
        return None, (Refus(FICHE, "fiche_illisible"),)
    return octets, ()


def _charger_un(dossier: Path, rang: int, portes: Mapping[str, Porte]) -> GreffonLu | GreffonRefuse:
    designation = designation_du_dossier(dossier.name, rang)
    identifiant = grammaire.PREFIXE_DE_L_IDENTIFIANT + dossier.name if designation == dossier.name else None

    def refuse(refus: tuple[Refus, ...]) -> GreffonRefuse:
        return GreffonRefuse(designation, refus, identifiant)
    try:
        if _est_un_lien(dossier):
            return refuse((Refus(DOSSIER, "fiche_non_ordinaire"),))
        octets, refus = _lire_les_octets(dossier / NOM_DU_FICHIER)
        if octets is None:
            return refuse(refus)
        lue, refus = grammaire.lire_la_fiche(octets)
        if refus:
            return refuse(refus)
        resultat = grammaire.valider_fiche(lue, portes)
        refus = list(resultat.refus)
        manifeste = resultat.manifeste
        if manifeste is not None and manifeste.plugin_id != grammaire.PREFIXE_DE_L_IDENTIFIANT + dossier.name:
            refus.append(Refus("id", "identifiant_different_du_dossier"))
        if refus or manifeste is None:
            return refuse(tuple(refus))
        return GreffonLu(manifeste.plugin_id, dossier.name, manifeste, empreinte_de_la_fiche(lue))
    except Exception as erreur:
        return refuse((Refus(FICHE, "verification_en_echec", type(erreur).__name__),))


def charger(dossier: Path | None, portes: Mapping[str, Porte] | None = None) -> Chargement:
    if dossier is None:
        return Chargement(None, False, (), ())
    try:
        if not dossier.is_dir():
            return Chargement(dossier, False, (), ())
        sous_dossiers = sorted((e for e in os.scandir(dossier) if e.is_dir(follow_symlinks=False) or e.is_symlink()
                                or _est_un_lien(e.path)), key=lambda e: e.name)
    except OSError:
        return Chargement(dossier, False, (), (GreffonRefuse("dossier des greffons", (Refus(DOSSIER, "dossier_illisible"),)),))
    connues = decouvrir_portes() if portes is None else portes
    lus: list[GreffonLu] = []
    refuses: list[GreffonRefuse] = []
    for rang, entree in enumerate(sous_dossiers[:GREFFONS_MAX], start=1):
        resultat = _charger_un(Path(entree.path), rang, connues)
        (lus if isinstance(resultat, GreffonLu) else refuses).append(resultat)
    if len(sous_dossiers) > GREFFONS_MAX:
        refuses.append(GreffonRefuse("dossier des greffons", (Refus(DOSSIER, "trop_de_greffons"),)))
    return Chargement(dossier, True, tuple(lus), tuple(refuses))
