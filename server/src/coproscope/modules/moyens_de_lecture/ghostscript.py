from __future__ import annotations

import math
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from .._environnement_du_programme import VARIABLES_DU_PROGRAMME, environnement_du_programme
from .contrat import PREFIXE_ABSENT, PREFIXE_NON_UTILISABLE, MoyenDeLecture, taille_de_l_image_png
from .ghostscript_commandes import (
    RESOLUTION_PAR_DEFAUT,
    chemin_sur,
    commande_pdfa,
    commande_rendu_page,
    commande_version,
    lire_la_version,
    trouver_le_programme,
)

NOM = "ghostscript"
VERSION_DE_LA_REGLE = "ghostscript-outils/1"
DELAI_DE_LA_VERSION_S = 15.0
DELAI_PAR_DEFAUT_S = 120.0
LONGUEUR_MAX_DES_ERREURS = 2000
SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass(frozen=True)
class ResultatProcessus:

    code_retour: int | None
    sortie: str = ""
    erreurs: str = ""
    delai_depasse: bool = False


class EchecGhostscript(RuntimeError):

    def __init__(self, message: str, erreurs: str = "") -> None:
        super().__init__(message)
        self.erreurs = erreurs[:LONGUEUR_MAX_DES_ERREURS]


@dataclass(frozen=True)
class ImageRendue:

    chemin: Path
    largeur_px: int
    hauteur_px: int
    resolution_dpi: float
    cropbox: bool


@dataclass(frozen=True)
class ResultatPdfA:
    chemin: Path
    niveau: int
    politique: int
    conformite_verifiee: bool = False
    erreurs: str = ""


def _texte(valeur: Any) -> str:
    if isinstance(valeur, bytes):
        return valeur.decode("utf-8", errors="replace")
    return valeur if isinstance(valeur, str) else ""


