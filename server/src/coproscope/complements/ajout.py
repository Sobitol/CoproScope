# -*- coding: utf-8 -*-
from __future__ import annotations

import contextlib
import os
import secrets
import shutil
import tempfile
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from . import archive, dossiers, lanceur as lanceur_du_poste, verrou
from .decouverte import PAQUET_DES_FICHES, toutes_les_fiches
from .echecs import AUTRE, EMPREINTE_DIFFERENTE, PLACE_MANQUANTE, Echec, genre_d_une_erreur
from .fiche import PRESENT, AVenir, Archive, Commande, Contexte, Etat, Fiche

EN_COURS, REUSSI, RATE = "en_cours", "reussi", "rate"
VOIE_COMMANDE, VOIE_ARCHIVE = "commande", "archive"
ATTENTE, DEPOT = "_attente", "_depot"
ANCIEN = "ancien"

REFUS = {
    "inconnu": "ce complément n'est pas connu.",
    "a_venir": "nous ne savons pas encore ajouter ce complément.",
    "marque": "cette demande a déjà servi, ou n'existe pas : il faut la refaire.",
    "dossier": "aucun dossier où poser ce complément.",
    "poste": "l'ajout sur ce poste n'est permis qu'au programme lui-même.",
    "occupe": "un autre CoproScope est en train d'ajouter ce complément : réessayez quand il aura fini.",
}


def _effacer_le_depot(depot: Path | None) -> None:
    if depot is not None:
        with contextlib.suppress(OSError):
            depot.unlink(missing_ok=True)


class Refus(ValueError):

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(REFUS[code])


@dataclass(frozen=True)
class Preparation:

    marque: str
    identifiant: str
    voie: str
    commande: tuple[str, ...] = ()
    ligne: str = ""
    adresse: str = ""
    taille: int = 0
    sha256: str = ""
    depuis_un_fichier: bool = False


class Deroulement:
    def __init__(self, identifiant: str) -> None:
        self.identifiant = identifiant
        self.etat = EN_COURS
        self.echec = ""
        self._fini = threading.Event()

    def attendre(self, delai: float | None = None) -> bool:
        return self._fini.wait(delai)

    def _finir(self, echec: str = "") -> None:
        self.echec, self.etat = echec, RATE if echec else REUSSI
        self._fini.set()


