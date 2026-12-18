"""Tablero de trabajos (sección 9 de docs/logica-negocio.md)."""
from datetime import date, timedelta
from types import SimpleNamespace
import unittest
import uuid

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from swagger_server.exception.custom_error_exception import CustomAPIException
from swagger_server.models.db import Base
from swagger_server.models.db.client_projects import Client
from swagger_server.models.db.inspection_technical import InspectionTechnical
from swagger_server.models.db.location import ClientLocation
from swagger_server.models.db.work_item import WorkItem, WorkItemEvent
from swagger_server.repository.internal_management_repository import InternalManagementRepository
from swagger_server.repository.work_item_repository import WorkItemRepository
from swagger_server.uses_cases.work_item_use_case import WorkItemUseCase

TABLES = [
    Client.__table__,
    ClientLocation.__table__,
    InspectionTechnical.__table__,
    WorkItem.__table__,
    WorkItemEvent.__table__,
]

TECH_USER = uuid.UUID("11111111-1111-1111-1111-111111111111")
OTHER_USER = uuid.UUID("22222222-2222-2222-2222-222222222222")
# public.users no existe en SQLite: _find_users se reemplaza con estos usuarios
USERS = {TECH_USER: ("lpacheco", "Luis Pacheco"), OTHER_USER: ("jvera", "Jorge Vera")}

ADMIN = {"role": "admin_tlsg", "user": "admin"}
JEFE_TECNICO = {"role": "jefe_tecnico", "user": "crivas"}
COORDINADOR = {"role": "coordinador_tecnico", "user": "amolina"}
JEFE_COMERCIAL = {"role": "jefe_comercial", "user": "rvelez"}
JEFE_CONTABLE = {"role": "jefe_contable", "user": "sortiz"}
TECNICO = {"role": "tecnico", "user": "lpacheco", "user_id": str(TECH_USER)}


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

    Base.metadata.create_all(engine, tables=TABLES)
    repository = WorkItemRepository.__new__(WorkItemRepository)
    repository.db_telearseg = SimpleNamespace(session_factory=sessionmaker(engine))
    repository._find_users = lambda session, ids: {i: USERS[i] for i in ids if i in USERS}
    return repository


class WorkItemTestCase(unittest.TestCase):
    def setUp(self):
        self.repository = sqlite_repository()
        self.use_case = WorkItemUseCase(self.repository)
        with self.session() as session:
            session.add_all([
                Client(id_client=1, name="EXPALSA", client_company_id=1),
                Client(id_client=2, name="Omarsa", client_company_id=2),
                ClientLocation(id_location=10, client_id=1, name="Camelmar"),
                ClientLocation(id_location=20, client_id=2, name="Gabarras"),
                InspectionTechnical(id_inspection=45, code="SOP-2026-0045", type="Soporte", client_id=1),
                InspectionTechnical(id_inspection=46, code="SOP-2026-0046", type="Soporte", client_id=2),
            ])
            session.commit()

    def session(self):
        return self.repository.db_telearseg.session_factory()

    def create(self, actor, **fields):
        data = {
            "client_id": 1,
            "location_id": 10,
            "title": "Instalación cámara PTZ P5",
            "priority": "Alta",
            "commitment_date": (date.today() + timedelta(days=10)).isoformat(),
            **fields,
            **actor,
        }
        return self.use_case.create_work_item(data, "i", "e")["id_work_item"]

    def detail(self, id_work_item, actor=ADMIN):
        return self.use_case.get_work_item(id_work_item, actor, "i", "e")

    def move(self, id_work_item, actor, status, **extra):
        return self.use_case.change_status(id_work_item, {"status": status, **extra, **actor}, "i", "e")

    def assert_error(self, status_code, fn, *args, **kwargs):
        with self.assertRaises(CustomAPIException) as ctx:
            fn(*args, **kwargs)
        self.assertEqual(ctx.exception.status_code, status_code, str(ctx.exception))
        return str(ctx.exception)


