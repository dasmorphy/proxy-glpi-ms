from decimal import Decimal
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from swagger_server.exception.custom_error_exception import CustomAPIException
from swagger_server.models.db import Base
from swagger_server.models.db.inspection_technical import InspectionTechnical
from swagger_server.models.db.material_delivery_detail import MaterialDeliveryDetail
from swagger_server.models.db.material_delivery_history import MaterialDeliveryHistory
from swagger_server.models.db.material_tech_ticket import MaterialTechTicket
from swagger_server.models.db.pending_material import PendingMaterial
from swagger_server.models.db.sale_additional_materials import SaleAdditionalMaterials
from swagger_server.models.db.sale_quotation import SaleQuotation
from swagger_server.models.db.sale_quotation_item import SaleQuotationItem
from swagger_server.models.db.sale_quotation_version import SaleQuotationVersion
from swagger_server.models.db.task_technical import TaskTechnical
from swagger_server.models.db.task_technical_assignments import TaskTechnicalAssignment
from swagger_server.models.db.technical_equipment import TechnicalEquipment
from swagger_server.models.db.technical_material_change import TechnicalMaterialChange
from swagger_server.models.db.technical_ticket_management import TechnicalTicketManagement
from swagger_server.repository.internal_management_repository import (
    InternalManagementRepository,
)
from swagger_server.uses_cases.internal_management_use_case import (
    InternalManagementUseCase,
)


TABLES = [
    InspectionTechnical.__table__,
    TechnicalTicketManagement.__table__,
    MaterialTechTicket.__table__,
    TaskTechnical.__table__,
    TaskTechnicalAssignment.__table__,
    TechnicalEquipment.__table__,
    SaleQuotation.__table__,
    SaleQuotationItem.__table__,
    SaleAdditionalMaterials.__table__,
    PendingMaterial.__table__,
    MaterialDeliveryHistory.__table__,
    MaterialDeliveryDetail.__table__,
    TechnicalMaterialChange.__table__,
    SaleQuotationVersion.__table__,
]


