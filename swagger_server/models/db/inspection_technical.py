from swagger_server.models.db import Base
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Integer,
    Sequence,
    String,
    Text,
    Time,
    ForeignKey,
    Uuid,
    func
)


class InspectionTechnical(Base):
    __tablename__ = 'inspection_technical'
    __table_args__ = {'schema': 'internal_management'}

    id_inspection = Column(
        Integer,
        Sequence("tickets_management_id_seq", schema="internal_management"),
        primary_key=True,
        nullable=False
    )

    management_area = Column(Text)
    type = Column(Text)
    next_area = Column(Text)
    title_ticket = Column(Text)
    status = Column(Text)
    case_type = Column(Text)
    commitment_date = Column(DateTime)
    # Solo para type = Soporte (reemplazan a commitment_date)
    start_date = Column(DateTime)
    end_date = Column(DateTime)
    management_status = Column(Text)
    code = Column(Text)
    contact = Column(Text)
    client_id = Column(Integer)
    ubication_id = Column(Integer)
    client_name = Column(Text)
    ubication_name = Column(Text)
    priority = Column(Text)
    responsible_id = Column(Uuid)
    responsible_name = Column(Text)
    sales_user = Column(Text)
    approve_support = Column(Boolean)
    # Trabajo del tablero de seguimiento al que pertenece (sección 9 de la doc).
    # La FK está en scripts.sql; aquí va sin ForeignKey para no obligar a cargar
    # el modelo WorkItem en los tests que solo usan inspecciones
    work_item_id = Column(Integer)

    created_by = Column(Text)
    updated_by = Column(Text)
    
    created_at = Column(
        DateTime,
        server_default=func.now()
    )

    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now()
    )