class TestCreateAndVisibility(WorkItemTestCase):
    def test_jefe_crea_en_su_propio_rol(self):
        # Aunque envíe otro rol, el jefe siempre crea para su tablero
        id_work_item = self.create(JEFE_TECNICO, assigned_role="jefe_comercial", assignee_id=str(TECH_USER))
        item = self.detail(id_work_item)
        self.assertEqual(item["assigned_role"], "jefe_tecnico")
        self.assertEqual(item["area_name"], "Técnico")
        self.assertEqual(item["status"], "Pendiente de ejecutar")
        self.assertEqual(item["assignee_name"], "Luis Pacheco")
        self.assertTrue(item["code"].startswith("TRB-"))
        self.assertEqual(item["client_name"], "EXPALSA")
        self.assertEqual(item["location_name"], "Camelmar")
        self.assertEqual([e["event_type"] for e in item["events"]], ["created"])

    def test_rol_sin_tablero_no_crea(self):
        self.assert_error(403, self.create, TECNICO)

    def test_ubicacion_de_otro_cliente(self):
        self.assert_error(400, self.create, JEFE_TECNICO, location_id=20)

    def test_admin_crea_por_asignar(self):
        id_work_item = self.create(ADMIN)
        self.assertEqual(self.detail(id_work_item)["status"], "Por asignar")
        # Ningún jefe lo ve hasta que tenga rol
        self.assertEqual(self.use_case.get_work_items(JEFE_TECNICO, "i", "e"), [])

    def test_visibilidad_por_rol(self):
        id_work_item = self.create(JEFE_TECNICO, assignee_id=str(TECH_USER))
        ids = lambda actor: [i["id_work_item"] for i in self.use_case.get_work_items(actor, "i", "e")]

        self.assertEqual(ids(ADMIN), [id_work_item])
        self.assertEqual(ids(JEFE_TECNICO), [id_work_item])
        self.assertEqual(ids(COORDINADOR), [id_work_item])  # alias de jefe_tecnico
        self.assertEqual(ids(TECNICO), [id_work_item])  # es el responsable
        self.assertEqual(ids(JEFE_COMERCIAL), [])
        self.assert_error(404, self.detail, id_work_item, JEFE_COMERCIAL)

        item = self.use_case.get_work_items(TECNICO, "i", "e")[0]
        self.assertFalse(item["can_manage"])
        self.assertTrue(item["can_follow_up"])

    def test_role_obligatorio(self):
        self.assert_error(400, self.use_case.get_work_items, {}, "i", "e")


