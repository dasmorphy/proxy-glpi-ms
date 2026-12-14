"""Cambios del técnico en los materiales de un registro devuelto: se registran
al guardar y pasan a la proforma al volver a aprobar (sección 6 de
docs/logica-negocio.md)."""
from decimal import Decimal
import unittest

from sqlalchemy import select

from swagger_server.exception.custom_error_exception import CustomAPIException
from swagger_server.models.db.commercial_followup import CommercialFollowup
from swagger_server.models.db.commercial_ticket_management import CommercialTicketManagement
from swagger_server.models.db.inspection_technical import InspectionTechnical
from swagger_server.models.db.material_tech_ticket import MaterialTechTicket
from swagger_server.models.db.pending_material import PendingMaterial
from swagger_server.models.db.sale_additional_materials import SaleAdditionalMaterials
from swagger_server.models.db.sale_quotation import SaleQuotation
from swagger_server.models.db.sale_quotation_item import SaleQuotationItem
from swagger_server.models.db.sale_quotation_version import SaleQuotationVersion
from swagger_server.models.db.technical_equipment import TechnicalEquipment
from swagger_server.models.db.technical_material_change import TechnicalMaterialChange
from swagger_server.models.db.technical_ticket_management import TechnicalTicketManagement
from swagger_server.test.test_return_to_commercial import sqlite_repository
from swagger_server.uses_cases.internal_management_use_case import (
    InternalManagementUseCase,
)

ADDED = TechnicalMaterialChange.ACTION_ADDED
MODIFIED = TechnicalMaterialChange.ACTION_MODIFIED
REMOVED = TechnicalMaterialChange.ACTION_REMOVED

# Materiales actuales del técnico, como los envía el front al guardar
CAMERA = {"id_material": 30, "material_id": 100, "quantity": 2}
SENSOR = {"id_material": 31, "other": "Sensor", "quantity": 1}
SWITCH = {"id_material": 32, "material_id": 200, "quantity": 5}
CABLE = {"id_material": 33, "other": "Cable", "quantity": 10}
# Creado al devolver para el componente Switch de materiales varios (línea 61)
SWITCH_EXTRA = {"id_material": 34, "material_id": 200, "quantity": 1}


