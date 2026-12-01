from datetime import date, datetime
import uuid

from swagger_server.exception.custom_error_exception import CustomAPIException
from swagger_server.repository.work_item_repository import WorkItemRepository


class WorkItemUseCase:
    """Valida y normaliza la entrada del tablero de trabajos; las reglas que
    dependen del estado del trabajo viven en WorkItemRepository."""

    EDITABLE_FIELDS = (
        "client_id", "location_id", "title", "description", "assigned_role", "assignee_id",
        "priority", "scheduled_date", "commitment_date", "current_situation", "next_step",
        "next_step_date",
    )

    def __init__(self, work_item_repository=None):
        self.repository = work_item_repository or WorkItemRepository()

    # ------------------------------------------------------------- catálogos

    def get_catalogs(self):
        """Roles (áreas), estados y prioridades para que el front no los repita."""
        repo = WorkItemRepository
        return {
            "roles": [{"role": role, "name": name} for role, name in repo.WORK_ROLES.items()],
            "role_aliases": repo.ROLE_ALIASES,
            "admin_roles": list(repo.ADMIN_ROLES),
            "statuses": list(repo.STATUSES),
            "blocked_statuses": list(repo.BLOCKED_STATUSES),
            "note_required_statuses": list(repo.NOTE_REQUIRED_STATUSES),
            "priorities": list(repo.PRIORITIES),
            "closure_checks": [{"field": f, "label": l} for f, l in repo.CLOSURE_CHECKS.items()],
            "stale_days": repo.STALE_DAYS,
            "closed_visible_days": repo.CLOSED_VISIBLE_DAYS,
        }

    # ------------------------------------------------------------- consultas

    def get_work_items(self, params, internal, external):
        actor = self.actor(params)
        return self.repository.get_work_items(self._filters(params), actor, internal, external)

    def get_summary(self, params, internal, external):
        actor = self.actor(params)
        return self.repository.get_summary(self._filters(params), actor, internal, external)

    def get_work_item(self, id_work_item, params, internal, external):
        return self.repository.get_work_item(id_work_item, self.actor(params), internal, external)

    def _filters(self, params):
        statuses = [s.strip() for s in str(params.get("status") or "").split(",") if s.strip()]
        for status in statuses:
            self._status(status)
        priority = self._text(params.get("priority"))
        if priority is not None and priority not in WorkItemRepository.PRIORITIES:
            raise CustomAPIException("El parámetro priority no es válido", 400)
        return {
            "assigned_role": self._text(params.get("assigned_role")),
            "client_id": self._int_list(params.get("client_id"), "client_id"),
            "assignee_id": self._uuid(params.get("assignee_id"), "assignee_id"),
            "priority": priority,
            "status": statuses or None,
            "search": self._text(params.get("search")),
            "mine": self._bool(params.get("mine")),
            "alerts": self._bool(params.get("alerts")),
            "include_closed": self._bool(params.get("include_closed")),
        }

    # --------------------------------------------------------------- acciones

    def create_work_item(self, body, internal, external):
        body = self._body(body)
        data = self._work_item_data(body, partial=False)
        return self.repository.create_work_item(data, self.actor(body), internal, external)

    def update_work_item(self, id_work_item, body, internal, external):
        body = self._body(body)
        data = self._work_item_data(body, partial=True)
        data["version"] = self._optional_int(body.get("version"), "version")
        return self.repository.update_work_item(id_work_item, data, self.actor(body), internal, external)

    def change_status(self, id_work_item, body, internal, external):
        body = self._body(body)
        data = {
            "status": self._status(body.get("status")),
            "note": self._text(body.get("note")),
            "assigned_role": self._text(body.get("assigned_role")),
            "waiting_role": self._text(body.get("waiting_role")),
            "version": self._optional_int(body.get("version"), "version"),
        }
        return self.repository.change_status(id_work_item, data, self.actor(body), internal, external)

    def update_follow_up(self, id_work_item, body, internal, external):
        body = self._body(body)
        situation = self._text(body.get("current_situation"))
        if not situation:
            raise CustomAPIException("Describa la situación actual", 400)
        data = {
            "current_situation": situation,
            "next_step": self._text(body.get("next_step")),
            "next_step_date": self._date(body.get("next_step_date"), "next_step_date"),
            "version": self._optional_int(body.get("version"), "version"),
        }
        return self.repository.update_follow_up(id_work_item, data, self.actor(body), internal, external)

    def update_checklist(self, id_work_item, body, internal, external):
        body = self._body(body)
        data = {"version": self._optional_int(body.get("version"), "version")}
        for field in WorkItemRepository.CLOSURE_CHECKS:
            if field in body:
                if not isinstance(body[field], bool):
                    raise CustomAPIException(f"El campo {field} debe ser booleano", 400)
                data[field] = body[field]
        return self.repository.update_checklist(id_work_item, data, self.actor(body), internal, external)

    def add_comment(self, id_work_item, body, internal, external):
        body = self._body(body)
        comment = self._text(body.get("comment"))
        if not comment:
            raise CustomAPIException("Escriba el comentario", 400)
        return self.repository.add_comment(
            id_work_item, {"comment": comment}, self.actor(body), internal, external
        )

    def link_inspection(self, id_work_item, body, internal, external):
        body = self._body(body)
        inspection_id = self._required_int(body.get("inspection_id"), "inspection_id")
        return self.repository.link_inspection(
            id_work_item, inspection_id, self.actor(body), internal, external
        )

    def unlink_inspection(self, id_work_item, inspection_id, params, internal, external):
        return self.repository.unlink_inspection(
            id_work_item, inspection_id, self.actor(params), internal, external
        )

    # ------------------------------------------------------------ validación

    @classmethod
    def actor(cls, source):
        """Rol, usuario y id_user de la sesión del front. En los GET llegan como
        query params; en los POST/PUT, dentro de data."""
        source = source or {}
        role = cls._text(source.get("role"))
        if not role:
            raise CustomAPIException("El campo role (rol de la sesión) es obligatorio", 400)
        return {
            "role": role,
            "user": cls._text(source.get("user")),
            "user_id": cls._uuid(source.get("user_id"), "user_id"),
        }

    def _work_item_data(self, body, partial):
        """partial=True (PUT): solo se toman los campos que llegan."""
        data = {}
        present = [field for field in self.EDITABLE_FIELDS if field in body]
        fields = present if partial else self.EDITABLE_FIELDS

        for field in fields:
            value = body.get(field)
            if field in ("client_id",):
                data[field] = self._required_int(value, field)
            elif field == "location_id":
                data[field] = self._optional_int(value, field)
            elif field == "assignee_id":
                data[field] = self._uuid(value, field)
            elif field in ("scheduled_date", "commitment_date", "next_step_date"):
                data[field] = self._date(value, field)
            elif field == "priority":
                data[field] = self._text(value) or "Media"
                if data[field] not in WorkItemRepository.PRIORITIES:
                    raise CustomAPIException(
                        f"El campo priority debe ser {', '.join(WorkItemRepository.PRIORITIES)}", 400
                    )
            else:
                data[field] = self._text(value)

        if (not partial or "title" in data) and not data.get("title"):
            raise CustomAPIException("El campo title es obligatorio", 400)
        if (not partial or "commitment_date" in data) and data.get("commitment_date") is None:
            raise CustomAPIException("El campo commitment_date es obligatorio", 400)
        if partial and "client_id" not in data:
            # El repositorio valida la ubicación contra el cliente
            raise CustomAPIException("El campo client_id es obligatorio", 400)
        return data

    @staticmethod
    def _body(body):
        if body is not None and not isinstance(body, dict):
            raise CustomAPIException("El campo data debe ser un objeto", 400)
        return body or {}

    @staticmethod
    def _status(value):
        if value not in WorkItemRepository.STATUSES:
            raise CustomAPIException(f"El estado {value} no es válido", 400)
        return value

    @staticmethod
    def _text(value):
        if value is None:
            return None
        return str(value).strip() or None

    @staticmethod
    def _bool(value):
        if isinstance(value, bool):
            return value
        return str(value or "").strip().lower() in ("true", "1", "si", "sí")

    @staticmethod
    def _required_int(value, field_name):
        if isinstance(value, bool):
            value = None
        if isinstance(value, str) and value.strip().isdigit():
            value = int(value.strip())
        if not isinstance(value, int):
            raise CustomAPIException(f"El campo {field_name} debe ser un número entero", 400)
        return value

    @classmethod
    def _optional_int(cls, value, field_name):
        if value in (None, ""):
            return None
        return cls._required_int(value, field_name)

    @staticmethod
    def _int_list(value, field_name):
        if value in (None, ""):
            return None
        try:
            return [int(item) for item in str(value).split(",") if item.strip()] or None
        except ValueError:
            raise CustomAPIException(
                f"El parámetro {field_name} debe ser una lista de números separados por coma", 400
            )

    @staticmethod
    def _uuid(value, field_name):
        if value in (None, ""):
            return None
        if isinstance(value, uuid.UUID):
            return value
        try:
            return uuid.UUID(str(value))
        except (TypeError, ValueError, AttributeError):
            raise CustomAPIException(f"El campo {field_name} no es un id de usuario válido", 400)

    @staticmethod
    def _date(value, field_name):
        """YYYY-MM-DD (también acepta un ISO con hora: se toma la fecha)."""
        if value in (None, ""):
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        text = str(value).strip()
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            raise CustomAPIException(f"El campo {field_name} debe ser una fecha YYYY-MM-DD", 400)
