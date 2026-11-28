"""Animal report data and standalone PDF/Excel renderers."""
from collections import OrderedDict
from io import BytesIO
from math import ceil
from pathlib import Path
import re
from xml.sax.saxutils import escape

from django.db.models import Prefetch, prefetch_related_objects
from django.utils import timezone

from .animal_summary import animal_genotype_details
from .models import CrossingLine, genotype_category_labels


HEADINGS = ("ID", "Sex", "Colour", "Date of Birth", "Breeding pair", "Dad", "Mum", "Genotype", "Notes")
WIDTHS = (35, 11, 18, 16, 20, 22, 22, 39, 51)
# At the base 8 pt size, ID fits about 35 characters including cell padding.
PDF_WIDTHS = (186, 24, 36, 54, 48, 40, 40)
ID_COLUMN_PADDING = 4
LOCAL_ID_COLOUR = "808080"


def is_missing_genotype_value(value):
    token = re.sub(r"[\W_]+", "", str(value or "").casefold())
    return token in {
        "", "unknown", "undetermined", "none", "na", "notavailable", "notapplicable",
        "notdone", "notgenotyped", "ungenotyped", "nottested", "untested",
        "notdetermined", "pending", "notrecorded", "noresult", "noresults", "missing",
    }


def report_groups(mice):
    prefetch_related_objects(
        mice, "crossing_definition__species", "genotype_calls__mouse_line",
        Prefetch("crossing_definition__crossing_lines", queryset=CrossingLine.objects.select_related("line").order_by("position", "crossing_line_id")),
    )
    labels = genotype_category_labels()
    groups = OrderedDict()
    for mouse in mice:
        strain = mouse.genetics_crossing_display or "Not recorded"
        key = (mouse.crossing_definition_id, strain)
        group = groups.setdefault(key, {"strain": strain, "rows": [], "lines": OrderedDict(), "local_identifiers": {}})
        results, legacy, _genotype = animal_genotype_details(mouse, labels)
        genotype = {}
        for result in results:
            group["lines"][result["line_id"]] = result["label"]
            genotype[result["line_id"]] = (
                "" if is_missing_genotype_value(result["code"]) or is_missing_genotype_value(result["value"])
                else result["value"] + (" (uncertain)" if result["uncertain"] else "")
            )
        if legacy and not is_missing_genotype_value(legacy):
            group["lines"][None] = "Other genotype"
            genotype[None] = legacy
        if mouse.tattoo:
            group["local_identifiers"][mouse.pk] = mouse.tattoo
        group["rows"].append((
            mouse.pk, mouse.get_sex_display() or "Unknown", mouse.colour,
            mouse.date_of_birth, mouse.breeding_pair,
            mouse.father_id or mouse.father_external_id,
            mouse.mother_id or mouse.mother_external_id, genotype, mouse.notes,
        ))
    for group in groups.values():
        columns = group.pop("lines")
        if not columns:
            columns[None] = "Unspecified"
        group["genotype_columns"] = list(columns.values())
        group["rows"] = [(*row[:7], *(row[7].get(key, "") for key in columns), row[8]) for row in group["rows"]]
    return list(groups.values())


def report_identifiers(group):
    for row in group["rows"]:
        mouse_id = row[0]
        local_id = group["local_identifiers"].get(mouse_id)
        yield f"{mouse_id} - {local_id}" if local_id else mouse_id


