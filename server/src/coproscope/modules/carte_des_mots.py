from __future__ import annotations

import json
import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..core.common import InstanceConfig
from ._lecture_mots_modele import (
    GRANULARITE_LIGNE,
    GRANULARITE_MOT,
    MOTEUR_RAPIDOCR,
    MOTEUR_TESSERACT,
    SUFFIXE_DES_MOTS,
    VERSION_DU_SCHEMA,
    LectureDePage,
    MotLu,
    PageLue,
    lecture_retenue,
    nombre_fini,
)
from .dossier_de_lecture import dossier_de_lecture, dossier_ouvert_a_l_ecriture
from .pdftrace_contracts import (
    SOURCE_ENGINE_PYMUPDF,
    SOURCE_ENGINE_RAPIDOCR,
    SOURCE_ENGINE_TESSERACT,
    file_sha256,
    normalize_hash,
)
from .pdftraceops import PdfPageTextMap, extract_pdf_text_map

ETAT_A_JOUR = "a_jour"
ETAT_PERIMEE = "carte_perimee"
ETAT_SANS_POSITIONS = "sans_positions"
ETAT_ABSENTE = "absente"

ORIGINE_COUCHE_DE_TEXTE = "couche_de_texte"
ORIGINE_OCR = "ocr"
ORIGINE_AUCUNE = "aucune"

RAISON_CARTE_ABSENTE = "carte_absente"
RAISON_CARTE_PERIMEE = "carte_perimee"
RAISON_TEXTE_JOINT = "texte_joint"
RAISON_NON_LUE = "non_lue"
RAISON_SANS_POSITIONS = "sans_positions"

MOTEUR_DE_TRACE = {MOTEUR_TESSERACT: SOURCE_ENGINE_TESSERACT, MOTEUR_RAPIDOCR: SOURCE_ENGINE_RAPIDOCR}

_TOLERANCE = 1e-6


@dataclass(frozen=True)
class PageDeCarte:

    carte: PdfPageTextMap
    origine: str
    source_engine: str
    lecture: str
    granularite: str
    raison: str = ""


@dataclass(frozen=True)
class CarteDesMots:
    etat: str
    raison: str
    pages: tuple[PageDeCarte, ...]


def chemin_de_la_source(instance: InstanceConfig, row: dict[str, str]) -> Path:
    return instance.root("workspace") / row.get("original_path", "")


def chemin_des_mots(instance: InstanceConfig, row: dict[str, str]) -> Path:
    return dossier_de_lecture(instance) / f"{row.get('doc_id') or 'DOC-UNKNOWN'}.{SUFFIXE_DES_MOTS}"


def empreinte_de_la_piece(instance: InstanceConfig, row: dict[str, str]) -> str:
    source = chemin_de_la_source(instance, row)
    if source.is_file():
        return file_sha256(source)
    declaree = row.get("sha256", "")
    return normalize_hash(declaree) if declaree else ""


def _mot_en_json(mot: MotLu) -> dict[str, Any]:
    return {
        "texte": mot.text, "x": mot.x, "y": mot.y, "largeur": mot.width, "hauteur": mot.height,
        "bloc": mot.block, "ligne": mot.line, "rang": mot.word,
        "granularite": mot.granularity, "confiance": mot.confidence,
    }


def _lecture_en_json(lecture: LectureDePage) -> dict[str, Any]:
    return {
        "id": lecture.id,
        "moyen": {"moteur": lecture.moteur, "version": lecture.version_du_moteur},
        "langues": list(lecture.langues),
        "langues_absentes": list(lecture.langues_absentes),
        "facteur_de_rendu": lecture.facteur_de_rendu,
        "version_de_la_regle": lecture.version_de_la_regle,
        "avec_positions": lecture.avec_positions,
        "rectangles_ramenes": lecture.rectangles_ramenes,
        "notes": list(lecture.notes),
        "texte": lecture.texte,
        "mots": [_mot_en_json(mot) for mot in lecture.mots],
    }


