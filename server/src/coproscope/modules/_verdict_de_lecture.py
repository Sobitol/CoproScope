# -*- coding: utf-8 -*-

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Mapping

from ..core._privacy_couverture import CHAMP, INDETERMINEE, RIEN_LU
from ..core.common import DEFAULT_DOCUMENT_FIELDS, read_csv
from ..core.privacy import (
    ACCESS_RANK,
    PAS_ENCORE_LU,
    POLICY_FIELDS,
    build_access_policy,
    ensure_policy_fields,
    exposure_risk_for,
    normalize_college,
    porte_une_decision_humaine,
)
from ._marqueur_page import porte_du_contenu
from .lisibilite import SEUIL_CAR_PAR_PAGE

OCR_REQUIS = "OCR_REQUIRED"
OCR_FAIT = "OCR_DONE"

FENETRE_DU_VERDICT = 6000

DECIDE = "DECIDE"
A_ARBITRER = "A_ARBITRER"

AUCUN_TEXTE = "pas encore lu"
QUELQUES_MOTS = "lu en partie"

CHAMP_REFUS = "lecture_refusee_le"


def _entier(valeur: object) -> int:
    try:
        return int(str(valeur or "0").strip() or 0)
    except ValueError:
        return 0


def _mince_pour_ses_pages(row: Mapping[str, str]) -> bool:
    if (row.get("extension") or "").lower() != "pdf":
        return False
    pages = _entier(row.get("page_count"))
    return pages >= 2 and _entier(row.get("text_char_count")) / pages < SEUIL_CAR_PAR_PAGE


def rien_lu(texte_lu: str, row: Mapping[str, str]) -> bool:
    statut = row.get("status_ocr", "")
    if statut == OCR_REQUIS or not porte_du_contenu(texte_lu):
        return True
    return statut != OCR_FAIT and _mince_pour_ses_pages(row)


def couverture_de_la_lecture(couverture: str, texte_lu: str, row: Mapping[str, str]) -> str:
    if rien_lu(texte_lu, row):
        return RIEN_LU
    return INDETERMINEE if couverture in ("", RIEN_LU) else couverture


def _date_lisible(horodatage: str) -> str:
    morceaux = (horodatage or "")[:10].split("-")
    return "/".join(reversed(morceaux)) if len(morceaux) == 3 else horodatage


def _plus_rien_a_tenter(row: Mapping[str, str]) -> bool:
    from .docai import IMAGE_EXTENSIONS

    statut = row.get("status_ocr", "")
    if statut == OCR_FAIT:
        return True
    if (row.get("ocr_engine") or "") not in ("", "unavailable"):
        return True
    formats_de_l_ocr = set(IMAGE_EXTENSIONS) | {"pdf"}
    return statut not in ("", "PENDING") and (row.get("extension") or "").lower() not in formats_de_l_ocr


def etat_de_lecture(row: Mapping[str, str], refus: Mapping[str, str] | None = None) -> tuple[str, str]:
    statut = row.get("privacy_review_status") or ""
    if porte_une_decision_humaine(row):
        return (A_ARBITRER if statut == A_ARBITRER else DECIDE), ""
    if statut != PAS_ENCORE_LU:
        return statut, ""
    date_du_refus = (refus or {}).get(row.get("doc_id", "")) or row.get(CHAMP_REFUS, "")
    if date_du_refus:
        return A_ARBITRER, "lecture refusée le " + _date_lisible(date_du_refus)
    if _plus_rien_a_tenter(row):
        return A_ARBITRER, "aucun texte trouvé"
    if exposure_risk_for(dict(row))[0] in ("P0", "P1"):
        return A_ARBITRER, ""
    return PAS_ENCORE_LU, ""


def signal_de_lecture(row: Mapping[str, str], refus: Mapping[str, str] | None = None) -> str:
    if porte_une_decision_humaine(row) or row.get(CHAMP) != RIEN_LU:
        return ""
    date_du_refus = (refus or {}).get(row.get("doc_id", "")) or row.get(CHAMP_REFUS, "")
    if date_du_refus:
        return "lecture refusée le " + _date_lisible(date_du_refus)
    if _plus_rien_a_tenter(row):
        return "aucun texte trouvé"
    return QUELQUES_MOTS if _entier(row.get("text_char_count")) > 0 else AUCUN_TEXTE


def lecture_en_attente(row: Mapping[str, str], refus: Mapping[str, str] | None = None) -> str:
    signal = signal_de_lecture(row, refus)
    return signal if signal in (AUCUN_TEXTE, QUELQUES_MOTS) else ""


def _s(n: int, singulier: str, pluriel: str) -> str:
    return singulier if n == 1 else pluriel


