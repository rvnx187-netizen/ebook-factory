from pathlib import Path

import pymupdf as fitz
from docx import Document
from openpyxl import Workbook
from pptx import Presentation
from pptx.util import Inches
from reportlab.pdfgen import canvas

from app.ingestion.extractors import extract_document


def test_extracts_supported_formats(tmp_path: Path):
    text_file = tmp_path / "notes.txt"
    text_file.write_text("Conteúdo fictício de banco de dados.", encoding="utf-8")

    docx_path = tmp_path / "sample.docx"
    doc = Document()
    doc.add_heading("Título de demonstração", level=1)
    doc.add_paragraph("Texto de teste autorizado.")
    doc.save(docx_path)

    pptx_path = tmp_path / "sample.pptx"
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    slide.shapes.title.text = "Slide fictício"
    slide.placeholders[1].text = "Conteúdo de demonstração"
    deck.save(pptx_path)

    xlsx_path = tmp_path / "sample.xlsx"
    workbook = Workbook()
    workbook.active.title = "Dados"
    workbook.active.append(["Nome", "Valor"])
    workbook.active.append(["Item fictício", 42])
    workbook.save(xlsx_path)

    pdf_path = tmp_path / "sample.pdf"
    pdf = canvas.Canvas(str(pdf_path))
    pdf.drawString(72, 760, "Texto de PDF de demonstração")
    pdf.save()

    assert "banco de dados" in extract_document(text_file).text
    assert "# Título de demonstração" in extract_document(docx_path).text
    assert "Slide fictício" in extract_document(pptx_path).text
    assert "Item fictício" in extract_document(xlsx_path).text
    assert "PDF de demonstração" in extract_document(pdf_path).text


def test_scanned_pdf_is_reported_as_ocr_required(tmp_path: Path):
    pdf_path = tmp_path / "scanned.pdf"
    document = fitz.open()
    document.new_page()
    document.save(pdf_path)
    document.close()

    result = extract_document(pdf_path)
    assert result.status == "ocr_required"
    assert "OCR" in result.warnings[0]


def test_invalid_pdf_raises_instead_of_faking_extraction(tmp_path: Path):
    invalid = tmp_path / "invalid.pdf"
    invalid.write_bytes(b"not a PDF")
    try:
        extract_document(invalid)
    except Exception:
        pass
    else:
        raise AssertionError("PDF inválido não deve ser tratado como texto extraído.")
