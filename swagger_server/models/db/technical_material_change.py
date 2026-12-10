from sqlalchemy import Column, DateTime, ForeignKey, Integer, Sequence, Text, func

from swagger_server.models.db import Base


class TechnicalMaterialChange(Base):
    """Cambio del técnico en los materiales de un registro que ya tiene proforma
    (devuelto a Técnica). Se aplica a la proforma al volver a aprobarse
    (docs/logica-negocio.md, sección 6)."""

    __tablename__ = "technical_material_change"
    __table_args__ = {"schema": "internal_management"}

    ACTION_ADDED = "Agregado"
    ACTION_MODIFIED = "Modificado"
    ACTION_REMOVED = "Eliminado"

    id_change = Column(
        Integer,
        Sequence("technical_material_change_id_seq", schema="internal_management"),
        primary_key=True,
        nullable=False,
    )
    inspection_id = Column(
        Integer,
        ForeignKey(
            "internal_management.inspection_technical.id_inspection",
            onupdate="NO ACTION",
            ondelete="NO ACTION",
        ),
        nullable=False,
    )
    # Sin FK: el material puede eliminarse (acción Eliminado)
    material_tech_ticket_id = Column(Integer, nullable=False)
    action = Column(Text, nullable=False)
    # Producto antes / después del cambio (catálogo o nombre del producto nuevo)
    previous_material_id = Column(Integer)
    previous_description = Column(Text)
    previous_quantity = Column(Integer)
    material_id = Column(Integer)
    description = Column(Text)
    quantity = Column(Integer)
    # Línea de la proforma del material eliminado (su vínculo se borra al eliminarlo)
    quotation_item_id = Column(Integer)
    additional_material_id = Column(Integer)

    applied_at = Column(DateTime)
    applied_by = Column(Text)
    created_at = Column(DateTime, server_default=func.now())
    created_by = Column(Text)
