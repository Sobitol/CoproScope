from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from ._poids_locaux import (
    ERREURS_DE_CHARGEMENT,
    architectures_declarees,
    bibliotheques_manquantes,
    dossier_de_poids,
    lire_la_configuration,
    poser_le_mode_hors_ligne,
    version_de_la_bibliotheque,
)
from ._qwen_sortie import (
    CONVENTIONS,
    FORME_INCONNUE,
    FORME_TEXTE_LIBRE,
    REPERE_NON_ETABLI,
    analyser_la_sortie,
)
from .contrat import (
    GRANULARITE_LIGNE,
    PREFIXE_ABSENT,
    PREFIXE_NON_UTILISABLE,
    Lecture,
    MoyenAbsent,
    MoyenDeLecture,
    MotLu,
    Rectangle,
    texte_depuis_mots,
)

NOM = "qwen2_5_vl"
VERSION_DE_LA_REGLE = "lecture-qwen2_5_vl/1"
VARIABLE_DU_MODELE = "COPROSCOPE_MODELE_QWEN_VL"
FAMILLE_ATTENDUE = "qwen2_5_vl"
ARCHITECTURE_ATTENDUE = "Qwen2_5_VLForConditionalGeneration"
BIBLIOTHEQUES = ("transformers", "torch", "PIL")

PIXELS_MIN_PAR_DEFAUT = 256 * 28 * 28
PIXELS_MAX_PAR_DEFAUT = 1280 * 28 * 28
JETONS_MAX_PAR_DEFAUT = 2048
PAS_DE_PATCH_PAR_DEFAUT = 14

INVITE_TRANSCRIPTION = (
    "Transcris fidèlement tout le texte visible sur cette image, en français, tel qu'il est écrit, dans l'ordre de "
    "lecture. Ne corrige rien, ne résume rien, n'ajoute rien. Réponds uniquement par la transcription."
)
INVITE_CADRES = (
    "Lis tout le texte de cette image, ligne par ligne, en français, tel qu'il est écrit, sans rien corriger ni "
    "résumer. Réponds uniquement par une liste JSON : chaque élément est une ligne, avec la clé \"bbox_2d\" "
    "([x1, y1, x2, y2], en pixels de l'image) et la clé \"text_content\" (le texte exact de la ligne)."
)


@dataclass(frozen=True)
class SortieDuModele:

    texte: str
    taille_vue: tuple[int, int] | None = None


Generateur = Callable[[Path, str], SortieDuModele]


