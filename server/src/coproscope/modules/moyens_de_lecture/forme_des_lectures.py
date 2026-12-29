from __future__ import annotations

import math
from collections.abc import Sequence

from .._lecture_mots_modele import UNITE_PIXELS, UNITE_POINTS, LectureDePage, PageLue
from .._lecture_mots_modele import MotLu as MotDuLotA
from .._lecture_mots_moteurs import identifiant_de_lecture
from .contrat import Lecture, MotLu

UNITES = (UNITE_POINTS, UNITE_PIXELS)
FACTEUR_INCONNU = 0.0


def facteur_de_rendu(lecture: Lecture) -> float:
    return round(lecture.resolution_dpi / 72.0, 6) if lecture.resolution_dpi else FACTEUR_INCONNU


def mot_du_lot_a(mot: MotLu, page_index: int) -> MotDuLotA:
    r = mot.rectangle
    return MotDuLotA(page_index=page_index, text=mot.texte, x=r.x, y=r.y, width=r.largeur, height=r.hauteur,
                     block=mot.bloc, line=mot.ligne, word=mot.rang, granularity=mot.granularite, confidence=mot.confiance)


def en_lecture_du_lot_a(lecture: Lecture) -> LectureDePage:
    facteur = facteur_de_rendu(lecture)
    return LectureDePage(
        id=identifiant_de_lecture(lecture.page_index, lecture.moyen, lecture.version_outil, lecture.langues, facteur,
                                  version_de_la_regle=lecture.version_regle, reglages=lecture.reglages),
        moteur=lecture.moyen,
        version_du_moteur=lecture.version_outil,
        langues=tuple(lecture.langues),
        langues_absentes=(),
        facteur_de_rendu=facteur,
        version_de_la_regle=lecture.version_regle,
        texte=lecture.texte,
        mots=tuple(mot_du_lot_a(mot, lecture.page_index) for mot in lecture.mots),
        avec_positions=bool(lecture.mots),
        rectangles_ramenes=0,
        notes=tuple(lecture.notes),
    )


def page_lue(
    index: int,
    *,
    largeur: float,
    hauteur: float,
    unite: str,
    rotation: int,
    lectures: Sequence[Lecture],
) -> PageLue:
    if unite not in UNITES:
        raise ValueError("unite de page inconnue : %r (attendu : %s)" % (unite, ", ".join(UNITES)))
    mesures = (largeur, hauteur)
    if any(not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) or v < 0 for v in mesures):
        raise ValueError("la taille d'une page est faite de deux nombres finis, positifs ou nuls")
    if not isinstance(index, int) or isinstance(index, bool) or index < 0 or not isinstance(rotation, int) or isinstance(rotation, bool):
        raise ValueError("l'index d'une page est un entier positif, sa rotation un entier")
    etrangeres = [lecture.moyen for lecture in lectures if lecture.page_index != index]
    if etrangeres:
        raise ValueError("une page ne porte que ses lectures ; d'une autre page : %s" % ", ".join(sorted(set(etrangeres))))
    return PageLue(index=index, largeur=largeur, hauteur=hauteur, unite=unite, rotation=rotation,
                   lectures=tuple(en_lecture_du_lot_a(lecture) for lecture in lectures))