class TestTechnicalMaterialSync(unittest.TestCase):
    def setUp(self):
        self.repository = sqlite_repository()
        # public.users no existe en SQLite
        self.repository._find_user_id = lambda session, username: None
        with self.session() as session:
            session.add_all([
                InspectionTechnical(id_inspection=45, code="AST-45", type="Asistencia",
                                    status="Listo para cotizar",
                                    management_area="Comercial", next_area="Financiera"),
                TechnicalTicketManagement(id_management_technical=4, inspection_id=45,
                                          status="Aprobado", is_field_record=False),
                MaterialTechTicket(id_material=30, tech_ticket=4, material_id=100, quantity=2),
                MaterialTechTicket(id_material=31, tech_ticket=4, other="Sensor", quantity=1),
                MaterialTechTicket(id_material=32, tech_ticket=4, material_id=200, quantity=5),
                MaterialTechTicket(id_material=33, tech_ticket=4, other="Cable", quantity=10),
                TechnicalEquipment(id_equipment=100, product="Cámara", base_price=10,
                                   profit_margin=Decimal("0.2")),
                TechnicalEquipment(id_equipment=200, product="Switch", base_price=4,
                                   profit_margin=Decimal("0.5")),
                TechnicalEquipment(id_equipment=300, product="Antena"),
                PendingMaterial(id_pending_material=1, inspection_id=45,
                                material_tech_ticket_id=31, name_material="Sensor",
                                quantity=1, status=PendingMaterial.STATUS_PENDING),
                CommercialTicketManagement(id_management_commercial=9, ticket_id=45,
                                           status_id=7, quoted_amount=Decimal("193.20")),
                SaleQuotation(id_quote=15, inspection_id=45, quote_number="104-15",
                              iva_rate=Decimal("0.15"), subtotal=Decimal("168"),
                              iva=Decimal("25.20"), total=Decimal("193.20")),
                # Cámara vinculada a su material del técnico
                SaleQuotationItem(id_item=50, sale_quote_id=15, item_number=1, material_id=100,
                                  material_tech_ticket_id=30, quantity=2, base_price=10,
                                  profit_margin_dollar=Decimal("2.5"), total=25,
                                  checked_item=True),
                # Producto nuevo del técnico con el precio que puso Comercial
                SaleQuotationItem(id_item=51, sale_quote_id=15, item_number=2, is_new=True,
                                  material_tech_ticket_id=31, description="Sensor", quantity=1,
                                  base_price=50, profit_margin_dollar=10, total=60,
                                  checked_item=True),
                # Proforma armada antes del vínculo: catálogo sin material_tech_ticket_id
                SaleQuotationItem(id_item=52, sale_quote_id=15, item_number=3, material_id=200,
                                  quantity=5, base_price=4, profit_margin_dollar=4, total=40,
                                  checked_item=True),
                # Mano de obra de Comercial
                SaleQuotationItem(id_item=53, sale_quote_id=15, item_number=4, is_labor=True,
                                  description="Instalación", quantity=1, base_price=15,
                                  profit_margin_dollar=0, total=15, checked_item=True),
                SaleQuotationItem(id_item=54, sale_quote_id=15, item_number=5, is_bundle=True,
                                  quantity=1, base_price=10, profit_margin_dollar=10,
                                  total=28, checked_item=True),
                SaleAdditionalMaterials(id_extra=60, sale_quote_id=15, quotation_item_id=54,
                                        is_new=True, description="Cable",
                                        material_tech_ticket_id=33, quantity=10, base_price=1,
                                        profit_margin_dollar=1, total=20),
                SaleAdditionalMaterials(id_extra=61, sale_quote_id=15, quotation_item_id=54,
                                        material_id=200, quantity=1, base_price=4,
                                        profit_margin_dollar=4, total=8),
            ])
            session.commit()
        self.repository.return_to_technical(
            {"inspection_id": 45, "reason": "Faltan materiales", "user": "asesor"}, None, None
        )

    def session(self):
        return self.repository.db_telearseg.session_factory()

    def save_technical(self, materials):
        self.repository.update_ticket_technical(
            {"inspection_id": 45, "user": "tecnico", "materials": materials}, None, None
        )

    def approve_technical(self):
        self.repository.approve_technical_inspection(
            {"id_inspection": 45, "user": "jefe"}, None, None
        )

    def items(self, session):
        return session.execute(
            select(SaleQuotationItem)
            .where(SaleQuotationItem.sale_quote_id == 15)
            .order_by(SaleQuotationItem.item_number)
        ).scalars().all()

    def changes(self, session):
        return session.execute(
            select(TechnicalMaterialChange).order_by(TechnicalMaterialChange.id_change)
        ).scalars().all()

    def followups(self, session):
        return [
            followup.observations
            for followup in session.execute(
                select(CommercialFollowup).order_by(CommercialFollowup.id_followup)
            ).scalars().all()
        ]

    def test_return_copies_quotation_lines_to_technical(self):
        with self.session() as session:
            materials = session.execute(
                select(MaterialTechTicket).order_by(MaterialTechTicket.id_material)
            ).scalars().all()
            self.assertEqual(
                [(30, 100, None, 2), (31, None, "Sensor", 1), (32, 200, None, 5),
                 (33, None, "Cable", 10), (34, 200, None, 1)],
                [(m.id_material, m.material_id, m.other, m.quantity) for m in materials],
            )
            # La línea sin vínculo toma el material del técnico del mismo producto;
            # el componente, uno nuevo. La mano de obra no pasa al técnico.
            self.assertEqual(32, session.get(SaleQuotationItem, 52).material_tech_ticket_id)
            self.assertEqual(34, session.get(SaleAdditionalMaterials, 61).material_tech_ticket_id)
            self.assertIsNone(session.get(SaleQuotationItem, 53).material_tech_ticket_id)
            self.assertEqual([], self.changes(session))

    def test_return_copies_commercial_new_product_and_its_pending(self):
        with self.session() as session:
            session.add_all([
                InspectionTechnical(id_inspection=47, code="INS-47", type="Inspección",
                                    status="Listo para cotizar",
                                    management_area="Comercial", next_area="Financiera"),
                TechnicalTicketManagement(id_management_technical=7, inspection_id=47,
                                          status="Aprobado", is_field_record=False),
                CommercialTicketManagement(id_management_commercial=11, ticket_id=47,
                                           status_id=7),
                SaleQuotation(id_quote=17, inspection_id=47, quote_number="104-17"),
                # Comercial lo agregó y la proforma se aprobó antes: ya tiene pendiente
                SaleQuotationItem(id_item=70, sale_quote_id=17, item_number=1, is_new=True,
                                  description="Rack", model="R-1", quantity=2, base_price=30,
                                  profit_margin_dollar=5, total=70, checked_item=True),
                SaleQuotationItem(id_item=71, sale_quote_id=17, item_number=2, material_id=100,
                                  quantity=3, base_price=10, profit_margin_dollar=2.5,
                                  total=Decimal("37.5")),
                PendingMaterial(id_pending_material=5, inspection_id=47, quote_id=17,
                                quotation_item_id=70, name_material="Rack", quantity=2,
                                status=PendingMaterial.STATUS_PENDING),

                # Producto nuevo del técnico copiado sin vínculo por el merge anterior
                MaterialTechTicket(id_material=82, tech_ticket=7, other="Canaleta 20x12",
                                   quantity=3),
                SaleQuotationItem(id_item=72, sale_quote_id=17, item_number=3, is_new=True,
                                  description="canaleta  20x12 ", quantity=4, base_price=2,
                                  profit_margin_dollar=1, total=12),
                # Del técnico, pero Comercial los quitó de la proforma
                MaterialTechTicket(id_material=80, tech_ticket=7, material_id=300, quantity=1),
                MaterialTechTicket(id_material=81, tech_ticket=7, other="Poste", quantity=1),
                PendingMaterial(id_pending_material=6, inspection_id=47,
                                material_tech_ticket_id=81, name_material="Poste", quantity=1,
                                status=PendingMaterial.STATUS_REMOVED),
            ])
            session.commit()
        self.repository.return_to_technical(
            {"inspection_id": 47, "reason": "Revisar", "user": "asesor"}, None, None
        )

        with self.session() as session:
            canaleta = session.get(MaterialTechTicket, 82)
            self.assertEqual((82, 4), (session.get(SaleQuotationItem, 72).material_tech_ticket_id,
                                       canaleta.quantity))
            rack, camera = session.execute(
                select(MaterialTechTicket)
                .where(MaterialTechTicket.tech_ticket == 7,
                       MaterialTechTicket.id_material != 82)
                .order_by(MaterialTechTicket.id_material)
            ).scalars().all()
            self.assertEqual((None, "Rack", 2), (rack.material_id, rack.other, rack.quantity))
            self.assertEqual((100, 3), (camera.material_id, camera.quantity))
            self.assertEqual(rack.id_material, session.get(PendingMaterial, 5).material_tech_ticket_id)
            # Lo que Comercial quitó sale del registro técnico (y su pendiente sin proforma)
            self.assertIsNone(session.get(MaterialTechTicket, 80))
            self.assertIsNone(session.get(MaterialTechTicket, 81))
            self.assertIsNone(session.get(PendingMaterial, 6))
            ids = rack.id_material, camera.id_material

        # El técnico solo cambia la cantidad del rack: no se duplica su pendiente
        self.repository.update_ticket_technical(
            {"inspection_id": 47, "user": "tecnico", "materials": [
                {"id_material": ids[0], "other": "Rack", "quantity": 4},
                {"id_material": ids[1], "material_id": 100, "quantity": 3},
                {"id_material": 82, "other": "Canaleta 20x12", "quantity": 4},
            ]},
            None, None,
        )
        self.repository.approve_technical_inspection(
            {"id_inspection": 47, "user": "jefe"}, None, None
        )
        with self.session() as session:
            rack_line = session.get(SaleQuotationItem, 70)
            self.assertEqual((Decimal("4"), Decimal("140"), "R-1", False),
                             (rack_line.quantity, rack_line.total, rack_line.model,
                              rack_line.checked_item))
            self.assertEqual(Decimal("37.5"), session.get(SaleQuotationItem, 71).total)
            self.assertEqual(
                [(5, Decimal("4"))],
                [(pending.id_pending_material, Decimal(str(pending.quantity)))
                 for pending in session.execute(
                     select(PendingMaterial).where(
                         PendingMaterial.material_tech_ticket_id == ids[0]
                     )
                 ).scalars().all()],
            )

    def test_changes_are_logged_and_applied_on_approval(self):
        self.save_technical([
            {**CAMERA, "quantity": 3},
            SWITCH,
            {**CABLE, "quantity": 12},
            SWITCH_EXTRA,
            # Mismo producto que ya tiene la proforma: va como línea aparte
            {"material_id": 100, "quantity": 1},
            {"other": "Router", "quantity": 2},
        ])  # SENSOR quitado

        with self.session() as session:
            self.assertEqual(
                [(MODIFIED, 30, 2, 3), (MODIFIED, 33, 10, 12), (ADDED, None, None, 1),
                 (ADDED, None, None, 2), (REMOVED, 31, 1, None)],
                [
                    (change.action,
                     change.material_tech_ticket_id if change.action != ADDED else None,
                     change.previous_quantity, change.quantity)
                    for change in self.changes(session)
                ],
            )
            removed = self.changes(session)[-1]
            self.assertEqual((51, "Sensor"), (removed.quotation_item_id, removed.previous_description))
            # Hasta la aprobación la proforma no cambia
            self.assertEqual(5, len(self.items(session)))
            self.assertIsNone(self.changes(session)[0].applied_at)

        self.approve_technical()

        with self.session() as session:
            items = self.items(session)
            self.assertEqual([1, 2, 3, 4, 5, 6], [item.item_number for item in items])
            camera, switch, labor, bundle, new_camera, router = items
            self.assertEqual((Decimal("3"), Decimal("37.50"), False),
                             (camera.quantity, camera.total, camera.checked_item))
            # Lo que el técnico no tocó conserva lo de Comercial
            self.assertEqual((Decimal("40"), True), (switch.total, switch.checked_item))
            self.assertTrue(labor.checked_item)
            self.assertIsNone(session.get(SaleQuotationItem, 51))
            # Materiales varios: el componente cambia y el grupo se recalcula
            self.assertEqual((Decimal("12"), Decimal("24")),
                             (session.get(SaleAdditionalMaterials, 60).quantity,
                              session.get(SaleAdditionalMaterials, 60).total))
            self.assertEqual((Decimal("32"), Decimal("16"), Decimal("16"), False),
                             (bundle.total, bundle.base_price, bundle.profit_margin_dollar,
                              bundle.checked_item))
            # Agregados: catálogo con su precio, producto nuevo sin precio
            self.assertEqual(
                (100, False, Decimal("10"), Decimal("2.5"), Decimal("12.5"), False),
                (new_camera.material_id, new_camera.is_new, new_camera.base_price,
                 new_camera.profit_margin_dollar, new_camera.total, new_camera.checked_item),
            )
            self.assertIsNotNone(new_camera.material_tech_ticket_id)
            self.assertEqual((None, True, "Router", None, None),
                             (router.material_id, router.is_new, router.description,
                              router.base_price, router.total))

            quotation = session.get(SaleQuotation, 15)
            # 37.50 + 40 + 15 + 32 + 12.50 (+ Router sin precio)
            self.assertEqual((Decimal("137"), Decimal("20.55"), Decimal("157.55")),
                             (quotation.subtotal, quotation.iva, quotation.total))
            self.assertEqual(Decimal("157.55"),
                             session.get(CommercialTicketManagement, 9).quoted_amount)

            self.assertTrue(all(change.applied_at for change in self.changes(session)))
            self.assertEqual("jefe", self.changes(session)[0].applied_by)
            self.assertEqual(
                ["Devuelto a Técnico: Faltan materiales",
                 "Aprobado nuevamente por Técnico; revisar la proforma",
                 "Técnico cambió la cantidad de Cámara de 2 a 3",
                 "Técnico cambió la cantidad de Cable de 10 a 12",
                 "Técnico agregó Cámara (cantidad 1)",
                 "Técnico agregó Router (cantidad 2)",
                 "Técnico quitó Sensor (cantidad 1)"],
                self.followups(session),
            )
            # Los productos nuevos de la proforma quedan Pendiente; el quitado ya no tiene
            self.assertEqual(
                [("Cable", PendingMaterial.STATUS_PENDING),
                 ("Router", PendingMaterial.STATUS_PENDING)],
                [(pending.name_material, pending.status)
                 for pending in session.execute(
                     select(PendingMaterial).order_by(PendingMaterial.name_material)
                 ).scalars().all()],
            )

    def test_legacy_line_without_link_is_found_by_product(self):
        self.save_technical([CAMERA, SENSOR, {**SWITCH, "quantity": 7}, CABLE, SWITCH_EXTRA])
        self.approve_technical()

        with self.session() as session:
            switch = session.get(SaleQuotationItem, 52)
            self.assertEqual((Decimal("7"), Decimal("56"), False, 32),
                             (switch.quantity, switch.total, switch.checked_item,
                              switch.material_tech_ticket_id))
            # El componente del mismo producto no se toca
            self.assertEqual(Decimal("1"), session.get(SaleAdditionalMaterials, 61).quantity)

    def test_product_change_takes_catalog_prices(self):
        self.save_technical([CAMERA, {"id_material": 31, "material_id": 300, "quantity": 1},
                             SWITCH, CABLE, SWITCH_EXTRA])
        self.approve_technical()

        with self.session() as session:
            [change] = self.changes(session)
            self.assertEqual(("Sensor", "Antena"), (change.previous_description, change.description))
            line = session.get(SaleQuotationItem, 51)
            self.assertEqual((300, False, None, None, None),
                             (line.material_id, line.is_new, line.description,
                              line.base_price, line.total))
            self.assertIn("Técnica cambió Sensor (cantidad 1) por Antena (cantidad 1)",
                          self.followups(session))

    def test_added_then_removed_before_approval_leaves_no_line(self):
        self.save_technical([CAMERA, SENSOR, SWITCH, CABLE, SWITCH_EXTRA, {"other": "Router", "quantity": 2}])
        with self.session() as session:
            router_id = session.execute(
                select(MaterialTechTicket.id_material).where(MaterialTechTicket.other == "Router")
            ).scalar_one()
        self.save_technical([CAMERA, SENSOR, SWITCH, CABLE, SWITCH_EXTRA])
        self.approve_technical()

        with self.session() as session:
            self.assertEqual(5, len(self.items(session)))
            self.assertEqual(Decimal("193.20"), session.get(SaleQuotation, 15).total)
            self.assertEqual([ADDED, REMOVED], [change.action for change in self.changes(session)
                                                if change.material_tech_ticket_id == router_id])

    def test_applied_changes_create_quotation_version(self):
        self.save_technical([CAMERA, SENSOR, {**SWITCH, "quantity": 7}, CABLE, SWITCH_EXTRA])
        self.approve_technical()

        with self.session() as session:
            [version] = session.execute(select(SaleQuotationVersion)).scalars().all()
            self.assertEqual((15, 1, "jefe"),
                             (version.quote_id, version.version_number, version.created_by))
            self.assertEqual(session.get(SaleQuotation, 15).total, version.total)

    def test_unchanged_save_logs_nothing(self):
        self.save_technical([CAMERA, SENSOR, SWITCH, CABLE, SWITCH_EXTRA])
        self.approve_technical()
        with self.session() as session:
            self.assertEqual([], self.changes(session))
            self.assertEqual(Decimal("193.20"), session.get(SaleQuotation, 15).total)
            # Sin cambios del técnico la proforma no cambia: no hay versión
            self.assertEqual([], session.execute(select(SaleQuotationVersion)).scalars().all())

    def test_without_quotation_nothing_is_logged(self):
        with self.session() as session:
            session.add_all([
                InspectionTechnical(id_inspection=46, code="INS-46", management_area="Técnica"),
                TechnicalTicketManagement(id_management_technical=5, inspection_id=46,
                                          is_field_record=False),
            ])
            session.commit()
        self.repository.update_ticket_technical(
            {"inspection_id": 46, "user": "tecnico",
             "materials": [{"material_id": 100, "quantity": 1}]},
            None, None,
        )
        with self.session() as session:
            self.assertEqual([], self.changes(session))

    def test_commercial_approval_is_blocked_with_unpriced_lines(self):
        self.save_technical([CAMERA, SENSOR, SWITCH, CABLE, SWITCH_EXTRA, {"other": "Router", "quantity": 2},
                             {"material_id": 300, "quantity": 1}])
        self.approve_technical()

        with self.assertRaises(CustomAPIException) as error:
            self.repository.update_ticket_commercial(
                {"inspection_id": 45, "status_id": 5, "user": "asesor"}, None, None
            )
        self.assertEqual(400, error.exception.status_code)
        self.assertIn("sin precio: Router, Antena", str(error.exception))
        with self.session() as session:
            self.assertEqual(7, session.get(CommercialTicketManagement, 9).status_id)

    def test_changes_endpoint_lists_latest_first(self):
        self.save_technical([{**CAMERA, "quantity": 3}, SENSOR, SWITCH, CABLE, SWITCH_EXTRA])
        use_case = InternalManagementUseCase(self.repository)

        [change] = use_case.get_technical_material_changes(45, None, None)
        self.assertEqual(
            (MODIFIED, "Cámara", 2, 3, False),
            (change["action"], change["description"], change["previous_quantity"],
             change["quantity"], change["applied"]),
        )
        self.approve_technical()
        self.assertTrue(use_case.get_technical_material_changes(45, None, None)[0]["applied"])


if __name__ == "__main__":
    unittest.main()