def _executer(commande: Sequence[str], delai_s: float) -> ResultatProcessus:
    arguments = list(commande)
    if not arguments or not all(isinstance(argument, str) for argument in arguments):
        raise ValueError("une commande est une liste non vide de chaines")
    chemin_sur(arguments[0])
    try:
        fini = subprocess.run(
            arguments,
            shell=False,
            env=environnement_du_programme(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=delai_s,
            check=False,
            creationflags=SANS_FENETRE,
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.TimeoutExpired as exc:
        return ResultatProcessus(None, _texte(exc.stdout), _texte(exc.stderr), delai_depasse=True)
    except OSError as exc:
        raise EchecGhostscript("Ghostscript n'a pas pu etre lance (%s)" % type(exc).__name__) from exc
    return ResultatProcessus(fini.returncode, _texte(fini.stdout), _texte(fini.stderr))


class MoyenGhostscript(MoyenDeLecture):
    nom = NOM
    local = True
    version_regle = VERSION_DE_LA_REGLE

    def __init__(
        self,
        chemin: Any = None,
        *,
        delai_s: float = DELAI_PAR_DEFAUT_S,
        environnement: Mapping[str, str] | None = None,
        chercher: Callable[[str], str | None] | None = None,
        dossiers_de_programmes: Sequence[Any] | None = None,
    ) -> None:
        delai = float(delai_s)
        if not (math.isfinite(delai) and delai > 0):
            raise ValueError("le delai d'un processus est un nombre de secondes fini et positif")
        self._chemin = chemin
        self._delai = delai
        self._environnement = environnement
        self._chercher = chercher
        self._dossiers = dossiers_de_programmes
        self._version = ""

    def programme(self) -> tuple[Path | None, str]:
        options: dict[str, Any] = {"environnement": self._environnement, "dossiers_de_programmes": self._dossiers}
        if self._chercher is not None:
            options["chercher"] = self._chercher
        return trouver_le_programme(self._chemin, **options)

    def disponible(self) -> tuple[bool, str]:
        programme, raison = self.programme()
        if programme is None:
            return False, PREFIXE_ABSENT + "Ghostscript introuvable (" + raison + ")"
        if not self._version:
            try:
                self.lire_la_version()
            except EchecGhostscript:
                return False, PREFIXE_NON_UTILISABLE + "le programme trouve ne repond pas comme Ghostscript (--version)"
        return True, ""

    def version_outil(self) -> str:
        return self._version

    def lire_la_version(self) -> str:
        programme = self._programme_ou_echec()
        resultat = self._lancer(programme, commande_version(programme), min(self._delai, DELAI_DE_LA_VERSION_S))
        version = lire_la_version(resultat.sortie) if resultat.code_retour == 0 else None
        if version is None:
            raise EchecGhostscript("Ghostscript n'a pas rendu de numero de version", resultat.erreurs)
        self._version = version
        return version

    def rendre_la_page(
        self,
        pdf: Any,
        page_index: int,
        sortie_png: Any,
        *,
        resolution_dpi: float = RESOLUTION_PAR_DEFAUT,
        utiliser_cropbox: bool = True,
    ) -> ImageRendue:
        programme = self._programme_ou_echec()
        pdf, sortie_png = Path(pdf), Path(sortie_png)
        if not pdf.is_file():
            raise EchecGhostscript("le PDF a rendre est introuvable")
        if not sortie_png.parent.is_dir():
            raise EchecGhostscript("le dossier de sortie du rendu est introuvable")
        commande = commande_rendu_page(programme, pdf.resolve(), page_index, sortie_png.parent.resolve() / sortie_png.name,
                                       resolution_dpi=resolution_dpi, utiliser_cropbox=utiliser_cropbox)
        resultat = self._lancer(programme, commande, self._delai)
        self._exiger_le_succes(resultat, "le rendu de la page")
        try:
            largeur, hauteur = taille_de_l_image_png(sortie_png)
        except (OSError, ValueError) as exc:
            raise EchecGhostscript("Ghostscript n'a pas produit d'image lisible", resultat.erreurs) from exc
        return ImageRendue(chemin=sortie_png, largeur_px=largeur, hauteur_px=hauteur,
                           resolution_dpi=resolution_dpi, cropbox=utiliser_cropbox)

    def convertir_en_pdfa(
        self,
        pdf_entree: Any,
        pdf_sortie: Any,
        *,
        definition_ps: Any,
        profil_icc: Any,
        niveau: int = 2,
        politique: int = 2,
        strategie_couleur: str = "RGB",
    ) -> ResultatPdfA:
        programme = self._programme_ou_echec()
        entree, sortie = Path(pdf_entree), Path(pdf_sortie)
        for nom, fichier in (("le PDF a convertir", entree), ("le fichier de definition PDF/A", Path(definition_ps)),
                             ("le profil ICC", Path(profil_icc))):
            if not fichier.is_file():
                raise EchecGhostscript("%s est introuvable : la conversion PDF/A est refusee" % nom)
        if not sortie.parent.is_dir():
            raise EchecGhostscript("le dossier de sortie du PDF/A est introuvable")
        commande = commande_pdfa(
            programme, entree.resolve(), sortie.parent.resolve() / sortie.name,
            definition_ps=Path(definition_ps).resolve(), profil_icc=Path(profil_icc).resolve(),
            niveau=niveau, politique=politique, strategie_couleur=strategie_couleur)
        resultat = self._lancer(programme, commande, self._delai)
        self._exiger_le_succes(resultat, "la conversion PDF/A")
        try:
            debut = sortie.read_bytes()[:5]
        except OSError as exc:
            raise EchecGhostscript("Ghostscript n'a pas produit de fichier PDF/A", resultat.erreurs) from exc
        if debut != b"%PDF-":
            raise EchecGhostscript("le fichier produit n'est pas un PDF", resultat.erreurs)
        return ResultatPdfA(chemin=sortie, niveau=niveau, politique=politique, erreurs=resultat.erreurs[:LONGUEUR_MAX_DES_ERREURS])

    def _programme_ou_echec(self) -> Path:
        programme, raison = self.programme()
        if programme is None:
            raise EchecGhostscript(PREFIXE_ABSENT + "Ghostscript introuvable (" + raison + ")")
        return programme

    @staticmethod
    def _lancer(programme: Path, commande: Sequence[str], delai_s: float) -> ResultatProcessus:
        if not commande or commande[0] != chemin_sur(programme):
            raise ValueError("seul le programme Ghostscript trouve peut etre lance")
        return _executer(commande, delai_s)

    @staticmethod
    def _exiger_le_succes(resultat: ResultatProcessus, objet: str) -> None:
        if resultat.delai_depasse:
            raise EchecGhostscript("%s a depasse son delai" % objet, resultat.erreurs)
        if resultat.code_retour != 0:
            raise EchecGhostscript("%s a echoue (code %s)" % (objet, resultat.code_retour), resultat.erreurs)
