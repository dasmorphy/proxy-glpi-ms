import os
import re
from io import BytesIO

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from swagger_server.utils.proforma_pdf import (
    ITEM_COLUMNS,
    SELLER_ROLE,
    _payment_lines,
    contact_lines,
    format_date,
    format_money,
    format_quantity,
)

# Proforma en Word (.docx): mismo contenido y diseño que el PDF (proforma_pdf.py).
# Word no admite degradados ni esquinas redondeadas en tablas: los bloques usan
# colores planos.

STATIC_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "resources",
    "static",
)
# PNG generados desde logo_telearseg.svg (logo blanco con fondo transparente)
LOGO_PATH = os.path.join(STATIC_PATH, "logo_telearseg.png")
LOGO_ICON_PATH = os.path.join(STATIC_PATH, "logo_telearseg_icon.png")

FONT = "Arial"
BLUE = "0B3CC1"
BLUE_TITLE = "1A5BE0"
BLUE_TEXT = "1D3FBF"
LABEL_COLOR = "1B2A7A"
DARK_GRAY = "3A3A3A"
WHITE = "FFFFFF"
BLACK = "000000"

MARGIN = 22  # pt, igual que el PDF (A4)
CONTENT_WIDTH = sum(ITEM_COLUMNS)
LINE = 4  # grosor de borde en octavos de punto (0,5 pt)


# ---------------------------------------------------------------- helpers XML

def _set(element, tag, **attributes):
    child = element.find(qn(tag))
    if child is None:
        child = OxmlElement(tag)
        element.append(child)
    for name, value in attributes.items():
        child.set(qn(f"w:{name}"), str(value))
    return child


def _shade(cell, color):
    _set(cell._tc.get_or_add_tcPr(), "w:shd", val="clear", color="auto", fill=color)


def _borders(element_pr, tag, edges):
    """edges: {"top": True/False, ...}; True = línea negra, False = sin línea."""
    borders = _set(element_pr, tag)
    for edge, visible in edges.items():
        if visible:
            _set(borders, f"w:{edge}", val="single", sz=LINE, space=0, color=BLACK)
        else:
            _set(borders, f"w:{edge}", val="nil")


def _cell_borders(cell, **edges):
    _borders(cell._tc.get_or_add_tcPr(), "w:tcBorders", edges)


def _table_borders(table, **edges):
    _borders(table._tbl.tblPr, "w:tblBorders", edges)


def _cell_margins(table, top=0, bottom=0, left=3, right=3, offset=0):
    """offset: distancia desde el margen izquierdo hasta el borde de la tabla."""
    margins = _set(table._tbl.tblPr, "w:tblCellMar")
    for edge, value in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        _set(margins, f"w:{edge}", w=int(value * 20), type="dxa")
    # Word corre la tabla a la izquierda lo que mide el margen de la celda: se
    # compensa para que el borde quede en el margen de la página, como en el PDF
    _set(table._tbl.tblPr, "w:tblInd", w=int((offset + left) * 20), type="dxa")


def _new_table(document, widths, rows, align=WD_TABLE_ALIGNMENT.LEFT):
    table = document.add_table(rows=rows, cols=len(widths))
    table.alignment = align
    table.autofit = False
    _set(table._tbl.tblPr, "w:tblLayout", type="fixed")
    _set(table._tbl.tblPr, "w:tblW", w=int(sum(widths) * 20), type="dxa")
    grid = table._tbl.tblGrid
    for column, width in zip(grid.findall(qn("w:gridCol")), widths):
        column.set(qn("w:w"), str(int(width * 20)))
    for row in table.rows:
        for cell, width in zip(row.cells, widths):
            cell.width = Pt(width)
    return table


def _no_split(row, header=False):
    tr_pr = row._tr.get_or_add_trPr()
    _set(tr_pr, "w:cantSplit")
    if header:
        _set(tr_pr, "w:tblHeader")


def _paragraph(cell, align=WD_ALIGN_PARAGRAPH.LEFT, first=True):
    paragraph = cell.paragraphs[0] if first else cell.add_paragraph()
    paragraph.alignment = align
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    return paragraph


_LINE_BREAKS = re.compile(r"\r\n|[\r\x0b\x0c\x85  ]")
# Caracteres que XML 1.0 no admite (lxml los rechaza): controles salvo \t y \n,
# sustitutos UTF-16 sueltos y U+FFFE/U+FFFF
_INVALID_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]")


def _clean(text):
    """Texto apto para el XML del .docx: los textos copiados de Excel/Word suelen
    traer saltos \\r o \\x0b y otros caracteres de control."""
    if text is None:
        return ""
    return _INVALID_XML.sub("", _LINE_BREAKS.sub("\n", str(text)))


def _lines(text):
    return _clean(text).split("\n")


def _run(paragraph, text, size, bold=False, italic=False, color=None):
    run = paragraph.add_run(_clean(text))
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    return run


