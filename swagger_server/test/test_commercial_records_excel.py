from datetime import datetime, timezone
from io import BytesIO
import unittest
from unittest.mock import patch

from openpyxl import load_workbook

from swagger_server.uses_cases.internal_management_use_case import (
    InternalManagementUseCase,
)
from swagger_server.utils.commercial_records_excel import (
    generate_commercial_records_excel,
)


RECORD = {
    "code": "SOL-0012",
    "created_at": datetime(2026, 11, 3, 14, 25),
    "client_name": "INDUSTRIAL PESQUERA SANTA PRISCILA S.A.",
    "location_name": "Taura",
    "title_ticket": "CCTV perimetral",
    "contact": "Juan Pérez",
    "priority": "Alta",
    "status": "Abierto",
    "status_name": "Aprobada",
    "name_sale_user": "Odalis Barba",
    "created_by": "obarba",
    "last_followup_at": datetime(2026, 11, 5, 9, 0, tzinfo=timezone.utc),
}


class TestCommercialRecordsExcel(unittest.TestCase):
    def test_columns_match_registered_table(self):
        content = generate_commercial_records_excel(
            [RECORD, {"code": "SOL-0013", "status": "Abierto"}],
            generated_at=datetime(2026, 11, 30, 10, 0),
        )
        sheet = load_workbook(BytesIO(content)).active

        self.assertEqual(
            [cell.value for cell in sheet[4]],
            [
                "Solicitud", "Fecha", "Cliente", "Ubicación", "Título", "Contacto",
                "Prioridad", "Estado", "Asesor", "Usuario", "Último seguimiento",
            ],
        )
        first = [cell.value for cell in sheet[5]]
        self.assertEqual(first[0], "SOL-0012")
        self.assertEqual(first[1], datetime(2026, 11, 3, 14, 25))
        self.assertEqual(first[7], "Aprobada")
        self.assertEqual(first[8], "Odalis Barba")
        # Zona horaria removida (openpyxl no la admite)
        self.assertEqual(first[10], datetime(2026, 11, 5, 9, 0))

        second = [cell.value for cell in sheet[6]]
        # Sin status_name se usa status; vacíos como en la tabla
        self.assertEqual(second[7], "Abierto")
        self.assertEqual(second[2], "N/A")
        self.assertIn("2 registros", sheet["A2"].value)

    def test_use_case_applies_same_filters(self):
        use_case = InternalManagementUseCase.__new__(InternalManagementUseCase)
        params = {"client_id": "1,2", "status_id": "5"}
        with patch.object(
            InternalManagementUseCase, "get_ticket_commercial", return_value=[RECORD]
        ) as get_records:
            content, name = use_case.generate_ticket_commercial_excel(
                {}, params, "int", "ext"
            )

        get_records.assert_called_once_with({}, params, "int", "ext")
        self.assertRegex(name, r"^registros-comercial-\d{8}-\d{4}\.xlsx$")
        sheet = load_workbook(BytesIO(content)).active
        self.assertEqual(sheet["A5"].value, "SOL-0012")


if __name__ == "__main__":
    unittest.main()
