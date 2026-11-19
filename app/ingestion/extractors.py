"""Format-specific, read-only text extractors."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pymupdf as fitz
from docx import Document
from openpyxl import load_workbook
from pptx import Presentation


@dataclass
class ExtractionResult:
    text: str
    status: str
    warnings: list[str] = field(default_factory=list)


def _pdf(path: Path) -> ExtractionResult:
    parts: list[str] = []
    with fitz.open(path) as document:
        for index, page in enumerate(document, start=1):
            page_text = page.get_text("text").strip()
            if page_text:
                parts.append(f"Página {index}\n{page_text}")
    text = "\n\n".join(parts).strip()
    if not text:
        return ExtractionResult(
            "", "ocr_required", ["Nenhum texto foi extraído; o PDF pode ser escaneado e requer OCR."]
        )
    return ExtractionResult(text, "completed")


def _docx(path: Path) -> ExtractionResult:
    document = Document(path)
    sections: list[str] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if text:
            style = paragraph.style.name if paragraph.style else ""
            prefix = f"# {text}" if style.casefold().startswith("heading") or style.casefold().startswith("title") else text
            sections.append(prefix)
    for table_index, table in enumerate(document.tables, start=1):
        rows = [" | ".join(cell.text.strip() for cell in row.cells) for row in table.rows]
        if rows:
            sections.append(f"Tabela {table_index}\n" + "\n".join(rows))
    text = "\n\n".join(sections).strip()
    return ExtractionResult(text, "completed" if text else "no_text")


def _pptx(path: Path) -> ExtractionResult:
    presentation = Presentation(path)
    slides: list[str] = []
    for index, slide in enumerate(presentation.slides, start=1):
        title = slide.shapes.title.text.strip() if slide.shapes.title else ""
        blocks = [f"Slide {index}" + (f": {title}" if title else "")]
        for shape in slide.shapes:
            if shape.has_text_frame and shape is not slide.shapes.title:
                text = shape.text.strip()
                if text:
                    blocks.append(text)
            if shape.has_table:
                blocks.extend(
                    " | ".join(cell.text.strip() for cell in row.cells)
                    for row in shape.table.rows
                )
        slides.append("\n".join(blocks))
    text = "\n\n".join(slides).strip()
    return ExtractionResult(text, "completed" if text else "no_text")


def _xlsx(path: Path) -> ExtractionResult:
    workbook = load_workbook(path, read_only=True, data_only=True)
    sheets: list[str] = []
    try:
        for sheet in workbook.worksheets:
            rows = []
            for row in sheet.iter_rows(values_only=True):
                values = [str(value).strip() for value in row if value is not None and str(value).strip()]
                if values:
                    rows.append(" | ".join(values))
            if rows:
                sheets.append(f"Planilha: {sheet.title}\n" + "\n".join(rows))
    finally:
        workbook.close()
    text = "\n\n".join(sheets).strip()
    return ExtractionResult(text, "completed" if text else "no_text")


def _txt(path: Path) -> ExtractionResult:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = raw.decode("cp1252")
        except UnicodeDecodeError as exc:
            raise ValueError("Codificação de texto não suportada; use UTF-8 ou Windows-1252.") from exc
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    return ExtractionResult(normalized, "completed" if normalized else "no_text")


EXTRACTORS = {
    ".pdf": _pdf,
    ".docx": _docx,
    ".pptx": _pptx,
    ".xlsx": _xlsx,
    ".txt": _txt,
}


def extract_document(path: str | Path) -> ExtractionResult:
    """Extract text from a supported document without executing its contents."""
    file_path = Path(path)
    extractor = EXTRACTORS.get(file_path.suffix.casefold())
    if extractor is None:
        raise ValueError(f"Formato não suportado: {file_path.suffix or '(sem extensão)'}")
    return extractor(file_path)
