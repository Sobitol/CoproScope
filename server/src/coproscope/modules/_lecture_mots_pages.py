from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from ._lecture_mots_modele import (
    FACTEUR_DE_RENDU,
    IMAGE_EXTENSIONS,
    UNITE_PIXELS,
    UNITE_POINTS,
    LectureDeDocument,
    LectureDePage,
    PageLue,
    PageRendue,
)


def _page_de_l_image(source: Path) -> PageRendue:
    largeur = hauteur = 0.0
    try:
        import fitz

        pixmap = fitz.Pixmap(str(source))
        largeur, hauteur = float(pixmap.width), float(pixmap.height)
    except (ImportError, RuntimeError, ValueError, OSError):
        pass
    return PageRendue(0, source, largeur, hauteur, UNITE_PIXELS, 0, 1.0)


def _pages_du_pdf(source: Path, dossier: Path, doc_id: str, max_pages: int) -> list[PageRendue]:
    try:
        import fitz
    except ImportError:
        return []
    dossier.mkdir(parents=True, exist_ok=True)
    pages: list[PageRendue] = []
    document = fitz.open(str(source))
    try:
        for index in range(min(document.page_count, max_pages)):
            page = document.load_page(index)
            pixmap = page.get_pixmap(matrix=fitz.Matrix(FACTEUR_DE_RENDU, FACTEUR_DE_RENDU), alpha=False)
            sortie = dossier / f"{doc_id}.p{index + 1:03d}.png"
            pixmap.save(str(sortie))
            pages.append(
                PageRendue(
                    index, sortie, float(page.rect.width), float(page.rect.height),
                    UNITE_POINTS, int(getattr(page, "rotation", 0) or 0), float(FACTEUR_DE_RENDU),
                )
            )
    finally:
        document.close()
    return pages


def rendre_les_pages(source: Path, extension: str, dossier: Path, doc_id: str, max_pages: int) -> list[PageRendue]:
    extension = extension.lower()
    if extension in IMAGE_EXTENSIONS:
        return [_page_de_l_image(source)]
    if extension == "pdf":
        return _pages_du_pdf(source, dossier, doc_id, max_pages)
    return []


def lire_le_document(
    pages: Sequence[PageRendue],
    lecteur: Callable[[PageRendue], LectureDePage | None],
    *,
    moteur: str,
) -> LectureDeDocument:
    lues: list[PageLue] = []
    non_lues: list[int] = []
    notes: list[str] = []
    for page in pages:
        lecture = lecteur(page)
        if lecture is None:
            non_lues.append(page.index + 1)
            continue
        lues.append(PageLue(page.index, page.largeur, page.hauteur, page.unite, page.rotation, (lecture,)))
        notes.extend(f"DocAI OCR: {note}" for note in lecture.notes if f"DocAI OCR: {note}" not in notes)
    if non_lues:
        notes.insert(0, f"DocAI OCR: {moteur} n'a pas lu la ou les pages {', '.join(str(n) for n in non_lues)}.")
    return LectureDeDocument(moteur=moteur, pages=tuple(lues), notes=tuple(notes), a_tourne=bool(lues) or not non_lues)
