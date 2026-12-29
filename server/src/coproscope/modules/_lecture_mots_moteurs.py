from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Sequence
from typing import Any, NamedTuple

from ._lecture_mots_modele import (
    GRANULARITE_LIGNE,
    GRANULARITE_MOT,
    MOTEUR_RAPIDOCR,
    MOTEUR_TESSERACT,
    VERSION_DE_LA_REGLE,
    LectureDePage,
    MotLu,
    PageRendue,
    nombre_fini,
    pixels_vers_fractions,
    texte_des_mots,
)

_CODE_DE_LANGUE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_/-]*$")
_VERSION_DE_TESSERACT = re.compile(r"tesseract\s+v?([0-9][^\s]*)", re.IGNORECASE)


def identifiant_de_lecture(
    index: int,
    moteur: str,
    version: str,
    langues: Sequence[str],
    facteur: float,
    *,
    version_de_la_regle: str = VERSION_DE_LA_REGLE,
    reglages: Sequence[tuple[str, str]] = (),
) -> str:
    parties = [moteur, version, "+".join(langues), str(facteur), version_de_la_regle]
    if reglages:
        parties.append(json.dumps(sorted(reglages), ensure_ascii=True, separators=(",", ":")))
    matiere = "|".join(parties)
    return f"p{index + 1:03d}-{moteur}-{hashlib.sha256(matiere.encode('utf-8')).hexdigest()[:8]}"


def langues_installees(sortie: str) -> tuple[str, ...]:
    codes: list[str] = []
    for ligne in sortie.splitlines():
        code = ligne.strip()
        if _CODE_DE_LANGUE.match(code) and code not in codes:
            codes.append(code)
    return tuple(codes)


