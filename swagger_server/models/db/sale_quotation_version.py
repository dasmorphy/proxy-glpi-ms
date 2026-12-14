from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    Sequence,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

from swagger_server.models.db import Base


class SaleQuotationVersion(Base):
    """Versión de una proforma: foto del documento (PDF) en cada guardado con
    cambios (docs/logica-negocio.md, sección 7)."""

    __tablename__ = "sale_quotation_version"
    __table_args__ = (
        UniqueConstraint(
            "quote_id",
            "version_number",
            name="sale_quotation_version_quote_number_key",
        ),
        {"schema": "internal_management"},
    )

    id_version = Column(
        Integer,
        Sequence("sale_quotation_version_id_seq", schema="internal_management"),
        primary_key=True,
        nullable=False,
    )
    quote_id = Column(
        Integer,
        ForeignKey(
            "internal_management.sale_quotation.id_quote",
            onupdate="NO ACTION",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    # 1, 2, 3... por proforma
    version_number = Column(Integer, nullable=False)
    # Datos con los que se genera el PDF (build_proforma_document_data en JSON)
    snapshot = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=False)
    total = Column(Numeric(15, 2))
    created_at = Column(DateTime, server_default=func.now())
    created_by = Column(Text)