def render_pdf(groups, share_code, custom_line=""):
    import reportlab
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Table, TableStyle

    # Embed ReportLab's bundled Unicode fonts; no host fonts or template required.
    fonts = Path(reportlab.__file__).parent / "fonts"
    for name, filename in (("ReportVera", "Vera.ttf"), ("ReportVeraBold", "VeraBd.ttf")):
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(fonts / filename)))
    style = ParagraphStyle("ReportCell", fontName="ReportVera", fontSize=8, leading=10, alignment=TA_CENTER, splitLongWords=True)
    heading_style = ParagraphStyle("ReportHeading", parent=style, fontName="ReportVeraBold", fontSize=8)

    def paragraph(value, heading=False):
        if hasattr(value, "strftime"):
            value = value.strftime("%d/%m/%Y")
        return Paragraph(escape(str(value or "")).replace("\n", "<br/>"), heading_style if heading else style)

    buffer = BytesIO()
    margin = 25 * mm
    side_margin = 20 * mm
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=side_margin, rightMargin=side_margin, topMargin=margin + 20, bottomMargin=margin + 16,
                            title="Animal summary", author="FLARE-ELN")
    generated = timezone.localdate().strftime("%d/%m/%Y")

    def page_frame(canvas, document):
        canvas.saveState()
        canvas.setFont("ReportVeraBold", 14)
        canvas.drawString(side_margin, document.pagesize[1] - margin, "Animal summary")
        canvas.setFont("ReportVera", 8)
        canvas.drawString(side_margin, margin, f"FLARE-ELN | Generated {generated}")
        canvas.drawRightString(document.pagesize[0] - side_margin, margin, f"Page {document.page}")
        canvas.restoreState()

    story = []
    for group in groups:
        if story:
            story.append(PageBreak())
        count = len(group["genotype_columns"])
        # Scale columns and text together, retaining room for IDs and longer notes.
        natural_widths = [*PDF_WIDTHS, *([52] * count), 100]
        identity_width = min(PDF_WIDTHS[0], max(
            [pdfmetrics.stringWidth("ID", "ReportVeraBold", 8)]
            + [pdfmetrics.stringWidth(identity, "ReportVera", 8) for identity in report_identifiers(group)]
        ) + ID_COLUMN_PADDING * pdfmetrics.stringWidth("0", "ReportVera", 8))
        natural_widths[-1] += natural_widths[0] - identity_width
        natural_widths[0] = identity_width
        scale = min(1, doc.width / sum(natural_widths))
        widths = [width * scale for width in natural_widths]
        style = ParagraphStyle("ScaledReportCell", parent=style, fontSize=8 * scale, leading=10 * scale)
        heading_style = ParagraphStyle("ScaledReportHeading", parent=heading_style, fontSize=8 * scale, leading=10 * scale)
        left_style = ParagraphStyle("ScaledReportLeft", parent=style, alignment=TA_LEFT)
        last = 7 + count
        offset = 1 if custom_line else 0
        metadata = [""] * (last + 1)
        metadata[0] = paragraph("STRAIN: " + group["strain"], True)
        metadata[5] = paragraph("SHARE CODE: " + share_code, True)
        top = [paragraph(heading, True) for heading in HEADINGS[:7]] + [paragraph("Genotype", True)] + [""] * (count - 1) + [paragraph("Notes", True)]
        bottom = [""] * 7 + [paragraph(line, True) for line in group["genotype_columns"]] + [""]
        rows = [metadata]
        if custom_line:
            custom_row = [""] * (last + 1)
            custom_row[0] = Paragraph(escape(custom_line).replace("\n", "<br/>"), left_style)
            rows.append(custom_row)
        rows.extend((top, bottom))
        for row in group["rows"]:
            sex = {"Male": "M", "Female": "F", "M": "M", "F": "F"}.get(row[1], "")
            identity = escape(row[0])
            local_id = group["local_identifiers"].get(row[0])
            if local_id:
                identity += f' <font color="#{LOCAL_ID_COLOUR}">- {escape(local_id)}</font>'
            rows.append([Paragraph(identity, style), *[paragraph(value) for value in (sex, *row[2:])]])
        table = Table(rows, colWidths=widths, repeatRows=3 + offset, splitByRow=1, splitInRow=1)
        spans = [("SPAN", (0, 0), (4, 0)), ("SPAN", (5, 0), (last, 0))]
        if custom_line:
            spans.append(("SPAN", (0, 1), (last, 1)))
        spans += [("SPAN", (col, 1 + offset), (col, 2 + offset)) for col in [*range(7), last]]
        if count > 1:
            spans.append(("SPAN", (7, 1 + offset), (last - 1, 1 + offset)))
        table.setStyle(TableStyle([
            *spans,
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("VALIGN", (0, 1 + offset), (-1, 2 + offset), "MIDDLE"),
            ("BACKGROUND", (0, 1 + offset), (-1, 2 + offset), colors.HexColor("#e8eef3")),
            ("GRID", (0, 1 + offset), (-1, -1), .45, colors.HexColor("#8798a5")),
            ("LEFTPADDING", (0, 0), (-1, -1), 3 * scale), ("RIGHTPADDING", (0, 0), (-1, -1), 3 * scale),
            ("TOPPADDING", (0, 0), (-1, -1), 7 * scale), ("BOTTOMPADDING", (0, 0), (-1, -1), 7 * scale),
        ]))
        story.append(table)
    doc.build(story, onFirstPage=page_frame, onLaterPages=page_frame)
    return buffer.getvalue()


