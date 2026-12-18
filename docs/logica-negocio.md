# Lógica de negocio

Documento vivo con los flujos de negocio de la API. Cada sección describe un
flujo: qué lo dispara, qué tablas toca y qué reglas aplica. Al cambiar un flujo,
actualizar su sección; al agregar uno nuevo, añadirlo al índice.

Las referencias a código apuntan a funciones (no a números de línea, que
cambian). Salvo que se indique otra cosa, están en
`swagger_server/repository/internal_management_repository.py`.

## Índice

1. [Materiales pendientes de creación](#1-materiales-pendientes-de-creación)
2. [Documentos de la inspección](#2-documentos-de-la-inspección)
3. [Tipo de inspección (Soporte / Asistencia)](#3-tipo-de-inspección-soporte--asistencia)
4. [Registro de proveedores](#4-registro-de-proveedores)
5. [Devolver un registro a Comercial](#5-devolver-un-registro-a-comercial)
6. [Devolver un registro a Técnica](#6-devolver-un-registro-a-técnica)
7. [Documentos de la proforma (PDF / Word / Excel)](#7-documentos-de-la-proforma-pdf--word--excel)
8. [Exportar registros comerciales a Excel](#8-exportar-registros-comerciales-a-excel)
9. [Tablero de trabajos](#9-tablero-de-trabajos)

---

## 1. Materiales pendientes de creación

### Propósito

Los **productos nuevos** son productos que todavía no existen en el catálogo
(`technical.technical_equipment`). Pueden aparecer en dos momentos:

- **Registro técnico** (`/register-technical`): el técnico agrega un producto
  que no está en el catálogo. El pendiente se genera **al guardar el técnico**,
  para que logística pueda crearlo en el catálogo antes de que exista la
  proforma.
- **Proforma** (`/register-commercial`): el comercial agrega un producto nuevo a
  mano, como ítem suelto o como componente de **materiales varios**. El
  pendiente se genera **al aprobar** la gestión comercial.

Un producto nuevo del técnico puede cotizarse como ítem suelto o dentro de
materiales varios, pero en **una sola línea** de la proforma.

Con el pendiente, bodega puede entregar el producto aunque no esté en el
catálogo y darlo de alta después sin perder la trazabilidad de lo entregado.

### Tabla

`internal_management.pending_material` (modelo `PendingMaterial`,
`swagger_server/models/db/pending_material.py`)

| Campo | Descripción |
|---|---|
| `inspection_id` | Ticket (inspección) al que pertenece. Siempre presente |
| `material_tech_ticket_id` | Material del registro técnico que lo originó. **Único**. `NULL` si lo originó la proforma |
| `quote_id` | Proforma aprobada. `NULL` hasta que se aprueba: es lo que indica si el pendiente ya está **vinculado** |
| `quotation_item_id` / `additional_material_id` | Línea aprobada: un ítem o un componente de materiales varios (uno de los dos). Ambos **únicos** |
| `name_material`, `description`, `model`, `quantity`, `base_price`, `profit_margin`, `profit_margin_dollar` | Datos sugeridos. Vienen del técnico y se actualizan con los de la proforma al aprobarse |
| `status` | `Pendiente`, `Creado` o `Eliminado de proforma` |
| `material_id` | Producto creado en el catálogo; `NULL` mientras está pendiente |
| `created_at/by`, `resolved_at/by` | Auditoría |

`sale_quotation_item` y `sale_additional_materials` tienen
`material_tech_ticket_id`, que guarda de qué material del técnico proviene la
línea nueva. Es lo que permite vincular el pendiente en lugar de duplicarlo.
Los componentes además tienen `is_new`, `model` y `description` (un componente
nuevo no tiene `material_id`).

Las migraciones están al final de `scripts.sql` (secciones *PENDIENTES DESDE EL
REGISTRO TÉCNICO* y *PRODUCTOS NUEVOS EN MATERIALES VARIOS*).

### Estados

| Desde | Evento | Hacia |
|---|---|---|
| — | El técnico guarda un producto nuevo, o se aprueba una proforma con un producto nuevo agregado por el comercial | `Pendiente` |
| `Pendiente` | El comercial guarda la proforma sin ese producto del técnico | `Eliminado de proforma` |
| `Pendiente` | Al editar una proforma ya aprobada, el comercial quita un producto nuevo que agregó él | `Eliminado de proforma` (y se desvincula de la proforma) |
| `Eliminado de proforma` | El comercial vuelve a incluirlo en la proforma | `Pendiente` |
| `Pendiente` | Logística lo crea en el catálogo (desde el modal de entrega o desde la lista de pendientes) | `Creado` |

- `Eliminado de proforma`: el comercial guardó la proforma sin ese producto del
  técnico. Es reversible: si lo vuelve a incluir, el pendiente regresa a
  `Pendiente`. No se puede crear en el catálogo en este estado.
- `Creado` es final.

### 1.1 Registro técnico

Función: `_save_technical_materials` (la usan `post_ticket_technical` y
`update_ticket_technical`).

- En la edición, los materiales que llegan con `id_material` **se actualizan**
  en lugar de recrearse, para conservar el vínculo con su pendiente. Los que no
  llegan se eliminan.
- `_sync_technical_pendings`: un pendiente por cada material con
  `material_id = NULL`. Usa `name_material = other` (o `material_description` si
  no hay `other`) y `description = material_description`.
  - Mientras el pendiente no esté en una proforma aprobada ni en el catálogo,
    sigue los cambios del técnico (nombre, descripción, cantidad).
  - Si el técnico cambia el producto nuevo por uno del catálogo, el pendiente
    se elimina.
- `_release_technical_pendings` (material quitado por el técnico): si el
  pendiente todavía no llegó a la proforma aprobada ni al catálogo, se elimina.
  Si ya llegó, se conserva y solo se desvincula del técnico.

### 1.2 Proforma

Función: `save_sale_quotation`.

- Los ítems y los componentes pueden enviar `material_tech_ticket_id`, sean
  productos nuevos o del catálogo: es el material del técnico del que proviene la
  línea y con él se aplican los cambios del técnico (sección 6).
  `_validate_quotation_technical_materials` valida que pertenezca a la misma
  inspección y que no se repita en la proforma; si no, error 400.
- Un componente de materiales varios sin `material_id` debe ser un producto
  nuevo (`is_new` con descripción); si no, error 400
  (`_validate_quotation_quantities`).
- `_sync_quotation_pendings`: los pendientes del técnico que la proforma no
  incluye pasan a `Eliminado de proforma`, y los que vuelve a incluir regresan a
  `Pendiente`. Solo afecta a los pendientes sin vincular y que no están en
  `Creado`.

### 1.3 Aprobación de la gestión comercial

Función: `_generate_pending_materials(session, quote_id, user)`. Es
**idempotente**.

Antes, al pasar la gestión a Aprobada (`POST` con `status_id = 5`, o `PUT`
que la cambia a 5), `_ensure_quotation_priced` rechaza con 400 una proforma con
líneas sin precio (`base_price` NULL; ítems que no son materiales varios y
componentes), nombrándolas: el total y la factura quedarían por debajo de lo
real. Un `PUT` sobre una gestión que ya estaba Aprobada no se valida.

Se procesan las líneas nuevas de la proforma con `material_id IS NULL`: los
ítems con `is_new = True` (sin mano de obra) y los componentes de materiales
varios con `is_new = True`.

- Si la línea trae `material_tech_ticket_id` y ese pendiente está libre, **se
  vincula**: se le asignan `quote_id` y `quotation_item_id` o
  `additional_material_id`, se actualizan
  cantidad, modelo y precios con los de la proforma, y si estaba en
  `Eliminado de proforma` vuelve a `Pendiente`.
- Si no, se crea un pendiente nuevo con origen proforma.

| Disparador | Endpoint | Condición |
|---|---|---|
| `post_ticket_commercial` | `POST /register-commercial` | Viene `sale_quotation` y `status_id == 5` (Aprobada) |
| `update_ticket_commercial` | `PUT /register-commercial` | La gestión queda en Aprobada |
| `get_project_materials` | `GET /project-materials/{id_task}` | Respaldo para proformas aprobadas antes de existir los pendientes |
| `post_material_delivery` | `POST /material-delivery` | Mismo respaldo |

### 1.4 Entrega de un producto pendiente

En `post_material_delivery`, si el ítem o el componente de la proforma no tiene
`material_id`:

- Se busca su pendiente; si no existe, error 400.
- El detalle se guarda con `pending_material_id` y
  `material_id = pending.material_id`.
- Si el pendiente aún no se creó en el catálogo, **no se descuenta stock**.
  Si ya se creó (por ejemplo, desde el técnico antes de la proforma), se
  descuenta del producto creado.
- Siempre se valida que no se entregue más de lo aprobado en la proforma.
- La **Asistencia** no pasa por esta entrega: al aprobarse la proforma se
  registra una entrega automática con el mismo modelo (`task_id` y
  `delivered_to` en `NULL`). Sus productos nuevos quedan igual, con su
  pendiente y sin descontar stock (sección 3).

### 1.5 Resolución (alta en el catálogo)

Endpoint: `POST /pending-material/{id_pending_material}/resolve`
Función: `resolve_pending_material`

Hay dos modos:
- **Crear producto** (sin `material_id`): crea un `TechnicalEquipment` nuevo.
- **Usar producto existente** (con `material_id`): vincula el pendiente a ese
  producto del catálogo, sin crear otro. Sirve cuando varios pendientes de
  distintas inspecciones o proformas son el mismo producto: el primero se crea
  y los demás se vinculan a él. Los datos del producto (nombre, precio,
  proveedor) no cambian; `stock` son las unidades recibidas y se suman al
  stock actual.

No se resuelven otros pendientes automáticamente por nombre: cada uno conserva
su línea de proforma, su material técnico, su cantidad y sus entregas, y una
persona elige qué producto le corresponde.

1. Bloquea el pendiente. Debe estar en `Pendiente`: si está en
   `Eliminado de proforma` o en `Creado`, error 400. Con `material_id`, también
   bloquea el producto; si no existe, error 404.
2. Valida el stock:
   - Con proforma aprobada (`quote_id` presente): stock ≥ cantidad de la
     proforma. Con un producto existente, se compara stock actual + recibido.
   - Sin proforma aprobada: stock ≥ 0.
3. Producto nuevo: `stock = stock ingresado − ya entregado`. Producto
   existente: `stock = stock actual + recibido − ya entregado`.
4. Enlaza las entregas previas al producto.
5. Si el pendiente viene del técnico:
   - Actualiza `material_tech_ticket.material_id`. Así, cuando el comercial arme
     la proforma, lo verá como producto del catálogo, con su precio.
   - Si la proforma todavía no está aprobada, los ítems y componentes que lo
     referencian pasan a `material_id = producto` y `is_new = False`.
6. Marca el pendiente como `Creado`.

### 1.6 Consulta

`GET /pending-material` (`get_pending_materials`) admite los filtros opcionales
`quote_id`, `inspection_id` y `status`. Usa *outer join* con la proforma porque
los pendientes del técnico pueden no tener una. Devuelve `origin` (`Técnico` o
`Proforma`), los datos del ticket (`inspection_code`, `title_ticket`,
`client_name`), `quote_number` y `additional_material_id`.

### Front (pw-tickets)

- `register-ticket-technical`: envía `id_material` al editar.
- `register-ticket-commercial`: conserva y envía `material_tech_ticket_id` en
  los ítems nuevos que vienen del técnico. El modal de materiales varios permite
  agregar "Material existente", "Producto nuevo" o uno "Del registro técnico";
  si este ya estaba como ítem suelto, al aplicar se mueve al grupo. Los ítems de
  la proforma tienen el mismo selector "Del registro técnico", con los productos
  del técnico que todavía no están en ninguna línea (ni como ítem ni en
  materiales varios). Así, si se quitó el ítem o se edita una proforma guardada,
  se puede volver a vincular al pendiente del técnico en lugar de crear un
  "Producto nuevo" suelto que al aprobar generaría otro pendiente.
- `register-ticket-commercial`: también conserva y envía `material_tech_ticket_id`
  en las líneas del catálogo que vienen del técnico (al armar la proforma desde
  `/inspection-materials` y al editar una guardada); si Comercial cambia el
  producto de la línea, se quita. Ya no agrega al editar los materiales que el
  técnico registró después (`mergeTechnicalMaterials` se eliminó): el backend los
  pasa a la proforma al volver a aprobar el registro técnico (sección 6). Al
  editar muestra "Cambios del registro técnico" (`GET
  /technical-material-changes/{id_inspection}`).
- `components/modals/pending-product-dialog`: diálogo reutilizable para crear el
  producto o, con "Usar producto existente", vincularlo a uno del catálogo
  (`tech-materials` del servicio técnico). Las opciones del catálogo se ordenan
  poniendo primero las que comparten palabras con el nombre o modelo del
  pendiente. Lo usan el modal de entrega de materiales y la página de pendientes.
- `pages/tables/pending-materials`: ruta `/productos-pendientes`, en el menú
  "Productos pendientes" (permiso `LOGISTICA`).

### Invariantes y riesgos

- Solo se puede editar una gestión comercial en estado Pendiente
  (`update_ticket_commercial`). Una vez aprobada, la proforma no cambia.
- `save_sale_quotation` **borra y recrea** los ítems y componentes de la
  proforma. Desde el commit `71dba1e`, una gestión ya aprobada se puede editar
  (por ejemplo, cuando se devuelve a Comercial), y sus pendientes ya están
  vinculados a las líneas. Por eso, antes de borrarlas,
  `_unlink_quotation_pendings` desvincula los pendientes de la proforma, y
  después `_relink_quotation_pendings` vuelve a vincular cada uno a la línea
  recreada con la misma clave (`_pending_line_key`): el material del técnico o,
  si no tiene, descripción + modelo. No se usa `item_number`, para que reordenar
  no los cruce. El pendiente toma la cantidad y los precios de la nueva línea.
  Si no hay coincidencia, queda con `quote_id = NULL` y, si estaba `Pendiente`,
  pasa a `Eliminado de proforma` (`Creado` no cambia). Si alguna línea ya tiene
  entregas (`material_delivery_detail`), se responde 400: el detalle de la
  entrega referencia la línea y no se puede recrear.
- `checked_item` es opcional en `POST` y `PUT /register-commercial`. Si un ítem
  no lo envía, `save_sale_quotation` conserva el valor anterior buscando la línea
  por `material_id`, luego por `material_tech_ticket_id` y por último por
  `item_number` (mano de obra, materiales varios y productos nuevos a mano); sin
  coincidencia queda en `false`. Si se reordenan esas últimas líneas, el valor
  puede quedar en otra línea, y dos líneas con el mismo `material_id` comparten
  el mismo valor anterior.
- Al devolver la proforma (`sale_quotation.items` en `GET /register-commercial`),
  los ítems con `is_labor = true` van al final; el resto mantiene el orden que
  trae la consulta. Solo cambia la respuesta: `item_number` y la BD no se tocan.
- El técnico debe enviar `id_material` al editar. Si no lo envía, sus
  materiales se recrean y los pendientes sin vincular se eliminan y se vuelven
  a generar.

### Tests

`swagger_server/test/test_material_delivery.py`, clases
`TestMaterialDeliveryRepository`, `TestTechnicalPendingMaterials`,
`TestBundleNewProducts` y `TestEditApprovedQuotation`.

---

## 2. Documentos de la inspección

### Propósito

Los archivos adjuntos se guardan **por inspección** (no por gestión), en
`internal_management.inspection_documents`, y se ven juntos en el detalle del
ticket.

### Cómo se reciben

| Endpoint | Formato | Comportamiento |
|---|---|---|
| `POST /inspection`, `POST /register-technical`, `POST /register-commercial`, `POST /register-financial` | `multipart/form-data` (`data` en JSON como texto + `files`) | Guarda la gestión y sus documentos |
| `PUT /register-technical`, `PUT /register-commercial`, `PUT /register-financial` | `application/json` o `multipart/form-data` (mismos campos) | Actualiza la gestión y **agrega** los documentos recibidos; los existentes no se modifican ni eliminan |

- En el controlador, el POST usa `_post_with_documents` y el PUT usa
  `_update_ticket_management`. Los dos leen el multipart con
  `_parse_multipart_request`.
- En Connexion 2, `application/json` debe declararse **primero** en el
  `requestBody` de los PUT. Si no, las peticiones JSON fallan.
- `validate_documents` rechaza las extensiones no permitidas (400) antes de
  escribir nada.
- `_save_inspection_documents` escribe los archivos dentro de la misma
  transacción. Si la transacción falla, `remove_documents` borra los archivos
  ya escritos.
- Las imágenes de los registros técnicos de campo (`management_technical_id`
  informado) **no** van a `INSPECTION_DOCUMENTS_PATH`: `save_field_record_image`
  las escribe en `FIELD_RECORD_IMAGES_PATH` (por defecto
  `/var/www/uploads/technical`, la carpeta que nginx publica y que también usa
  technical-control-ms) y en `document_path` guarda la ruta pública
  `FIELD_RECORD_IMAGES_URL/<archivo>` (`/uploads/technical/...`). Así la app y la
  web las abren con `TECHNICAL_BASE_URL + document_path`, como las imágenes de
  `tech_record_image`. `resolve_document_path` traduce esa ruta pública a la
  carpeta en disco, así que `GET /inspection-documents/{id}` también las sirve.
  El contenedor necesita el volumen `/var/www/uploads/technical` con permiso de
  escritura (ver `docker-compose.yml`).
- Un registro de campo solo admite imágenes (`validate_images`,
  `IMAGE_EXTENSIONS`: png, jpg, jpeg, gif, webp, bmp) al crearlo o editarlo;
  otro tipo de archivo → 400. La web las sube al editar el registro
  (`/editar-registro-tecnico/:inspection_id/:id_management_technical`) y se
  agregan a las que ya tiene.

### Eliminación

`DELETE /inspection-documents/{id_document}` borra el registro de
`inspection_documents` (404 si no existe) y, después del commit, su archivo
del disco. La ruta se valida con `resolve_document_path` (solo dentro de
`INSPECTION_DOCUMENTS_PATH` o `FIELD_RECORD_IMAGES_PATH`). Si el archivo ya no
existe o no se puede borrar, solo se registra un warning: la respuesta es 200
con `data.file_deleted = false`. En la web se elimina desde la sección
Documentos del detalle (`ticket-detail-sidebar`), con modal de confirmación.

### Front (pw-tickets)

`glpi.service.ts`: `save*` y `updateTicket*` envían `buildMultipart(data, files)`.
Los formularios técnico, comercial y financiero muestran `app-document-upload`
también al editar.

### Tests

`swagger_server/test/test_financial_update.py`, clase `TestUpdateTicketDocuments`.

---

## 3. Tipo de inspección (Soporte / Asistencia)

### Propósito

`inspection_technical.type` distingue:

- **Inspección**: flujo completo Técnica → Comercial → Proyectos → Financiera.
- **Asistencia**: Técnica → Comercial → **Financiera** (sin Proyectos). En
  Técnica y Comercial sigue el flujo de la Inspección (registro técnico con
  materiales, aprobación técnica, proforma). Usa fecha inicio y fin, en el front
  se aprueba desde la bandeja "Soportes / Asistencias", y al aprobarse su
  gestión comercial pasa directo a Financiera descontando el stock (ver
  "Aprobación comercial de la Asistencia").
- **Soporte**: solo se registra en `inspection_technical` y no continúa a las
  siguientes áreas.

`NULL` (inspecciones antiguas) se trata como Inspección; por eso `_in_flow()` usa
`type IS DISTINCT FROM 'Soporte'` y no `type != 'Soporte'`, que descartaría los
`NULL`. `SUPPORT_TYPES` (Soporte y Asistencia) solo se usa para las fechas.

### Reglas

- `post_inspection_technical`: `type` se valida con `_inspection_type`
  (vacío → Inspección; otro valor → 400). Un Soporte queda en
  `management_area = 'Técnica'` con `next_area = NULL`, aunque llegue con
  estado "Listo para cotizar" (el estado se guarda, el área no cambia). La
  Asistencia toma las áreas igual que una Inspección.
- Soporte y Asistencia usan `start_date` y `end_date` en lugar de
  `commitment_date`: ambas obligatorias y `end_date >= start_date`
  (`_validate_support_dates`, en POST y PUT, sobre el registro resultante). Las
  fechas ISO con zona se guardan en UTC sin zona (`_parse_datetime`), igual que
  `commitment_date` al editar.
- `update_inspection_technical`: acepta `type`. "Listo para cotizar" no mueve
  un Soporte a Comercial. Pasar a Soporte da 400 si la inspección ya avanzó
  (`_inspection_started_flow`: salió de Técnica o tiene registro técnico o
  comercial) y deja `approve_support = false`, `next_area = NULL`. Pasar de
  Soporte a Inspección/Asistencia estando en Técnica restaura
  `next_area = 'Comercial'` y `approve_support = false`.
- `post_ticket_technical`, `post_ticket_commercial` y
  `approve_technical_inspection` rechazan un Soporte con 400
  (`_ensure_not_support`). La Asistencia los acepta.
- Aprobación:
  - Soporte: `POST /approve-support` → `approve_support = true`; se queda en
    Técnica. Una Asistencia ahí responde 400.
  - Asistencia: `approve_technical_inspection` (igual que una Inspección: registro
    técnico `Aprobado`, inspección "Listo para cotizar" → Comercial) y además
    `approve_support = true`, para que el front la muestre aprobada.
- **Asistencias antiguas**: antes se aprobaban con `/approve-support` y pasaban a
  Comercial sin registro técnico. Siguen en su área;
  `_legacy_approved_assistance()` (Asistencia con `approve_support = true`) las
  excluye de `pending_technical` cuando no tienen registro técnico.
- `GET /register-technical`:
  - `type` (uno o varios, `_type_condition`).
  - `responsible` (lo envía el front para el rol técnico): `responsible_id =
    responsible` y las **Asistencias solo salen si `management_status` no es
    `Completado`** (incluye `NULL`). Las Inspecciones no se filtran por
    `management_status`. Sin `responsible` (otros roles) sale todo.
  - `pending_commercial` excluye el Soporte.
- `GET /inspection`: `pending_technical=true` y `pending_commercial=true`
  excluyen el Soporte (`_in_flow()`). Filtro opcional
  `type=Inspección|Soporte|Asistencia`; `pending_approve_support=true` →
  `approve_support` no es `true` (el front lo usa solo con `type=Soporte`). Con
  `responsible_id` o `responsible` (consulta de un técnico) se aplica la misma regla
  que en `/register-technical`: las Asistencias en `management_status = 'Completado'`
  no salen (`_not_completed_assistance()`).
- Dashboard: `_dashboard_inspection_conditions` (fechas + `_in_flow()`) lo
  usan `get_dashboard_counts` y `get_dashboard_area_times`, así que los
  Soportes no cuentan en pendientes, finalizados, cotizaciones, facturas, SLA
  ni tiempos por área. Las Asistencias cuentan como una Inspección.
- Dashboard `pending_technical` y `GET /inspection?pending_technical=true`: en el
  flujo y sin registro técnico (salvo Asistencias antiguas aprobadas) **o** con
  el registro técnico en `Devuelto` (sección 6).
- Dashboard `pending_commercial`: mismo conteo que
  `GET /inspection?pending_commercial=true` (en el flujo, `status = 'Listo para
  cotizar'` y sin registro comercial). Las que siguen en Técnica no cuentan.

### Personal técnico y registros técnicos

Un Soporte o una Asistencia tiene su propio **personal técnico**, como un
proyecto. Una Inspección lo asigna al crear el proyecto.

- Tabla `internal_management.inspection_technical_assignments`
  (`InspectionTechnicalAssignment`): `inspection_id` + `user_id`
  (`public.users.id_user`, sin FK porque `public.users` es una tabla foránea; la
  existencia la valida la API), única por par. Equivale a
  `technical.task_technical_assignments`.
- `assigned_technicians` (lista de `id_user`), en `data`:
  - `POST /inspection`: obligatoria con al menos uno para Soporte y Asistencia
    (`_save_technicians`); se ignora en una Inspección. Se quitan los repetidos.
  - `PUT /inspection/{id}`: si llega, **reemplaza** la guardada (vacía → 400); si
    no llega, se conserva. Así los Soportes / Asistencias anteriores a este cambio
    (sin personal) se siguen editando. Al pasar a Inspección se elimina.
  - Un id que no es UUID o no existe en `public.users` → 400.
- `technical.technical_record` queda solo para Proyectos técnicos. Los registros
  de Soportes / Asistencias se escriben con `/register-technical` y se leen con
  `GET /inspection` (ver "Registros técnicos de campo"); los pocos registros
  antiguos de `technical_record` con `inspection_id` ya no se consultan.
- `GET /inspection` y `GET /register-technical` (`_support_staff`) devuelven en
  cada Soporte / Asistencia:
  - `assigned_technicians`: `[{id_user, user, fullname}]`.
  - `record_technical`: los registros de campo del caso (`_add_field_records`),
    más recientes primero, con `source = register_technical`:
    `id_management_technical`, `code_management`, `resume` (= `description`), `vehicle`, `status`
      (= `record_status`), `approval_status` (= `status` del flujo),
      `technical_staff`, `materials` (`id_material`, `id_equipment`, `material`,
      `other`, `material_description`, `quantity`) e `images` (rutas públicas
      `/uploads/technical/...` de `inspection_documents` del registro; se abren
      con `TECHNICAL_BASE_URL`).

### Registros técnicos de campo (app)

Los técnicos registran su trabajo en un Soporte / Asistencia desde la app con
`POST /register-technical` y `field_record = true`. Conviven en
`internal_management.technical_ticket_management` con la gestión técnica de la
web y se distinguen por `is_field_record`:

| | Gestión técnica (web) | Registro de campo (app) |
|---|---|---|
| `is_field_record` | `false` | `true` |
| Por caso | Una (409 si ya existe) | Varias |
| Tipos | Inspección y Asistencia (Soporte → 400) | Soporte y Asistencia (Inspección → 400) |
| `vehicle`, `record_status` | `NULL` | Del registro (`record_status`: `Completado` / `Incompleto`) |
| Personal | — | `technical.tech_staff_record` (`inspection_id` + `management_technical_id`) |
| Imágenes / documentos | `inspection_documents` (`management_technical_id NULL`), archivo en `INSPECTION_DOCUMENTS_PATH` | `inspection_documents` con su `management_technical_id`, archivo en `FIELD_RECORD_IMAGES_PATH` (ruta pública `/uploads/technical/...`) |

- Se quitó el `UNIQUE (inspection_id)` de `technical_ticket_management`; la regla
  "una gestión por inspección" la valida la API solo para `is_field_record = false`.
- Bloqueos (`_ensure_field_record_allowed`, en el POST y el PUT): 400 si el caso
  tiene `approve_support = true` o si `management_area` no es `NULL` ni `Técnica`
  (el Soporte nunca sale de Técnica).
- `technical_staff` (lista de `id_user`) se guarda **solo si llega**; en el PUT,
  si llega reemplaza el personal del registro. Un id que no es UUID → 400.
- `PUT /register-technical`: con `id_management_technical` de un registro de campo
  actualiza `description`, `vehicle`, `record_status`, `materials`,
  `technical_staff` y agrega sus imágenes, sin tocar el flujo. **Sin**
  `id_management_technical` se edita la gestión de la web, nunca un registro de campo.
- Todas las consultas del flujo usan solo la gestión (`is_field_record = false`):
  `GET /register-technical`, el join de `GET /inspection` (`technical_id`,
  `description_technical`, `pending_technical`), contadores del dashboard,
  `_inspection_started_flow`, devolver a Técnica y los materiales de la proforma
  (`get_inspection_materials` y su validación). Los materiales de los registros
  de campo **no** pasan a la proforma.
- Aprobación (`_approve_technical_records`): `approve-support` (Soporte) y
  `approve-technical-inspection` (Asistencia) marcan `Aprobado` la gestión y todos
  los registros de campo del caso. La Asistencia se puede aprobar aunque no tenga
  gestión ni registros; la Inspección sigue exigiendo su gestión (404).
- La app los lista desde `GET /inspection?type=Soporte&type=Asistencia&technical=<id_user>`
  (`record_technical` de cada caso). "Registros recientes" (technical-control-ms,
  `GET /technical_record`) sigue mostrando solo los registros de proyectos.

  En una Inspección ambos son `[]`. El filtro del técnico (`responsible` /
  `responsible_id`) **no** cambia: sigue siendo el responsable, no el personal
  técnico.
- `GET /inspection?technical=<id_user>` (UUID; otro valor → 400): registros
  donde ese usuario es el responsable (`responsible_id`) **o** está en el
  personal técnico (`inspection_technical_assignments`), vía
  `_technical_condition`. Se combina con los demás filtros (p. ej. `type`). No
  aplica la regla de Asistencias completadas de `responsible` / `responsible_id`.

### Aprobación comercial de la Asistencia

> **TEMPORAL (2026-11-26): el descuento de bodega está desactivado.** Las llamadas
> a `_discount_assistance_materials` en `post_ticket_commercial` y
> `update_ticket_commercial` están comentadas: al aprobarse, la Asistencia pasa a
> Financiera y genera sus pendientes, pero no crea la entrega automática, no
> descuenta stock ni valida que alcance (el paso 3 de abajo no se ejecuta). Las
> entregas de bodega a proyectos (`post_material_delivery`) siguen descontando.
> Las Asistencias aprobadas en este período no se descuentan al reactivarlo (ya
> están en Financiera y bloqueadas). Los tests del descuento están marcados con
> `@DISCOUNT_DISABLED` en `test_assistance_financial.py`.

Mientras está en Comercial, `next_area` es el área a la que pasará al aprobarse
(`_area_after_commercial`): `Financiera` para la Asistencia y `Proyectos` para la
Inspección. Se asigna al entrar a Comercial (crear o editar con `Listo para
cotizar`, `approve-technical-inspection`, devolver a Comercial, guardar la gestión
comercial sin aprobar) y se recalcula si el tipo cambia entre Inspección y
Asistencia estando en Comercial.

Cuando la gestión comercial de una Asistencia pasa a Aprobada (`status_id = 5`):
en `post_ticket_commercial`, o en `update_ticket_commercial` estando en Comercial.
Todo va en la misma transacción que la aprobación:

1. `_move_on_commercial_approval`: `management_area = next_area = 'Financiera'` e
   historial `Comercial → Financiera` (una Inspección va a Proyectos, como siempre).
   Así sale en `GET /register-commercial?pending_financial=true` y en el contador
   `pending_financial` del dashboard sin cambiar esas consultas.
2. `_generate_pending_materials` (sección 1.3).
3. `_discount_assistance_materials`: entrega automática en
   `material_delivery_history` con `task_id = NULL`, `delivered_to = NULL`,
   `created_by` = usuario que guarda la proforma y `observation = 'Descuento
   automático por asistencia'`. Un detalle por línea con la **cantidad de la
   proforma aprobada**:
   - Entran los ítems de material y los componentes de materiales varios; no la
     mano de obra (`is_labor`) ni la línea agrupadora (`is_bundle`).
   - Producto del catálogo: se descuenta su stock (`SELECT … FOR UPDATE` de todos
     los productos en una consulta). Si un producto se repite en varias líneas se
     valida la suma. Si no alcanza: 400 `Stock insuficiente de "<producto>":
     disponible X, requerido Y` y no se guarda nada (ni la aprobación).
   - Producto nuevo: el detalle va con su pendiente y no descuenta. Al crearlo,
     `resolve_pending_material` resta lo entregado, así que su stock inicial ya
     descuenta lo usado en la Asistencia (sección 1.5).
   - Proforma sin materiales: no se crea entrega.

Antes de aprobar nunca se descuenta (guardar la proforma en Pendiente no toca el
stock). Después de aprobada:

- `_assistance_sent_to_financial` (Asistencia con historial `Comercial →
  Financiera` **que sigue en Financiera**): `POST /register-commercial`, y `PUT` con `sale_quotation` o con
  un `status_id` distinto de 5, responden 400. El `PUT` de otros campos
  (observaciones, etc.) sí se permite.
- Se puede devolver a Comercial desde Financiera (sección 5): se revierte la
  entrega automática, el stock vuelve a bodega y deja de estar bloqueada.
  Mientras el descuento esté desactivado, al volver a aprobarla no se descuenta.
- `approve-ticket-commercial` (Proyectos → Financiera) responde 400.
- `ready_for_project` es `false` (flag de `GET /inspection` y filtro
  `ready_for_project=true`): no se crea proyecto.
- Estas entregas no salen en las consultas de entregas por proyecto (logística
  no las ve). `finished_projects` del dashboard no las cuenta (exige
  `Proyectos → Financiera`) y en tiempos por área no hay tramo de Proyectos.

**Asistencias antiguas** aprobadas antes de este cambio (en Proyectos): siguen el
flujo anterior (proyecto, entregas, `approve-ticket-commercial`) y no descuentan
stock al aprobarse. La migración de `scripts.sql` deja `task_id` y `delivered_to`
de `material_delivery_history` como nullable.

### Front (pw-tickets)

- `inspection-form`: dropdown "Tipo" (`Inspección` por defecto). Al editar se carga
  el `type` guardado; si no, el formulario reenviaría `Inspección` y convertiría un
  Soporte. Con Soporte o Asistencia se ocultan "Fecha compromiso" y se muestran
  "Fecha inicio" y "Fecha fin" (obligatorias); al guardar se envía en `null` la
  fecha que no corresponde al tipo. Con Soporte o Asistencia también muestra el
  multiselect obligatorio "Personal técnico" (`assigned_technicians`); con una
  Inspección se envía `[]`. Al editar se carga desde `assigned_technicians`.
- `components/support-records`: contenido de la fila expandida de un Soporte /
  Asistencia (chips del personal técnico + tabla de `record_technical`, como en
  Proyectos técnicos) con la acción ver detalle (modal con imágenes). Son
  registros de campo (`id_management_technical`), así que no tienen PDF ni
  borrado (esos endpoints de technical-control-api trabajan por `id_record`). Lo usan `inspections-technical` en la ruta
  `/soportes-asistencias` (columna para expandir y "N. registros"; `dataKey` es
  `id_inspection`) y la pestaña Soportes / Asistencias de `inspections-approval`.
- `tickets-technical`: la Asistencia aparece en pendientes para "Registro" (formulario
  de materiales). El técnico consulta `/register-technical` con `responsible`.
- `inspections-approval` ("Por aprobar"):
  - Pestaña Inspecciones: `/register-technical` con `type=Inspección`.
  - Pestaña Soportes / Asistencias: Soportes y Asistencias de `/inspection`
    (`type=Soporte&type=Asistencia&pending_approve_support=true`), con o sin
    registros técnicos.
  - Asistencia: "Editar" abre `/registro-inspeccion-tecnica/:id` (materiales) y
    "Aprobar" usa `approve-technical-inspection`. Soporte: "Editar" abre el
    formulario de la inspección y "Aprobar" usa `approve-support`.

### Tests

`swagger_server/test/test_inspection_type.py` (personal técnico:
`TestSupportTechnicians`), `swagger_server/test/test_field_record.py` (registros
de campo) y `swagger_server/test/test_assistance_financial.py`
(aprobación comercial).

---

## 4. Registro de proveedores

### Propósito

Alta de proveedores en `internal_management.providers_products`. El listado
(`GET /providers`, `get_providers`) se usa como catálogo.

### Reglas

`POST /providers` (`post_provider`). Body: `{"data": {...}, "channel", "externalTransactionId"}`.

- Solo `provider` es obligatorio; vacío o solo espacios responde 400.
- `ruc`, `address`, `seller`, `number_contact`, `email` y `status` son opcionales.
  Los textos se recortan y los vacíos se guardan como `NULL`. `status` no tiene
  valor por defecto.
- `data.user` se guarda en `created_by`; `created_at` lo pone la BD.
- No valida duplicados (mismo `ruc` o nombre).
- Responde `data.id_provider` con el id creado.

### Tests

`swagger_server/test/test_providers.py`.

---

## 5. Devolver un registro a Comercial

### Propósito

Un registro aprobado (gestión comercial con `status_id = 5`) que ya está en
Proyectos o Financiera vuelve a Comercial para que se edite la proforma. Antes
se hacía con cambios manuales en la base.

### Disparador

`POST /return-to-commercial` (`return_to_commercial`). Body:
`{"data": {"inspection_id", "reason", "user"}, "channel", "externalTransactionId"}`.

### Validaciones (en orden)

| Regla | Respuesta |
|---|---|
| `inspection_id` entero, `reason` con texto (use case) | 400 |
| La inspección existe | 404 `Inspección no encontrada` |
| `management_area` en `Proyectos` o `Financiera` | 400 (`ya está en Comercial` / `Solo se pueden devolver registros de Proyectos o Financiera`) |
| `status` de la inspección distinto de `Finalizado` | 400 |
| Última gestión comercial existe y está aprobada (5) | 404 / 400 |
| Ninguna proforma de la inspección tiene entregas (`material_delivery_history`), salvo la automática de una Asistencia, que se revierte antes de validar | 400: el detalle de la entrega referencia las líneas, que no se podrían recrear al editar |
| No hay gestiones financieras (`Cobrada` tiene su propio mensaje) | 400: hay que eliminarlas antes |

### Efectos (una transacción)

- Gestión comercial → `status_id = 7` (Pendiente), `updated_by = user`.
- Inspección → `management_area = 'Comercial'`, `next_area = 'Proyectos'`.
- `history_area_ticket`: `previous_area` (Proyectos/Financiera) → `Comercial`, con
  el motivo en `reason`.
- `commercial_followup` con `"Devuelto a Comercial desde <área>: <motivo>"`.
- **Asistencia** (`_revert_assistance_discount`): sus entregas automáticas
  (`task_id NULL`, observación `Descuento automático por asistencia`) se
  revierten. El stock que descontaron vuelve a cada producto del catálogo
  (solo las `Registrada`; los productos nuevos aún sin crear no descontaron) y la
  entrega se **borra** (cabecera y detalle), porque el detalle referencia las
  líneas de la proforma (`material_delivery_detail_source_check`). Queda
  constancia en otro `commercial_followup`: `"Stock devuelto a bodega por la
  devolución: "<producto>": +N, …"`. `next_area` vuelve a ser `Financiera`. Las
  entregas a proyectos siguen bloqueando y la reversión se deshace con el resto
  de la transacción. Al volver a aprobarla, con el descuento desactivado
  (TEMPORAL, sección 3), no se descuenta de nuevo.
- **No se tocan** la proforma, los pendientes ni el proyecto (`task_technical`).
  Al editar la proforma, `save_sale_quotation` re-vincula los pendientes (sección 1).
  Al aprobar otra vez, `update_ticket_commercial` mueve el registro a Proyectos y
  `_generate_pending_materials` no duplica pendientes. El proyecto se conserva y
  sigue vinculado, porque no se elimina un registro del dominio técnico.

Responde `data`: `{inspection_id, previous_area, management_area, commercial_status_id}`.

### Tests

`swagger_server/test/test_return_to_commercial.py`.

---

## 6. Devolver un registro a Técnica

### Propósito

Un registro que está en Comercial, con una gestión comercial **no aprobada**, vuelve
a Técnica para corregir el registro técnico (materiales, descripción). No se borra
nada: la gestión comercial, la proforma, los pendientes y los documentos se
conservan, y la gestión comercial queda **congelada** hasta que Técnica la vuelva a
aprobar.

### Disparador

`POST /return-to-technical` (`return_to_technical`). Body:
`{"data": {"inspection_id", "reason", "user"}, "channel", "externalTransactionId"}`.

### Validaciones (en orden)

| Regla | Respuesta |
|---|---|
| `inspection_id` entero, `reason` con texto (use case, `_return_payload`) | 400 |
| La inspección existe | 404 |
| `status` distinto de `Finalizado` | 400 |
| `management_area = 'Comercial'` | 400 (`ya está en Técnica` / `Solo se pueden devolver a Técnica registros de Comercial`) |
| Tiene registro técnico (las Asistencias aprobadas con el flujo anterior no tienen) | 400 |
| Última gestión comercial existe, no está Aprobada (5) ni ya devuelta (9) | 404 / 400 |
| No hay proyecto (`task_technical`): se armó con una proforma aprobada antes | 400 |
| Sin entregas ni gestiones financieras (`_ensure_returnable`, compartida con la sección 5) | 400 |

### Efectos (una transacción)

- Registro técnico → `status = 'Devuelto'`. Se ve en `GET /register-technical`.
- Gestión comercial → `status_id = 9` (`Devuelto a Técnica`, migración al final de
  `scripts.sql`).
- Inspección → `status = 'Devuelto a Técnica'`, `management_area = 'Técnica'`,
  `next_area = 'Comercial'`. Si es Asistencia, además `approve_support = false`:
  vuelve a la sección "por aprobar" (`pending_approve_support=true`) y admite
  registros de campo; al re-aprobarla `approve_technical_inspection` lo pone en
  `true` otra vez (caso AST-2026-0212, que quedaba invisible en Técnica).
- `history_area_ticket`: Comercial → Técnica, con el motivo en `reason` (columna
  agregada al final de `scripts.sql`; `NULL` en los avances normales).
- `commercial_followup` con `"Devuelto a Técnica: <motivo>"`.
- Si hay proforma, `_copy_quotation_lines_to_technical` pasa sus materiales al
  registro técnico para que Técnica los vea al editar: cada ítem que no es mano de
  obra ni materiales varios, y cada componente de materiales varios, queda
  vinculado (`material_tech_ticket_id`) a un material de la gestión técnica. Si ya
  lo estaba se usa ese; si no, el material del técnico sin línea con el mismo
  `material_id`, o con el mismo nombre si es producto nuevo (`other` = descripción
  de la línea, sin importar mayúsculas ni espacios; proformas armadas con el merge
  anterior del front, que no guardaba el vínculo), o uno nuevo (lo que agregó
  Comercial; producto nuevo → `other` = descripción de la línea). El material toma
  la cantidad de la línea. El pendiente de un producto nuevo de Comercial
  (proforma aprobada antes) se vincula al material para no duplicarse. No se
  registra en `technical_material_change`. Los materiales del técnico que no quedan
  en la proforma (Comercial los quitó) se eliminan del registro técnico, con
  `_release_technical_pendings`: su pendiente se borra si no tiene proforma ni está
  `Creado`; si no, solo se desvincula.

`status_id = 9` solo lo pone este endpoint: `POST`/`PUT /register-commercial`
con `status_id = 9` responden 400 (`_ensure_not_returned_status`). Puesto desde el
formulario comercial, solo cambiaba la gestión y el registro no aparecía en Técnica
(caso INS-2026-0079). Un registro en Proyectos o Financiera se devuelve primero a
Comercial (sección 5) y luego a Técnica.

El motivo se consulta con `GET /history-area-ticket/{id_inspection}` (incluye
`reason`): el front toma el último registro Comercial → Técnica. No hay un endpoint
propio para esto.

### Mientras está devuelto

- `PUT /register-commercial` responde 400 (gestión en 9 o inspección en Técnica).
- `POST /register-commercial` responde 400 si la última gestión está en 9.
- `approve-commercial-ticket` y `return-to-commercial` ya lo rechazan (exigen
  Aprobada / Proyectos-Financiera).
- Cuenta en `pending_technical` del dashboard y de `GET /inspection`.

### Corrección y nueva aprobación

`Devuelto` → (`PUT /register-technical` sin `status`) → `Pendiente aprobación` →
(`approve_technical_inspection`) → `Aprobado`. Al aprobar, la inspección vuelve a
Comercial con "Listo para cotizar" y `_resume_returned_commercial` pasa la gestión
comercial de 9 a Pendiente (7), con el seguimiento "Aprobado nuevamente por Técnica;
revisar la proforma". Lo mismo ocurre si el registro pasa a Comercial por
`update_ticket_technical` o `update_inspection_technical` con "Listo para cotizar".
No aparece en `pending_commercial` (exige no tener gestión comercial): se ve en
`/register-commercial` como Pendiente.

### Notificaciones

Se publican en RabbitMQ (`work.callbacks.notification`, canal `TLSG_WEB`) después
del commit; si RabbitMQ falla solo se loguea y la operación no se revierte.

- `RETURNED_TO_TECHNICAL` (al devolver): responsable de la inspección
  (`responsible_id`) y jefe técnico (`TECHNICAL_BOSS_USER_ID`).
- `RETURNED_TECHNICAL_APPROVED` (cuando `_resume_returned_commercial` pasa la
  gestión de 9 a 7, es decir, al volver a Comercial por cualquiera de las tres
  vías de arriba): quien lo devolvió y el jefe comercial
  (`COMMERCIAL_BOSS_USER_ID`). Quien lo devolvió es el `created_by` (username) de
  la última fila Comercial → Técnica con `reason` de `history_area_ticket`,
  convertido a `public.users.id_user`; si no se encuentra, solo se avisa al jefe
  comercial. Guardar la corrección (`Devuelto` → `Pendiente aprobación`) no
  notifica.

Variables de ambas: `username` (quien hizo la acción) e `inspection_code`; `data`
lleva `inspection_id`.

### Impacto de los cambios del técnico en los materiales

Como la gestión no está aprobada, no hay proyecto, entregas ni facturas. Técnica y
Comercial pueden cambiar los materiales y las cantidades; Comercial no edita
mientras el registro está devuelto.

**Registro** (`_save_technical_materials`, solo en la gestión técnica, no en los
registros de campo, y solo si la inspección ya tiene proforma): cada guardado del
técnico deja una fila en `technical_material_change` (DDL al final de
`scripts.sql`) por material `Agregado`, `Modificado` (cambió el producto o la
cantidad) o `Eliminado`, con producto y cantidad antes/después. Guardar sin
cambios no registra nada. Del eliminado se guarda su línea de la proforma
(`quotation_item_id` / `additional_material_id`), porque
`_release_technical_pendings` borra su vínculo. La proforma no cambia todavía. Se
consultan con `GET /technical-material-changes/{id_inspection}` (`applied` indica
si ya pasaron a la proforma).

**Aplicación** (`_apply_technical_material_changes`, desde
`_resume_returned_commercial`, es decir, por cualquiera de las tres vías de nueva
aprobación). Por material, con el resultado neto de sus cambios pendientes:

- Agregado (y todavía presente): línea nueva al final, **aparte** aunque la
  proforma ya tenga ese producto. Catálogo: precios de `technical_equipment` con la
  fórmula de la sección 7 (PVP = costo / (1 − margen)). Producto nuevo:
  `is_new`, descripción del técnico y sin precio. Agregado y quitado antes de
  aprobar: nada.
- Eliminado: se borra su línea (o el componente de materiales varios); los
  pendientes vinculados a ella quedan sin proforma y, si estaban `Pendiente`,
  pasan a `Eliminado de proforma`. Un material ya `Creado` en bodega se puede
  quitar: el producto queda en el catálogo.
- Modificado: su línea toma la cantidad y, si cambió, el producto (catálogo →
  precios del catálogo; producto nuevo → sin precio). Si el producto no cambió se
  conservan los precios de Comercial. La línea se busca por
  `material_tech_ticket_id`; en proformas armadas antes de ese vínculo, por la
  primera línea sin vínculo del mismo `material_id` (anterior al cambio), y
  queda vinculada. Si Comercial la había quitado, se agrega de nuevo.
- Toda línea agregada o modificada queda con `checked_item = false`; en
  materiales varios, el ítem del grupo, que se recalcula como en el front
  (cantidad 1, suma de cantidad × precio) y se elimina si se queda sin
  componentes.
- Se renumeran las líneas y se recalculan subtotal, IVA (`iva_rate` de la
  proforma, 0.15 si no tiene) y total; las líneas sin precio suman 0. La gestión
  comercial toma el total en `quoted_amount`.
- `_sync_quotation_pendings` con los materiales del técnico que quedaron en la
  proforma (los productos nuevos agregados quedan `Pendiente`).
- Un seguimiento comercial por cada cambio registrado ("Tecnico agregó …",
  "Tecnico cambió la cantidad de … de 2 a 3", "Tecnico cambió … por …",
  "Tecnico quitó …"), con `created_by` del técnico, y los cambios quedan con
  `applied_at` / `applied_by`.

Las líneas sin precio se ven vacías en el PDF, Word y Excel. Comercial no puede
aprobar hasta ponerles precio (sección 1.3).

Los pendientes de productos nuevos siguen las reglas de la sección 1: el editado
(sin `quote_id` y no `Creado`) toma los cambios; el quitado o cambiado por uno del
catálogo se elimina, salvo que ya esté `Creado` (solo se desvincula y el stock
ingresado no se revierte).

**Casos devueltos antes de este cambio** (p. ej. AST-2026-0212): no tienen filas en
`technical_material_change`; sus materiales nuevos se pasan a la proforma a mano
o editando la proforma.

### Tests

`swagger_server/test/test_return_to_technical.py`,
`swagger_server/test/test_technical_material_sync.py`.

## 7. Documentos de la proforma (PDF / Word / Excel)

### Propósito

Descargar la proforma (`internal_management.sale_quotation`) para el cliente (PDF o Word)
o para uso interno con el detalle de costos (Excel).

### Endpoints

- `GET /sale-quotation/{id_quote}/pdf` (`inline=true` para verla en el navegador):
  cotización para el cliente, sin costos ni ganancias.
- `GET /sale-quotation/{id_quote}/word`: la misma cotización del PDF en `.docx`
  (`utils/proforma_word.py`, python-docx), editable por el asesor. Mismo contenido,
  orden y colores; Word no admite degradados ni esquinas redondeadas en tablas, así
  que esos bloques van en color plano. El logo usa `resources/static/logo_telearseg.png`
  y `logo_telearseg_icon.png` (PNG generados desde el SVG; python-docx no inserta SVG):
  si cambia el SVG hay que regenerarlos.
- `GET /sale-quotation/{id_quote}/excel`: `.xlsx` con cliente, RUC, proyecto,
  solicitante, asesor y fecha; por ítem: modelo, descripción, tipo, cantidad, costo,
  ganancia %, ganancia $, PVP y total; luego subtotal, IVA, total y condiciones.

### Reglas

Los tres salen de `InternalManagementUseCase._build_sale_quotation_document`:

- Asesor (header del PDF/Word y fila "Asesor" del Excel): `attributes.fullname` de
  `public.users` del asesor asignado a la inspección (`inspection_technical.sales_user`);
  si no hay asesor asignado, del usuario que creó la proforma (`sale_quotation.created_by`).
  Sin `fullname`, se muestra el login.
- Contacto del header del PDF/Word: teléfono = `attributes.cell_phone` y correo =
  `email` del mismo usuario de `public.users`. Si falta (o está vacío) alguno, se usa
  el de la empresa (`COMPANY_PHONE` / `COMPANY_EMAIL` en `utils/proforma_pdf.py`,
  función `contact_lines`). La dirección es siempre la de la empresa.
- Ítem del catálogo: modelo y descripción se toman de `technical_equipment`.
- Materiales varios: modelo `M/V` por defecto y descripción armada con sus
  componentes (`sale_additional_materials`).
- Mano de obra: modelo `M/V` por defecto.
- Nombre del archivo (`sale_quotation_file_name`): `<quote_number> - <proyecto>.pdf|docx|xlsx`,
  p. ej. `JPEREZ-0042 - Instalación cámaras bodega norte.pdf`. `quote_number` es
  `<código del asesor>-<id_quote 4 dígitos>`; proyecto = `inspection_technical.title_ticket`
  sin caracteres inválidos en nombres de archivo y recortado a 80 caracteres. Sin
  proyecto: `<quote_number>.pdf`; sin `quote_number` se usa `id_quote`. Va en
  `Content-Disposition` (`filename*` UTF-8 conserva tildes); CORS expone ese header.
- PVP = `total / quantity`. Ganancia % = `profit_margin`; en materiales varios es
  `profit_margin_dollar / (base_price + profit_margin_dollar)` (ponderado sobre la venta).

### Historial de versiones

Cada guardado que cambia la proforma deja una versión en
`internal_management.sale_quotation_version` (`quote_id`, `version_number` 1, 2, 3…
por proforma, `snapshot` JSONB, `total`, `created_at`, `created_by`).

- **Qué se guarda**: `snapshot` es el mismo diccionario con el que se genera el PDF
  (`build_proforma_document_data` en `utils/proforma_document.py`), con los montos
  como texto y las fechas en ISO (`document_to_snapshot`). Guarda los datos tal como
  estaban: si después cambian el catálogo, el asesor o el cliente, la versión no
  cambia.
- **Cuándo**: `_record_quotation_version`, dentro de la misma transacción (si falla,
  se revierte el guardado):
  - en `POST` y `PUT /register-commercial`, después de `save_sale_quotation`
    (solo si el body trae `sale_quotation`), con `created_by` = usuario que guarda;
  - al aplicar a la proforma los cambios del técnico (`_apply_technical_material_changes`,
    sección 6), con `created_by` = quien vuelve a aprobar Técnica.
- **Sin cambios no hay versión**: antes de comparar se hace `flush` + `expire_all`
  para leer los montos de la BD (redondeados como en el PDF) y se compara con el
  `snapshot` de la última versión; si es igual no se inserta nada. Cambiar el
  teléfono o el correo del asesor, o la descripción de un producto en el catálogo,
  sí genera una versión nueva al siguiente guardado, porque cambia el PDF.
- Las proformas guardadas antes de existir el historial no tienen versiones hasta
  su próximo guardado con cambios (no hay script de carga inicial).
- **Endpoints**:
  - `GET /sale-quotation/{id_quote}/versions`: de la más reciente a la más antigua,
    con `id_version`, `version_number`, `created_at`, `created_by`, `total` e
    `items_count`. 404 si la proforma no existe.
  - `GET /sale-quotation/{id_quote}/versions/{version_number}/pdf` (`inline=true`
    para verla en el navegador): genera el PDF con `generate_proforma_pdf(snapshot)`,
    es decir, con el **formato actual** del PDF. La fecha es la de creación de la
    proforma (`sale_quotation.created_at`), como en el PDF normal. Nombre:
    `<quote_number> - <proyecto> - v<N>.pdf`. 404 si la proforma o la versión no
    existen.
- **Front**: en `tickets-commercial`, opción "Historial de proforma" del menú de
  acciones de la tabla de registros comerciales; abre
  `components/modals/quotation-history-modal` (timeline de PrimeNG) con ver y
  descargar PDF por versión.
- Tests: `swagger_server/test/test_sale_quotation_versions.py` y
  `test_applied_changes_create_quotation_version` en `test_technical_material_sync.py`.

### Fórmula del precio de venta (margen sobre la venta)

El % de ganancia es margen sobre el precio de venta, no markup sobre el costo:

```
PVP        = costo / (1 - margen)      # 34,61 al 30 % => 49,44
ganancia $ = PVP - costo               # 14,83 = 30 % de 49,44
```

- La calcula el front (`pw-tickets/src/app/utils/pricing.ts`, `priceFromMargin`) en la
  proforma, en materiales varios, en el catálogo de bodega y al crear un producto
  pendiente. El margen debe ser menor a 100 %.
- Al cargar un producto del catálogo en la proforma, el PVP se recalcula con
  `base_price` y `profit_margin`; no se usa el `price` guardado.
- Hasta el 13/11/2026 se usaba `PVP = costo × (1 + margen)`. `scripts.sql` recalcula
  `technical.technical_equipment` con la fórmula nueva. Las proformas ya guardadas
  conservan sus precios; si se edita el costo o el % de una línea, se recalcula con la
  fórmula nueva.
- 404 si la proforma no existe.

### Front (pw-tickets)

`ticket-detail-sidebar`: botones ver/descargar PDF, descargar Excel y descargar Word
(`GlpiService.downloadSaleQuote` / `downloadSaleQuoteExcel` / `downloadSaleQuoteWord`,
con `observe: 'response'`).
El nombre de la descarga se toma de `Content-Disposition` con
`UtilsService.fileNameFromHeaders`; `cotizacion-<id>.pdf|docx` / `proforma-<id>.xlsx` solo
si el header no llega.

### Tests

`swagger_server/test/test_sale_quotation_pdf.py`,
`swagger_server/test/test_sale_quotation_excel.py`,
`swagger_server/test/test_sale_quotation_word.py`.

## 8. Exportar registros comerciales a Excel

### Propósito

Descargar en `.xlsx` lo que muestra la pestaña "Registrados" de `/tickets-comercial`.

### Endpoint

`GET /register-commercial/excel` (`download_ticket_commercial_excel`). Acepta los
mismos query params que `GET /register-commercial` y los procesa igual:
`InternalManagementUseCase.generate_ticket_commercial_excel` llama a
`get_ticket_commercial` y pasa los registros serializados a
`utils/commercial_records_excel.py`. No hay consulta propia: cualquier cambio de
filtros en `GET /register-commercial` aplica también al Excel.

### Reglas

- Columnas = tabla "Registrados" del front: Solicitud (`code`), Fecha
  (`created_at` de la gestión), Cliente, Ubicación, Título, Contacto, Prioridad,
  Estado (`status_name`, o `status` si no hay), Asesor (`name_sale_user`), Usuario
  (`created_by` de la gestión) y Último seguimiento (`last_followup_at`).
- Orden: el de `GET /register-commercial` (`created_at` desc). Vacíos como `N/A`.
- Fechas en `dd/mm/yyyy hh:mm` tal como se guardan (sin zona horaria, igual que el
  front que las muestra en UTC).
- `client_id` acepta varios ids separados por coma (`1,2,3`), en ambos endpoints.
- Nombre: `registros-comercial-<AAAAMMDD-HHMM>.xlsx` en `Content-Disposition`.

### Front (pw-tickets)

`tickets-commercial`, pestaña Registrados: barra de filtros (fecha, cliente, estado,
origen, tipo de solución y asesor) que se aplica a la tabla y al botón "Exportar
Excel" (`GlpiService.downloadTicketsCommercialExcel`; comparte los params con
`getTicketsCommercial` en `commercialParams`). El rol `asesor_ventas` no ve el
filtro de asesor: siempre se envía su `sales_user`.

### Tests

`swagger_server/test/test_commercial_records_excel.py`.

---

## 9. Tablero de trabajos

### Propósito

Reemplaza la hoja "Trabajos" de `seguimiento.xlsx`: un tablero kanban con lo que
hace cada área, quién tiene la pelota y cuál es el próximo paso. Desde un trabajo
se crean inspecciones, soportes o asistencias, que siguen el flujo de siempre.

Código propio, separado del resto: `controllers/work_item_controller.py`
(`WorkItemView`), `uses_cases/work_item_use_case.py` (valida la entrada),
`repository/work_item_repository.py` (reglas y transacciones) y
`models/db/work_item.py`. Migración al final de `scripts.sql` (*TABLERO DE TRABAJOS*).

### Tablas

- `internal_management.work_item`: el trabajo. `status`, `assigned_role` (rol dueño),
  `waiting_role` (rol que tiene la pelota mientras está bloqueado), `assignee_id`
  (`public.users.id_user`, sin FK) + `assignee_name`, fechas (`scheduled_date`,
  `commitment_date`, `next_step_date`), `current_situation`, `next_step`, los checks de
  cierre (`report_delivered`, `uploaded_to_vision`, `invoiced`), `version` (bloqueo
  optimista) y `deleted_at` (borrado lógico). `code` = `TRB-<año>-<id 4 dígitos>`.
- `internal_management.work_item_event`: bitácora (`created`, `edited`, `status`,
  `area`, `assignee`, `follow_up`, `comment`, `checklist`, `linked`, `unlinked`,
  `deleted`).
- `internal_management.inspection_technical.work_item_id`: un trabajo tiene 0..N
  casos; un caso pertenece como máximo a un trabajo.

`scripts.sql` protege dos reglas con `CHECK`: `Por asignar` si y solo si
`assigned_role IS NULL`, y `Cerrado` solo con los tres checks.

### Áreas = roles

El área de un trabajo es el rol que lo gestiona (`WORK_ROLES`): `jefe_tecnico`
(Técnico), `jefe_comercial` (Comercial), `proyectos` (Proyectos), `jefe_sistemas`
(Sistemas) y `jefe_contable` (Contabilidad). `coordinador_tecnico` gestiona el
tablero de `jefe_tecnico` (`ROLE_ALIASES`). Admin = `admin`, `admin_tlsg`.

El front envía el rol de la sesión en cada petición (actor): en los GET y el DELETE
como query params `role`, `user`, `user_id`; en los POST/PUT dentro de `data`. `role`
es obligatorio (400). **La API confía en el rol que envía el front**: no lo valida
contra `public.users.role_id`.

| Actor | Ve | Gestiona (editar, reasignar, cerrar, desvincular) | Seguimiento (mover salvo cerrar, seguimiento, checks, comentar, vincular) |
|---|---|---|---|
| Admin | Todo | Todo | Todo |
| Jefe de un rol | Dueño = su rol, o en espera de su rol | Dueño = su rol | Dueño o en espera de su rol |
| Otro (técnico, asesor) | Donde es `assignee_id` | — | Donde es `assignee_id` |

Un trabajo que el actor no ve responde 404. Cada trabajo devuelve `can_manage` y
`can_follow_up` para que el front muestre u oculte acciones.

### Estados

`Por asignar`, `Pendiente de ejecutar`, `Programado`, `En ejecución`, bloqueados
(`Pendiente informe / aprobación de proforma`, `En validación`, `En pausa`,
`En espera – cliente`), `Finalizado`, `Cerrado`. Respecto al Excel:

- "⚠ Retrasado – crítico" ya no es un estado: `is_overdue` se calcula
  (`commitment_date` vencida y el trabajo no está Finalizado ni Cerrado).
- "Finalizado – pendiente Visión / informe / facturar" son los checks de cierre.
- Responsable "Cliente" es el estado `En espera – cliente`.

Reglas de `POST /work-items/{id}/status` (`change_status`):

- `Cerrado` es final: no se mueve ni se edita (400). Los comentarios sí se permiten.
- No se vuelve a `Por asignar` (400): se edita y se quita el rol (solo el admin).
- Salir de `Por asignar` exige `assigned_role` y lo hace el admin (403).
- Los bloqueados y `Finalizado` exigen `note`, que pasa a `current_situation`.
- `waiting_role` solo se guarda en los bloqueados; al salir de ellos se limpia.
- `Cerrado`: desde `Finalizado`, con los tres checks y por quien gestiona el trabajo.
- Los checks (`POST .../checklist`) solo se marcan en `Finalizado`.
- `version` (opcional en status, follow-up, checklist y PUT): si no coincide, 409.

Alta (`POST /work-items`): admin o jefe (403 al resto). El jefe siempre crea para su
rol aunque envíe otro; el admin elige el rol o lo deja `Por asignar`. Se valida que el
cliente exista y la ubicación sea de ese cliente, y que `assignee_id` exista en
`public.users`. `scheduled_date` y `commitment_date` son opcionales (el formulario de
alta no las pide; se completan al editar). Sin `commitment_date` el trabajo nunca
queda `is_overdue`.

Baja (`DELETE /work-items/{id}`, `role`/`user`/`user_id` en query): borrado lógico
(`deleted_at`) por quien gestiona el trabajo (403 al resto, 404 si no lo ve o ya está
eliminado). Las inspecciones vinculadas **no se borran**: solo se pone
`work_item_id = NULL` (queda un evento `unlinked` por cada una) y quedan libres para
otro trabajo. Deja un evento `deleted` y devuelve `unlinked_inspections`.

### Consulta

`GET /work-items`: filtros `assigned_role`, `client_id` (varios con coma),
`assignee_id`, `priority`, `status` (varios con coma), `search`, `mine`, `alerts`
(retrasado, próximo paso vencido o 5+ días sin actualizar) e `include_closed`. Sin
`include_closed`, los cerrados hace más de 30 días no salen. Calculados por trabajo:
`is_overdue`, `next_step_state` (`overdue` / `today` / `soon` a 2 días), 
`days_since_update`, `is_stale`, `has_alert`, `linked_count`. Las fechas se comparan
con la fecha del servidor.

`GET /work-items/summary`: conteos por estado y por rol (abiertos, retrasados,
bloqueados, por cerrar, sin actualizar); equivale a la hoja "Resumen".
`GET /work-items/{id}`: además `events` (más reciente primero) y `linked_records`.
`GET /work-items/catalogs`: roles, estados, prioridades y checks.

### Vínculo con inspecciones

- **Crear el caso desde el trabajo**: `POST /inspection` con `work_item_id` en `data`
  (más `role` y `user_id` de la sesión). `_link_new_inspection_to_work_item` lo
  vincula en la misma transacción del alta, con los permisos de seguimiento.
- **Vincular uno existente**: `POST /work-items/{id}/inspections` (`inspection_id`).
- **Desvincular**: `DELETE /work-items/{id}/inspections/{inspection_id}` (gestión).

Validaciones (`link_in_session`): trabajo no cerrado, la inspección es del mismo
cliente (si tiene `client_id`) y no está vinculada a otro trabajo. Cada vínculo deja
un evento con `inspection_id`. `GET /inspection` devuelve `work_item_id`.

**El flujo de la inspección no mueve el trabajo** (decisión del 2026-11-30): el
estado, el rol en espera y los checks de cierre del trabajo se cambian solo a mano
desde el tablero. El vínculo es de referencia: el detalle del trabajo muestra el
estado de cada caso (`linked_records`) para que el jefe decida. Ningún endpoint del
flujo (registro técnico, comercial, financiero, aprobaciones, devoluciones) toca
`work_item`.

No se valida que, al editar el cliente de una inspección vinculada, siga siendo el
del trabajo.

### Front (pw-tickets)

- `services/work-item.service.ts`: llamadas a `/work-items`. Envía el actor desde la
  sesión (`role`, `user`, `id_user` del JWT). Guarda la lista en un signal y, después
  de cada cambio, la recarga y avanza `changes` para refrescar el detalle abierto.
  Envía `version` en status, follow-up, checklist y PUT; ante un 409 recarga.
- `pages/tables/work-items` (ruta `/trabajos`, menú "Trabajos"): tablero, tabla y
  resumen. Los filtros se aplican en el front sobre la lista que devuelve el API.
  El formulario "Nuevo trabajo" oculta fecha programada y de compromiso; "Editar" las
  muestra (opcionales). El detalle tiene "Eliminar" (con confirmación) si `can_manage`. El
  resumen se calcula ahí mismo (no usa `/work-items/summary`) para respetar los
  filtros. Las acciones se muestran según `can_manage` / `can_follow_up`.
  `/trabajos?id=X` abre el detalle.
- Crear un caso desde el trabajo: navega a `/nueva-inspeccion?work_item_id=X&type=...`.
  `inspection-form` precarga cliente, ubicación, título, prioridad (`Crítica` →
  `Urgente`) y responsable, y envía `work_item_id`, `role` y `user_id`; al guardar
  vuelve a `/trabajos?id=X`. "Vincular existente" lista los casos del cliente sin
  `work_item_id` (`GET /inspection?client_id=`).
- Responsables posibles por área (`AREA_MEMBER_ROLES` en `models/work-item.ts`):
  usuarios de `all-users` con los roles del área.

### Tests

`swagger_server/test/test_work_items.py`.