class Complements:
    def __init__(
        self, *, poste_reel: bool = False, dossier_ajouts: Path | None = None, dossier_livre: Path | None = None,
        env: Mapping[str, str] | None = None, lanceur: Callable[[Sequence[str], float], int] | None = None,
        ouvrir: Callable[[str], BinaryIO] | None = None, paquet: str = PAQUET_DES_FICHES,
    ) -> None:
        self.ajouts = Path(dossier_ajouts) if dossier_ajouts is not None else dossiers.dossier_des_ajouts(poste_reel)
        self.livre = Path(dossier_livre) if dossier_livre is not None else dossiers.dossier_livre()
        self.env = env
        self.lanceur = lanceur or (lanceur_du_poste.lancer if poste_reel else None)
        self.ouvrir = ouvrir or (archive.ouvrir_l_adresse if poste_reel else None)
        self.paquet = paquet
        self._verrou = threading.Lock()
        self._en_attente: dict[str, Preparation] = {}
        self._servies: dict[str, str] = {}
        self._deroulements: dict[str, Deroulement] = {}


    def fiches(self) -> dict[str, Fiche]:
        return toutes_les_fiches(self.paquet)

    def _fiche(self, identifiant: str) -> Fiche:
        fiche = self.fiches().get(identifiant)
        if fiche is None:
            raise Refus("inconnu")
        return fiche

    def etat(self, identifiant: str) -> Etat:
        return self._fiche(identifiant).reconnaitre(Contexte(self.livre, self.ajouts, self.env))

    def deroulement(self, identifiant: str) -> Deroulement | None:
        return self._deroulements.get(identifiant)

    def emplacement_de_depot(self, identifiant: str) -> Path | None:
        fiche = self._fiche(identifiant)
        return None if self.ajouts is None else self.ajouts / DEPOT / f"{fiche.identifiant}.zip"


    def preparer(self, identifiant: str) -> Preparation:
        fiche = self._fiche(identifiant)
        voie, marque = fiche.voie, secrets.token_urlsafe(24)
        if isinstance(voie, AVenir):
            raise Refus("a_venir")
        if isinstance(voie, Commande):
            preparation = Preparation(marque, identifiant, VOIE_COMMANDE, commande=voie.arguments,
                                      ligne=lanceur_du_poste.ligne_de_commande(voie.arguments))
        else:
            depot = self.emplacement_de_depot(identifiant)
            du_depot = depot is not None and depot.is_file()
            preparation = Preparation(marque, identifiant, VOIE_ARCHIVE, adresse="" if du_depot else voie.adresse,
                                      taille=voie.taille, sha256=voie.sha256, depuis_un_fichier=du_depot)
        with self._verrou:
            self._en_attente[marque] = preparation
        return preparation

    def executer(self, marque: str) -> Deroulement:
        with self._verrou:
            preparation = self._en_attente.get(marque)
            identifiant = preparation.identifiant if preparation else self._servies.get(marque)
            if identifiant is None:
                raise Refus("marque")
            courant = self._deroulements.get(identifiant)
            if courant is not None and courant.etat == EN_COURS:
                self._consommer(marque, identifiant)
                return courant
            if preparation is None:
                raise Refus("marque")
            fiche = self._fiche(identifiant)
            self._verifier_les_moyens(preparation)
            tenu = self._prendre_le_tour(identifiant)
            self._consommer(marque, identifiant)
            deroulement = self._deroulements[identifiant] = Deroulement(identifiant)
            threading.Thread(target=self._ajouter, args=(fiche, preparation, deroulement, tenu), daemon=True).start()
        return deroulement

    def _prendre_le_tour(self, identifiant: str) -> BinaryIO:
        try:
            tenu = verrou.prendre(self.ajouts / ATTENTE / f"{identifiant}.verrou")
        except OSError:
            raise Refus("dossier") from None
        if tenu is None:
            raise Refus("occupe")
        return tenu

    def _consommer(self, marque: str, identifiant: str) -> None:
        self._en_attente.pop(marque, None)
        self._servies[marque] = identifiant

    def _verifier_les_moyens(self, preparation: Preparation) -> None:
        if self.ajouts is None:
            raise Refus("dossier")
        if preparation.voie == VOIE_COMMANDE:
            moyen = self.lanceur
        else:
            moyen = True if preparation.depuis_un_fichier else self.ouvrir
        if moyen is None:
            raise Refus("poste")


    def _ajouter(self, fiche: Fiche, preparation: Preparation, deroulement: Deroulement, tenu: BinaryIO) -> None:
        echec = AUTRE
        try:
            if preparation.voie == VOIE_COMMANDE:
                self._lancer_la_commande(fiche, preparation)
            else:
                self._poser_l_archive(fiche, preparation)
            echec = ""
        except Echec as raison:
            echec = raison.genre
        except OSError as erreur:
            echec = genre_d_une_erreur(erreur)
        except (RuntimeError, ValueError):
            echec = AUTRE
        finally:
            tenu.close()
            deroulement._finir(echec)

    def _lancer_la_commande(self, fiche: Fiche, preparation: Preparation) -> None:
        if self.lanceur(preparation.commande, fiche.voie.delai) != 0:
            raise Echec(AUTRE)
        if fiche.reconnaitre(Contexte(self.livre, self.ajouts, self.env)).genre != PRESENT:
            raise Echec(AUTRE)

    def _poser_l_archive(self, fiche: Fiche, preparation: Preparation) -> None:
        voie: Archive = fiche.voie
        identifiant = fiche.identifiant
        attentes = self.ajouts / ATTENTE
        for reste in attentes.glob(f"{identifiant}.*"):
            if reste.is_dir():
                self._reprendre(fiche, reste / ANCIEN)
                shutil.rmtree(reste, ignore_errors=True)
        attente = Path(tempfile.mkdtemp(prefix=f"{identifiant}.", dir=attentes))
        depot = self.ajouts / DEPOT / f"{identifiant}.zip" if preparation.depuis_un_fichier else None
        pose = False
        try:
            if shutil.disk_usage(attente).free < voie.taille + voie.taille_ouverte_max:
                raise Echec(PLACE_MANQUANTE)
            neuf = attente / "neuf"
            try:
                recue = archive.recuperer(voie, attente, self.ouvrir, depot)
            except Echec as raison:
                if raison.genre == EMPREINTE_DIFFERENTE:
                    _effacer_le_depot(depot)
                raise
            with recue:
                archive.extraire(recue, neuf, voie.taille_ouverte_max)
            self._mettre_en_place(fiche, neuf, attente / ANCIEN)
            pose = True
            _effacer_le_depot(depot)
        finally:
            if pose or not (attente / ANCIEN).exists():
                shutil.rmtree(attente, ignore_errors=True)

    def _place(self, fiche: Fiche) -> Path:
        return self.ajouts / (fiche.dossier or fiche.identifiant)

    def _reconnu(self, fiche: Fiche) -> bool:
        return fiche.reconnaitre(Contexte(None, self.ajouts, self.env)).genre == PRESENT

    def _reprendre(self, fiche: Fiche, ancien: Path) -> None:
        if not ancien.exists() or self._reconnu(fiche):
            return
        cible = self._place(fiche)
        if cible.exists():
            shutil.rmtree(cible)
        os.replace(ancien, cible)

    def _mettre_en_place(self, fiche: Fiche, neuf: Path, ancien: Path) -> None:
        cible = self._place(fiche)
        if cible.exists():
            os.replace(cible, ancien)
        pose = reconnu = False
        try:
            os.replace(neuf, cible)
            pose = True
            if not self._reconnu(fiche):
                raise Echec(AUTRE)
            reconnu = True
        finally:
            if not reconnu:
                if pose:
                    os.replace(cible, neuf)
                if ancien.exists():
                    os.replace(ancien, cible)
