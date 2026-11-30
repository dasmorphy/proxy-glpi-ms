from datetime import datetime
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

# Excel de GET /register-commercial/excel: mismas columnas que la tabla
# "Registrados" de /tickets-comercial (pw-tickets)

NAVY = "0B2F68"
MUTED = "7C899D"
BORDER_COLOR = "DBE3EE"
ROW_ALT = "F6F8FB"

DATE_TIME = "dd/mm/yyyy hh:mm"
EMPTY = "N/A"

# (título, ancho, función que obtiene el valor del registro serializado)
COLUMNS = [
    ("Solicitud", 16, lambda r: r.get("code")),
    ("Fecha", 17, lambda r: r.get("created_at")),
    ("Cliente", 34, lambda r: r.get("client_name")),
    ("Ubicación", 28, lambda r: r.get("location_name")),
    ("Título", 45, lambda r: r.get("title_ticket")),
    ("Contacto", 24, lambda r: r.get("contact")),
    ("Prioridad", 12, lambda r: r.get("priority")),
    ("Estado", 18, lambda r: r.get("status_name") or r.get("status")),
    ("Asesor", 26, lambda r: r.get("name_sale_user")),
    ("Usuario", 16, lambda r: r.get("created_by")),
    ("Último seguimiento", 19, lambda r: r.get("last_followup_at")),
]
LAST_COLUMN = get_column_letter(len(COLUMNS))

_thin = Side(style="thin", color=BORDER_COLOR)
_border = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)
_wrap_top = Alignment(vertical="top", wrap_text=True)


def _cell_value(value):
    # openpyxl no admite datetimes con zona horaria; la tabla los muestra en UTC
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    if value is None or value == "":
        return EMPTY
    return value


def generate_commercial_records_excel(records, generated_at=None):
    """records: registros serializados de GET /register-commercial.
    Retorna el .xlsx en bytes."""
    generated_at = generated_at or datetime.now()
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Registrados"
    sheet.sheet_view.showGridLines = False

    for index, (_, width, _) in enumerate(COLUMNS, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width

    sheet["A1"] = "Solicitudes comerciales registradas"
    sheet["A1"].font = Font(bold=True, size=14, color=NAVY)
    sheet.merge_cells(f"A1:{LAST_COLUMN}1")
    sheet.row_dimensions[1].height = 22
    sheet["A2"] = (
        f"Generado el {generated_at.strftime('%d/%m/%Y %H:%M')} · "
        f"{len(records)} registro{'' if len(records) == 1 else 's'}"
    )
    sheet["A2"].font = Font(color=MUTED, italic=True)
    sheet.merge_cells(f"A2:{LAST_COLUMN}2")

    header_row = 4
    for index, (name, _, _) in enumerate(COLUMNS, start=1):
        cell = sheet.cell(row=header_row, column=index, value=name)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=NAVY)
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = _border
    sheet.row_dimensions[header_row].height = 20

    row = header_row
    for position, record in enumerate(records):
        row += 1
        fill = PatternFill("solid", fgColor=ROW_ALT) if position % 2 else None
        for index, (_, _, getter) in enumerate(COLUMNS, start=1):
            value = _cell_value(getter(record))
            cell = sheet.cell(row=row, column=index, value=value)
            cell.border = _border
            cell.alignment = _wrap_top
            if isinstance(value, datetime):
                cell.number_format = DATE_TIME
            if value == EMPTY:
                cell.font = Font(color=MUTED, italic=True)
            if fill:
                cell.fill = fill

    sheet.freeze_panes = sheet.cell(row=header_row + 1, column=1)
    sheet.auto_filter.ref = f"A{header_row}:{LAST_COLUMN}{row}"

    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
