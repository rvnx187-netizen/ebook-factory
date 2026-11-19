"""Readable ReportLab PDF layouts with two visual themes."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from app.models import EditorialProject, Source
from app.editorial.validation import has_substantive_content
from app.security import safe_output_name

THEMES = {
    "midnight": {
        "primary": colors.HexColor("#5B8CFF"), "dark": colors.HexColor("#16213B"),
        "cover": colors.HexColor("#101827"), "accent": colors.HexColor("#B7C7E8"),
    },
    "sage": {
        "primary": colors.HexColor("#397A68"), "dark": colors.HexColor("#18362F"),
        "cover": colors.HexColor("#142822"), "accent": colors.HexColor("#C4DED2"),
    },
}


class NumberedCanvas:
    """Canvas mixin preserving page states for final page numbering."""

    def __new__(cls, *args, **kwargs):
        from reportlab.pdfgen.canvas import Canvas

        class _Canvas(Canvas):
            def __init__(self, *canvas_args, **canvas_kwargs):
                super().__init__(*canvas_args, **canvas_kwargs)
                self._saved_page_states = []

            def showPage(self):
                self._saved_page_states.append(dict(self.__dict__))
                self._startPage()

            def save(self):
                page_count = len(self._saved_page_states)
                for state in self._saved_page_states:
                    self.__dict__.update(state)
                    if self._pageNumber > 1:
                        self.saveState()
                        self.setFont("Helvetica", 8)
                        self.setFillColor(colors.HexColor("#667085"))
                        self.drawString(22 * mm, 13 * mm, "EBOOK FACTORY")
                        self.drawRightString(188 * mm, 13 * mm, f"{self._pageNumber} / {page_count}")
                        self.restoreState()
                    super().showPage()
                super().save()

        return _Canvas(*args, **kwargs)


def generate_pdf(
    project: EditorialProject,
    sources: dict[int, Source],
    output_dir: str | Path,
    template: str = "midnight",
) -> Path:
    if template not in THEMES:
        raise ValueError("Modelo visual inválido.")
    if not project.chapters or any(
        not has_substantive_content(chapter.content, chapter.title, chapter.sections or [])
        for chapter in project.chapters
    ):
        raise ValueError("PDF não gerado: todos os capítulos precisam possuir conteúdo.")
    destination = Path(output_dir).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    output = destination / f"{safe_output_name(project.title)}-{datetime.now():%Y%m%d-%H%M%S}.pdf"
    palette = THEMES[template]
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="CoverTitle", parent=styles["Title"], fontName="Helvetica-Bold",
        fontSize=30, leading=37, textColor=colors.white, alignment=TA_LEFT, spaceAfter=12,
    ))
    styles.add(ParagraphStyle(
        name="Chapter", parent=styles["Heading1"], fontName="Helvetica-Bold",
        fontSize=22, leading=28, textColor=palette["dark"], spaceBefore=8, spaceAfter=14,
    ))
    styles.add(ParagraphStyle(
        name="Section", parent=styles["Heading2"], fontSize=14, leading=19,
        textColor=palette["primary"], spaceBefore=12, spaceAfter=6,
    ))
    styles.add(ParagraphStyle(
        name="BodyBook", parent=styles["BodyText"], fontSize=10.5, leading=16,
        alignment=TA_LEFT, spaceAfter=8,
    ))
    styles.add(ParagraphStyle(
        name="SmallBook", parent=styles["BodyText"], fontSize=9, leading=13,
        textColor=colors.HexColor("#475467"), spaceAfter=5,
    ))
    styles.add(ParagraphStyle(
        name="CodeBook", parent=styles["Code"], fontName="Courier", fontSize=8,
        leading=11, backColor=colors.HexColor("#F0F2F5"), borderColor=colors.HexColor("#D4D9E1"),
        borderWidth=0.5, borderPadding=7, spaceBefore=4, spaceAfter=9,
    ))
    styles.add(ParagraphStyle(
        name="TableHeaderBook", parent=styles["SmallBook"], fontName="Helvetica-Bold",
        textColor=colors.white,
    ))
    doc = SimpleDocTemplate(
        str(output), pagesize=A4, rightMargin=23 * mm, leftMargin=23 * mm,
        topMargin=23 * mm, bottomMargin=23 * mm,
        title=project.title, author="EBOOK FACTORY",
    )
    story = []
    cover = Table(
        [[Paragraph(escape(project.title), styles["CoverTitle"])],
         [Paragraph(escape(project.main_topic), styles["BodyBook"])],
         [Spacer(1, 50 * mm)],
         [Paragraph(f"Guia para {escape(project.audience)}", styles["BodyBook"])],
         [Paragraph("EBOOK FACTORY · Rascunho editorial para revisão humana", styles["SmallBook"])]],
        colWidths=[155 * mm], rowHeights=[45 * mm, 18 * mm, 44 * mm, 18 * mm, 15 * mm],
    )
    cover.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), palette["cover"]),
        ("TEXTCOLOR", (0, 1), (-1, -1), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 18 * mm),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12 * mm),
        ("TOPPADDING", (0, 0), (-1, -1), 6 * mm),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6 * mm),
    ]))
    story.extend([Spacer(1, 12 * mm), cover, PageBreak()])
    story.extend([
        Paragraph("Créditos e orientação de uso", styles["Chapter"]),
        Paragraph("Rascunho produzido localmente a partir do briefing editorial. Revise fatos, referências, "
                  "direitos de uso e adequação antes de publicar ou comercializar.", styles["BodyBook"]),
        Paragraph(f"Público-alvo: {escape(project.audience)}", styles["BodyBook"]),
        Paragraph(f"Objetivo de aprendizagem: {escape(project.learning_objective)}", styles["BodyBook"]),
        Paragraph(f"Modelo visual: {escape(template)} · Conteúdo sujeito a revisão humana.", styles["SmallBook"]),
        PageBreak(),
        Paragraph("Sumário", styles["Chapter"]),
    ])
    for chapter in project.chapters:
        story.append(Paragraph(f"{chapter.position}. {escape(chapter.title)}", styles["BodyBook"]))
    story.append(PageBreak())
    story.extend([
        Paragraph("Introdução", styles["Chapter"]),
        Paragraph(
            f"Este ebook foi planejado para {escape(project.audience)}. Ao final, o leitor deverá "
            f"ser capaz de {escape(project.learning_objective)}. Use os capítulos em sequência e adapte "
            "os exemplos ao contexto real.", styles["BodyBook"],
        ),
    ])
    for chapter in project.chapters:
        story.extend([PageBreak(), Paragraph(f"Capítulo {chapter.position}", styles["SmallBook"]),
                      Paragraph(escape(chapter.title), styles["Chapter"])])
        content_sections = chapter.content.split("\n\n")
        for paragraph_text in content_sections:
            if not paragraph_text.strip():
                continue
            story.append(Paragraph(escape(paragraph_text.strip()).replace("\n", "<br/>"), styles["BodyBook"]))
        for example in chapter.examples:
            story.extend([Paragraph("Exemplo", styles["Section"]), Paragraph(escape(example), styles["BodyBook"])])
        for code in chapter.code_examples:
            story.extend([
                Paragraph("Exemplo de código", styles["Section"]),
                Paragraph(escape(code).replace("\n", "<br/>"), styles["CodeBook"]),
            ])
        for table_data in chapter.tables:
            title = str(table_data.get("title", "Tabela"))
            rows = table_data.get("rows", [])
            if not isinstance(rows, list) or not rows:
                continue
            clean_rows = []
            for row_index, row in enumerate(rows):
                if isinstance(row, list) and row:
                    row_style = styles["TableHeaderBook"] if row_index == 0 else styles["SmallBook"]
                    clean_rows.append([Paragraph(escape(str(value)), row_style) for value in row])
            if not clean_rows:
                continue
            column_count = max(len(row) for row in clean_rows)
            normalized_rows = [row + [Paragraph("", styles["SmallBook"])] * (column_count - len(row)) for row in clean_rows]
            table = Table(normalized_rows, colWidths=[154 * mm / column_count] * column_count, repeatRows=1)
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), palette["dark"]),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D4D9E1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]))
            story.extend([Paragraph(escape(title), styles["Section"]), table, Spacer(1, 7)])
        if chapter.exercises:
            story.append(Paragraph("Exercícios originais", styles["Section"]))
            for index, exercise in enumerate(chapter.exercises, start=1):
                story.append(Paragraph(f"{index}. {escape(exercise)}", styles["BodyBook"]))
    story.extend([
        PageBreak(), Paragraph("Conclusão", styles["Chapter"]),
        Paragraph(f"Retome o objetivo — {escape(project.learning_objective)} — e transforme os aprendizados "
                  "em um plano de aplicação. Revise este material e complemente-o com fontes verificadas.",
                  styles["BodyBook"]),
        Paragraph("Referências e procedência", styles["Chapter"]),
    ])
    referenced_ids = sorted({
        source_id for chapter in project.chapters for source_id in chapter.source_ids
    })
    if referenced_ids:
        for source_id in referenced_ids:
            source = sources.get(source_id)
            if source:
                story.append(Paragraph(f"Documento de apoio: {escape(source.name)} (fonte local importada; "
                                       "consulte a licença antes de reutilizar conteúdo).", styles["SmallBook"]))
    else:
        story.append(Paragraph("Texto elaborado a partir do briefing editorial declarado; nenhuma fonte externa "
                               "foi incorporada automaticamente.", styles["SmallBook"]))
    for chapter in project.chapters:
        for reference in chapter.references:
            story.append(Paragraph(escape(reference), styles["SmallBook"]))
    doc.build(story, canvasmaker=NumberedCanvas)
    return output
