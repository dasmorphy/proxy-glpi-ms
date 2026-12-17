from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from swagger_server.exception.custom_error_exception import CustomAPIException
from swagger_server.models.db import Base
from swagger_server.models.db.commercial_followup import CommercialFollowup
from swagger_server.models.db.commercial_ticket_management import CommercialTicketManagement
from swagger_server.models.db.financial_ticket_management import FinancialTicketManagement
from swagger_server.models.db.history_area_ticket import HistoryAreaTicket
from swagger_server.models.db.inspection_technical import InspectionTechnical
from swagger_server.models.db.material_delivery_detail import MaterialDeliveryDetail
from swagger_server.models.db.material_delivery_history import MaterialDeliveryHistory
from swagger_server.models.db.pending_material import PendingMaterial
from swagger_server.models.db.sale_quotation import SaleQuotation
from swagger_server.models.db.sale_quotation_item import SaleQuotationItem
from swagger_server.models.db.task_technical import TaskTechnical
from swagger_server.models.db.technical_equipment import TechnicalEquipment
from swagger_server.repository.internal_management_repository import (
    InternalManagementRepository,
)
from swagger_server.test.test_material_delivery import TABLES
from swagger_server.uses_cases.internal_management_use_case import (
    InternalManagementUseCase,
)

EXTRA_TABLES = [
    CommercialTicketManagement.__table__,
    CommercialFollowup.__table__,
    FinancialTicketManagement.__table__,
    HistoryAreaTicket.__table__,
]


def sqlite_repository():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def attach_schemas(connection, _):
        for schema in ("internal_management", "technical"):
            connection.execute(f"ATTACH DATABASE ':memory:' AS {schema}")

    Base.metadata.create_all(engine, tables=TABLES + EXTRA_TABLES)
    repository = InternalManagementRepository.__new__(InternalManagementRepository)
    repository.db_telearseg = SimpleNamespace(session_factory=sessionmaker(engine))
    repository.rabbitMQ = MagicMock()
    # public.users no existe en SQLite: la proforma sale con el contacto de la empresa
    repository._find_quotation_seller = lambda session, seller_user: None
    return repository


