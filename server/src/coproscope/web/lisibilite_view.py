from __future__ import annotations

from typing import Any

from ..modules._verdict_de_lecture import QUELQUES_MOTS, lecture_en_attente, phrase_du_compte_a_lire
from ..modules.lisibilite import (
    ACCEPTE,
    decisions,
    demande_utilisateur,
    refus_dates,
)

RIEN_A_SIGNALER = "rien_a_signaler"
A_DECIDER = "a_decider"


def _nom(row: dict[str, str]) -> str:

    from ..core.libelle_public import libelle_public_document

    return libelle_public_document(row)


def _texte(instance, row: dict[str, str]) -> str:
    chemin = row.get("text_path")
    if not chemin:
        return ""
    fichier = instance.root("workspace") / chemin
    if not fichier.exists():
        return ""
    return fichier.read_text(encoding="utf-8", errors="ignore")


def _duree_totale(pages: int) -> str:
    from ..modules.lisibilite import SECONDES_PAR_PAGE

    minutes = round(max(pages, 1) * SECONDES_PAR_PAGE / 60)
    if minutes < 1:
        return "moins d'une minute"
    return f"environ {minutes} minute{'s' if minutes > 1 else ''}"


def _ocr_possible(row: dict[str, str]) -> bool:
    from ..modules.docai import IMAGE_EXTENSIONS

    lue_une_fois = (row.get("status_ocr") or "") not in ("", "PENDING")
    return lue_une_fois and (row.get("extension") or "").lower() in set(IMAGE_EXTENSIONS) | {"pdf"}


def build_lisibilite_view(instance) -> dict[str, Any]:
    from ..core.common import read_csv

    try:
        _, rows = read_csv(instance.register("documents"))
    except Exception:
        rows = []

    deja = decisions(instance)
    refus = refus_dates(instance)
    from .libelles_diffusion import SANS_MOTEUR, SANS_MOTEUR_PAGE, explication_quelques_mots
    from .lisibilite_route import moteur_de_lecture_present

    moteur = moteur_de_lecture_present()
    quelques_mots = 0
    attente: list[dict[str, Any]] = []
    en_cours: list[dict[str, Any]] = []
    refuses = 0
    reconnus = 0
    pages_totales = 0

    for row in rows:
        doc_id = row.get("doc_id") or ""
        if row.get("status_ocr") == "OCR_DONE":
            reconnus += 1
            continue
        pages = int(row.get("page_count") or 0)
        if doc_id in refus:
            refuses += 1
            continue
        lecture = lecture_en_attente(row, refus)
        if not lecture:
            continue
        quelques_mots += lecture == QUELQUES_MOTS
        brut = _texte(instance, row)
        reponse = deja.get(doc_id)
        if reponse == ACCEPTE:
            en_cours.append({"doc_id": doc_id, "nom": _nom(row), "pages": pages})
            continue
        message = demande_utilisateur(_nom(row), pages, brut)
        message["doc_id"] = doc_id
        message["signal"] = "? Lu en partie" if lecture == QUELQUES_MOTS else "? Pas encore lu"
        if lecture == QUELQUES_MOTS:
            message.update(titre=f"« {_nom(row)} » est lu en partie", constat=explication_quelques_mots(row))
        message["ocr_possible"] = _ocr_possible(row) and moteur
        message["sans_moteur"] = SANS_MOTEUR if _ocr_possible(row) and not moteur else ""
        message["type"] = row.get("document_type") or ""
        attente.append(message)
        pages_totales += pages

    attente.sort(key=lambda m: (-int(m["pages"] or 0), str(m["titre"])))
    pas_encore_lus = len(attente) + len(en_cours)
    return {
        "etat": A_DECIDER if (attente or en_cours) else RIEN_A_SIGNALER,
        "documents": attente,
        "nombre": len(attente),
        "pages_totales": pages_totales,
        "duree_totale": _duree_totale(pages_totales),
        "refuses": refuses,
        "deja_reconnus": reconnus,
        "en_cours": en_cours,
        "moteur": moteur,
        "sans_moteur": "" if moteur else SANS_MOTEUR_PAGE,
        "pas_encore_lus": pas_encore_lus,
        "quelques_mots": quelques_mots,
        "resume": phrase_du_compte_a_lire(pas_encore_lus - quelques_mots, quelques_mots)
        or "Tous les documents ont été lus.",
        "pourquoi_ca_compte": (
            "Un document que CoproScope ne peut pas lire n'apparaît dans aucun "
            "contrôle : ni dans les résolutions d'assemblée, ni dans le "
            "rapprochement des dépenses. Il est présent dans le coffre, mais "
            "invisible pour les vérifications."
        ),
    }
