from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

VARIABLE_DU_PROGRAMME = "COPROSCOPE_GHOSTSCRIPT"
NOMS_DU_PROGRAMME = ("gswin64c", "gswin32c", "gs")
RESOLUTION_PAR_DEFAUT = 200.0
RESOLUTION_MIN, RESOLUTION_MAX = 36.0, 1200.0
NIVEAUX_PDFA = (1, 2, 3)
POLITIQUES_PDFA = (1, 2)
STRATEGIES_DE_COULEUR = ("RGB", "CMYK", "UseDeviceIndependentColor")

_VERSION = re.compile(r"^\s*(\d+(?:\.\d+)+)\s*$")
_DOSSIER_GS_WINDOWS = re.compile(r"^gs(\d+(?:\.\d+)*)$")


def chemin_sur(chemin: Any, *, pour_permission: bool = False) -> str:
    texte = str(chemin)
    if not texte or "\0" in texte or "\n" in texte or "\r" in texte:
        raise ValueError("chemin vide ou contenant un caractere de controle")
    if texte.startswith(("-", "@")):
        raise ValueError("un chemin ne commence ni par « - » ni par « @ »")
    if not Path(texte).is_absolute():
        raise ValueError("un chemin donne a Ghostscript doit etre absolu")
    if pour_permission and ("," in texte or ";" in texte):
        raise ValueError("un chemin de permission ne contient ni virgule ni point-virgule")
    return texte


def _sortie(chemin: Any) -> str:
    return chemin_sur(chemin).replace("%", "%%")


def commande_version(programme: Any) -> list[str]:
    return [chemin_sur(programme), "--version"]


def lire_la_version(sortie: str) -> str | None:
    lignes = (sortie or "").strip().splitlines()
    if len(lignes) != 1:
        return None
    trouvee = _VERSION.match(lignes[0])
    return trouvee.group(1) if trouvee else None


def commande_rendu_page(
    programme: Any,
    pdf: Any,
    page_index: int,
    sortie_png: Any,
    *,
    resolution_dpi: float = RESOLUTION_PAR_DEFAUT,
    utiliser_cropbox: bool = True,
    appareil: str = "png16m",
) -> list[str]:
    if page_index < 0:
        raise ValueError("un index de page est positif")
    if not RESOLUTION_MIN <= resolution_dpi <= RESOLUTION_MAX:
        raise ValueError("resolution hors de %g a %g dpi" % (RESOLUTION_MIN, RESOLUTION_MAX))
    if appareil not in ("png16m", "pnggray"):
        raise ValueError("appareil de rendu inconnu : %r" % (appareil,))
    page = page_index + 1
    commande = [
        chemin_sur(programme), "-dSAFER", "-dBATCH", "-dNOPAUSE", "-dQUIET",
        "-sDEVICE=" + appareil, "-r%g" % resolution_dpi,
        "-dTextAlphaBits=4", "-dGraphicsAlphaBits=4",
        "-dFirstPage=%d" % page, "-dLastPage=%d" % page,
    ]
    if utiliser_cropbox:
        commande.append("-dUseCropBox")
    commande += ["-sOutputFile=" + _sortie(sortie_png), chemin_sur(pdf)]
    return commande