class TestReturnToCommercial(unittest.TestCase):
    def setUp(self):
        self.repository = sqlite_repository()
        with self.session() as session:
            session.add_all([
                InspectionTechnical(id_inspection=45, code="INS-45", status="En proceso",
                                    management_area="Financiera", next_area="Financiera"),
                CommercialTicketManagement(id_management_commercial=9, ticket_id=45, status_id=5),
                SaleQuotation(id_quote=15, inspection_id=45, quote_number="PRF-15"),
                TaskTechnical(id_task=3, inspection_id=45, code="PRY-3"),
            ])
            session.commit()

    def session(self):
        return self.repository.db_telearseg.session_factory()

    def return_it(self, **overrides):
        data = {"inspection_id": 45, "reason": "Cambios del cliente", "user": "dmales", **overrides}
        return self.repository.return_to_commercial(data, None, None)

    def assert_rejected(self, status_code, text, **overrides):
        with self.assertRaises(CustomAPIException) as error:
            self.return_it(**overrides)
        self.assertEqual(status_code, error.exception.status_code)
        self.assertIn(text, str(error.exception))
        with self.session() as session:
            self.assertEqual(5, session.get(CommercialTicketManagement, 9).status_id)

    def update(self, model, key, **fields):
        with self.session() as session:
            record = session.get(model, key)
            for field, value in fields.items():
                setattr(record, field, value)
            session.commit()

    def test_returns_record_to_commercial_as_pending(self):
        result = self.return_it()

        self.assertEqual(
            {"inspection_id": 45, "previous_area": "Financiera",
             "management_area": "Comercial", "commercial_status_id": 7},
            result,
        )
        with self.session() as session:
            inspection = session.get(InspectionTechnical, 45)
            self.assertEqual(("Comercial", "Proyectos"),
                             (inspection.management_area, inspection.next_area))
            self.assertEqual("dmales", session.get(CommercialTicketManagement, 9).updated_by)
            history = session.execute(select(HistoryAreaTicket)).scalar_one()
            self.assertEqual(("Financiera", "Comercial", "Cambios del cliente"),
                             (history.previous_area, history.current_area, history.reason))
            followup = session.execute(select(CommercialFollowup)).scalar_one()
            self.assertEqual(9, followup.management_commercial_id)
            self.assertIn("Cambios del cliente", followup.observations)
            # 1b: el proyecto se conserva
            self.assertIsNotNone(session.get(TaskTechnical, 3))

    def test_returns_from_projects(self):
        self.update(InspectionTechnical, 45, management_area="Proyectos")
        self.assertEqual("Proyectos", self.return_it()["previous_area"])

    def test_rejects_unknown_inspection(self):
        self.assert_rejected(404, "Inspección no encontrada", inspection_id=99)

    def test_rejects_record_already_in_commercial_or_technical(self):
        self.update(InspectionTechnical, 45, management_area="Comercial")
        self.assert_rejected(400, "ya está en Comercial")
        self.update(InspectionTechnical, 45, management_area="Técnica")
        self.assert_rejected(400, "Proyectos o Financiera")

    def test_rejects_finished_record(self):
        self.update(InspectionTechnical, 45, status="Finalizado")
        self.assert_rejected(400, "finalizado")

    def test_rejects_commercial_management_not_approved(self):
        # La última gestión comercial es la que manda
        with self.session() as session:
            session.add(CommercialTicketManagement(id_management_commercial=10,
                                                   ticket_id=45, status_id=7))
            session.commit()
        with self.assertRaises(CustomAPIException) as error:
            self.return_it()
        self.assertEqual(400, error.exception.status_code)
        self.assertIn("no está aprobada", str(error.exception))

    def test_rejects_when_materials_were_delivered(self):
        with self.session() as session:
            session.add(MaterialDeliveryHistory(task_id=3, quote_id=15, delivered_to="jperez"))
            session.commit()
        self.assert_rejected(400, "materiales entregados")

    def test_rejects_when_there_are_financial_managements(self):
        with self.session() as session:
            session.add(FinancialTicketManagement(id_management_financial=1, ticket_id=45,
                                                  status="Facturada"))
            session.commit()
        self.assert_rejected(400, "gestiones financieras")
        self.update(FinancialTicketManagement, 1, status="Cobrada")
        self.assert_rejected(400, "facturas cobradas")


