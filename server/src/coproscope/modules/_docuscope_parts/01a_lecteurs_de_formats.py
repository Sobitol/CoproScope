# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path


def _extract_pdf_with_pymupdf(path: Path) -> tuple[list[str], str]:
    try:
        import fitz
    except ImportError as exc:
        raise RuntimeError("Module PyMuPDF/fitz indisponible.") from exc

    document = fitz.open(str(path))
    try:
        pages = [document.load_page(index).get_text("text").strip() for index in range(document.page_count)]
        return pages, str(document.page_count)
    finally:
        document.close()


def _extract_pdf_with_pypdf(path: Path) -> tuple[list[str], str]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("Module pypdf indisponible.") from exc

    reader = PdfReader(str(path))
    pages: list[str] = []
    for index, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception as exc:
            text = f"[ERREUR_EXTRACTION_PAGE_{index}: {exc}]"
        pages.append(text.strip())
    return pages, str(len(reader.pages))


def _extract_pdf(path: Path) -> tuple[list[str], str, str]:
    try:
        pages, page_count = _extract_pdf_with_pymupdf(path)
        return pages, page_count, "L1_NATIVE_TEXT_PYMUPDF"
    except Exception:
        pages, page_count = _extract_pdf_with_pypdf(path)
        return pages, page_count, "L1_NATIVE_TEXT_PYPDF"


def _extract_plain_text(path: Path) -> tuple[list[str], str, str]:
    text, note = decode_source(path)
    return [text], "1", note


class _VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.skip_depth = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag.lower() in {"script", "style", "noscript"}:
            self.skip_depth += 1
        if tag.lower() in {"p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript"} and self.skip_depth:
            self.skip_depth -= 1
        if tag.lower() in {"p", "div", "li", "tr", "h1", "h2", "h3", "h4"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip_depth:
            self.parts.append(data)

    def text(self) -> str:
        return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", "".join(self.parts))).strip()


def _extract_html(path: Path) -> tuple[list[str], str, str]:
    raw, note = decode_source(path)
    parser = _VisibleTextParser()
    parser.feed(raw)
    return [parser.text()], "1", note


def _extract_docx(path: Path) -> tuple[list[str], str]:
    try:
        from docx import Document
    except ImportError as exc:
        raise RuntimeError("Module python-docx indisponible.") from exc

    document = Document(str(path))
    lines = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]
    for table in document.tables:
        for row in table.rows:
            values = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if values:
                lines.append(" | ".join(values))
    return ["\n".join(lines)], "1"


def _extract_xlsx(path: Path) -> tuple[list[str], str]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError("Module openpyxl indisponible.") from exc

    workbook = load_workbook(str(path), read_only=True, data_only=True)
    try:
        pages: list[str] = []
        for worksheet in workbook.worksheets:
            lines = [f"===== FEUILLE {worksheet.title} ====="]
            for row in worksheet.iter_rows(values_only=True):
                values = [str(value).strip() if value is not None else "" for value in row]
                if any(values):
                    lines.append(" | ".join(values).rstrip())
            pages.append("\n".join(lines))
    finally:
        workbook.close()
    return pages, str(len(pages))