def _write(cell, text, size, align=WD_ALIGN_PARAGRAPH.LEFT, **style):
    """Texto en la celda; los saltos de línea se mantienen."""
    paragraph = _paragraph(cell, align)
    for index, line in enumerate(_lines(text)):
        run = _run(paragraph, line, size, **style)
        if index:
            run._r.addprevious(_break_run())
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    return paragraph


def _break_run():
    run = OxmlElement("w:r")
    run.append(OxmlElement("w:br"))
    return run


def _spacer(document, height):
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.line_spacing = Pt(height)
    _run(paragraph, "", 1)
    return paragraph


def _picture(paragraph, path, height):
    if os.path.exists(path):
        paragraph.add_run().add_picture(path, height=Pt(height))


# ---------------------------------------------------------------- secciones

def _header(document, data):
    # Bloque azul con el logo | bloque gris con asesor y contacto
    table = _new_table(document, [226, 160, 165], rows=1)
    _table_borders(table, top=False, left=False, bottom=False, right=False,
                   insideH=False, insideV=False)
    _cell_margins(table, top=8, bottom=8, left=10, right=8)
    _no_split(table.rows[0])
    logo, seller, contact = table.rows[0].cells

    _shade(logo, BLUE)
    logo.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    _picture(_paragraph(logo, WD_ALIGN_PARAGRAPH.CENTER), LOGO_PATH, 36)

    for cell in (seller, contact):
        _shade(cell, DARK_GRAY)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    _run(_paragraph(seller), data["seller_name"], 15, bold=True, color=WHITE)
    _run(_paragraph(seller, first=False), SELLER_ROLE, 10, color=WHITE)

    # Separador blanco entre el asesor y los datos de contacto
    _set(_set(contact._tc.get_or_add_tcPr(), "w:tcBorders"), "w:left",
         val="single", sz=6, space=0, color=WHITE)
    for index, line in enumerate(contact_lines(data)):
        paragraph = _paragraph(contact, first=index == 0)
        paragraph.paragraph_format.space_after = Pt(3)
        _run(paragraph, line, 5.6, color=WHITE)

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    title.paragraph_format.space_before = Pt(10)
    title.paragraph_format.space_after = Pt(14)
    title.paragraph_format.right_indent = Pt(40)
    _run(title, "COTIZACIÓN COMERCIAL", 17, bold=True, color=BLUE_TITLE)


def _info(document, data):
    table = _new_table(document, [110, 300, 46, 95], rows=4)
    _table_borders(table, top=False, left=False, bottom=False, right=False,
                   insideH=False, insideV=False)
    _cell_margins(table, top=3.5, bottom=3.5, left=2, right=2)
    rows = [
        ("Cotización:", data["quote_number"], "Fecha:", format_date(data["date"])),
        ("Ruc:", data["ruc"], None, None),
        ("Cliente:", data["client"], "Solicita:", data["requested_by"]),
        ("Proyecto:", data["project"], None, None),
    ]
    for row, values in zip(table.rows, rows):
        label, value, label_2, value_2 = values
        cells = row.cells
        _write(cells[0], label, 8, bold=True, color=LABEL_COLOR)
        _write(cells[1], value, 7.5, bold=True)
        if label_2:
            _write(cells[2], label_2, 8, WD_ALIGN_PARAGRAPH.RIGHT, bold=True, color=LABEL_COLOR)
            _write(cells[3], value_2, 7.5, bold=True)


def _description(cell, item):
    paragraph = _paragraph(cell, WD_ALIGN_PARAGRAPH.CENTER)
    label = item.get("label")
    color = None
    if label:
        _run(paragraph, f"{label}: ", 7, bold=True)
        color = BLUE_TEXT
    for index, line in enumerate(_lines(item.get("description"))):
        run = _run(paragraph, line, 7, color=color)
        if index:
            run._r.addprevious(_break_run())
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def _items(document, data):
    items = data["items"]
    table = _new_table(document, ITEM_COLUMNS, rows=2 + len(items))
    _table_borders(table, top=True, left=True, bottom=True, right=True,
                   insideH=True, insideV=False)
    _cell_margins(table, top=6, bottom=6, left=3, right=3)

    # Fila 0: proyecto (gris); fila 1: encabezados (azul). Se repiten en cada página
    title = table.rows[0].cells[0].merge(table.rows[0].cells[-1])
    _shade(title, DARK_GRAY)
    _write(title, data["project"], 8, WD_ALIGN_PARAGRAPH.CENTER, bold=True, color=WHITE)

    header = table.rows[1].cells
    pvp = header[4].merge(header[5])
    total = header[6].merge(header[7])
    for cell, text in zip((header[0], header[1], header[2], header[3], pvp, total),
                          ("Ítem", "Modelo", "Descripción", "Cant.", "PVP", "Total")):
        _shade(cell, BLUE)
        _write(cell, text, 9, WD_ALIGN_PARAGRAPH.CENTER, bold=True, color=WHITE)
    for row in table.rows[:2]:
        _no_split(row, header=True)

    for row, item in zip(table.rows[2:], items):
        _no_split(row)
        cells = row.cells
        _shade(cells[0], DARK_GRAY)
        _write(cells[0], item["item_number"], 7, WD_ALIGN_PARAGRAPH.CENTER, color=WHITE)
        _write(cells[1], item["model"], 7, WD_ALIGN_PARAGRAPH.CENTER)
        _description(cells[2], item)
        _write(cells[3], format_quantity(item["quantity"]), 7, WD_ALIGN_PARAGRAPH.CENTER)
        _write(cells[4], "$", 7)
        _write(cells[5], format_money(item["price"]), 7, WD_ALIGN_PARAGRAPH.RIGHT)
        _write(cells[6], "$", 7)
        _write(cells[7], format_money(item["total"]), 7, WD_ALIGN_PARAGRAPH.RIGHT)
        # El símbolo $ y su valor comparten celda visual: sin línea entre ambos
        for column in (1, 2, 3, 4, 6):
            _cell_borders(cells[column], left=True)

    for column in (1, 2, 3):
        _cell_borders(header[column], left=True)
    _cell_borders(pvp, left=True)
    _cell_borders(total, left=True)