class TestStatus(WorkItemTestCase):
    def test_salir_de_por_asignar_exige_rol(self):
        id_work_item = self.create(ADMIN)
        self.assert_error(400, self.move, id_work_item, ADMIN, "Programado")
        self.move(id_work_item, ADMIN, "Programado", assigned_role="proyectos")
        item = self.detail(id_work_item)
        self.assertEqual((item["status"], item["assigned_role"]), ("Programado", "proyectos"))
        self.assertIn("area", [e["event_type"] for e in item["events"]])

    def test_no_se_vuelve_a_por_asignar(self):
        id_work_item = self.create(JEFE_TECNICO)
        self.assert_error(400, self.move, id_work_item, JEFE_TECNICO, "Por asignar")

    def test_bloqueado_exige_nota_y_comparte_con_rol_en_espera(self):
        id_work_item = self.create(JEFE_TECNICO)
        self.assert_error(400, self.move, id_work_item, JEFE_TECNICO, "En validación")
        self.move(id_work_item, JEFE_TECNICO, "En validación",
                  note="Falta aprobación de compra", waiting_role="jefe_contable")

        item = self.detail(id_work_item)
        self.assertEqual(item["current_situation"], "Falta aprobación de compra")
        self.assertEqual(item["waiting_area_name"], "Contabilidad")

        # Contabilidad lo ve y puede moverlo, pero no editarlo
        contable = self.use_case.get_work_items(JEFE_CONTABLE, "i", "e")
        self.assertEqual([i["id_work_item"] for i in contable], [id_work_item])
        self.assertFalse(contable[0]["can_manage"])
        self.assert_error(403, self.use_case.update_work_item, id_work_item,
                          {"client_id": 1, "title": "Otro", **JEFE_CONTABLE}, "i", "e")
        self.move(id_work_item, JEFE_CONTABLE, "Pendiente de ejecutar")

        # Al salir del bloqueo se limpia el rol en espera y Contabilidad deja de verlo
        self.assertIsNone(self.detail(id_work_item)["waiting_role"])
        self.assertEqual(self.use_case.get_work_items(JEFE_CONTABLE, "i", "e"), [])

    def test_cierre_exige_checks_y_jefe(self):
        id_work_item = self.create(JEFE_TECNICO, assignee_id=str(TECH_USER))
        self.move(id_work_item, TECNICO, "Finalizado", note="Cámara instalada y operativa")

        self.assert_error(400, self.move, id_work_item, JEFE_TECNICO, "Cerrado")
        self.use_case.update_checklist(id_work_item, {"report_delivered": True, "uploaded_to_vision": True,
                                                      "invoiced": True, **TECNICO}, "i", "e")
        # El técnico responsable no cierra; el jefe sí
        self.assert_error(403, self.move, id_work_item, TECNICO, "Cerrado")
        self.move(id_work_item, JEFE_TECNICO, "Cerrado")

        item = self.detail(id_work_item)
        self.assertEqual(item["status"], "Cerrado")
        self.assertIsNotNone(item["closed_at"])
        self.assert_error(400, self.move, id_work_item, ADMIN, "En ejecución")

    def test_checks_solo_en_finalizado(self):
        id_work_item = self.create(JEFE_TECNICO)
        self.assert_error(400, self.use_case.update_checklist, id_work_item,
                          {"invoiced": True, **JEFE_TECNICO}, "i", "e")

    def test_conflicto_de_version(self):
        id_work_item = self.create(JEFE_TECNICO)
        version = self.detail(id_work_item)["version"]
        self.move(id_work_item, JEFE_TECNICO, "Programado", version=version)
        self.assert_error(409, self.move, id_work_item, JEFE_TECNICO, "En ejecución", version=version)

    def test_estado_invalido(self):
        id_work_item = self.create(JEFE_TECNICO)
        self.assert_error(400, self.move, id_work_item, JEFE_TECNICO, "Retrasado")


class TestFollowUpAndAlerts(WorkItemTestCase):
    def test_seguimiento_y_alertas(self):
        id_work_item = self.create(
            JEFE_TECNICO,
            commitment_date=(date.today() - timedelta(days=3)).isoformat(),
        )
        self.use_case.update_follow_up(id_work_item, {
            "current_situation": "Material en sitio",
            "next_step": "Programar ejecución",
            "next_step_date": date.today().isoformat(),
            **JEFE_TECNICO,
        }, "i", "e")
        self.use_case.add_comment(id_work_item, {"comment": "Llamar al cliente", **JEFE_TECNICO}, "i", "e")

        item = self.detail(id_work_item)
        self.assertTrue(item["is_overdue"])
        self.assertEqual(item["next_step_state"], "today")
        self.assertEqual(item["events"][0]["event_type"], "comment")

        alerts = self.use_case.get_work_items({**JEFE_TECNICO, "alerts": "true"}, "i", "e")
        self.assertEqual(len(alerts), 1)

    def test_resumen(self):
        self.create(JEFE_TECNICO)
        self.create(ADMIN)
        summary = self.use_case.get_summary(ADMIN, "i", "e")
        counts = {row["status"]: row["count"] for row in summary["by_status"]}
        self.assertEqual(counts["Pendiente de ejecutar"], 1)
        self.assertEqual(counts["Por asignar"], 1)
        self.assertEqual({row["area"] for row in summary["by_role"]}, {"Técnico", "Por asignar"})


