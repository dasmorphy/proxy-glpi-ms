from datetime import date, datetime, timedelta

from loguru import logger
from sqlalchemy import false, func, or_, select

from swagger_server.exception.custom_error_exception import CustomAPIException
from swagger_server.models.db.client_projects import Client
from swagger_server.models.db.inspection_technical import InspectionTechnical
from swagger_server.models.db.location import ClientLocation
from swagger_server.models.db.users import Users
from swagger_server.models.db.work_item import WorkItem, WorkItemEvent
from swagger_server.resources.databases.postgresql import PostgreSQLClient
from swagger_server.service.rabbitMQ import RabbitMQClient


class WorkItemRepository:
    """Tablero de trabajos (sección 9 de docs/logica-negocio.md).

    El "área" de un trabajo es el **rol** que lo gestiona. El front envía en cada
    petición el rol, el usuario y el id_user de la sesión (actor); con eso se
    decide qué trabajos ve y qué puede hacer.
    """

    ADMIN_ROLES = ("admin", "admin_tlsg")
    # Rol dueño -> nombre del área que se muestra
    WORK_ROLES = {
        "jefe_tecnico": "Técnico",
        "jefe_comercial": "Comercial",
        "proyectos": "Proyectos",
        "jefe_sistemas": "Sistemas",
        "jefe_contable": "Contabilidad",
    }
    # Roles que gestionan el tablero de otro rol (el front ya trata al coordinador
    # técnico como al jefe técnico)
    ROLE_ALIASES = {"coordinador_tecnico": "jefe_tecnico"}

    STATUS_UNASSIGNED = "Por asignar"
    STATUS_PENDING = "Pendiente de ejecutar"
    STATUS_SCHEDULED = "Programado"
    STATUS_IN_PROGRESS = "En ejecución"
    STATUS_BLOCKED_PROFORMA = "Pendiente informe / aprobación de proforma"
    STATUS_BLOCKED_VALIDATION = "En validación"
    STATUS_PAUSED = "En pausa"
    STATUS_WAITING_CLIENT = "En espera – cliente"
    STATUS_FINISHED = "Finalizado"
    STATUS_CLOSED = "Cerrado"

    STATUSES = (
        STATUS_UNASSIGNED,
        STATUS_PENDING,
        STATUS_SCHEDULED,
        STATUS_IN_PROGRESS,
        STATUS_BLOCKED_PROFORMA,
        STATUS_BLOCKED_VALIDATION,
        STATUS_PAUSED,
        STATUS_WAITING_CLIENT,
        STATUS_FINISHED,
        STATUS_CLOSED,
    )
    BLOCKED_STATUSES = (
        STATUS_BLOCKED_PROFORMA,
        STATUS_BLOCKED_VALIDATION,
        STATUS_PAUSED,
        STATUS_WAITING_CLIENT,
    )
    # Estados que exigen describir la situación al entrar
    NOTE_REQUIRED_STATUSES = BLOCKED_STATUSES + (STATUS_FINISHED,)
    PRIORITIES = ("Baja", "Media", "Alta", "Crítica")
    CLOSURE_CHECKS = {
        "report_delivered": "Informe entregado",
        "uploaded_to_vision": "Caso subido a Visión",
        "invoiced": "Facturado",
    }
    # Días sin actualizar para marcar el trabajo como "sin seguimiento"
    STALE_DAYS = 5
    # Los cerrados hace más de estos días no salen en el tablero (salvo que se pida)
    CLOSED_VISIBLE_DAYS = 30

    def __init__(self):
        self.db_telearseg = PostgreSQLClient("TELEARSEG")
        self.rabbitMQ = RabbitMQClient()

    # ------------------------------------------------------------------ actor

    @classmethod
    def managed_role(cls, role):
        """Rol cuyo tablero gestiona el actor (None si no gestiona ninguno)."""
        role = cls.ROLE_ALIASES.get(role, role)
        return role if role in cls.WORK_ROLES else None

    @classmethod
    def is_admin(cls, actor):
        return actor.get("role") in cls.ADMIN_ROLES

    @classmethod
    def can_manage(cls, item, actor):
        """Editar, reasignar, cerrar y desvincular casos."""
        if cls.is_admin(actor):
            return True
        managed = cls.managed_role(actor.get("role"))
        return managed is not None and item.assigned_role == managed

    @classmethod
    def can_follow_up(cls, item, actor):
        """Mover de estado (salvo cerrar), actualizar seguimiento, checks,
        comentarios y vincular casos. Incluye al rol en espera y al responsable."""
        if cls.can_manage(item, actor):
            return True
        managed = cls.managed_role(actor.get("role"))
        if managed is not None and item.waiting_role == managed:
            return True
        user_id = actor.get("user_id")
        return user_id is not None and item.assignee_id == user_id

    @classmethod
    def _visibility_condition(cls, actor):
        if cls.is_admin(actor):
            return None
        conditions = []
        managed = cls.managed_role(actor.get("role"))
        if managed is not None:
            conditions += [WorkItem.assigned_role == managed, WorkItem.waiting_role == managed]
        if actor.get("user_id") is not None:
            conditions.append(WorkItem.assignee_id == actor["user_id"])
        return or_(*conditions) if conditions else false()

    # ------------------------------------------------------------- consultas

    def get_work_items(self, filters, actor, internal, external):
        with self.db_telearseg.session_factory() as session:
            try:
                rows = self._query_items(session, filters, actor)
                items = [self._serialize(session, *row, actor=actor) for row in rows]
                if filters.get("alerts"):
                    items = [item for item in items if item["has_alert"]]
                return items
            except Exception as exception:
                self._raise_database_error(exception, "Error al consultar los trabajos", internal, external)

    def get_summary(self, filters, actor, internal, external):
        """Equivalente a la hoja "Resumen" del Excel: conteos por estado y por rol."""
        items = self.get_work_items(filters, actor, internal, external)
        by_status = {status: 0 for status in self.STATUSES}
        by_role = {}
        for item in items:
            by_status[item["status"]] += 1
            if item["status"] == self.STATUS_CLOSED:
                continue
            key = item["assigned_role"] or ""
            row = by_role.setdefault(key, {
                "role": item["assigned_role"],
                "area": item["area_name"],
                "open": 0, "overdue": 0, "blocked": 0, "pending_close": 0, "stale": 0,
            })
            row["open"] += 1
            row["overdue"] += int(item["is_overdue"])
            row["blocked"] += int(item["status"] in self.BLOCKED_STATUSES)
            row["pending_close"] += int(item["status"] == self.STATUS_FINISHED)
            row["stale"] += int(item["is_stale"])
        return {
            "total": len(items),
            "by_status": [{"status": status, "count": count} for status, count in by_status.items()],
            "by_role": list(by_role.values()),
        }

    def get_work_item(self, id_work_item, actor, internal, external):
        with self.db_telearseg.session_factory() as session:
            try:
                rows = self._query_items(session, {"id_work_item": id_work_item, "include_closed": True}, actor)
                if not rows:
                    raise CustomAPIException("Trabajo no encontrado", 404)
                data = self._serialize(session, *rows[0], actor=actor)
                data["events"] = [
                    self._serialize_event(event)
                    for event in session.execute(
                        select(WorkItemEvent)
                        .where(WorkItemEvent.work_item_id == id_work_item)
                        .order_by(WorkItemEvent.created_at.desc(), WorkItemEvent.id_event.desc())
                    ).scalars().all()
                ]
                data["linked_records"] = [
                    {
                        "id_inspection": inspection.id_inspection,
                        "code": inspection.code,
                        "type": inspection.type,
                        "title_ticket": inspection.title_ticket,
                        "status": inspection.status,
                        "management_area": inspection.management_area,
                        "management_status": inspection.management_status,
                        "created_at": inspection.created_at,
                    }
                    for inspection in session.execute(
                        select(InspectionTechnical)
                        .where(InspectionTechnical.work_item_id == id_work_item)
                        .order_by(InspectionTechnical.id_inspection)
                    ).scalars().all()
                ]
                return data
            except Exception as exception:
                self._raise_database_error(exception, "Error al consultar el trabajo", internal, external)

    def _query_items(self, session, filters, actor):
        linked_count = (
            select(func.count(InspectionTechnical.id_inspection))
            .where(InspectionTechnical.work_item_id == WorkItem.id_work_item)
            .correlate(WorkItem)
            .scalar_subquery()
        )
        stmt = (
            select(
                WorkItem,
                Client.name.label("client_name"),
                ClientLocation.name.label("location_name"),
                linked_count.label("linked_count"),
            )
            .outerjoin(Client, Client.id_client == WorkItem.client_id)
            .outerjoin(ClientLocation, ClientLocation.id_location == WorkItem.location_id)
            .where(WorkItem.deleted_at.is_(None))
        )

        visibility = self._visibility_condition(actor)
        if visibility is not None:
            stmt = stmt.where(visibility)

        if filters.get("id_work_item") is not None:
            stmt = stmt.where(WorkItem.id_work_item == filters["id_work_item"])
        if filters.get("assigned_role"):
            stmt = stmt.where(WorkItem.assigned_role == filters["assigned_role"])
        if filters.get("client_id"):
            stmt = stmt.where(WorkItem.client_id.in_(filters["client_id"]))
        if filters.get("assignee_id") is not None:
            stmt = stmt.where(WorkItem.assignee_id == filters["assignee_id"])
        if filters.get("priority"):
            stmt = stmt.where(WorkItem.priority == filters["priority"])
        if filters.get("status"):
            stmt = stmt.where(WorkItem.status.in_(filters["status"]))
        if filters.get("mine"):
            stmt = stmt.where(WorkItem.assignee_id == actor.get("user_id"))
        if filters.get("search"):
            term = f"%{filters['search']}%"
            stmt = stmt.where(or_(
                WorkItem.code.ilike(term),
                WorkItem.title.ilike(term),
                WorkItem.current_situation.ilike(term),
                Client.name.ilike(term),
                ClientLocation.name.ilike(term),
            ))
        if not filters.get("include_closed"):
            since = datetime.now() - timedelta(days=self.CLOSED_VISIBLE_DAYS)
            stmt = stmt.where(or_(
                WorkItem.status != self.STATUS_CLOSED,
                WorkItem.closed_at >= since,
            ))

        return session.execute(stmt.order_by(WorkItem.updated_at.desc(), WorkItem.id_work_item.desc())).all()

    # --------------------------------------------------------------- acciones

    def create_work_item(self, data, actor, internal, external):
        with self.db_telearseg.session_factory() as session:
            try:
                if not self.is_admin(actor) and self.managed_role(actor.get("role")) is None:
                    raise CustomAPIException("Su rol no puede crear trabajos", 403)
                assigned_role = self._role_for_new_item(data.get("assigned_role"), actor)
                self._validate_client(session, data["client_id"], data.get("location_id"))

                item = WorkItem(
                    client_id=data["client_id"],
                    location_id=data.get("location_id"),
                    title=data["title"],
                    description=data.get("description"),
                    status=self.STATUS_PENDING if assigned_role else self.STATUS_UNASSIGNED,
                    assigned_role=assigned_role,
                    priority=data["priority"],
                    scheduled_date=data.get("scheduled_date"),
                    commitment_date=data["commitment_date"],
                    current_situation=data.get("current_situation"),
                    next_step=data.get("next_step"),
                    next_step_date=data.get("next_step_date"),
                    report_delivered=False,
                    uploaded_to_vision=False,
                    invoiced=False,
                    version=1,
                    created_by=actor.get("user"),
                    updated_by=actor.get("user"),
                )
                self._set_assignee(session, item, data.get("assignee_id"))
                session.add(item)
                session.flush()
                item.code = self.generate_code(item.id_work_item)
                self._add_event(session, item, "created", actor, note=item.title)
                session.commit()

                try:
                    data_notification = {
                        "channel": "TLSG_WEB",
                        "data": {
                            "data": {
                                "work_item_id": item.id_work_item
                            },
                            "notification_type": "NEW_TASK_ASSIGNED",
                            "user_ids": [str(data["assignee_id"])] if data.get("assignee_id") else [],                            
                            "variables": {
                                "username": actor.get("user"),
                            }
                        },
                        "externalTransactionId": external
                    }

                    self.rabbitMQ.send_event(
                        routing_key="work.callbacks.notification",
                        body=data_notification
                    )
                except Exception as e:
                    logger.error("Error enviando notificación: {}", str(e), internal=internal, external=external)

                return {"id_work_item": item.id_work_item, "code": item.code}
            except Exception as exception:
                session.rollback()
                self._raise_database_error(exception, "Error al crear el trabajo", internal, external)

    def update_work_item(self, id_work_item, data, actor, internal, external):
        """Edita los datos del trabajo. El estado se cambia con change_status."""
        with self.db_telearseg.session_factory() as session:
            try:
                item = self._get_for_update(session, id_work_item, actor, data.get("version"))
                if not self.can_manage(item, actor):
                    raise CustomAPIException("Solo el jefe del área puede editar el trabajo", 403)
                self._ensure_not_closed(item)
                self._validate_client(session, data["client_id"], data.get("location_id"))

                if "assigned_role" in data and data["assigned_role"] != item.assigned_role:
                    self._reassign_role(session, item, data["assigned_role"], actor)

                if "assignee_id" in data and data["assignee_id"] != item.assignee_id:
                    previous = item.assignee_name
                    self._set_assignee(session, item, data["assignee_id"])
                    self._add_event(session, item, "assignee", actor,
                                    from_value=previous, to_value=item.assignee_name)

                for field in ("client_id", "location_id", "title", "description", "priority",
                              "scheduled_date", "commitment_date", "current_situation",
                              "next_step", "next_step_date"):
                    if field in data:
                        setattr(item, field, data[field])

                self._add_event(session, item, "edited", actor)
                self._touch(item, actor)
                session.commit()

                try:
                    data_notification = {
                        "channel": "TLSG_WEB",
                        "data": {
                            "data": {
                                "work_item_id": id_work_item
                            },
                            "notification_type": "NEW_TASK_ASSIGNED",
                            "user_ids": [str(data["assignee_id"])] if data.get("assignee_id") else [],                            
                            "variables": {
                                "username": actor.get("user"),
                            }
                        },
                        "externalTransactionId": external
                    }

                    self.rabbitMQ.send_event(
                        routing_key="work.callbacks.notification",
                        body=data_notification
                    )
                except Exception as e:
                    logger.error("Error enviando notificación: {}", str(e), internal=internal, external=external)


                return {"id_work_item": item.id_work_item, "version": item.version}
            except Exception as exception:
                session.rollback()
                self._raise_database_error(exception, "Error al actualizar el trabajo", internal, external)

    def change_status(self, id_work_item, data, actor, internal, external):
        """Mueve el trabajo en el tablero (arrastre o selector "Mover a")."""
        with self.db_telearseg.session_factory() as session:
            try:
                item = self._get_for_update(session, id_work_item, actor, data.get("version"))
                self._ensure_not_closed(item)
                target = data["status"]
                note = data.get("note")
                waiting_role = data.get("waiting_role") if target in self.BLOCKED_STATUSES else None

                if target == item.status and waiting_role == item.waiting_role:
                    raise CustomAPIException(f"El trabajo ya está en «{target}»", 400)
                if target == self.STATUS_UNASSIGNED:
                    raise CustomAPIException(
                        "Para dejar un trabajo sin área, edítelo y quite el rol asignado", 400
                    )
                if not self.can_follow_up(item, actor):
                    raise CustomAPIException("No tiene permisos para mover este trabajo", 403)
                if target in self.NOTE_REQUIRED_STATUSES and not note:
                    raise CustomAPIException(f"Describa la situación para pasar a «{target}»", 400)
                if waiting_role is not None and waiting_role not in self.WORK_ROLES:
                    raise CustomAPIException(f"El rol en espera {waiting_role} no es válido", 400)

                if target == self.STATUS_CLOSED:
                    if not self.can_manage(item, actor):
                        raise CustomAPIException("Solo el jefe del área puede cerrar el trabajo", 403)
                    if item.status != self.STATUS_FINISHED:
                        raise CustomAPIException("Solo se cierran trabajos finalizados", 400)
                    missing = [label for field, label in self.CLOSURE_CHECKS.items() if not getattr(item, field)]
                    if missing:
                        raise CustomAPIException(
                            f"Para cerrar falta: {', '.join(missing)}", 400
                        )
                    item.closed_at = datetime.now()

                if item.status == self.STATUS_UNASSIGNED:
                    # Salir de "Por asignar" exige el rol dueño (lo asigna el admin)
                    if not self.is_admin(actor):
                        raise CustomAPIException(
                            "Solo el administrador asigna el área de un trabajo sin asignar", 403
                        )
                    if not data.get("assigned_role"):
                        raise CustomAPIException("Seleccione el rol responsable del trabajo", 400)
                    self._reassign_role(session, item, data["assigned_role"], actor)

                previous = item.status
                item.status = target
                if waiting_role != item.waiting_role:
                    item.waiting_role = waiting_role
                if note:
                    item.current_situation = note
                self._add_event(
                    session, item, "status", actor, from_value=previous, to_value=target, note=note
                )
                self._touch(item, actor)
                session.commit()
                return {"id_work_item": item.id_work_item, "status": item.status, "version": item.version}
            except Exception as exception:
                session.rollback()
                self._raise_database_error(exception, "Error al cambiar el estado del trabajo", internal, external)

    def update_follow_up(self, id_work_item, data, actor, internal, external):
        with self.db_telearseg.session_factory() as session:
            try:
                item = self._get_for_update(session, id_work_item, actor, data.get("version"))
                if not self.can_follow_up(item, actor):
                    raise CustomAPIException("No tiene permisos sobre este trabajo", 403)
                self._ensure_not_closed(item)
                item.current_situation = data["current_situation"]
                item.next_step = data.get("next_step")
                item.next_step_date = data.get("next_step_date")
                note = item.current_situation
                if item.next_step:
                    note += f"\nPróximo paso: {item.next_step}"
                self._add_event(session, item, "follow_up", actor, note=note)
                self._touch(item, actor)
                session.commit()
                return {"id_work_item": item.id_work_item, "version": item.version}
            except Exception as exception:
                session.rollback()
                self._raise_database_error(exception, "Error al actualizar el seguimiento", internal, external)

    def update_checklist(self, id_work_item, data, actor, internal, external):
        with self.db_telearseg.session_factory() as session:
            try:
                item = self._get_for_update(session, id_work_item, actor, data.get("version"))
                if not self.can_follow_up(item, actor):
                    raise CustomAPIException("No tiene permisos sobre este trabajo", 403)
                if item.status != self.STATUS_FINISHED:
                    raise CustomAPIException("Los checks de cierre solo aplican a trabajos finalizados", 400)
                changed = False
                for field, label in self.CLOSURE_CHECKS.items():
                    if field in data and data[field] != getattr(item, field):
                        setattr(item, field, data[field])
                        self._add_event(session, item, "checklist", actor,
                                        note=f"{'Marcó' if data[field] else 'Desmarcó'} «{label}»")
                        changed = True
                if not changed:
                    raise CustomAPIException("No hay cambios en los checks de cierre", 400)
                self._touch(item, actor)
                session.commit()
                return {
                    "id_work_item": item.id_work_item,
                    "version": item.version,
                    **{field: getattr(item, field) for field in self.CLOSURE_CHECKS},
                }
            except Exception as exception:
                session.rollback()
                self._raise_database_error(exception, "Error al actualizar los checks de cierre", internal, external)

    def add_comment(self, id_work_item, data, actor, internal, external):
        with self.db_telearseg.session_factory() as session:
            try:
                item = self._get_for_update(session, id_work_item, actor)
                if not self.can_follow_up(item, actor):
                    raise CustomAPIException("No tiene permisos sobre este trabajo", 403)
                event = self._add_event(session, item, "comment", actor, note=data["comment"])
                # Un comentario cuenta como seguimiento, pero no cambia datos (no sube la versión)
                item.updated_at = datetime.now()
                item.updated_by = actor.get("user")
                session.commit()
                return {"id_event": event.id_event}
            except Exception as exception:
                session.rollback()
                self._raise_database_error(exception, "Error al registrar el comentario", internal, external)

    def delete_work_item(self, id_work_item, actor, internal, external):
        """Borrado lógico (deleted_at). Los casos vinculados no se borran: solo se
        les quita el work_item_id y quedan libres para otro trabajo."""
        with self.db_telearseg.session_factory() as session:
            try:
                item = self._get_for_update(session, id_work_item, actor)
                if not self.can_manage(item, actor):
                    raise CustomAPIException("Solo el jefe del área puede eliminar el trabajo", 403)

                inspections = session.execute(
                    select(InspectionTechnical)
                    .where(InspectionTechnical.work_item_id == item.id_work_item)
                    .with_for_update()
                ).scalars().all()
                for inspection in inspections:
                    inspection.work_item_id = None
                    self._add_event(session, item, "unlinked", actor,
                                    note=f"{inspection.type or 'Inspección'} {inspection.code or ''}".strip(),
                                    inspection_id=inspection.id_inspection)

                self._add_event(session, item, "deleted", actor, note=item.title)
                item.deleted_at = datetime.now()
                self._touch(item, actor)
                session.commit()
                return {
                    "id_work_item": item.id_work_item,
                    "unlinked_inspections": [inspection.id_inspection for inspection in inspections],
                }
            except Exception as exception:
                session.rollback()
                self._raise_database_error(exception, "Error al eliminar el trabajo", internal, external)

    # -------------------------------------------------- vínculo con inspecciones

    def link_inspection(self, id_work_item, inspection_id, actor, internal, external):
        with self.db_telearseg.session_factory() as session:
            try:
                item = self._get_for_update(session, id_work_item, actor)
                if not self.can_follow_up(item, actor):
                    raise CustomAPIException("No tiene permisos sobre este trabajo", 403)
                inspection = session.get(InspectionTechnical, inspection_id, with_for_update=True)
                if inspection is None:
                    raise CustomAPIException("Inspección no encontrada", 404)
                self.link_in_session(session, item, inspection, actor)
                session.commit()
                return {"id_work_item": item.id_work_item, "inspection_id": inspection.id_inspection}
            except Exception as exception:
                session.rollback()
                self._raise_database_error(exception, "Error al vincular la inspección", internal, external)

    def unlink_inspection(self, id_work_item, inspection_id, actor, internal, external):
        with self.db_telearseg.session_factory() as session:
            try:
                item = self._get_for_update(session, id_work_item, actor)
                if not self.can_manage(item, actor):
                    raise CustomAPIException("Solo el jefe del área puede desvincular casos", 403)
                self._ensure_not_closed(item)
                inspection = session.get(InspectionTechnical, inspection_id, with_for_update=True)
                if inspection is None or inspection.work_item_id != item.id_work_item:
                    raise CustomAPIException("La inspección no está vinculada a este trabajo", 404)
                inspection.work_item_id = None
                self._add_event(session, item, "unlinked", actor,
                                note=f"{inspection.type or 'Inspección'} {inspection.code}",
                                inspection_id=inspection.id_inspection)
                self._touch(item, actor)
                session.commit()
                return {"id_work_item": item.id_work_item, "inspection_id": inspection.id_inspection}
            except Exception as exception:
                session.rollback()
                self._raise_database_error(exception, "Error al desvincular la inspección", internal, external)

    @classmethod
    def link_in_session(cls, session, item, inspection, actor):
        """Vincula una inspección al trabajo dentro de una transacción abierta.
        La usa también post_inspection_technical al crear un caso desde el trabajo."""
        cls._ensure_not_closed(item)
        if inspection.work_item_id == item.id_work_item:
            raise CustomAPIException("La inspección ya está vinculada a este trabajo", 400)
        if inspection.work_item_id is not None:
            raise CustomAPIException("La inspección ya está vinculada a otro trabajo", 400)
        if inspection.client_id is not None and inspection.client_id != item.client_id:
            raise CustomAPIException("La inspección es de otro cliente que el trabajo", 400)
        inspection.work_item_id = item.id_work_item
        cls._add_event(session, item, "linked", actor,
                       note=f"{inspection.type or 'Inspección'} {inspection.code or ''}".strip(),
                       inspection_id=inspection.id_inspection)
        cls._touch(item, actor)

    @classmethod
    def lock_for_link(cls, session, id_work_item):
        """Trabajo bloqueado para vincular un caso nuevo (post_inspection_technical)."""
        item = session.get(WorkItem, id_work_item, with_for_update=True)
        if item is None or item.deleted_at is not None:
            raise CustomAPIException("Trabajo no encontrado", 404)
        return item

    # ---------------------------------------------------------------- helpers

    @staticmethod
    def generate_code(id_work_item):
        return f"TRB-{datetime.now().year}-{id_work_item:04d}"

    def _get_for_update(self, session, id_work_item, actor, version=None):
        item = session.get(WorkItem, id_work_item, with_for_update=True)
        # Un trabajo que no ve se responde como inexistente
        if item is None or item.deleted_at is not None or not self.can_follow_up(item, actor):
            raise CustomAPIException("Trabajo no encontrado", 404)
        if version is not None and version != item.version:
            raise CustomAPIException(
                "El trabajo fue modificado por otro usuario; recargue y vuelva a intentar", 409
            )
        return item

    @classmethod
    def _ensure_not_closed(cls, item):
        if item.status == cls.STATUS_CLOSED:
            raise CustomAPIException("El trabajo está cerrado", 400)

    def _role_for_new_item(self, requested_role, actor):
        if self.is_admin(actor):
            if requested_role is not None and requested_role not in self.WORK_ROLES:
                raise CustomAPIException(f"El rol {requested_role} no es válido", 400)
            return requested_role
        # Un jefe solo crea trabajos de su propio tablero
        return self.managed_role(actor.get("role"))

    def _reassign_role(self, session, item, new_role, actor):
        if new_role is not None and new_role not in self.WORK_ROLES:
            raise CustomAPIException(f"El rol {new_role} no es válido", 400)
        if new_role is None and not self.is_admin(actor):
            raise CustomAPIException("Solo el administrador puede dejar un trabajo sin asignar", 403)
        previous = item.assigned_role
        item.assigned_role = new_role
        if new_role is None:
            item.status = self.STATUS_UNASSIGNED
            item.waiting_role = None
        elif item.status == self.STATUS_UNASSIGNED:
            item.status = self.STATUS_PENDING
        self._add_event(session, item, "area", actor,
                        from_value=self.WORK_ROLES.get(previous, "Por asignar"),
                        to_value=self.WORK_ROLES.get(new_role, "Por asignar"))

    def _set_assignee(self, session, item, assignee_id):
        if assignee_id is None:
            item.assignee_id = None
            item.assignee_name = None
            return
        users = self._find_users(session, [assignee_id])
        if assignee_id not in users:
            raise CustomAPIException("El responsable no existe", 400)
        user, fullname = users[assignee_id]
        item.assignee_id = assignee_id
        item.assignee_name = fullname or user

    @staticmethod
    def _find_users(session, user_ids):
        """{id_user: (user, fullname)} de public.users (en los tests se reemplaza)."""
        return {
            id_user: (user, (attributes or {}).get("fullname"))
            for id_user, user, attributes in session.execute(
                select(Users.id_user, Users.user, Users.attributes).where(Users.id_user.in_(user_ids))
            ).all()
        }

    @staticmethod
    def _validate_client(session, client_id, location_id):
        if session.get(Client, client_id) is None:
            raise CustomAPIException("El cliente no existe", 400)
        if location_id is not None:
            location = session.get(ClientLocation, location_id)
            if location is None or location.client_id != client_id:
                raise CustomAPIException("La ubicación no pertenece al cliente", 400)

    @staticmethod
    def _touch(item, actor):
        item.version = (item.version or 0) + 1
        item.updated_by = actor.get("user")
        item.updated_at = datetime.now()

    @staticmethod
    def _add_event(session, item, event_type, actor, from_value=None, to_value=None,
                   note=None, inspection_id=None):
        event = WorkItemEvent(
            work_item_id=item.id_work_item,
            event_type=event_type,
            from_value=from_value,
            to_value=to_value,
            note=note,
            inspection_id=inspection_id,
            created_by=actor.get("user"),
            created_by_role=actor.get("role"),
            created_at=datetime.now(),
        )
        session.add(event)
        session.flush()
        return event

    def _serialize(self, session, item, client_name, location_name, linked_count, actor):
        today = date.today()
        is_done = item.status in (self.STATUS_FINISHED, self.STATUS_CLOSED)
        is_overdue = bool(item.commitment_date) and not is_done and item.commitment_date < today

        next_step_state = None
        if item.next_step_date and not is_done:
            diff = (item.next_step_date - today).days
            if diff < 0:
                next_step_state = "overdue"
            elif diff == 0:
                next_step_state = "today"
            elif diff <= 2:
                next_step_state = "soon"

        updated_at = item.updated_at or item.created_at
        days_since_update = (today - updated_at.date()).days if updated_at else 0
        is_stale = item.status != self.STATUS_CLOSED and days_since_update >= self.STALE_DAYS

        return {
            "id_work_item": item.id_work_item,
            "code": item.code,
            "client_id": item.client_id,
            "client_name": client_name,
            "location_id": item.location_id,
            "location_name": location_name,
            "title": item.title,
            "description": item.description,
            "status": item.status,
            "assigned_role": item.assigned_role,
            "area_name": self.WORK_ROLES.get(item.assigned_role, "Por asignar"),
            "waiting_role": item.waiting_role,
            "waiting_area_name": self.WORK_ROLES.get(item.waiting_role),
            "assignee_id": item.assignee_id,
            "assignee_name": item.assignee_name,
            "priority": item.priority,
            "scheduled_date": item.scheduled_date,
            "commitment_date": item.commitment_date,
            "current_situation": item.current_situation,
            "next_step": item.next_step,
            "next_step_date": item.next_step_date,
            "report_delivered": bool(item.report_delivered),
            "uploaded_to_vision": bool(item.uploaded_to_vision),
            "invoiced": bool(item.invoiced),
            "closed_at": item.closed_at,
            "version": item.version,
            "linked_count": linked_count or 0,
            # Calculados: el Excel los tenía como estados manuales
            "is_overdue": is_overdue,
            "next_step_state": next_step_state,
            "days_since_update": days_since_update,
            "is_stale": is_stale,
            "has_alert": is_overdue or next_step_state == "overdue" or is_stale,
            # Permisos del actor sobre este trabajo (el front muestra u oculta acciones)
            "can_manage": self.can_manage(item, actor),
            "can_follow_up": self.can_follow_up(item, actor),
            "created_by": item.created_by,
            "created_at": item.created_at,
            "updated_by": item.updated_by,
            "updated_at": item.updated_at,
        }

    @staticmethod
    def _serialize_event(event):
        return {
            "id_event": event.id_event,
            "event_type": event.event_type,
            "from_value": event.from_value,
            "to_value": event.to_value,
            "note": event.note,
            "inspection_id": event.inspection_id,
            "created_by": event.created_by,
            "created_by_role": event.created_by_role,
            "created_at": event.created_at,
        }

    @staticmethod
    def _raise_database_error(exception, message, internal, external):
        logger.error('Error: {}', str(exception), internal=internal, external=external)
        if isinstance(exception, CustomAPIException):
            raise exception
        raise CustomAPIException(message, 500)