def render_excel(groups, share_code, custom_line=""):
    from openpyxl import Workbook
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.page import PageMargins

    workbook = Workbook()
    workbook.remove(workbook.active)
    border = Border(*(Side(style="thin", color="8798A5") for _ in range(4)))
    for index, group in enumerate(groups, 1):
        title = re.sub(r"[\\/*?:\[\]]", "-", group["strain"]).strip("'") or "Animals"
        sheet = workbook.create_sheet(f"{index} {title}"[:31])
        count = len(group["genotype_columns"])
        last = 8 + count
        last_letter = get_column_letter(last)
        widths = [*WIDTHS[:7], *([22] * count), WIDTHS[-1]]
        identity_width = min(WIDTHS[0], max([len(HEADINGS[0])] + [len(identity) for identity in report_identifiers(group)]) + ID_COLUMN_PADDING)
        widths[-1] += widths[0] - identity_width
        widths[0] = identity_width
        offset = 1 if custom_line else 0
        headings_row = 3 + offset
        genotype_row = 4 + offset
        data_start_row = 5 + offset
        sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=last)
        sheet.cell(1, 1, "Animal summary").font = Font(size=16, bold=True)
        sheet.merge_cells("A2:E2")
        sheet.merge_cells(start_row=2, start_column=6, end_row=2, end_column=last)
        sheet.cell(2, 1, "STRAIN: " + group["strain"])
        sheet.cell(2, 6, "SHARE CODE: " + share_code)
        sheet.row_dimensions[2].height = 40
        if custom_line:
            # Match the STRAIN cell above (A2:E2) so the line reads as part of the header block.
            sheet.merge_cells(start_row=3, start_column=1, end_row=3, end_column=5)
            sheet.cell(3, 1, custom_line)
        sheet.append([*HEADINGS[:7], "Genotype", *([None] * (count - 1)), "Notes"])
        sheet.append([None] * 7 + group["genotype_columns"] + [None])
        for column in [*range(1, 8), last]:
            sheet.merge_cells(start_row=headings_row, start_column=column, end_row=genotype_row, end_column=column)
        if count > 1:
            sheet.merge_cells(start_row=headings_row, start_column=8, end_row=headings_row, end_column=last - 1)
        for values in group["rows"]:
            identity = values[0]
            local_id = group["local_identifiers"].get(identity)
            if local_id:
                identity = CellRichText(identity, TextBlock(InlineFont(color=LOCAL_ID_COLOUR), f" - {local_id}"))
            sex = {"Male": "M", "Female": "F", "M": "M", "F": "F"}.get(values[1], "")
            sheet.append([identity, sex, *values[2:]])
        for row in sheet:
            for cell in row:
                # Animal IDs and notes are text, including leading '=' or '+'.
                if isinstance(cell.value, str):
                    cell.data_type = "s"
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                if cell.row >= headings_row:
                    cell.border = border
                    cell.font = Font(size=10, bold=cell.row in (headings_row, genotype_row))
                if cell.row in (headings_row, genotype_row):
                    cell.fill = PatternFill("solid", fgColor="E8EEF3")
        for row in range(data_start_row, sheet.max_row + 1):
            sheet.cell(row, 4).number_format = "dd/mm/yyyy"
            lines = max(
                sum(max(1, ceil(len(line) / (width - 2))) for line in str(cell.value or "").split("\n"))
                for cell, width in zip(sheet[row], widths)
            )
            sheet.row_dimensions[row].height = min(409, max(23, 15 * lines + 8))
        for col, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(col)].width = width
        sheet.freeze_panes = f"B{data_start_row}"
        sheet.print_title_rows = f"1:{data_start_row - 1}"
        sheet.print_area = f"A1:{last_letter}{sheet.max_row}"
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.page_margins = PageMargins(left=.3, right=.3, top=.4, bottom=.4)
        sheet.oddFooter.center.text = "Page &P of &N"
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