def commande_pdfa(
    programme: Any,
    entree: Any,
    sortie: Any,
    *,
    definition_ps: Any,
    profil_icc: Any,
    niveau: int = 2,
    politique: int = 2,
    strategie_couleur: str = "RGB",
) -> list[str]:
    if niveau not in NIVEAUX_PDFA:
        raise ValueError("niveau PDF/A inconnu : %r" % (niveau,))
    if politique not in POLITIQUES_PDFA:
        raise ValueError("politique de compatibilite refusee : %r (la politique 0 etiquette PDF/A un fichier qui ne l'est pas)" % (politique,))
    if strategie_couleur not in STRATEGIES_DE_COULEUR:
        raise ValueError("strategie de couleur inconnue : %r" % (strategie_couleur,))
    return [
        chemin_sur(programme), "-dSAFER", "-dBATCH", "-dNOPAUSE", "-dQUIET",
        "-dPDFA=%d" % niveau, "-dPDFACompatibilityPolicy=%d" % politique,
        "-sColorConversionStrategy=" + strategie_couleur, "-sDEVICE=pdfwrite",
        "--permit-file-read=" + chemin_sur(profil_icc, pour_permission=True),
        "--permit-file-read=" + chemin_sur(definition_ps, pour_permission=True),
        "-sOutputFile=" + _sortie(sortie), chemin_sur(definition_ps), chemin_sur(entree),
    ]


def chaine_postscript(texte: str) -> str:
    return "(" + texte.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


def contenu_pdfa_def(profil_icc: Any, *, composantes: int = 3, condition_de_sortie: str = "sRGB") -> str:
    if composantes not in (1, 3, 4):
        raise ValueError("un profil ICC a 1, 3 ou 4 composantes")
    icc = chemin_sur(profil_icc, pour_permission=True)
    return "\n".join((
        "%!",
        "% Intention de sortie PDF/A : d'apres l'exemple PDFA_def.ps de Ghostscript (a verifier contre la version installee).",
        "/ICCProfile %s def" % chaine_postscript(icc),
        "[/_objdef {icc_PDFA} /type /stream /OBJ pdfmark",
        "[{icc_PDFA} <</N %d>> /PUT pdfmark" % composantes,
        "[{icc_PDFA} ICCProfile (r) file /PUT pdfmark",
        "[/_objdef {OutputIntent_PDFA} /type /dict /OBJ pdfmark",
        "[{OutputIntent_PDFA} <<",
        "  /Type /OutputIntent",
        "  /S /GTS_PDFA1",
        "  /DestOutputProfile {icc_PDFA}",
        "  /OutputConditionIdentifier %s" % chaine_postscript(condition_de_sortie),
        ">> /PUT pdfmark",
        "[{Catalog} <</OutputIntents [ {OutputIntent_PDFA} ]>> /PUT pdfmark",
        "",
    ))


def _cle_de_version(chemin: Path) -> tuple[int, ...]:
    trouvee = _DOSSIER_GS_WINDOWS.match(chemin.parent.parent.name)
    return tuple(int(p) for p in trouvee.group(1).split(".")) if trouvee else (0,)


def trouver_le_programme(
    chemin: Any = None,
    *,
    environnement: Mapping[str, str] | None = None,
    chercher: Callable[[str], str | None] = shutil.which,
    dossiers_de_programmes: Sequence[Any] | None = None,
) -> tuple[Path | None, str]:
    env = os.environ if environnement is None else environnement
    donne = str(chemin).strip() if chemin else (env.get(VARIABLE_DU_PROGRAMME) or "").strip()
    if donne:
        fichier = Path(donne).expanduser()
        return (fichier.resolve(), "") if fichier.is_file() else (None, "le chemin donne pour Ghostscript n'existe pas")
    for nom in NOMS_DU_PROGRAMME:
        trouve = chercher(nom)
        if trouve:
            return Path(trouve).resolve(), ""
    racines = dossiers_de_programmes if dossiers_de_programmes is not None else [
        env[v] for v in ("ProgramFiles", "ProgramFiles(x86)") if env.get(v)]
    candidats: list[Path] = []
    for racine in racines:
        base = Path(str(racine)) / "gs"
        if base.is_dir():
            for nom in ("gswin64c.exe", "gswin32c.exe"):
                candidats += [p for p in base.glob("gs*/bin/" + nom) if p.is_file()]
    if candidats:
        return max(candidats, key=_cle_de_version).resolve(), ""
    return None, "aucun programme Ghostscript (gswin64c, gswin32c, gs) dans le PATH ni dans les dossiers d'installation"
