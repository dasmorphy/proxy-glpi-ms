"""Datos del documento de la proforma (PDF / Word / Excel) y su foto en JSON
para el historial de versiones (docs/logica-negocio.md, sección 7)."""
from datetime import date, datetime
from decimal import Decimal

from swagger_server.utils.proforma_pdf import format_quantity


def build_proforma_document_data(quotation, inspection, company, seller, items, components, equipment):
    """Arma el diccionario que reciben generate_proforma_pdf / _word / _excel con
    lo que retorna el repositorio (get_sale_quotation_document)."""
    components_by_item = {}
    for component in components:
        components_by_item.setdefault(component.quotation_item_id, []).append(component)

    def product(material_id):
        record = equipment.get(material_id)
        return record.product if record else None

    def margin_rate(item):
        # En los bundles el % es el ponderado de sus componentes, sobre la
        # venta: ganancia / PVP (PVP = costo + ganancia)
        base = getattr(item, "base_price", None)
        margin = getattr(item, "profit_margin_dollar", None)
        if item.is_bundle and base is not None and margin is not None and base + margin:
            return margin / (base + margin)
        return getattr(item, "profit_margin", None)

    document_items = []
    for item in items:
        label = None
        model = item.model
        description = item.description
        if item.is_bundle:
            label, model = "Materiales varios", model or "M/V"
            description = ", ".join(
                f"{format_quantity(component.quantity)} {name}"
                for component in components_by_item.get(item.id_item, [])
                for name in [product(component.material_id) or component.description]
                if name
            )
        elif item.is_labor:
            label, model = "Mano de obra", model or "M/V"
        elif not item.is_new and item.material_id in equipment:
            model = equipment[item.material_id].model
            description = equipment[item.material_id].product

        quantity = item.quantity or 0
        document_items.append({
            "item_number": item.item_number,
            "model": model,
            "label": label,
            "description": description,
            "quantity": item.quantity,
            "base_price": getattr(item, "base_price", None),
            "profit_margin": margin_rate(item),
            "profit_margin_dollar": getattr(item, "profit_margin_dollar", None),
            "price": (item.total or 0) / quantity if quantity else item.total,
            "total": item.total,
        })

    seller_attributes = (seller.attributes if seller else None) or {}

    def seller_contact(value):
        # Vacío -> None: el documento usa el teléfono / correo de la empresa
        return str(value).strip() or None if value else None

    return {
        "quote_number": quotation.quote_number,
        "date": quotation.created_at,
        "ruc": company.identity if company else None,
        "client": company.company_name if company else None,
        "requested_by": inspection.contact if inspection else None,
        "project": inspection.title_ticket if inspection else None,
        # Asesor asignado a la inspección (sales_user); sin asignar, quien creó la proforma
        "seller_name": (
            seller_attributes.get("fullname")
            or (getattr(inspection, "sales_user", None) if inspection else None)
            or quotation.created_by
            or ""
        ),
        # Contacto del asesor (public.users.email / attributes.cell_phone)
        "seller_phone": seller_contact(seller_attributes.get("cell_phone")),
        "seller_email": seller_contact(getattr(seller, "email", None)),
        "items": document_items,
        "subtotal": quotation.subtotal,
        "iva_rate": getattr(quotation, "iva_rate", None),
        "iva": quotation.iva,
        "total": quotation.total,
        "delivery_time": quotation.delivery_time,
        "payment_terms": quotation.payment_terms,
        "validity_days": quotation.validity_days,
    }


def _to_json(value):
    if isinstance(value, dict):
        return {key: _to_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_json(item) for item in value]
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (Decimal, float)):
        # Texto: conserva los decimales exactos (los formatos usan Decimal(str(x)))
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def document_to_snapshot(data):
    """Foto del documento apta para JSONB: Decimal/float como texto y fechas en ISO."""
    return _to_json(data)


def document_from_snapshot(snapshot):
    """Reconstruye el diccionario del documento a partir de la foto guardada."""
    data = dict(snapshot)
    value = data.get("date")
    if isinstance(value, str) and value:
        data["date"] = datetime.fromisoformat(value)
    return data
