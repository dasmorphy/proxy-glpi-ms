"""Historial de versiones de la proforma (docs/logica-negocio.md, sección 7)."""
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
import unittest

from sqlalchemy import select

from swagger_server.exception.custom_error_exception import CustomAPIException
from swagger_server.models.db.commercial_ticket_management import CommercialTicketManagement
from swagger_server.models.db.inspection_technical import InspectionTechnical
from swagger_server.models.db.sale_quotation import SaleQuotation
from swagger_server.models.db.sale_quotation_version import SaleQuotationVersion
from swagger_server.models.db.technical_equipment import TechnicalEquipment
from swagger_server.test.test_assistance_financial import quotation
from swagger_server.test.test_return_to_commercial import sqlite_repository
from swagger_server.uses_cases.internal_management_use_case import (
    InternalManagementUseCase,
    sale_quotation_file_name,
)
from swagger_server.utils.proforma_document import (
    document_from_snapshot,
    document_to_snapshot,
)

PENDING = 7


class TestSaleQuotationVersions(unittest.TestCase):
    def setUp(self):
        self.repository = sqlite_repository()
        self.use_case = InternalManagementUseCase(self.repository)
        with self.session() as session:
            session.add_all([
                InspectionTechnical(id_inspection=50, code="INS-50", type="Inspección",
                                    status="Listo para cotizar", title_ticket="Cámaras bodega",
                                    contact="Ing. Torres",
                                    management_area="Comercial", next_area="Proyectos"),
                CommercialTicketManagement(id_management_commercial=9, ticket_id=50,
                                           status_id=PENDING),
                TechnicalEquipment(id_equipment=100, product="Cámara IP", model="CAM-1",
                                   stock=5),
                TechnicalEquipment(id_equipment=200, product="Conector RJ45", stock=30),
            ])
            session.commit()

    def session(self):
        return self.repository.db_telearseg.session_factory()

    def save(self, sale_quotation=None, user="ventas"):
        body = {"inspection_id": 50, "user": user, "sales_code": "V1",
                "status_id": PENDING, "sale_quotation": sale_quotation or quotation()}
        self.repository.update_ticket_commercial(body, "i", "e", files=[])

    def quote_id(self):
        with self.session() as session:
            return session.execute(select(SaleQuotation.id_quote)).scalar_one()

    def versions(self):
        with self.session() as session:
            return session.execute(
                select(SaleQuotationVersion).order_by(SaleQuotationVersion.version_number)
            ).scalars().all()

    def test_first_save_creates_version_one_with_document_data(self):
        self.save()

        [version] = self.versions()
        self.assertEqual(1, version.version_number)
        self.assertEqual(self.quote_id(), version.quote_id)
        self.assertEqual("ventas", version.created_by)
        self.assertEqual(Decimal("112.00"), version.total)
        snapshot = version.snapshot
        self.assertEqual("Cámaras bodega", snapshot["project"])
        self.assertEqual("Ing. Torres", snapshot["requested_by"])
        self.assertEqual(4, len(snapshot["items"]))
        # Ítem del catálogo: modelo y descripción de technical_equipment
        self.assertEqual(("CAM-1", "Cámara IP"),
                         (snapshot["items"][0]["model"], snapshot["items"][0]["description"]))
        # Montos como texto, leídos de la BD (redondeados como en el PDF)
        self.assertEqual("112.00", snapshot["total"])
        self.assertIsInstance(snapshot["date"], str)

    def test_saving_without_changes_does_not_create_a_version(self):
        self.save()
        self.save(user="otro")

        self.assertEqual([1], [version.version_number for version in self.versions()])

    def test_each_save_with_changes_creates_next_version(self):
        self.save()
        changed = quotation(camera_quantity=6)
        changed["items"][0]["total"] = 60
        changed["subtotal"], changed["total"] = 120, 134.4
        self.save(changed, user="jefe")

        first, second = self.versions()
        self.assertEqual((1, 2), (first.version_number, second.version_number))
        self.assertEqual("jefe", second.created_by)
        self.assertEqual(Decimal("134.40"), second.total)
        self.assertEqual("4", first.snapshot["items"][0]["quantity"].split(".")[0])
        self.assertEqual("6", second.snapshot["items"][0]["quantity"].split(".")[0])

    def test_update_without_proforma_does_not_create_a_version(self):
        self.repository.update_ticket_commercial(
            {"inspection_id": 50, "user": "ventas", "observations": "Llamar al cliente"},
            "i", "e", files=[],
        )

        self.assertEqual([], self.versions())

    def test_use_case_lists_versions_latest_first(self):
        self.save()
        changed = quotation()
        changed["items"][2]["total"] = 25
        changed["subtotal"], changed["total"] = 105, 117.6
        self.save(changed)

        versions = self.use_case.get_sale_quotation_versions(self.quote_id(), "i", "e")

        self.assertEqual([2, 1], [version["version_number"] for version in versions])
        self.assertEqual(117.6, versions[0]["total"])
        self.assertEqual(4, versions[0]["items_count"])
        self.assertEqual("ventas", versions[0]["created_by"])

    def test_version_pdf_uses_snapshot_and_version_file_name(self):
        self.save()
        changed = quotation()
        changed["items"][2]["total"] = 25
        changed["subtotal"], changed["total"] = 105, 117.6
        self.save(changed)

        content, name = self.use_case.generate_sale_quotation_version_pdf(
            self.quote_id(), 1, "i", "e"
        )

        self.assertTrue(content.startswith(b"%PDF"))
        with self.session() as session:
            quote_number = session.execute(select(SaleQuotation.quote_number)).scalar_one()
        self.assertEqual(f"{quote_number} - Cámaras bodega - v1.pdf", name)

    def test_unknown_quotation_or_version_is_404(self):
        with self.assertRaises(CustomAPIException) as error:
            self.use_case.get_sale_quotation_versions(999, "i", "e")
        self.assertEqual(404, error.exception.status_code)

        self.save()
        with self.assertRaises(CustomAPIException) as error:
            self.use_case.generate_sale_quotation_version_pdf(self.quote_id(), 5, "i", "e")
        self.assertEqual(404, error.exception.status_code)


class TestProformaSnapshot(unittest.TestCase):
    def test_round_trip_keeps_amounts_and_date(self):
        data = {
            "date": datetime(2026, 9, 22, 10, 30),
            "total": Decimal("12094.06"),
            "iva_rate": 0.15,
            "validity_days": 30,
            "seller_phone": None,
            "items": [{"quantity": Decimal("6.00"), "price": Decimal("328.055")}],
        }

        snapshot = document_to_snapshot(data)
        self.assertEqual("12094.06", snapshot["total"])
        self.assertEqual("6.00", snapshot["items"][0]["quantity"])
        self.assertEqual("2026-09-22T10:30:00", snapshot["date"])

        restored = document_from_snapshot(snapshot)
        self.assertEqual(datetime(2026, 9, 22, 10, 30), restored["date"])
        self.assertEqual(30, restored["validity_days"])

    def test_file_name_with_version_suffix(self):
        quote = SimpleNamespace(quote_number="JPEREZ-0042", id_quote=42)
        self.assertEqual("JPEREZ-0042 - Bodega - v3.pdf",
                         sale_quotation_file_name(quote, "Bodega", "pdf", suffix="v3"))
        self.assertEqual("JPEREZ-0042 - v3.pdf",
                         sale_quotation_file_name(quote, None, "pdf", suffix="v3"))


if __name__ == "__main__":
    unittest.main()