def phrase_du_compte_a_lire(aucun_texte: int, quelques_mots: int) -> str:
    total = aucun_texte + quelques_mots
    if not total:
        return ""
    parts = ([f"{aucun_texte} pas encore {_s(aucun_texte, 'lue', 'lues')}"] if aucun_texte else []) + (
        [f"{quelques_mots} {_s(quelques_mots, 'lue', 'lues')} en partie"] if quelques_mots else [])
    return f"{total} {_s(total, 'pièce', 'pièces')} à lire : " + ", ".join(parts)


def pieces_a_lire(points: Iterable[tuple[Mapping[str, str], Mapping[str, str], str]],
                  documents: Iterable[Mapping[str, str]], refus: Mapping[str, str] | None = None) -> tuple[int, int]:
    hors_de_la_file = comptes_de_diffusion(documents, refus)["pas_encore_lus"]
    return hors_de_la_file, sum(1 for _ligne, piece, _etat in points if lecture_en_attente(piece, refus))


def phrase_des_pieces_a_lire(hors_de_la_file: int, dans_la_file: int) -> str:
    phrases = []
    if hors_de_la_file:
        n = hors_de_la_file
        pieces = _s(n, "pièce pas encore lue", "pièces pas encore lues")
        comptee = _s(n, "n'est pas comptée", "ne sont pas comptées")
        phrases.append(f"{n} {pieces} {comptee} ici : CoproScope doit d'abord {_s(n, 'la', 'les')} lire.")
    if dans_la_file:
        m = dans_la_file
        autres = _s(m, "autre pièce", "autres pièces") if hors_de_la_file else _s(m, "pièce", "pièces")
        phrases.append(f"{m} {autres} à lire {_s(m, 'est', 'sont')} dans la file, pour {_s(m, 'son', 'leur')} alerte.")
    return " ".join(phrases)


def est_un_point_a_traiter(piece: Mapping[str, str], etat: str) -> bool:
    return (piece.get("remediation_priority") in {"P0", "P1", "P2"} or bool(piece.get("review_required"))
            or piece.get("privacy_review_status") in {"A_ARBITRER", "BLOQUE"} or etat == A_ARBITRER)


def points_a_traiter(lignes_du_controle: Iterable[Mapping[str, str]], documents: Iterable[Mapping[str, str]],
                     refus: Mapping[str, str] | None = None) -> list[tuple[Mapping[str, str], dict[str, str], str]]:
    par_piece = {row.get("doc_id", ""): row for row in documents}
    points = []
    for ligne in lignes_du_controle:
        piece = {**ligne, **par_piece.get(ligne.get("doc_id", ""), {})}
        etat = etat_de_lecture(piece, refus)[0]
        if est_un_point_a_traiter(piece, etat):
            points.append((ligne, piece, etat))
    return points


def comptes_de_diffusion(rows: Iterable[Mapping[str, str]], refus: Mapping[str, str] | None = None) -> dict[str, int]:
    total = pas_encore_lus = a_arbitrer = 0
    for row in rows:
        total += 1
        etat, _ = etat_de_lecture(row, refus)
        pas_encore_lus += etat == PAS_ENCORE_LU
        a_arbitrer += etat == A_ARBITRER
    return {"pas_encore_lus": pas_encore_lus, "a_arbitrer": a_arbitrer,
            "autres": total - pas_encore_lus - a_arbitrer, "total": total}


def texte_extrait_lu(instance, row: dict[str, str]) -> str:
    relatif = row.get("text_path", "")
    chemin = instance.root("workspace") / relatif
    if not relatif or not chemin.is_file():
        return ""
    return chemin.read_text(encoding="utf-8", errors="ignore")[:FENETRE_DU_VERDICT]


def _rang(verdict: dict[str, str]) -> int:
    return ACCESS_RANK[normalize_college(verdict.get("raw_max_college"), default="C2_Coproprietaires")]


def verdict_sans_lecture(row: dict[str, str], precedente: dict[str, str], instance) -> None:
    if precedente.get(CHAMP):
        row[CHAMP] = precedente[CHAMP]
    elif not precedente.get("privacy_review_status"):
        row[CHAMP] = RIEN_LU
    frais = build_access_policy(row, "", instance)
    if not precedente.get("privacy_review_status") or _rang(frais) > _rang(precedente):
        row.update(frais)
        return
    for champ, valeur in precedente.items():
        if champ in POLICY_FIELDS or champ not in DEFAULT_DOCUMENT_FIELDS:
            row[champ] = valeur


def cle_de_chemin(chemin: str) -> str:
    return chemin.replace("\\", "/").lower()


def lectures_par_chemin(chemin: Path) -> dict[tuple[str, str], dict[str, str]]:
    _, lignes = read_csv(chemin)
    return {(cle_de_chemin(ligne.get("original_path", "")), ligne.get("sha256", "")): ligne
            for ligne in lignes if ligne.get("sha256")}


def champs_du_registre(chemin: Path) -> list[str]:
    existants, _ = read_csv(chemin)
    champs = ensure_policy_fields(list(DEFAULT_DOCUMENT_FIELDS))
    return champs + [champ for champ in existants if champ not in champs]