def ecrire_les_mots(instance: InstanceConfig, row: dict[str, str], pages: Sequence[PageLue]) -> Path:
    chemin = chemin_des_mots(instance, row)
    dossier_ouvert_a_l_ecriture(instance)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    contenu = {
        "version_du_schema": VERSION_DU_SCHEMA,
        "piece": {"doc_id": row.get("doc_id", ""), "empreinte": empreinte_de_la_piece(instance, row)},
        "pages": [
            {
                "index": page.index, "largeur": page.largeur, "hauteur": page.hauteur,
                "unite": page.unite, "rotation": page.rotation,
                "lectures": [_lecture_en_json(lecture) for lecture in page.lectures],
            }
            for page in pages
        ],
    }
    provisoire = chemin.with_name(chemin.name + ".tmp")
    try:
        provisoire.write_text(json.dumps(contenu, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        os.replace(provisoire, chemin)
    finally:
        _retirer_le_provisoire(provisoire)
    return chemin


def _retirer_le_provisoire(provisoire: Path) -> None:
    try:
        provisoire.unlink(missing_ok=True)
    except OSError:
        pass


def retirer_les_mots(instance: InstanceConfig, row: dict[str, str]) -> bool:
    chemin = chemin_des_mots(instance, row)
    if not chemin.is_file():
        return False
    chemin.unlink()
    return True


@dataclass(frozen=True)
class FichierDesMots:
    doc_id: str
    empreinte: str
    pages: tuple[PageLue, ...]


class _Illisible(ValueError):
    pass


def _entier(valeur: object, defaut: int = 0) -> int:
    nombre = nombre_fini(valeur)
    return int(nombre) if nombre is not None and nombre >= 0 else defaut


def _mot_depuis_json(index: int, brut: object) -> MotLu:
    if not isinstance(brut, dict):
        raise _Illisible("un mot n'est pas un objet")
    texte = brut.get("texte")
    valeurs = [nombre_fini(brut.get(cle)) for cle in ("x", "y", "largeur", "hauteur")]
    if not isinstance(texte, str) or not texte.strip() or any(valeur is None for valeur in valeurs):
        raise _Illisible("un mot n'a pas de texte ou de rectangle")
    x, y, largeur, hauteur = (float(valeur) for valeur in valeurs if valeur is not None)
    if min(x, y, largeur, hauteur) < 0 or x > 1 + _TOLERANCE or y > 1 + _TOLERANCE \
            or x + largeur > 1 + _TOLERANCE or y + hauteur > 1 + _TOLERANCE:
        raise _Illisible("un rectangle sort de la page")
    return MotLu(
        page_index=index, text=texte, x=x, y=y, width=largeur, height=hauteur,
        block=_entier(brut.get("bloc")), line=_entier(brut.get("ligne")), word=_entier(brut.get("rang")),
        granularity=GRANULARITE_MOT if brut.get("granularite") == GRANULARITE_MOT else GRANULARITE_LIGNE,
        confidence=nombre_fini(brut.get("confiance")),
    )


def _textes(valeur: object) -> tuple[str, ...]:
    return tuple(element for element in valeur if isinstance(element, str)) if isinstance(valeur, list) else ()


def _lecture_depuis_json(index: int, brut: object) -> LectureDePage:
    if not isinstance(brut, dict) or not isinstance(brut.get("moyen"), dict):
        raise _Illisible("une lecture n'a pas la forme attendue")
    mots = brut.get("mots")
    if not isinstance(mots, list) or not isinstance(brut.get("texte"), str) or not isinstance(brut.get("id"), str):
        raise _Illisible("une lecture n'a ni texte, ni identifiant, ni liste de mots")
    moyen = brut["moyen"]
    return LectureDePage(
        id=brut["id"], moteur=str(moyen.get("moteur", "")), version_du_moteur=str(moyen.get("version", "")),
        langues=_textes(brut.get("langues")), langues_absentes=_textes(brut.get("langues_absentes")),
        facteur_de_rendu=nombre_fini(brut.get("facteur_de_rendu")) or 0.0,
        version_de_la_regle=str(brut.get("version_de_la_regle", "")), texte=brut["texte"],
        mots=tuple(_mot_depuis_json(index, mot) for mot in mots),
        avec_positions=brut.get("avec_positions") is True,
        rectangles_ramenes=_entier(brut.get("rectangles_ramenes")), notes=_textes(brut.get("notes")),
    )


def _page_depuis_json(brut: object) -> PageLue:
    if not isinstance(brut, dict) or not isinstance(brut.get("lectures"), list):
        raise _Illisible("une page n'a pas de lectures")
    index = nombre_fini(brut.get("index"))
    largeur, hauteur = nombre_fini(brut.get("largeur")), nombre_fini(brut.get("hauteur"))
    if index is None or index < 0 or largeur is None or hauteur is None or largeur < 0 or hauteur < 0:
        raise _Illisible("une page n'a pas d'index ou de taille")
    return PageLue(
        index=int(index), largeur=largeur, hauteur=hauteur, unite=str(brut.get("unite", "")),
        rotation=_entier(brut.get("rotation")),
        lectures=tuple(_lecture_depuis_json(int(index), lecture) for lecture in brut["lectures"]),
    )


def lire_le_fichier(chemin: Path) -> tuple[FichierDesMots | None, str]:
    if not chemin.is_file():
        return None, ""
    try:
        brut = json.loads(chemin.read_text(encoding="utf-8"))
        if not isinstance(brut, dict) or brut.get("version_du_schema") != VERSION_DU_SCHEMA:
            raise _Illisible("schéma absent ou inconnu")
        piece = brut.get("piece")
        pages = brut.get("pages")
        if not isinstance(piece, dict) or not isinstance(pages, list):
            raise _Illisible("ni pièce ni pages")
        return FichierDesMots(
            doc_id=str(piece.get("doc_id", "")),
            empreinte=str(piece.get("empreinte", "")),
            pages=tuple(_page_depuis_json(page) for page in pages),
        ), ""
    except _Illisible as erreur:
        return None, f"fichier des mots illisible ({erreur})"
    except (OSError, ValueError) as erreur:
        return None, f"fichier des mots illisible ({type(erreur).__name__})"


def _en_mots_lus(page: PdfPageTextMap) -> PdfPageTextMap:
    mots = tuple(
        MotLu(
            page_index=mot.page_index, text=mot.text, x=mot.x, y=mot.y, width=mot.width, height=mot.height,
            block=mot.block, line=mot.line, word=mot.word,
        )
        for mot in page.words
    )
    return PdfPageTextMap(page.page_index, page.page_label, page.width, page.height, page.rotation, mots)


def _pages_de_la_couche_de_texte(instance: InstanceConfig, row: dict[str, str], empreinte: str) -> dict[int, PdfPageTextMap]:
    source = chemin_de_la_source(instance, row)
    if row.get("extension", "").lower() != "pdf" or not source.is_file() or not empreinte:
        return {}
    try:
        carte = extract_pdf_text_map(source, document_ref=row.get("doc_id", ""), document_hash=empreinte)
    except (RuntimeError, ValueError):
        return {}
    return {page.page_index: _en_mots_lus(page) for page in carte.pages}


def _etat(
    fichier: FichierDesMots | None, probleme: str, row: dict[str, str], empreinte: str, a_une_couche: bool
) -> tuple[str, str]:
    if row.get("ocr_engine") == "sidecar_ocr":
        return ETAT_SANS_POSITIONS, "lue par un texte joint : le texte n'a pas de positions"
    if fichier is None:
        if probleme:
            return ETAT_ABSENTE, probleme
        if a_une_couche:
            return ETAT_A_JOUR, "la carte vient de la couche de texte du PDF"
        return ETAT_ABSENTE, "aucune lecture avec positions pour cette pièce"
    if not empreinte:
        return ETAT_PERIMEE, "la pièce d'origine est introuvable : l'empreinte ne peut pas être comparée"
    if fichier.doc_id != row.get("doc_id", "") or normalize_hash(fichier.empreinte) != empreinte:
        return ETAT_PERIMEE, "l'empreinte de la carte n'est plus celle de la pièce"
    return ETAT_A_JOUR, ""


def carte_des_mots_de_la_piece(instance: InstanceConfig, row: dict[str, str]) -> CarteDesMots:
    empreinte = empreinte_de_la_piece(instance, row)
    couche = _pages_de_la_couche_de_texte(instance, row, empreinte)
    fichier, probleme = lire_le_fichier(chemin_des_mots(instance, row))
    etat, raison_de_l_etat = _etat(fichier, probleme, row, empreinte, any(page.words for page in couche.values()))

    lues = {page.index: page for page in fichier.pages} if fichier and etat == ETAT_A_JOUR else {}
    raison_sans_mots = {
        ETAT_SANS_POSITIONS: RAISON_TEXTE_JOINT, ETAT_PERIMEE: RAISON_CARTE_PERIMEE, ETAT_ABSENTE: RAISON_CARTE_ABSENTE,
    }.get(etat, RAISON_NON_LUE if fichier else RAISON_CARTE_ABSENTE)
    pages: list[PageDeCarte] = []
    for index in sorted(set(couche) | set(lues)):
        page_pdf = couche.get(index)
        if page_pdf is not None and page_pdf.words:
            pages.append(PageDeCarte(page_pdf, ORIGINE_COUCHE_DE_TEXTE, SOURCE_ENGINE_PYMUPDF, "", GRANULARITE_MOT))
            continue
        lue = lues.get(index)
        lecture = lecture_retenue(lue) if lue else None
        if lue is not None and lecture is not None and lecture.avec_positions:
            carte = PdfPageTextMap(index, str(index + 1), lue.largeur, lue.hauteur, lue.rotation, lecture.mots)
            granularite = lecture.mots[0].granularity if lecture.mots else ""
            pages.append(
                PageDeCarte(carte, ORIGINE_OCR, MOTEUR_DE_TRACE.get(lecture.moteur, lecture.moteur), lecture.id, granularite)
            )
            continue
        vide = page_pdf if page_pdf is not None else PdfPageTextMap(
            index, str(index + 1), lue.largeur if lue else 1.0, lue.hauteur if lue else 1.0, lue.rotation if lue else 0, ()
        )
        raison = RAISON_SANS_POSITIONS if lecture is not None else raison_sans_mots
        pages.append(PageDeCarte(vide, ORIGINE_AUCUNE, "", "", "", raison))
    return CarteDesMots(etat, raison_de_l_etat, tuple(pages))