def sqlite_repository():
    """Repositorio sobre SQLite en memoria con los esquemas adjuntos, para
    ejercitar las transacciones reales de entrega."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def attach_schemas(connection, _):
        for schema in ("internal_management", "technical"):
            connection.execute(f"ATTACH DATABASE ':memory:' AS {schema}")

    Base.metadata.create_all(engine, tables=TABLES)
    repository = InternalManagementRepository.__new__(InternalManagementRepository)
    repository.db_telearseg = SimpleNamespace(session_factory=sessionmaker(engine))
    # public.users no existe en SQLite: la proforma sale con el contacto de la empresa
    repository._find_quotation_seller = lambda session, seller_user: None
    return repository


def seed(repository):
    """Proforma con: un producto del catálogo, uno nuevo, mano de obra y
    materiales varios con un componente."""
    with repository.db_telearseg.session_factory() as session:
        session.add_all([
            InspectionTechnical(id_inspection=50, code="INS-50", title_ticket="Cámaras",
                                client_name="Cliente"),
            InspectionTechnical(id_inspection=60, code="INS-60"),
            TechnicalTicketManagement(id_management_technical=30, inspection_id=50),
            TechnicalTicketManagement(id_management_technical=40, inspection_id=60),
            TaskTechnical(id_task=1, inspection_id=50, code="PRY-1"),
            TaskTechnicalAssignment(task_id=1, user="jperez"),
            TechnicalEquipment(id_equipment=100, product="Cámara IP", stock=5),
            TechnicalEquipment(id_equipment=200, product="Conector RJ45", stock=30),
            SaleQuotation(id_quote=10, inspection_id=50, quote_number="PRF-10"),
            SaleQuotationItem(id_item=1, sale_quote_id=10, item_number=1, material_id=100,
                              is_new=False, is_labor=False, is_bundle=False, quantity=Decimal("4")),
            SaleQuotationItem(id_item=2, sale_quote_id=10, item_number=2, material_id=None,
                              is_new=True, is_labor=False, is_bundle=False, quantity=Decimal("3"),
                              description="Soporte personalizado", model="SP-1",
                              base_price=Decimal("10"), profit_margin=Decimal("0.3"),
                              profit_margin_dollar=Decimal("3")),
            SaleQuotationItem(id_item=3, sale_quote_id=10, item_number=3, material_id=None,
                              is_new=False, is_labor=True, is_bundle=False, quantity=Decimal("1"),
                              description="Instalación"),
            SaleQuotationItem(id_item=4, sale_quote_id=10, item_number=4, material_id=None,
                              is_new=False, is_labor=False, is_bundle=True, quantity=Decimal("1")),
            SaleAdditionalMaterials(id_extra=7, sale_quote_id=10, quotation_item_id=4,
                                    material_id=200, quantity=Decimal("20")),
        ])
        session.commit()


def delivery(items, delivered_to="jperez"):
    return {"task_id": 1, "delivered_to": delivered_to, "items": items, "user": "bodega"}


class TestQuotationQuantities(unittest.TestCase):
    def test_material_quantities_must_be_integers(self):
        with self.assertRaises(CustomAPIException):
            InternalManagementRepository._validate_quotation_quantities(
                {"items": [{"item": 1, "quantity": 2.5}]}
            )

    def test_bundle_component_quantities_must_be_integers(self):
        with self.assertRaises(CustomAPIException):
            InternalManagementRepository._validate_quotation_quantities({
                "items": [{"item": 1, "is_bundle": True, "quantity": 1,
                           "components": [{"material_id": 200, "quantity": 12.5}]}]
            })

    def test_bundle_component_must_be_catalog_or_new_with_description(self):
        for component in ({"quantity": 1}, {"is_new": True, "description": "  ", "quantity": 1}):
            with self.assertRaises(CustomAPIException):
                InternalManagementRepository._validate_quotation_quantities({
                    "items": [{"item": 1, "is_bundle": True, "quantity": 1,
                               "components": [component]}]
                })

    def test_labor_and_integer_quantities_are_accepted(self):
        InternalManagementRepository._validate_quotation_quantities({
            "items": [
                {"item": 1, "is_labor": True, "quantity": 1.5},
                {"item": 2, "quantity": 3},
                {"item": 3, "quantity": "4.00"},
                {"item": 4, "is_bundle": True, "quantity": 1, "components": [
                    {"material_id": 200, "quantity": 2},
                    {"is_new": True, "description": "Soporte", "quantity": 1},
                ]},
            ]
        })


class TestMaterialDeliveryRepository(unittest.TestCase):
    def setUp(self):
        self.repository = sqlite_repository()
        seed(self.repository)

    def session(self):
        return self.repository.db_telearseg.session_factory()

    def test_generates_pending_only_for_new_items_and_is_idempotent(self):
        with self.session() as session:
            created = InternalManagementRepository._generate_pending_materials(session, 10, "ventas")
            again = InternalManagementRepository._generate_pending_materials(session, 10, "ventas")
            session.commit()
            pendings = session.execute(select(PendingMaterial)).scalars().all()

        self.assertEqual(1, len(created))
        self.assertEqual([], again)
        self.assertEqual(1, len(pendings))
        self.assertEqual(2, pendings[0].quotation_item_id)
        self.assertEqual("Soporte personalizado", pendings[0].name_material)
        self.assertEqual(PendingMaterial.STATUS_PENDING, pendings[0].status)

    def test_delivery_discounts_catalog_stock_and_records_detail(self):
        self.repository.post_material_delivery(delivery([
            {"quotation_item_id": 1, "additional_material_id": None, "quantity": 3},
            {"quotation_item_id": None, "additional_material_id": 7, "quantity": 20},
        ]), "internal", "external")

        with self.session() as session:
            self.assertEqual(2, session.get(TechnicalEquipment, 100).stock)
            self.assertEqual(10, session.get(TechnicalEquipment, 200).stock)
            details = session.execute(
                select(MaterialDeliveryDetail).order_by(MaterialDeliveryDetail.id_delivery_material)
            ).scalars().all()

        self.assertEqual([100, 200], [detail.material_id for detail in details])
        self.assertEqual([Decimal("1"), Decimal("0")], [detail.quantity_remaining for detail in details])

    def test_delivery_is_rejected_when_stock_is_insufficient(self):
        with self.session() as session:
            session.get(TechnicalEquipment, 100).stock = 1
            session.commit()

        with self.assertRaises(CustomAPIException) as error:
            self.repository.post_material_delivery(delivery([
                {"quotation_item_id": 1, "additional_material_id": None, "quantity": 2},
            ]), "internal", "external")

        self.assertIn("Stock insuficiente", str(error.exception))
        with self.session() as session:
            self.assertEqual(1, session.get(TechnicalEquipment, 100).stock)
            self.assertEqual([], session.execute(select(MaterialDeliveryHistory)).scalars().all())

    def test_delivery_cannot_exceed_the_remaining_quantity(self):
        self.repository.post_material_delivery(delivery([
            {"quotation_item_id": 1, "additional_material_id": None, "quantity": 3},
        ]), "internal", "external")

        with self.assertRaises(CustomAPIException) as error:
            self.repository.post_material_delivery(delivery([
                {"quotation_item_id": 1, "additional_material_id": None, "quantity": 2},
            ]), "internal", "external")

        self.assertIn("supera lo pendiente de entregar (1)", str(error.exception))

    def test_labor_items_cannot_be_delivered(self):
        with self.assertRaises(CustomAPIException):
            self.repository.post_material_delivery(delivery([
                {"quotation_item_id": 3, "additional_material_id": None, "quantity": 1},
            ]), "internal", "external")

    def test_new_product_is_delivered_with_its_pending_and_without_stock(self):
        self.repository.post_material_delivery(delivery([
            {"quotation_item_id": 2, "additional_material_id": None, "quantity": 2},
        ]), "internal", "external")

        with self.session() as session:
            detail = session.execute(select(MaterialDeliveryDetail)).scalar_one()
            pending = session.execute(select(PendingMaterial)).scalar_one()

        self.assertIsNone(detail.material_id)
        self.assertEqual(pending.id_pending_material, detail.pending_material_id)

    def test_resolving_pending_discounts_what_was_already_delivered(self):
        self.repository.post_material_delivery(delivery([
            {"quotation_item_id": 2, "additional_material_id": None, "quantity": 2},
        ]), "internal", "external")
        with self.session() as session:
            pending_id = session.execute(select(PendingMaterial)).scalar_one().id_pending_material

        equipment_id = self.repository.resolve_pending_material(
            pending_id,
            {"product": "Soporte personalizado", "stock": 5, "user": "bodega"},
            "internal",
            "external",
        )

        with self.session() as session:
            equipment = session.get(TechnicalEquipment, equipment_id)
            detail = session.execute(select(MaterialDeliveryDetail)).scalar_one()
            pending = session.get(PendingMaterial, pending_id)

        self.assertEqual(3, equipment.stock)
        self.assertEqual(equipment_id, detail.material_id)
        self.assertEqual(pending_id, detail.pending_material_id)
        self.assertEqual(PendingMaterial.STATUS_CREATED, pending.status)
        self.assertEqual(equipment_id, pending.material_id)

        # Ya creado, la siguiente entrega descuenta del catálogo
        self.repository.post_material_delivery(delivery([
            {"quotation_item_id": 2, "additional_material_id": None, "quantity": 1},
        ]), "internal", "external")
        with self.session() as session:
            self.assertEqual(2, session.get(TechnicalEquipment, equipment_id).stock)

    def test_resolving_pending_requires_at_least_the_proforma_quantity(self):
        with self.session() as session:
            InternalManagementRepository._generate_pending_materials(session, 10, None)
            session.commit()
            pending_id = session.execute(select(PendingMaterial)).scalar_one().id_pending_material

        with self.assertRaises(CustomAPIException) as error:
            self.repository.resolve_pending_material(
                pending_id, {"product": "Soporte", "stock": 2}, "internal", "external"
            )
        self.assertIn("al menos la cantidad de la proforma (3)", str(error.exception))

    def test_resolving_twice_is_rejected(self):
        with self.session() as session:
            InternalManagementRepository._generate_pending_materials(session, 10, None)
            session.commit()
            pending_id = session.execute(select(PendingMaterial)).scalar_one().id_pending_material

        self.repository.resolve_pending_material(
            pending_id, {"product": "Soporte", "stock": 3}, "internal", "external"
        )
        with self.assertRaises(CustomAPIException):
            self.repository.resolve_pending_material(
                pending_id, {"product": "Soporte", "stock": 3}, "internal", "external"
            )

    def test_resolving_with_existing_product_adds_stock_without_creating_another(self):
        self.repository.post_material_delivery(delivery([
            {"quotation_item_id": 2, "additional_material_id": None, "quantity": 2},
        ]), "internal", "external")
        with self.session() as session:
            pending_id = session.execute(select(PendingMaterial)).scalar_one().id_pending_material

        # Producto 100 con stock 5: recibe 1, se descuentan las 2 ya entregadas
        equipment_id = self.repository.resolve_pending_material(
            pending_id, {"material_id": 100, "stock": 1, "user": "bodega"}, "internal", "external"
        )

        self.assertEqual(100, equipment_id)
        with self.session() as session:
            equipment = session.get(TechnicalEquipment, 100)
            pending = session.get(PendingMaterial, pending_id)
            detail = session.execute(select(MaterialDeliveryDetail)).scalar_one()
            catalog_size = len(session.execute(select(TechnicalEquipment)).scalars().all())
        self.assertEqual(4, equipment.stock)
        self.assertEqual("Cámara IP", equipment.product)
        self.assertEqual(2, catalog_size)
        self.assertEqual((PendingMaterial.STATUS_CREATED, 100), (pending.status, pending.material_id))
        self.assertEqual(100, detail.material_id)

    def test_existing_product_stock_plus_received_must_cover_the_proforma(self):
        with self.session() as session:
            InternalManagementRepository._generate_pending_materials(session, 10, None)
            session.get(TechnicalEquipment, 100).stock = 1
            session.commit()
            pending_id = session.execute(select(PendingMaterial)).scalar_one().id_pending_material

        with self.assertRaises(CustomAPIException) as error:
            self.repository.resolve_pending_material(
                pending_id, {"material_id": 100, "stock": 1}, "internal", "external"
            )
        self.assertIn("debe cubrir la cantidad de la proforma (3)", str(error.exception))

        # Stock actual 1 + recibido 2 alcanza
        self.repository.resolve_pending_material(
            pending_id, {"material_id": 100, "stock": 2}, "internal", "external"
        )
        with self.session() as session:
            self.assertEqual(3, session.get(TechnicalEquipment, 100).stock)

    def test_resolving_with_unknown_product_is_rejected(self):
        with self.session() as session:
            InternalManagementRepository._generate_pending_materials(session, 10, None)
            session.commit()
            pending_id = session.execute(select(PendingMaterial)).scalar_one().id_pending_material

        with self.assertRaises(CustomAPIException) as error:
            self.repository.resolve_pending_material(
                pending_id, {"material_id": 999, "stock": 5}, "internal", "external"
            )
        self.assertEqual(404, error.exception.status_code)
        with self.session() as session:
            self.assertEqual(PendingMaterial.STATUS_PENDING, session.get(PendingMaterial, pending_id).status)


class TestTechnicalPendingMaterials(unittest.TestCase):
    def setUp(self):
        self.repository = sqlite_repository()
        seed(self.repository)

    def session(self):
        return self.repository.db_telearseg.session_factory()

    def save_technical(self, materials, management_id=30):
        with self.session() as session:
            management = session.get(TechnicalTicketManagement, management_id)
            self.repository._save_technical_materials(session, management, materials, "tecnico")
            session.commit()

    def save_quotation(self, items, inspection_id=50):
        with self.session() as session:
            quotation = self.repository.save_sale_quotation(
                session, inspection_id, {"items": items}, "ventas", 1
            )
            session.commit()
            return quotation.id_quote

    def technical_material_id(self):
        with self.session() as session:
            return session.execute(
                select(MaterialTechTicket.id_material).where(MaterialTechTicket.material_id.is_(None))
            ).scalar_one()

    def pendings(self):
        with self.session() as session:
            return session.execute(select(PendingMaterial)).scalars().all()

    @staticmethod
    def new_item(material_tech_ticket_id, quantity=3):
        return {"item": 1, "material_id": None, "is_new": True, "quantity": quantity,
                "description": "Soporte - acero", "model": "SP-2", "base_price": 10,
                "profit_margin": 0.3, "profit_margin_dollar": 3,
                "material_tech_ticket_id": material_tech_ticket_id}

    def checked_items(self):
        with self.session() as session:
            items = session.execute(select(SaleQuotationItem)).scalars().all()
            # Como en la respuesta: sin valor (SQLite no tiene el DEFAULT) es false
            return {item.item_number: bool(item.checked_item) for item in items}

    def test_checked_item_defaults_to_false(self):
        self.save_quotation([{"item": 1, "material_id": 100, "quantity": 1}])

        self.assertEqual({1: False}, self.checked_items())

    def test_checked_item_is_saved_when_sent(self):
        self.save_quotation([
            {"item": 1, "material_id": 100, "quantity": 1, "checked_item": True},
        ])

        self.assertEqual({1: True}, self.checked_items())

    def test_checked_item_is_kept_on_edit_when_not_sent(self):
        self.save_quotation([
            {"item": 1, "material_id": 100, "quantity": 1, "checked_item": True},
            {"item": 2, "material_id": None, "is_labor": True, "quantity": 1, "checked_item": True},
            {"item": 3, "material_id": 200, "quantity": 1},
        ])

        # El producto del catálogo cambia de línea y conserva su valor
        self.save_quotation([
            {"item": 1, "material_id": 200, "quantity": 1},
            {"item": 2, "material_id": None, "is_labor": True, "quantity": 1},
            {"item": 3, "material_id": 100, "quantity": 2},
        ])

        self.assertEqual({1: False, 2: True, 3: True}, self.checked_items())

    def test_checked_item_sent_on_edit_replaces_previous_value(self):
        self.save_quotation([
            {"item": 1, "material_id": 100, "quantity": 1, "checked_item": True},
        ])

        self.save_quotation([
            {"item": 1, "material_id": 100, "quantity": 1, "checked_item": False},
        ])

        self.assertEqual({1: False}, self.checked_items())

    def test_new_technical_material_creates_pending_without_proforma(self):
        self.save_technical([
            {"material_id": 100, "quantity": 2},
            {"material_id": None, "other": "Soporte", "material_description": "acero", "quantity": 3},
        ])

        [pending] = self.pendings()
        self.assertEqual(50, pending.inspection_id)
        self.assertEqual(self.technical_material_id(), pending.material_tech_ticket_id)
        self.assertIsNone(pending.quote_id)
        self.assertEqual("Soporte", pending.name_material)
        self.assertEqual("acero", pending.description)
        self.assertEqual(PendingMaterial.STATUS_PENDING, pending.status)

    def test_technical_edit_keeps_pending_and_removing_material_deletes_it(self):
        self.save_technical([{"material_id": None, "other": "Soporte", "quantity": 3}])
        [before] = self.pendings()
        material_id = self.technical_material_id()

        self.save_technical([{"id_material": material_id, "material_id": None,
                              "other": "Soporte reforzado", "quantity": 5}])
        [after] = self.pendings()
        self.assertEqual(before.id_pending_material, after.id_pending_material)
        self.assertEqual("Soporte reforzado", after.name_material)
        self.assertEqual(5, after.quantity)

        self.save_technical([])
        self.assertEqual([], self.pendings())

    def test_switching_to_catalog_product_deletes_pending(self):
        self.save_technical([{"material_id": None, "other": "Soporte", "quantity": 3}])
        material_id = self.technical_material_id()

        self.save_technical([{"id_material": material_id, "material_id": 100, "quantity": 3}])
        self.assertEqual([], self.pendings())

    def test_proforma_without_the_material_marks_it_removed_and_readding_restores_it(self):
        self.save_technical([{"material_id": None, "other": "Soporte", "quantity": 3}])
        material_id = self.technical_material_id()

        self.save_quotation([])
        [pending] = self.pendings()
        self.assertEqual(PendingMaterial.STATUS_REMOVED, pending.status)

        self.save_quotation([self.new_item(material_id)])
        [pending] = self.pendings()
        self.assertEqual(PendingMaterial.STATUS_PENDING, pending.status)

    def test_approval_links_the_technical_pending_instead_of_duplicating(self):
        self.save_technical([{"material_id": None, "other": "Soporte", "quantity": 2}])
        material_id = self.technical_material_id()
        quote_id = self.save_quotation([self.new_item(material_id, quantity=3)])

        with self.session() as session:
            InternalManagementRepository._generate_pending_materials(session, quote_id, "ventas")
            session.commit()
            item = session.execute(select(SaleQuotationItem)).scalar_one()

        [pending] = self.pendings()
        self.assertEqual(quote_id, pending.quote_id)
        self.assertEqual(item.id_item, pending.quotation_item_id)
        self.assertEqual(material_id, pending.material_tech_ticket_id)
        self.assertEqual(3, pending.quantity)
        self.assertEqual("SP-2", pending.model)
        self.assertEqual(Decimal("10"), pending.base_price)

    def test_resolving_before_proforma_allows_zero_stock_and_updates_technical_and_draft(self):
        self.save_technical([{"material_id": None, "other": "Soporte", "quantity": 3}])
        material_id = self.technical_material_id()
        self.save_quotation([self.new_item(material_id)])
        [pending] = self.pendings()

        equipment_id = self.repository.resolve_pending_material(
            pending.id_pending_material, {"product": "Soporte", "stock": 0, "user": "bodega"},
            "internal", "external",
        )

        with self.session() as session:
            material = session.get(MaterialTechTicket, material_id)
            item = session.execute(select(SaleQuotationItem)).scalar_one()
            pending = session.get(PendingMaterial, pending.id_pending_material)
            equipment = session.get(TechnicalEquipment, equipment_id)
        self.assertEqual(equipment_id, material.material_id)
        self.assertEqual(equipment_id, item.material_id)
        self.assertFalse(item.is_new)
        self.assertEqual(PendingMaterial.STATUS_CREATED, pending.status)
        self.assertEqual(0, equipment.stock)

    def test_resolving_a_removed_pending_is_rejected(self):
        self.save_technical([{"material_id": None, "other": "Soporte", "quantity": 3}])
        self.save_quotation([])
        [pending] = self.pendings()

        with self.assertRaises(CustomAPIException) as error:
            self.repository.resolve_pending_material(
                pending.id_pending_material, {"product": "Soporte", "stock": 3},
                "internal", "external",
            )
        self.assertIn("eliminado de la proforma", str(error.exception))

    def test_quotation_rejects_technical_material_of_another_inspection(self):
        self.save_technical([{"material_id": None, "other": "Soporte", "quantity": 3}],
                            management_id=40)
        material_id = self.technical_material_id()

        with self.assertRaises(CustomAPIException):
            self.save_quotation([self.new_item(material_id)])

    def test_pending_list_includes_technical_pendings_without_proforma(self):
        self.save_technical([{"material_id": None, "other": "Soporte", "quantity": 3}])

        rows = self.repository.get_pending_materials({"inspection_id": 50}, "internal", "external")
        [(pending, quote_number, inspection)] = rows
        self.assertIsNone(quote_number)
        self.assertEqual("INS-50", inspection.code)

        result = InternalManagementUseCase(SimpleNamespace(
            get_pending_materials=lambda *_: rows
        )).get_pending_materials({"inspection_id": "50"}, "internal", "external")
        self.assertEqual("Técnico", result[0]["origin"])
        self.assertEqual("INS-50", result[0]["inspection_code"])


class TestBundleNewProducts(unittest.TestCase):
    """Productos nuevos dentro de materiales varios: agregados por el comercial
    o traídos del registro técnico."""

    def setUp(self):
        self.repository = sqlite_repository()
        seed(self.repository)

    def session(self):
        return self.repository.db_telearseg.session_factory()

    def save_technical(self, materials):
        with self.session() as session:
            management = session.get(TechnicalTicketManagement, 30)
            self.repository._save_technical_materials(session, management, materials, "tecnico")
            session.commit()

    def save_quotation(self, items):
        with self.session() as session:
            quotation = self.repository.save_sale_quotation(
                session, 50, {"items": items}, "ventas", 1
            )
            session.commit()
            return quotation.id_quote

    def approve(self, quote_id):
        with self.session() as session:
            created = InternalManagementRepository._generate_pending_materials(
                session, quote_id, "ventas"
            )
            session.commit()
            return len(created)

    def technical_material_id(self):
        with self.session() as session:
            return session.execute(
                select(MaterialTechTicket.id_material).where(MaterialTechTicket.material_id.is_(None))
            ).scalar_one()

    def pendings(self):
        with self.session() as session:
            return session.execute(select(PendingMaterial)).scalars().all()

    def components(self):
        with self.session() as session:
            return session.execute(
                select(SaleAdditionalMaterials).order_by(SaleAdditionalMaterials.id_extra)
            ).scalars().all()

    @staticmethod
    def bundle(*components):
        return {"item": 1, "is_bundle": True, "quantity": 1, "components": list(components)}

    @staticmethod
    def new_component(quantity=2, material_tech_ticket_id=None):
        return {"material_id": None, "is_new": True, "model": "CE-1",
                "description": "Caja estanca", "quantity": quantity, "base_price": 4,
                "profit_margin": 0.5, "profit_margin_dollar": 2, "total": 12 * quantity / 2,
                "material_tech_ticket_id": material_tech_ticket_id}

    def test_new_component_is_saved_and_generates_pending_on_approval(self):
        quote_id = self.save_quotation([self.bundle(
            {"material_id": 200, "quantity": 5, "is_new": True, "description": "ignorado"},
            self.new_component(),
        )])
        catalog, new = self.components()
        self.assertFalse(catalog.is_new)
        self.assertIsNone(catalog.description)
        self.assertTrue(new.is_new)
        self.assertEqual("Caja estanca", new.description)

        self.assertEqual(1, self.approve(quote_id))
        self.assertEqual(0, self.approve(quote_id))

        [pending] = self.pendings()
        self.assertEqual(quote_id, pending.quote_id)
        self.assertIsNone(pending.quotation_item_id)
        self.assertEqual(new.id_extra, pending.additional_material_id)
        self.assertEqual("Caja estanca", pending.name_material)
        self.assertEqual("CE-1", pending.model)
        self.assertEqual(2, pending.quantity)

    def test_technical_product_in_bundle_links_its_pending(self):
        self.save_technical([{"material_id": None, "other": "Caja", "quantity": 1}])
        material_id = self.technical_material_id()
        quote_id = self.save_quotation([self.bundle(
            self.new_component(quantity=2, material_tech_ticket_id=material_id),
        )])
        [pending] = self.pendings()
        self.assertEqual(PendingMaterial.STATUS_PENDING, pending.status)

        self.approve(quote_id)
        [component] = self.components()
        [pending] = self.pendings()
        self.assertEqual(material_id, pending.material_tech_ticket_id)
        self.assertEqual(component.id_extra, pending.additional_material_id)
        self.assertEqual(2, pending.quantity)

    def test_technical_material_cannot_be_repeated_in_the_proforma(self):
        self.save_technical([{"material_id": None, "other": "Caja", "quantity": 1}])
        material_id = self.technical_material_id()

        with self.assertRaises(CustomAPIException) as error:
            self.save_quotation([
                {"item": 1, "material_id": None, "is_new": True, "quantity": 1,
                 "description": "Caja", "material_tech_ticket_id": material_id},
                {**self.bundle(self.new_component(material_tech_ticket_id=material_id)), "item": 2},
            ])
        self.assertIn("repetido", str(error.exception))

    def test_resolving_technical_pending_before_approval_updates_the_component(self):
        self.save_technical([{"material_id": None, "other": "Caja", "quantity": 1}])
        material_id = self.technical_material_id()
        self.save_quotation([self.bundle(
            self.new_component(material_tech_ticket_id=material_id),
        )])
        [pending] = self.pendings()

        equipment_id = self.repository.resolve_pending_material(
            pending.id_pending_material, {"product": "Caja estanca", "stock": 0, "user": "bodega"},
            "internal", "external",
        )

        [component] = self.components()
        self.assertEqual(equipment_id, component.material_id)
        self.assertFalse(component.is_new)

    def test_new_component_is_delivered_with_its_pending_and_without_stock(self):
        quote_id = self.save_quotation([self.bundle(self.new_component(quantity=2))])
        self.approve(quote_id)
        [component] = self.components()
        [pending] = self.pendings()

        self.repository.post_material_delivery(
            delivery([{"quotation_item_id": None, "additional_material_id": component.id_extra,
                       "quantity": 2}]),
            "internal", "external",
        )
        with self.assertRaises(CustomAPIException):
            self.repository.post_material_delivery(
                delivery([{"quotation_item_id": None, "additional_material_id": component.id_extra,
                           "quantity": 1}]),
                "internal", "external",
            )

        with self.session() as session:
            detail = session.execute(select(MaterialDeliveryDetail)).scalar_one()
        self.assertEqual(pending.id_pending_material, detail.pending_material_id)
        self.assertIsNone(detail.material_id)

        # Con la proforma aprobada el stock debe cubrir la cantidad; descuenta lo entregado
        with self.assertRaises(CustomAPIException):
            self.repository.resolve_pending_material(
                pending.id_pending_material, {"product": "Caja estanca", "stock": 1},
                "internal", "external",
            )
        equipment_id = self.repository.resolve_pending_material(
            pending.id_pending_material, {"product": "Caja estanca", "stock": 5},
            "internal", "external",
        )
        with self.session() as session:
            self.assertEqual(3, session.get(TechnicalEquipment, equipment_id).stock)
            detail = session.execute(select(MaterialDeliveryDetail)).scalar_one()
        self.assertEqual(equipment_id, detail.material_id)


class TestEditApprovedQuotation(unittest.TestCase):
    """Una proforma aprobada puede volver a Comercial y editarse: sus
    pendientes se re-vinculan a las líneas recreadas. SQLite no valida FK
    entre bases adjuntas: se comprueba que ningún pendiente apunte a una
    línea borrada (en Postgres eso hace fallar el DELETE)."""

    def setUp(self):
        self.repository = sqlite_repository()
        seed(self.repository)

    def session(self):
        return self.repository.db_telearseg.session_factory()

    def save_quotation(self, items):
        with self.session() as session:
            quotation = self.repository.save_sale_quotation(
                session, 50, {"items": items}, "ventas", 1
            )
            session.commit()
            return quotation.id_quote

    def approve(self, quote_id):
        with self.session() as session:
            created = InternalManagementRepository._generate_pending_materials(
                session, quote_id, "ventas"
            )
            session.commit()
            return len(created)

    def pendings(self):
        with self.session() as session:
            return session.execute(
                select(PendingMaterial).order_by(PendingMaterial.id_pending_material)
            ).scalars().all()

    def line_of(self, pending):
        with self.session() as session:
            if pending.quotation_item_id is not None:
                line = session.get(SaleQuotationItem, pending.quotation_item_id)
            else:
                line = session.get(SaleAdditionalMaterials, pending.additional_material_id)
        self.assertIsNotNone(line, "el pendiente apunta a una línea borrada")
        return line

    @staticmethod
    def new_item(number, description, quantity=1, model=None):
        return {"item": number, "material_id": None, "is_new": True, "is_labor": False,
                "is_bundle": False, "quantity": quantity, "base_price": 2,
                "model": model, "description": description, "components": []}

    @staticmethod
    def labor(number):
        return {"item": number, "material_id": None, "is_new": False, "is_labor": True,
                "is_bundle": False, "quantity": 1, "model": "M/V",
                "description": "Instalación", "components": []}

    def approved_quotation(self):
        items = [
            self.new_item(1, "CAMARA ANALOGA", model="DS-2CE"),
            self.new_item(2, "FUENTE 12VDC", quantity=2),
            {"item": 3, "is_bundle": True, "quantity": 1, "components": [
                {"material_id": None, "is_new": True, "model": "CE-1",
                 "description": "Caja estanca", "quantity": 4},
            ]},
            self.labor(4),
        ]
        quote_id = self.save_quotation(items)
        self.assertEqual(3, self.approve(quote_id))
        return quote_id, items

    def test_editing_an_approved_quotation_relinks_its_pendings(self):
        quote_id, items = self.approved_quotation()
        before = {p.id_pending_material: p.name_material for p in self.pendings()}

        items[1] = self.new_item(2, "FUENTE 12VDC", quantity=5)
        self.save_quotation(items)

        pendings = self.pendings()
        self.assertEqual(before, {p.id_pending_material: p.name_material for p in pendings})
        for pending in pendings:
            self.assertEqual(quote_id, pending.quote_id)
            self.assertEqual(PendingMaterial.STATUS_PENDING, pending.status)
            self.assertEqual(pending.name_material, self.line_of(pending).description)
        self.assertEqual(5, pendings[1].quantity)
        # Volver a aprobar no duplica
        self.assertEqual(0, self.approve(quote_id))

    def test_reordering_lines_keeps_each_pending_on_its_product(self):
        quote_id, items = self.approved_quotation()
        camera, power = items[0], items[1]
        self.save_quotation([{**power, "item": 1}, {**camera, "item": 2}, *items[2:]])

        for pending in self.pendings():
            self.assertEqual(pending.name_material, self.line_of(pending).description)

    def test_removed_product_marks_its_pending_removed(self):
        quote_id, items = self.approved_quotation()
        self.save_quotation([items[0], items[2], items[3]])

        removed = [p for p in self.pendings() if p.name_material == "FUENTE 12VDC"]
        [pending] = removed
        self.assertEqual(PendingMaterial.STATUS_REMOVED, pending.status)
        self.assertIsNone(pending.quote_id)
        self.assertIsNone(pending.quotation_item_id)

    def test_edit_is_rejected_when_lines_were_delivered(self):
        quote_id, items = self.approved_quotation()
        with self.session() as session:
            line = session.execute(
                select(SaleQuotationItem).where(SaleQuotationItem.sale_quote_id == quote_id,
                                                SaleQuotationItem.item_number == 1)
            ).scalar_one()
            pending = session.execute(
                select(PendingMaterial).where(PendingMaterial.quotation_item_id == line.id_item)
            ).scalar_one()
            history = MaterialDeliveryHistory(task_id=1, quote_id=quote_id, delivered_to="jperez",
                                              status=MaterialDeliveryHistory.STATUS_REGISTERED)
            session.add(history)
            session.flush()
            session.add(MaterialDeliveryDetail(history_id=history.id_history,
                                               quotation_item_id=line.id_item,
                                               pending_material_id=pending.id_pending_material,
                                               quantity_delivered=1))
            session.commit()

        with self.assertRaises(CustomAPIException) as error:
            self.save_quotation(items)
        self.assertEqual(400, error.exception.status_code)


class FakeDeliveryRepository:
    def __init__(self):
        self.delivery = None

    def post_material_delivery(self, data, internal, external):
        self.delivery = data
        return 1

    def get_project_materials(self, task_id, internal, external):
        pending = SimpleNamespace(
            id_pending_material=9, status="Pendiente", name_material="Soporte",
            description=None, model="SP-1",
            quantity=Decimal("3.00"), base_price=Decimal("10.00"), profit_margin=Decimal("0.30"),
            profit_margin_dollar=Decimal("3.00"), material_id=None,
        )
        bundle_pending = SimpleNamespace(
            id_pending_material=10, status="Pendiente", name_material="Caja estanca",
            description=None, model=None, quantity=Decimal("2.00"), base_price=None,
            profit_margin=None, profit_margin_dollar=None, material_id=None,
        )
        return {
            "task": SimpleNamespace(id_task=task_id),
            "quotation": SimpleNamespace(id_quote=10, quote_number="PRF-10"),
            "items": [
                SimpleNamespace(id_item=1, item_number=1, material_id=100, is_labor=False,
                                is_bundle=False, quantity=Decimal("4.00"), description=None, model=None),
                SimpleNamespace(id_item=2, item_number=2, material_id=None, is_labor=False,
                                is_bundle=False, quantity=Decimal("3.00"), description="Soporte", model="SP-1"),
                SimpleNamespace(id_item=3, item_number=3, material_id=None, is_labor=True,
                                is_bundle=False, quantity=Decimal("1.00"), description="Instalación", model=None),
                SimpleNamespace(id_item=4, item_number=4, material_id=None, is_labor=False,
                                is_bundle=True, quantity=Decimal("1.00"), description=None, model=None),
            ],
            "components": [
                SimpleNamespace(id_extra=7, quotation_item_id=4, material_id=200, quantity=Decimal("20.00"),
                                description=None, model=None),
                SimpleNamespace(id_extra=8, quotation_item_id=4, material_id=None, quantity=Decimal("2.00"),
                                description="Caja estanca", model=None),
            ],
            "pendings": {("item", 2): pending, ("additional", 8): bundle_pending},
            "equipment": {
                100: SimpleNamespace(product="Cámara IP", model="CAM", code="C-1", unit="Unid.", stock=5),
                200: SimpleNamespace(product="Conector RJ45", model=None, code="R-1", unit="Unid.", stock=30),
            },
            "delivered": {("item", 1): 3, ("additional", 7): 20},
            "histories": [
                SimpleNamespace(id_history=5, delivered_to="jperez", created_by="bodega",
                                created_at=None, observation=None, status="Registrada"),
            ],
            "details": [
                SimpleNamespace(history_id=5, quotation_item_id=1, additional_material_id=None,
                                material_id=100, pending_material_id=None, quantity_delivered=3),
            ],
            "technicians": ["jperez"],
            "fullnames": {"jperez": "Juan Pérez"},
        }


class TestMaterialDeliveryUseCase(unittest.TestCase):
    def setUp(self):
        self.repository = FakeDeliveryRepository()
        self.use_case = InternalManagementUseCase(self.repository)

    def test_project_materials_skip_labor_and_expand_bundles(self):
        result = self.use_case.get_project_materials(1, "internal", "external")
        materials = {material["key"]: material for material in result["materials"]}

        self.assertEqual(["item-1", "item-2", "additional-7", "additional-8"], list(materials))
        self.assertEqual(1, materials["item-1"]["pending"])
        self.assertEqual(5, materials["item-1"]["stock"])
        self.assertIsNone(materials["item-2"]["stock"])
        self.assertTrue(materials["item-2"]["is_new"])
        self.assertEqual(9, materials["item-2"]["pending_material"]["id_pending_material"])
        self.assertEqual(0, materials["additional-7"]["pending"])
        self.assertEqual("Materiales varios (ítem 4)", materials["additional-7"]["group"])
        self.assertFalse(materials["additional-7"]["is_new"])
        self.assertEqual("Caja estanca", materials["additional-8"]["product"])
        self.assertIsNone(materials["additional-8"]["stock"])
        self.assertEqual(10, materials["additional-8"]["pending_material"]["id_pending_material"])
        self.assertEqual([{"user": "jperez", "fullname_user": "Juan Pérez"}], result["technicians"])
        self.assertEqual("Juan Pérez", result["deliveries"][0]["technician_name"])
        self.assertEqual("item-1", result["deliveries"][0]["items"][0]["key"])

    def test_delivery_quantities_must_be_integers(self):
        with self.assertRaises(CustomAPIException):
            self.use_case.post_material_delivery(
                {"task_id": 1, "delivered_to": "jperez",
                 "items": [{"quotation_item_id": 1, "quantity": 1.5}]},
                "internal", "external",
            )

    def test_delivery_requires_technician_and_distinct_materials(self):
        with self.assertRaises(CustomAPIException):
            self.use_case.post_material_delivery(
                {"task_id": 1, "items": [{"quotation_item_id": 1, "quantity": 1}]},
                "internal", "external",
            )
        with self.assertRaises(CustomAPIException):
            self.use_case.post_material_delivery(
                {"task_id": 1, "delivered_to": "jperez", "items": [
                    {"quotation_item_id": 1, "quantity": 1},
                    {"quotation_item_id": 1, "quantity": 2},
                ]},
                "internal", "external",
            )

    def test_delivery_normalizes_the_payload(self):
        self.use_case.post_material_delivery(
            {"task_id": "1", "delivered_to": " jperez ", "observation": "  ",
             "items": [{"additional_material_id": 7, "quantity": 2.0}], "user": "bodega"},
            "internal", "external",
        )

        self.assertEqual({
            "task_id": 1,
            "delivered_to": "jperez",
            "observation": None,
            "items": [{"quotation_item_id": None, "additional_material_id": 7, "quantity": 2}],
            "user": "bodega",
        }, self.repository.delivery)

    def test_resolve_requires_integer_stock(self):
        with self.assertRaises(CustomAPIException):
            self.use_case.resolve_pending_material(
                9, {"product": "Soporte", "stock": 2.5}, "internal", "external"
            )

    def test_resolve_with_existing_product_does_not_require_product_data(self):
        repository = MagicMock()
        use_case = InternalManagementUseCase(repository)

        use_case.resolve_pending_material(
            "9", {"material_id": "100", "stock": 0, "product": "ignorado", "user": "bodega"},
            "internal", "external",
        )

        repository.resolve_pending_material.assert_called_once_with(
            9, {"material_id": 100, "stock": 0, "user": "bodega"}, "internal", "external"
        )
        with self.assertRaises(CustomAPIException):
            use_case.resolve_pending_material(9, {"material_id": "x", "stock": 0}, "i", "e")


if __name__ == "__main__":
    unittest.main()