def choisir_les_langues(
    demandees: Iterable[str], installees: Sequence[str] | None
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    vues: list[str] = []
    for langue in demandees:
        code = str(langue).strip()
        if code and code not in vues:
            vues.append(code)
    if installees is None:
        return tuple(code for code in vues if _CODE_DE_LANGUE.match(code)), ()
    return (
        tuple(code for code in vues if code in installees),
        tuple(code for code in vues if code not in installees),
    )


def version_de_tesseract(sortie: str) -> str:
    trouve = _VERSION_DE_TESSERACT.search(sortie or "")
    return trouve.group(1) if trouve else "inconnue"


class _MotBrut(NamedTuple):
    text: str
    gauche: float
    haut: float
    droite: float
    bas: float
    bloc: int
    ligne: int
    rang: int
    confiance: float | None


def _mots_du_tsv(tsv: str) -> list[_MotBrut]:
    blocs: dict[tuple[int, int], int] = {}
    mots: list[_MotBrut] = []
    for ligne in tsv.splitlines():
        champs = ligne.split("\t", 11)
        if len(champs) < 12:
            continue
        try:
            niveau = int(champs[0])
            numero_bloc, numero_paragraphe, numero_ligne, numero_mot = (int(champ) for champ in champs[2:6])
            gauche, haut, largeur, hauteur = (float(champ) for champ in champs[6:10])
        except ValueError:
            continue
        texte = " ".join(champs[11].split())
        if niveau != 5 or not texte:
            continue
        confiance = nombre_fini(champs[10])
        mots.append(
            _MotBrut(
                texte,
                gauche,
                haut,
                gauche + largeur,
                haut + hauteur,
                blocs.setdefault((numero_bloc, numero_paragraphe), len(blocs)),
                numero_ligne,
                numero_mot,
                None if confiance is None or confiance < 0 else min(1.0, confiance / 100.0),
            )
        )
    return mots


def lecture_depuis_tsv(
    tsv: str,
    page: PageRendue,
    *,
    version: str,
    langues: Sequence[str],
    langues_absentes: Sequence[str] = (),
) -> LectureDePage:
    positions = page.largeur > 0 and page.hauteur > 0
    mots: list[MotLu] = []
    ramenes = 0
    for brut in _mots_du_tsv(tsv):
        x = y = largeur = hauteur = 0.0
        if positions:
            x, y, largeur, hauteur, ramene = pixels_vers_fractions(
                (brut.gauche, brut.haut, brut.droite, brut.bas), page.largeur, page.hauteur, page.facteur
            )
            ramenes += int(ramene)
        mots.append(
            MotLu(
                page_index=page.index, text=brut.text, x=x, y=y, width=largeur, height=hauteur,
                block=brut.bloc, line=brut.ligne, word=brut.rang,
                granularity=GRANULARITE_MOT, confidence=brut.confiance,
            )
        )
    notes = () if positions else ("taille de la page inconnue : texte lu, aucune position gardée",)
    return LectureDePage(
        id=identifiant_de_lecture(page.index, MOTEUR_TESSERACT, version, langues, page.facteur),
        moteur=MOTEUR_TESSERACT, version_du_moteur=version,
        langues=tuple(langues), langues_absentes=tuple(langues_absentes),
        facteur_de_rendu=page.facteur, version_de_la_regle=VERSION_DE_LA_REGLE,
        texte=texte_des_mots(mots), mots=tuple(mots) if positions else (),
        avec_positions=positions, rectangles_ramenes=ramenes, notes=notes,
    )


_Ligne = tuple[str, Any, Any]
NOTE_FORME_INCONNUE = "forme de sortie RapidOCR inconnue pour {n} élément(s) : ignoré(s)"
NOTE_SANS_CADRES = "cadres absents ou illisibles : texte lu, aucune position gardée pour cette page"


def _est_une_suite(valeur: object) -> bool:
    return isinstance(valeur, Iterable) and not isinstance(valeur, (str, bytes, dict))


def _boite_des_points(points: object) -> tuple[float, float, float, float] | None:
    if not _est_une_suite(points):
        return None
    xs: list[float] = []
    ys: list[float] = []
    for point in points:
        try:
            x, y = nombre_fini(point[0]), nombre_fini(point[1])
        except (TypeError, IndexError, KeyError):
            return None
        if x is None or y is None:
            return None
        xs.append(x)
        ys.append(y)
    if len(xs) < 2 or max(xs) <= min(xs) or max(ys) <= min(ys):
        return None
    return min(xs), min(ys), max(xs), max(ys)


def _ligne_depuis_element(element: Any) -> _Ligne | None:
    if isinstance(element, str):
        return element, None, None
    if not isinstance(element, (list, tuple)) or len(element) < 2:
        return None
    boite = _boite_des_points(element[0])
    second = element[1]
    if isinstance(second, str):
        return second, boite, nombre_fini(element[2]) if len(element) > 2 else None
    if isinstance(second, (list, tuple)) and second and isinstance(second[0], str):
        return second[0], boite, nombre_fini(second[1]) if len(second) > 1 else None
    return None


def _lignes_de_l_objet(resultat: Any) -> tuple[list[_Ligne], int]:
    textes, boites, scores = (getattr(resultat, nom, None) for nom in ("txts", "boxes", "scores"))
    if textes is None:
        return [], 0
    if not _est_une_suite(textes):
        return [], 1
    boites = list(boites) if _est_une_suite(boites) else []
    scores = list(scores) if _est_une_suite(scores) else []
    lignes: list[_Ligne] = []
    inconnues = 0
    for rang, texte in enumerate(textes):
        if not isinstance(texte, str):
            inconnues += 1
            continue
        lignes.append(
            (
                texte,
                _boite_des_points(boites[rang]) if rang < len(boites) else None,
                nombre_fini(scores[rang]) if rang < len(scores) else None,
            )
        )
    return lignes, inconnues


def lignes_depuis_rapidocr(resultat: Any) -> tuple[list[_Ligne], int]:
    if resultat is None:
        return [], 0
    if hasattr(resultat, "txts"):
        return _lignes_de_l_objet(resultat)
    valeurs = (resultat[0] if resultat else None) if isinstance(resultat, tuple) else resultat
    if valeurs is None:
        return [], 0
    if isinstance(valeurs, str):
        return [(valeurs, None, None)], 0
    if not _est_une_suite(valeurs):
        return [], 1
    lignes: list[_Ligne] = []
    inconnues = 0
    for element in valeurs:
        ligne = _ligne_depuis_element(element)
        if ligne is None:
            inconnues += 1
        else:
            lignes.append(ligne)
    return lignes, inconnues


def lecture_depuis_rapidocr(resultat: Any, page: PageRendue, *, version: str) -> LectureDePage:
    lues, inconnues = lignes_depuis_rapidocr(resultat)
    lignes = [(" ".join(texte.split()), boite, score) for texte, boite, score in lues if texte.strip()]
    positions = page.largeur > 0 and page.hauteur > 0 and all(boite is not None for _, boite, _ in lignes)
    notes: list[str] = []
    if inconnues:
        notes.append(NOTE_FORME_INCONNUE.format(n=inconnues))
    if lignes and not positions:
        notes.append(NOTE_SANS_CADRES)
    mots: list[MotLu] = []
    ramenes = 0
    for rang, (texte, boite, score) in enumerate(lignes):
        x = y = largeur = hauteur = 0.0
        if positions and boite is not None:
            x, y, largeur, hauteur, ramene = pixels_vers_fractions(boite, page.largeur, page.hauteur, page.facteur)
            ramenes += int(ramene)
        mots.append(
            MotLu(
                page_index=page.index, text=texte, x=x, y=y, width=largeur, height=hauteur,
                block=0, line=rang, word=0, granularity=GRANULARITE_LIGNE,
                confidence=None if score is None else min(1.0, max(0.0, score)),
            )
        )
    return LectureDePage(
        id=identifiant_de_lecture(page.index, MOTEUR_RAPIDOCR, version, (), page.facteur),
        moteur=MOTEUR_RAPIDOCR, version_du_moteur=version, langues=(), langues_absentes=(),
        facteur_de_rendu=page.facteur, version_de_la_regle=VERSION_DE_LA_REGLE,
        texte=texte_des_mots(mots), mots=tuple(mots) if positions else (),
        avec_positions=positions, rectangles_ramenes=ramenes, notes=tuple(notes),
    )


__all__ = [
    "NOTE_FORME_INCONNUE",
    "NOTE_SANS_CADRES",
    "choisir_les_langues",
    "identifiant_de_lecture",
    "langues_installees",
    "lecture_depuis_rapidocr",
    "lecture_depuis_tsv",
    "lignes_depuis_rapidocr",
    "version_de_tesseract",
]
