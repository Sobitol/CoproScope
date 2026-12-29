from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from ._poids_locaux import (
    ERREURS_DE_CHARGEMENT,
    architectures_declarees,
    bibliotheques_manquantes,
    dossier_de_poids,
    lire_la_configuration,
    poser_le_mode_hors_ligne,
    version_de_la_bibliotheque,
)
from .contrat import PREFIXE_ABSENT, PREFIXE_NON_UTILISABLE, MoyenAbsent, MoyenDeLecture, MotLu, Rectangle, Zone
from .roles_de_mise_en_page import (
    CORRESPONDANCE_PAR_DEFAUT,
    VERSION_DE_LA_REGLE,
    etiquettes_generiques,
    regrouper_en_zones,
    verifier_la_correspondance,
)

NOM = "layoutlmv3_zones"
VARIABLE_DU_MODELE = "COPROSCOPE_MODELE_LAYOUTLMV3"
FAMILLE_ATTENDUE = "layoutlmv3"
ARCHITECTURE_ATTENDUE = "LayoutLMv3ForTokenClassification"
FENETRE_DE_JETONS = 512
MOTS_PAR_PASSAGE = 100
BIBLIOTHEQUES = ("transformers", "torch", "PIL")

Etiqueteur = Callable[[Path, Sequence[MotLu]], list]


@dataclass(frozen=True)
class ResultatZones:

    moyen: str
    version_outil: str
    version_regle: str
    page_index: int
    zones: tuple[Zone, ...]
    nb_mots: int
    mots_sans_etiquette: int = 0
    mots_hors_zone: int = 0
    notes: tuple[str, ...] = field(default_factory=tuple)


def boite_layoutlm(rectangle: Rectangle) -> list[int]:
    def borne(valeur: float) -> int:
        return max(0, min(1000, round(valeur * 1000)))

    return [borne(rectangle.x), borne(rectangle.y), borne(rectangle.x + rectangle.largeur),
            borne(rectangle.y + rectangle.hauteur)]


def table_des_etiquettes(configuration: Mapping[str, Any]) -> dict[int, str]:
    brute = configuration.get("id2label")
    if not isinstance(brute, Mapping):
        return {}
    table: dict[int, str] = {}
    for cle, valeur in brute.items():
        try:
            table[int(cle)] = str(valeur)
        except (TypeError, ValueError):
            return {}
    return table


def etiquettes_par_mot(
    ids_de_mots: Sequence[int | None],
    ids_predits: Sequence[int],
    probabilites: Sequence[float],
    nb_mots: int,
    table: Mapping[int, str],
) -> list[tuple[str, float] | None]:
    sortie: list[tuple[str, float] | None] = [None] * nb_mots
    vus: set[int] = set()
    for position, mot in enumerate(ids_de_mots):
        if mot is None or mot in vus or not 0 <= mot < nb_mots:
            continue
        vus.add(mot)
        etiquette = table.get(int(ids_predits[position]))
        if etiquette is not None:
            sortie[mot] = (etiquette, float(probabilites[position]))
    return sortie