class TestReturnAssistanceToCommercial(unittest.TestCase):
    """Asistencia aprobada en Financiera: se devuelve revirtiendo su entrega
    automática (el stock vuelve a bodega)."""

    def setUp(self):
        self.repository = sqlite_repository()
        with self.session() as session:
            session.add_all([
                InspectionTechnical(id_inspection=89, code="INS-89", status="En proceso",
                                    type="Asistencia", management_area="Financiera",
                                    next_area="Financiera"),
                CommercialTicketManagement(id_management_commercial=9, ticket_id=89, status_id=5),
                HistoryAreaTicket(ticket_id=89, previous_area="Comercial",
                                  current_area="Financiera"),
                SaleQuotation(id_quote=15, inspection_id=89, quote_number="PRF-15"),
                SaleQuotationItem(id_item=1, sale_quote_id=15, material_id=100, quantity=2),
                SaleQuotationItem(id_item=2, sale_quote_id=15, material_id=100, quantity=1),
                SaleQuotationItem(id_item=3, sale_quote_id=15, is_new=True, quantity=4),
                TechnicalEquipment(id_equipment=100, product="Cámara IP", stock=5),
                PendingMaterial(id_pending_material=7, inspection_id=89, quote_id=15,
                                quotation_item_id=3, quantity=4),
                MaterialDeliveryHistory(
                    id_history=47, task_id=None, quote_id=15,
                    observation=MaterialDeliveryHistory.ASSISTANCE_OBSERVATION,
                    status=MaterialDeliveryHistory.STATUS_REGISTERED,
                ),
                MaterialDeliveryDetail(history_id=47, quotation_item_id=1, material_id=100,
                                       quantity_delivered=2, quantity_remaining=0),
                MaterialDeliveryDetail(history_id=47, quotation_item_id=2, material_id=100,
                                       quantity_delivered=1, quantity_remaining=0),
                # Producto nuevo aún sin crear: no descontó stock
                MaterialDeliveryDetail(history_id=47, quotation_item_id=3,
                                       pending_material_id=7, quantity_delivered=4,
                                       quantity_remaining=0),
            ])
            session.commit()

    def session(self):
        return self.repository.db_telearseg.session_factory()

    def return_it(self):
        data = {"inspection_id": 89, "reason": "Cambio en la proforma", "user": "dmales"}
        return self.repository.return_to_commercial(data, None, None)

    def test_returns_assistance_and_restores_stock(self):
        result = self.return_it()

        self.assertEqual("Comercial", result["management_area"])
        with self.session() as session:
            inspection = session.get(InspectionTechnical, 89)
            self.assertEqual(("Comercial", "Financiera"),
                             (inspection.management_area, inspection.next_area))
            self.assertEqual(8, session.get(TechnicalEquipment, 100).stock)
            self.assertIsNone(session.get(MaterialDeliveryHistory, 47))
            self.assertEqual([], session.execute(select(MaterialDeliveryDetail)).all())
            # Los pendientes se conservan; save_sale_quotation los re-vincula
            self.assertIsNotNone(session.get(PendingMaterial, 7))
            followups = [f.observations for f in session.execute(
                select(CommercialFollowup).order_by(CommercialFollowup.id_followup)
            ).scalars()]
            self.assertIn('"Cámara IP": +3', followups[-1])
            # Ya no está bloqueada: Comercial puede editar la proforma
            self.assertFalse(
                InternalManagementRepository._assistance_sent_to_financial(session, inspection)
            )

    def test_project_delivery_still_blocks_and_rolls_back(self):
        with self.session() as session:
            session.add(TaskTechnical(id_task=3, inspection_id=89, code="PRY-3"))
            session.add(MaterialDeliveryHistory(task_id=3, quote_id=15, delivered_to="jperez"))
            session.commit()

        with self.assertRaises(CustomAPIException) as error:
            self.return_it()
        self.assertIn("materiales entregados", str(error.exception))
        with self.session() as session:
            self.assertEqual(5, session.get(TechnicalEquipment, 100).stock)
            self.assertIsNotNone(session.get(MaterialDeliveryHistory, 47))
            self.assertEqual("Financiera", session.get(InspectionTechnical, 89).management_area)

    def test_assistance_still_locked_while_in_financial(self):
        with self.session() as session:
            inspection = session.get(InspectionTechnical, 89)
            self.assertTrue(
                InternalManagementRepository._assistance_sent_to_financial(session, inspection)
            )


class TestReturnToCommercialUseCase(unittest.TestCase):
    def setUp(self):
        self.repository = MagicMock()
        self.use_case = InternalManagementUseCase(self.repository)

    def test_requires_reason_and_integer_inspection(self):
        for body in ({"inspection_id": 45}, {"inspection_id": 45, "reason": "  "},
                     {"inspection_id": "x", "reason": "Motivo"}, None):
            with self.subTest(body=body):
                with self.assertRaises(CustomAPIException) as error:
                    self.use_case.return_to_commercial(body, None, None)
                self.assertEqual(400, error.exception.status_code)
        self.repository.return_to_commercial.assert_not_called()

    def test_normalizes_payload(self):
        self.use_case.return_to_commercial(
            {"inspection_id": "45", "reason": " Motivo ", "user": " dmales "}, "i", "e"
        )
        self.repository.return_to_commercial.assert_called_once_with(
            {"inspection_id": 45, "reason": "Motivo", "user": "dmales"}, "i", "e"
        )


if __name__ == "__main__":
    unittest.main()
