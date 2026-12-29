from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from ...core.classement_etabli import classement_est_etabli
from ...modules._marqueur_page import MARQUEUR_RE
from ._mots import contient_la_suite, porte_un_mot
from ._registre_en_lecture import Connu

TYPES_QUI_DEFINISSENT = ("Reglement_Copropriete", "EDD")
MOTIF_TYPE = "type_qui_ne_definit_pas"
MOTIF_CLASSEMENT = "classement_non_affirme"
MOTIF_TITRE = "titre_qui_ne_definit_pas"
INTITULES_QUI_DEFINISSENT = (("reglement", "de", "copropriete"), ("etat", "descriptif", "de", "division"))
MOTS_DE_MODIFICATION = ("modificatif", "modificative", "modificatifs", "modificatives", "modification", "modifications",
                        "avenant", "additif", "rectificatif", "rectificative")
LIGNES_DE_TITRE = 12
_EMPREINTE = re.compile(r"[0-9a-f]{64}")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_INTERDIT = re.compile(r"[^A-Za-z0-9._-]")


@dataclass(frozen=True)
class Piece:
    doc_id: str
    empreinte: str
    nature: str
    date_piece: str | None
    modificatif: bool
    source_id: str
    creer_source: bool
    prefixe_de_cle: str
    motif_modificatif: str | None = None


def identifiant(doc_id: str) -> str:
    return _INTERDIT.sub("-", doc_id)[:40] or "piece"


def _date_complete(valeur: str) -> str | None:
    valeur = (valeur or "").strip()
    if not _DATE.fullmatch(valeur):
        return None
    try:
        date.fromisoformat(valeur)
    except ValueError:
        return None
    return valeur


def _premieres_lignes(texte: str) -> list[str]:
    lignes = [ligne.strip() for ligne in (texte or "").splitlines()]
    return [ligne for ligne in lignes if ligne and not MARQUEUR_RE.search(ligne)][:LIGNES_DE_TITRE]


def _le_titre_ne_definit_pas(texte: str) -> bool:
    lignes = _premieres_lignes(texte)
    if any(porte_un_mot(ligne, MOTS_DE_MODIFICATION) for ligne in lignes):
        return True
    return not any(contient_la_suite(ligne, suite) for ligne in lignes for suite in INTITULES_QUI_DEFINISSENT)


def motif_de_modificatif(ligne: dict | None, texte: str) -> str | None:
    ligne = ligne or {}
    if ligne.get("document_type") not in TYPES_QUI_DEFINISSENT:
        return MOTIF_TYPE
    if not classement_est_etabli(ligne.get("classification_status")):
        return MOTIF_CLASSEMENT
    if _le_titre_ne_definit_pas(texte):
        return MOTIF_TITRE
    return None


def est_un_modificatif(ligne: dict | None, texte: str) -> bool:
    return motif_de_modificatif(ligne, texte) is not None


def lire_la_piece(ligne: dict, texte: str, connu: Connu) -> Piece | None:
    empreinte = (ligne.get("sha256") or "").strip().lower()
    if not _EMPREINTE.fullmatch(empreinte):
        return None
    doc_id = ligne.get("doc_id") or ""
    source_connue = connu.source_id
    motif = motif_de_modificatif(ligne, texte)
    return Piece(
        doc_id=doc_id,
        empreinte=empreinte,
        nature="reglement_edd" if ligne.get("document_type") in TYPES_QUI_DEFINISSENT else "autre",
        date_piece=_date_complete(ligne.get("suspected_date") or ""),
        modificatif=motif is not None,
        source_id=source_connue or "S-" + identifiant(doc_id),
        creer_source=source_connue is None,
        prefixe_de_cle="K-" + identifiant(doc_id),
        motif_modificatif=motif,
    )