class MoyenQwenVL(MoyenDeLecture):
    nom = NOM
    local = True
    version_regle = VERSION_DE_LA_REGLE

    def __init__(
        self,
        chemin_modele: Any = None,
        *,
        convention: str | None = None,
        appareil: str = "cpu",
        pixels_min: int = PIXELS_MIN_PAR_DEFAUT,
        pixels_max: int = PIXELS_MAX_PAR_DEFAUT,
        jetons_max: int = JETONS_MAX_PAR_DEFAUT,
        generateur: Generateur | None = None,
    ) -> None:
        if convention is not None and convention not in CONVENTIONS:
            raise ValueError("convention de cadres inconnue : %r" % (convention,))
        self._chemin = chemin_modele
        self._convention = convention
        self._appareil = appareil
        self._pixels = (int(pixels_min), int(pixels_max))
        self._jetons_max = int(jetons_max)
        self._generateur = generateur

    def disponible(self) -> tuple[bool, str]:
        if self._generateur is not None:
            return True, ""
        dossier, raison = dossier_de_poids(self._chemin, VARIABLE_DU_MODELE)
        if dossier is None:
            return False, raison
        manquantes = bibliotheques_manquantes(BIBLIOTHEQUES)
        if manquantes:
            return False, PREFIXE_ABSENT + "bibliothèque non installée : " + ", ".join(manquantes)
        raison = self._verifier_le_modele(dossier)
        return (False, raison) if raison else (True, "")

    def version_outil(self) -> str:
        version = version_de_la_bibliotheque("transformers")
        return "transformers " + version if version else ""

    @staticmethod
    def _verifier_le_modele(dossier: Path) -> str:
        configuration, raison = lire_la_configuration(dossier)
        if configuration is None:
            return raison
        if configuration.get("model_type") != FAMILLE_ATTENDUE:
            return PREFIXE_NON_UTILISABLE + "ce modèle n'est pas un Qwen2.5-VL (model_type : %r)" % (
                configuration.get("model_type"),)
        architectures = architectures_declarees(configuration)
        if ARCHITECTURE_ATTENDUE not in architectures:
            return PREFIXE_NON_UTILISABLE + "architecture non prise en charge (attendu %s ; lu : %s)" % (
                ARCHITECTURE_ATTENDUE, ", ".join(architectures) or "aucune architecture déclarée")
        return ""

    def lire_la_page(
        self,
        chemin_image: Any,
        *,
        page_index: int,
        avec_cadres: bool = True,
        resolution_dpi: float | None = None,
        cadre_du_rendu: Rectangle | None = None,
    ) -> Lecture:
        generateur = self._obtenir_le_generateur()
        sortie = generateur(Path(chemin_image), INVITE_CADRES if avec_cadres else INVITE_TRANSCRIPTION)
        if not avec_cadres:
            texte = sortie.texte.strip().replace("\r\n", "\n")
            notes = ("transcription sans position : aucune zone ne peut s'en déduire",)
            if not texte:
                notes += ("le modèle n'a rien rendu",)
            return self._lecture(page_index, texte, (), notes, resolution_dpi, avec_cadres=False)
        analyse = analyser_la_sortie(sortie.texte, convention=self._convention, taille_vue=sortie.taille_vue,
                                     cadre_du_rendu=cadre_du_rendu)
        if self._convention is None:
            notes: list[str] = [REPERE_NON_ETABLI + " : le texte des lignes est gardé, aucun rectangle ne l'est"]
        else:
            notes = ["repère des cadres : %s%s" % (
                self._convention, " (image vue : %dx%d)" % sortie.taille_vue if sortie.taille_vue else "")]
        if analyse.forme == FORME_TEXTE_LIBRE:
            notes.append("le modèle n'a pas rendu de cadres : texte sans position")
            return self._lecture(page_index, analyse.texte_libre, (), tuple(notes), resolution_dpi, avec_cadres=True)
        if analyse.forme == FORME_INCONNUE:
            notes.append("forme de sortie non reconnue, refusée : aucun texte ni cadre n'est repris (%s)"
                         % "; ".join(analyse.refus))
            return self._lecture(page_index, "", (), tuple(notes), resolution_dpi, avec_cadres=True)
        if analyse.refus:
            notes.append("%d élément(s) refusé(s) : %s" % (len(analyse.refus), "; ".join(analyse.refus[:5])))
        if analyse.tronquee:
            notes.append("sortie incomplète ou suivie d'autre texte : seuls les éléments complets sont gardés")
        if self._convention is None:
            texte = "\n".join(element.texte for element in analyse.elements)
            return self._lecture(page_index, texte, (), tuple(notes), resolution_dpi, avec_cadres=True,
                                 tronquee=analyse.tronquee)
        lignes: list[MotLu] = []
        for rang, element in enumerate(analyse.elements):
            if element.rectangle is None:
                raise ValueError("une ligne lue avec un repère déclaré porte son rectangle")
            lignes.append(MotLu(texte=element.texte, rectangle=element.rectangle, bloc=0, ligne=rang, rang=0,
                                granularite=GRANULARITE_LIGNE, confiance=None))
        mots = tuple(lignes)
        return self._lecture(page_index, texte_depuis_mots(mots), mots, tuple(notes), resolution_dpi, avec_cadres=True,
                             tronquee=analyse.tronquee)

    def _reglages(self, avec_cadres: bool) -> tuple[tuple[str, str], ...]:
        reglages = [("mode", "cadres" if avec_cadres else "transcription")]
        if avec_cadres:
            reglages.append(("repere_des_cadres", self._convention or "aucun"))
        reglages += [("pixels", "%d-%d" % self._pixels), ("jetons_max", str(self._jetons_max))]
        return tuple(reglages)

    def _lecture(self, page_index: int, texte: str, mots: tuple[MotLu, ...], notes: tuple[str, ...],
                 resolution_dpi: float | None, *, avec_cadres: bool, tronquee: bool = False) -> Lecture:
        return Lecture(moyen=self.nom, version_outil=self.version_outil(), version_regle=self.version_regle,
                       page_index=page_index, texte=texte, mots=mots, langues=(), resolution_dpi=resolution_dpi,
                       notes=notes, tronquee=tronquee, local=self.local is True, reglages=self._reglages(avec_cadres))

    def _obtenir_le_generateur(self) -> Generateur:
        if self._generateur is None:
            ok, raison = self.disponible()
            if not ok:
                raise MoyenAbsent(raison)
            dossier, _ = dossier_de_poids(self._chemin, VARIABLE_DU_MODELE)
            self._generateur = charger_le_generateur(
                dossier, self._appareil, self._pixels[0], self._pixels[1], self._jetons_max)
        return self._generateur


def charger_le_generateur(dossier: Path, appareil: str, pixels_min: int, pixels_max: int, jetons_max: int) -> Generateur:
    poser_le_mode_hors_ligne()
    try:
        import torch
        import transformers
        from PIL import Image
    except ImportError as exc:
        raise MoyenAbsent(PREFIXE_ABSENT + "bibliothèque non installée (%s)" % (exc.name or "inconnue")) from exc
    try:
        processeur = transformers.AutoProcessor.from_pretrained(
            str(dossier), local_files_only=True, min_pixels=pixels_min, max_pixels=pixels_max)
        modele = transformers.Qwen2_5_VLForConditionalGeneration.from_pretrained(
            str(dossier), local_files_only=True, torch_dtype="auto")
        modele.to(appareil)
        modele.eval()
    except ERREURS_DE_CHARGEMENT as exc:
        raise MoyenAbsent(PREFIXE_NON_UTILISABLE + "chargement des poids refusé (%s)" % type(exc).__name__) from exc

    def generateur(chemin_image: Path, invite: str) -> SortieDuModele:
        image = Image.open(chemin_image).convert("RGB")
        messages = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": invite}]}]
        texte = processeur.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        entrees = processeur(text=[texte], images=[image], padding=True, return_tensors="pt").to(appareil)
        identifiants = modele.generate(**entrees, max_new_tokens=jetons_max, do_sample=False)
        rognes = [sortie[len(entree):] for entree, sortie in zip(entrees["input_ids"], identifiants)]
        decode = processeur.batch_decode(rognes, skip_special_tokens=True, clean_up_tokenization_spaces=False)
        taille_vue = None
        grille = entrees.get("image_grid_thw") if hasattr(entrees, "get") else None
        if grille is not None:
            _temps, hauteur, largeur = (int(v) for v in grille[0])
            pas = int(getattr(getattr(processeur, "image_processor", None), "patch_size", PAS_DE_PATCH_PAR_DEFAUT))
            taille_vue = (largeur * pas, hauteur * pas)
        return SortieDuModele(texte=decode[0] if decode else "", taille_vue=taille_vue)

    return generateur
