from io import BytesIO
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from docx import Document

from swagger_server.test.test_sale_quotation_pdf import FakeRepository
from swagger_server.uses_cases.internal_management_use_case import (
    InternalManagementUseCase,
)
from swagger_server.utils.proforma_word import generate_proforma_word


class TestSaleQuotationWord(unittest.TestCase):
    def setUp(self):
        seller = SimpleNamespace(user="obarba", attributes={"fullname": "Odalis Barba"})
        self.use_case = InternalManagementUseCase(FakeRepository(seller))

    def _data(self):
        with patch(
            "swagger_server.uses_cases.internal_management_use_case.generate_proforma_word",
            side_effect=lambda data: data,
        ):
            return self.use_case.generate_sale_quotation_word(7, "int", "ext")

    def test_name_uses_docx_extension(self):
        _, name = self._data()
        self.assertEqual(
            name, "10150159 - IMPLEMENTACION DE SISTEMA CCTV PERIMETRAL - TAURA 2.docx"
        )

    def test_same_content_as_pdf(self):
        data, _ = self._data()
        document = Document(BytesIO(generate_proforma_word(data)))
        header, info, items, totals, payment = document.tables

        def texts(table):
            return [[cell.text for cell in row.cells] for row in table.rows]

        self.assertIn("Odalis Barba", texts(header)[0][1])
        self.assertTrue(
            any(p.text == "COTIZACIÓN COMERCIAL" for p in document.paragraphs)
        )
        info_rows = texts(info)
        self.assertEqual(info_rows[0][1], data["quote_number"])
        self.assertEqual(info_rows[1][1], "0991257721001")
        self.assertEqual(info_rows[2][1], "INDUSTRIAL PESQUERA SANTA PRISCILA S.A.")

        item_rows = texts(items)
        self.assertEqual(item_rows[0][0], data["project"])
        self.assertEqual(item_rows[1][:4], ["Ítem", "Modelo", "Descripción", "Cant."])
        self.assertEqual(len(item_rows), 2 + len(data["items"]))
        first = item_rows[2]
        self.assertEqual(first[1], "DS-2TD2617-10/QA")
        self.assertEqual(first[2], "CAMARA IP TUBO TERMICA")
        self.assertEqual(first[3], "6")
        self.assertTrue(item_rows[-1][2].startswith("Mano de obra: "))

        self.assertEqual(texts(totals)[2], ["Total", "$", "12.094,06"])
        self.assertIn("DETALLES DEL PAGO:", texts(payment)[0][0])

    def test_control_characters_are_removed(self):
        # Textos pegados desde Excel/Word traen \r, \x0b (salto de Word) o \x00
        data, _ = self._data()
        data["client"] = "CLIENTE\x00 S.A.\x07"
        data["items"][0]["model"] = "MODELO\x1f"
        data["items"][0]["description"] = "LINEA 1\r\nLINEA 2\x0bLINEA 3\rLINEA 4"
        document = Document(BytesIO(generate_proforma_word(data)))
        _, info, items, _, _ = document.tables
        self.assertEqual(info.rows[2].cells[1].text, "CLIENTE S.A.")
        first = items.rows[2].cells
        self.assertEqual(first[1].text, "MODELO")
        self.assertEqual(first[2].text, "LINEA 1\nLINEA 2\nLINEA 3\nLINEA 4")


if __name__ == "__main__":
    unittest.main()