class TestLinkInspections(WorkItemTestCase):
    def test_vincular_y_desvincular(self):
        id_work_item = self.create(JEFE_TECNICO, assignee_id=str(TECH_USER))

        # Otro cliente
        self.assert_error(400, self.use_case.link_inspection, id_work_item,
                          {"inspection_id": 46, **JEFE_TECNICO}, "i", "e")
        self.use_case.link_inspection(id_work_item, {"inspection_id": 45, **TECNICO}, "i", "e")

        item = self.detail(id_work_item)
        self.assertEqual(item["linked_count"], 1)
        self.assertEqual(item["linked_records"][0]["code"], "SOP-2026-0045")

        # Ya vinculada a este trabajo / a otro
        self.assert_error(400, self.use_case.link_inspection, id_work_item,
                          {"inspection_id": 45, **JEFE_TECNICO}, "i", "e")
        other = self.create(JEFE_TECNICO)
        self.assert_error(400, self.use_case.link_inspection, other,
                          {"inspection_id": 45, **JEFE_TECNICO}, "i", "e")

        # Desvincular es del jefe, no del responsable
        self.assert_error(403, self.use_case.unlink_inspection, id_work_item, 45, TECNICO, "i", "e")
        self.use_case.unlink_inspection(id_work_item, 45, JEFE_TECNICO, "i", "e")
        self.assertEqual(self.detail(id_work_item)["linked_count"], 0)

    def test_crear_inspeccion_desde_trabajo(self):
        """POST /inspection con work_item_id (post_inspection_technical)."""
        id_work_item = self.create(JEFE_TECNICO)
        with self.session() as session:
            inspection = InspectionTechnical(id_inspection=47, code="SOP-2026-0047", type="Soporte", client_id=1)
            session.add(inspection)
            session.flush()
            InternalManagementRepository._link_new_inspection_to_work_item(
                session, inspection, {"work_item_id": id_work_item, "user": "crivas", "role": "jefe_tecnico"}
            )
            session.commit()
            self.assertEqual(session.get(InspectionTechnical, 47).work_item_id, id_work_item)

        with self.session() as session:
            inspection = InspectionTechnical(id_inspection=48, code="SOP-2026-0048", type="Soporte", client_id=1)
            session.add(inspection)
            session.flush()
            with self.assertRaises(CustomAPIException) as ctx:
                InternalManagementRepository._link_new_inspection_to_work_item(
                    session, inspection, {"work_item_id": id_work_item, "role": "jefe_comercial"}
                )
            self.assertEqual(ctx.exception.status_code, 403)

        events = self.detail(id_work_item)["events"]
        self.assertEqual(events[0]["event_type"], "linked")
        self.assertEqual(events[0]["inspection_id"], 47)


class TestDelete(WorkItemTestCase):
    def test_crear_sin_fechas(self):
        id_work_item = self.create(JEFE_TECNICO, commitment_date=None, scheduled_date=None)
        item = self.detail(id_work_item)
        self.assertIsNone(item["commitment_date"])
        self.assertFalse(item["is_overdue"])

    def test_eliminar_libera_inspecciones(self):
        id_work_item = self.create(JEFE_TECNICO, assignee_id=str(TECH_USER))
        self.use_case.link_inspection(id_work_item, {"inspection_id": 45, **JEFE_TECNICO}, "i", "e")

        # Solo quien gestiona el trabajo
        self.assert_error(403, self.use_case.delete_work_item, id_work_item, TECNICO, "i", "e")
        self.assert_error(404, self.use_case.delete_work_item, id_work_item, JEFE_COMERCIAL, "i", "e")

        result = self.use_case.delete_work_item(id_work_item, JEFE_TECNICO, "i", "e")
        self.assertEqual(result["unlinked_inspections"], [45])

        with self.session() as session:
            inspection = session.get(InspectionTechnical, 45)
            self.assertIsNotNone(inspection)  # la inspección no se borra
            self.assertIsNone(inspection.work_item_id)
            self.assertIsNotNone(session.get(WorkItem, id_work_item).deleted_at)

        self.assertEqual(self.use_case.get_work_items(ADMIN, "i", "e"), [])
        self.assert_error(404, self.detail, id_work_item)
        self.assert_error(404, self.use_case.delete_work_item, id_work_item, ADMIN, "i", "e")

        # Queda libre para otro trabajo
        other = self.create(JEFE_TECNICO)
        self.use_case.link_inspection(other, {"inspection_id": 45, **JEFE_TECNICO}, "i", "e")


if __name__ == "__main__":
    unittest.main()
