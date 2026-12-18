from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Sequence,
    Text,
    Uuid,
    func,
)

from swagger_server.models.db import Base


class WorkItem(Base):
    """Trabajo del tablero de seguimiento (kanban por rol). Ver sección 9 de
    docs/logica-negocio.md."""

    __tablename__ = "work_item"
    __table_args__ = {"schema": "internal_management"}

    id_work_item = Column(
        Integer,
        Sequence("work_item_id_seq", schema="internal_management"),
        primary_key=True,
        nullable=False,
    )
    code = Column(Text)

    client_id = Column(Integer, nullable=False)
    location_id = Column(Integer)
    title = Column(Text, nullable=False)
    description = Column(Text)

    status = Column(Text, nullable=False)
    # Rol dueño del trabajo (jefe_tecnico, jefe_comercial, proyectos, jefe_sistemas,
    # jefe_contable). NULL = "Por asignar"
    assigned_role = Column(Text)
    # Rol que tiene la pelota mientras el trabajo está bloqueado (p. ej. jefe_contable
    # aprobando una compra). Lo ve en su tablero sin ser el dueño
    waiting_role = Column(Text)
    # public.users.id_user (tabla foránea, sin FK)
    assignee_id = Column(Uuid)
    assignee_name = Column(Text)
    priority = Column(Text, nullable=False)

    scheduled_date = Column(Date)
    # Opcional: el formulario de alta no la pide; se completa al editar
    commitment_date = Column(Date)
    current_situation = Column(Text)
    next_step = Column(Text)
    next_step_date = Column(Date)

    # Checks de cierre (reemplazan "Finalizado – pendiente Visión / informe / facturar")
    report_delivered = Column(Boolean, nullable=False, default=False)
    uploaded_to_vision = Column(Boolean, nullable=False, default=False)
    invoiced = Column(Boolean, nullable=False, default=False)
    closed_at = Column(DateTime)

    # Bloqueo optimista: el front envía la versión que leyó
    version = Column(Integer, nullable=False, default=1)

    created_by = Column(Text)
    updated_by = Column(Text)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    deleted_at = Column(DateTime)


class WorkItemEvent(Base):
    """Bitácora del trabajo: cambios de estado, rol, responsable, seguimiento,
    comentarios, checks y vínculos con inspecciones."""

    __tablename__ = "work_item_event"
    __table_args__ = {"schema": "internal_management"}

    id_event = Column(
        Integer,
        Sequence("work_item_event_id_seq", schema="internal_management"),
        primary_key=True,
        nullable=False,
    )
    work_item_id = Column(
        Integer,
        ForeignKey("internal_management.work_item.id_work_item"),
        nullable=False,
    )
    event_type = Column(Text, nullable=False)
    from_value = Column(Text)
    to_value = Column(Text)
    note = Column(Text)
    inspection_id = Column(Integer)

    created_by = Column(Text)
    created_by_role = Column(Text)
    created_at = Column(DateTime, server_default=func.now())