def _totals(document, data):
    widths = [ITEM_COLUMNS[4] + ITEM_COLUMNS[5], ITEM_COLUMNS[6], ITEM_COLUMNS[7]]
    table = _new_table(document, widths, rows=3)
    _table_borders(table, top=True, left=True, bottom=True, right=True,
                   insideH=True, insideV=False)
    # Alineada a la derecha, bajo las columnas PVP y Total
    _cell_margins(table, top=7, bottom=7, left=3, right=3,
                  offset=CONTENT_WIDTH - sum(widths))
    for row, (label, value) in zip(table.rows, (
        ("Subtotal", data["subtotal"]),
        ("IVA", data["iva"]),
        ("Total", data["total"]),
    )):
        _no_split(row)
        cells = row.cells
        for cell in cells:
            _shade(cell, BLUE)
        _write(cells[0], label, 8, WD_ALIGN_PARAGRAPH.CENTER, bold=True, color=WHITE)
        _write(cells[1], "$", 8, bold=True, color=WHITE)
        _write(cells[2], format_money(value), 8, WD_ALIGN_PARAGRAPH.RIGHT, bold=True, color=WHITE)
        _cell_borders(cells[1], left=True)
        # Mantiene los totales juntos con los detalles del pago
        for paragraph in (p for cell in cells for p in cell.paragraphs):
            paragraph.paragraph_format.keep_with_next = True


def _payment(document, data):
    table = _new_table(document, [CONTENT_WIDTH - 110, 110], rows=1)
    _table_borders(table, top=False, left=False, bottom=False, right=False,
                   insideH=False, insideV=False)
    _cell_margins(table, top=6, bottom=0, left=4, right=0)
    _no_split(table.rows[0])
    text, icon = table.rows[0].cells
    for cell in (text, icon):
        _shade(cell, BLUE)
        # Sin línea entre el texto y el ícono: el recuadro se ve como un solo bloque
        _cell_borders(cell, top=False, left=False, bottom=False, right=False)

    heading = _paragraph(text)
    heading.paragraph_format.space_after = Pt(8)
    _run(heading, "DETALLES DEL PAGO:", 15, bold=True, italic=True, color=WHITE)
    for line in _payment_lines(data):
        paragraph = _paragraph(text, first=False)
        paragraph.paragraph_format.space_after = Pt(6)
        _run(paragraph, line, 7, bold=True, color=WHITE)

    icon.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.BOTTOM
    _picture(_paragraph(icon, WD_ALIGN_PARAGRAPH.RIGHT), LOGO_ICON_PATH, 60)


def generate_proforma_word(data):
    """Genera la proforma en Word y retorna su contenido en bytes.

    data: el mismo diccionario de generate_proforma_pdf.
    """
    document = Document()
    section = document.sections[0]
    section.orientation = WD_ORIENT.PORTRAIT
    section.page_width, section.page_height = Pt(595.28), Pt(841.89)  # A4
    section.left_margin = section.right_margin = Pt(MARGIN)
    section.top_margin = section.bottom_margin = Pt(30)
    section.header_distance = section.footer_distance = Pt(15)

    normal = document.styles["Normal"]
    normal.font.name = FONT
    normal.font.size = Pt(8)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    normal.paragraph_format.space_after = Pt(0)

    properties = document.core_properties
    properties.title = _clean(f"Cotización {data.get('quote_number') or ''}").strip()
    properties.author = "TeleArseg"

    _header(document, data)
    _info(document, data)
    _spacer(document, 12)
    _items(document, data)
    _spacer(document, 4).paragraph_format.keep_with_next = True
    _totals(document, data)
    spacer = _spacer(document, 30)
    spacer.paragraph_format.keep_with_next = True
    _payment(document, data)
    # Word exige que el cuerpo termine en un párrafo, no en una tabla
    _spacer(document, 1)

    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()