class MoyenLayoutLMv3(MoyenDeLecture):
    nom = NOM
    local = True
    version_regle = VERSION_DE_LA_REGLE

    def __init__(
        self,
        chemin_modele: Any = None,
        *,
        correspondance: Mapping[str, str] | None = None,
        mots_par_passage: int = MOTS_PAR_PASSAGE,
        etiqueteur: Etiqueteur | None = None,
    ) -> None:
        self._chemin = chemin_modele
        self._correspondance = (verifier_la_correspondance(correspondance) if correspondance is not None
                                else dict(CORRESPONDANCE_PAR_DEFAUT))
        self._mots_par_passage = max(1, int(mots_par_passage))
        self._etiqueteur = etiqueteur

    def disponible(self) -> tuple[bool, str]:
        if self._etiqueteur is not None:
            return True, ""
        dossier, raison = dossier_de_poids(self._chemin, VARIABLE_DU_MODELE)
        if dossier is None:
            return False, raison
        manquantes = bibliotheques_manquantes(BIBLIOTHEQUES)
        if manquantes:
            return False, PREFIXE_ABSENT + "bibliothèque non installée : " + ", ".join(manquantes)
        _table, raison = self._verifier_le_modele(dossier)
        return (False, raison) if raison else (True, "")

    def version_outil(self) -> str:
        version = version_de_la_bibliotheque("transformers")
        return "transformers " + version if version else ""

    @staticmethod
    def _verifier_le_modele(dossier: Path) -> tuple[dict[int, str], str]:
        configuration, raison = lire_la_configuration(dossier)
        if configuration is None:
            return {}, raison
        if configuration.get("model_type") != FAMILLE_ATTENDUE:
            return {}, PREFIXE_NON_UTILISABLE + "ce modèle n'est pas de la famille LayoutLMv3 (model_type : %r)" % (
                configuration.get("model_type"),)
        architectures = architectures_declarees(configuration)
        if ARCHITECTURE_ATTENDUE not in architectures:
            return {}, PREFIXE_NON_UTILISABLE + (
                "il faut un modèle affiné pour classer les mots (%s) ; ce dossier déclare : %s. Les poids de base et les "
                "détecteurs Detectron2 ne donnent pas de rôles de mise en page" % (
                    ARCHITECTURE_ATTENDUE, ", ".join(architectures) or "aucune architecture"))
        table = table_des_etiquettes(configuration)
        if not table:
            return {}, PREFIXE_NON_UTILISABLE + "la table des étiquettes (id2label) est absente de config.json"
        if etiquettes_generiques(table):
            return {}, PREFIXE_NON_UTILISABLE + "les étiquettes sont génériques (LABEL_n) : ce n'est pas un affinage de mise en page"
        return table, ""

    def detecter_les_zones(self, chemin_image: Any, mots: Sequence[MotLu], *, page_index: int) -> ResultatZones:
        etiqueteur = self._obtenir_l_etiqueteur()
        etiquettes = etiqueteur(Path(chemin_image), mots)
        if len(etiquettes) != len(mots):
            raise MoyenAbsent(PREFIXE_NON_UTILISABLE + "l'étiqueteur a rendu un nombre d'étiquettes différent du nombre de mots")
        zones, sans_etiquette, hors_zone = regrouper_en_zones(
            mots, etiquettes, page_index=page_index, correspondance=self._correspondance)
        notes: list[str] = []
        if not mots:
            notes.append("aucun mot donné : cette voie classe des mots, une page sans mot ne donne aucune zone")
        if sans_etiquette:
            notes.append("%d mot(s) non classé(s) (au-delà de la fenêtre de %d jetons du modèle) : aucune zone ne les contient"
                         % (sans_etiquette, FENETRE_DE_JETONS))
        return ResultatZones(
            moyen=self.nom, version_outil=self.version_outil(), version_regle=self.version_regle, page_index=page_index,
            zones=zones, nb_mots=len(mots), mots_sans_etiquette=sans_etiquette, mots_hors_zone=hors_zone,
            notes=tuple(notes),
        )

    def _obtenir_l_etiqueteur(self) -> Etiqueteur:
        if self._etiqueteur is None:
            ok, raison = self.disponible()
            if not ok:
                raise MoyenAbsent(raison)
            dossier, _ = dossier_de_poids(self._chemin, VARIABLE_DU_MODELE)
            table, _ = self._verifier_le_modele(dossier)
            self._etiqueteur = charger_l_etiqueteur(dossier, table, self._mots_par_passage)
        return self._etiqueteur


def charger_l_etiqueteur(dossier: Path, table: Mapping[int, str], mots_par_passage: int) -> Etiqueteur:
    poser_le_mode_hors_ligne()
    try:
        import torch
        import transformers
        from PIL import Image
    except ImportError as exc:
        raise MoyenAbsent(PREFIXE_ABSENT + "bibliothèque non installée (%s)" % (exc.name or "inconnue")) from exc
    try:
        processeur = transformers.LayoutLMv3Processor.from_pretrained(str(dossier), apply_ocr=False, local_files_only=True)
        modele = transformers.LayoutLMv3ForTokenClassification.from_pretrained(str(dossier), local_files_only=True)
        modele.eval()
    except ERREURS_DE_CHARGEMENT as exc:
        raise MoyenAbsent(PREFIXE_NON_UTILISABLE + "chargement des poids refusé (%s)" % type(exc).__name__) from exc

    def etiqueteur(chemin_image: Path, mots: Sequence[MotLu]) -> list:
        image = Image.open(chemin_image).convert("RGB")
        resultat: list = [None] * len(mots)
        for debut in range(0, len(mots), mots_par_passage):
            groupe = mots[debut:debut + mots_par_passage]
            encodage = processeur(
                image, [m.texte for m in groupe], boxes=[boite_layoutlm(m.rectangle) for m in groupe],
                truncation=True, max_length=FENETRE_DE_JETONS, padding="max_length", return_tensors="pt",
            )
            if not hasattr(encodage, "word_ids"):
                raise MoyenAbsent(PREFIXE_NON_UTILISABLE + "le processeur ne rend pas la correspondance mot-jeton")
            with torch.no_grad():
                sortie = modele(**encodage)
            scores, ids = sortie.logits[0].softmax(-1).max(-1)
            par_mot = etiquettes_par_mot(encodage.word_ids(0), ids.tolist(), scores.tolist(), len(groupe), table)
            resultat[debut:debut + len(groupe)] = par_mot
        return resultat

    return etiqueteur
