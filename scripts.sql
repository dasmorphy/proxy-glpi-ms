CREATE TABLE internal_management.technical_ticket_management
(
    id_management_technical integer NOT NULL,
    code_management text,
    case_type text,
    management_status text,
    next_action text,
    commitment_date timestamp without time zone,
    observations text,
    requires_material boolean,
    requires_monitoring boolean,
    status text,
    created_at timestamp without time zone DEFAULT now(),
    updated_at timestamp without time zone DEFAULT now(),
    created_by text,
    updated_by text,
    PRIMARY KEY (id_management_technical)
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.technical_ticket_management
    OWNER to telearseg;



CREATE SEQUENCE internal_management.technical_ticket_management_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.technical_ticket_management_id_seq
    OWNED BY internal_management.technical_ticket_management.id_management_technical;

ALTER SEQUENCE internal_management.technical_ticket_management_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.technical_ticket_management
    ALTER COLUMN id_management_technical SET DEFAULT nextval('internal_management.technical_ticket_management_id_seq'::regclass);


---------------------------------------------------------------------------------------------------------

-- Table: internal_management.tickets_management

-- DROP TABLE IF EXISTS internal_management.tickets_management;

CREATE TABLE IF NOT EXISTS internal_management.inspection_technical
(
    id_inspection integer NOT NULL DEFAULT nextval('internal_management.tickets_management_id_seq'::regclass),
    management_area text COLLATE pg_catalog."default",
    status text COLLATE pg_catalog."default",
    created_at timestamp without time zone DEFAULT now(),
    created_by text COLLATE pg_catalog."default",
    updated_at timestamp without time zone DEFAULT now(),
    updated_by text COLLATE pg_catalog."default",
    priority text COLLATE pg_catalog."default",
    client_id integer,
    ubication_id integer,
    approve_support boolean,
    contact text COLLATE pg_catalog."default",
    sales_user text COLLATE pg_catalog."default",
    type text COLLATE pg_catalog."default",
    start_date timestamp without time zone,
    end_date timestamp without time zone,
    code text COLLATE pg_catalog."default",
    next_area text COLLATE pg_catalog."default",
    title_ticket text COLLATE pg_catalog."default",
    client_name text COLLATE pg_catalog."default",
    ubication_name text COLLATE pg_catalog."default",
    responsible_id uuid,
    responsible_name text COLLATE pg_catalog."default",
    case_type text COLLATE pg_catalog."default",
    management_status text COLLATE pg_catalog."default",
    commitment_date timestamp without time zone,
    CONSTRAINT tickets_management_pkey PRIMARY KEY (id_inspection)
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.inspection_technical
    OWNER to telearseg;




CREATE SEQUENCE internal_management.tickets_management_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.tickets_management_id_seq
    OWNED BY internal_management.inspection_technical.id_inspection;

ALTER SEQUENCE internal_management.tickets_management_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.inspection_technical
    ALTER COLUMN id_ticket SET DEFAULT nextval('internal_management.tickets_management_id_seq'::regclass);



------------------------------------------------------------------------------------------------------------------------------------

ALTER TABLE IF EXISTS internal_management.technical_ticket_management DROP COLUMN IF EXISTS ticket_glpi;

ALTER TABLE IF EXISTS internal_management.technical_ticket_management
    ADD COLUMN ticket_id integer;
ALTER TABLE IF EXISTS internal_management.technical_ticket_management
    ADD CONSTRAINT tech_ticket_fkey FOREIGN KEY (ticket_id)
    REFERENCES internal_management.tickets_management (id_ticket) MATCH SIMPLE
    ON UPDATE NO ACTION
    ON DELETE NO ACTION;
CREATE INDEX IF NOT EXISTS fki_tech_ticket_fkey
    ON internal_management.technical_ticket_management(ticket_id);

-------------------------------------------------------------------------------------------------------------------------------------


CREATE TABLE internal_management.history_area_ticket
(
    id_history integer NOT NULL,
    ticket_id integer,
    previous_area text,
    current_area text,
    created_at timestamp without time zone DEFAULT now(),
    created_by text,
    CONSTRAINT history_area_pkey PRIMARY KEY (id_history),
    CONSTRAINT ticket_fkey FOREIGN KEY (ticket_id)
        REFERENCES internal_management.tickets_management (id_ticket) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.history_area_ticket
    OWNER to telearseg;


CREATE SEQUENCE internal_management.history_area_ticket_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.history_area_ticket_id_seq
    OWNED BY internal_management.history_area_ticket.id_history;

ALTER SEQUENCE internal_management.history_area_ticket_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.history_area_ticket
    ALTER COLUMN id_history SET DEFAULT nextval('internal_management.history_area_ticket_id_seq'::regclass);


-----------------------------------------------------------------------------------------------------------------------------------------

-- Table: internal_management.commercial_origin

-- DROP TABLE IF EXISTS internal_management.commercial_origin;

CREATE TABLE IF NOT EXISTS internal_management.commercial_origin
(
    id_origin integer NOT NULL,
    name text COLLATE pg_catalog."default",
    created_at timestamp without time zone DEFAULT now(),
    created_by text COLLATE pg_catalog."default",
    CONSTRAINT commercial_origin_pkey PRIMARY KEY (id_origin)
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.commercial_origin
    OWNER to telearseg;


CREATE SEQUENCE internal_management.commercial_origin_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.commercial_origin_id_seq
    OWNED BY internal_management.commercial_origin.id_origin;

ALTER SEQUENCE internal_management.commercial_origin_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.commercial_origin
    ALTER COLUMN id_origin SET DEFAULT nextval('internal_management.commercial_origin_id_seq'::regclass);



-----------------------------------------------------------------------------------------------------------------------------------------

-- Table: internal_management.commercial_type_solution

-- DROP TABLE IF EXISTS internal_management.commercial_type_solution;

CREATE TABLE IF NOT EXISTS internal_management.commercial_type_solution
(
    id_solution integer NOT NULL,
    name text COLLATE pg_catalog."default",
    created_at timestamp without time zone DEFAULT now(),
    created_by text COLLATE pg_catalog."default",
    CONSTRAINT commercial_type_solution_pkey PRIMARY KEY (id_solution)
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.commercial_type_solution
    OWNER to telearseg;


CREATE SEQUENCE internal_management.commercial_type_solution_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.commercial_type_solution_id_seq
    OWNED BY internal_management.commercial_type_solution.id_solution;

ALTER SEQUENCE internal_management.commercial_type_solution_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.commercial_type_solution
    ALTER COLUMN id_solution SET DEFAULT nextval('internal_management.commercial_type_solution_id_seq'::regclass);

-----------------------------------------------------------------------------------------------------------------------------------------
-- Table: internal_management.commmercial_ticket_status

-- DROP TABLE IF EXISTS internal_management.commmercial_ticket_status;

CREATE TABLE IF NOT EXISTS internal_management.commmercial_ticket_status
(
    id_status integer NOT NULL,
    name text COLLATE pg_catalog."default",
    created_at timestamp without time zone DEFAULT now(),
    created_by text COLLATE pg_catalog."default",
    CONSTRAINT commmercial_ticket_status_pkey PRIMARY KEY (id_status)
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.commmercial_ticket_status
    OWNER to telearseg;


CREATE SEQUENCE internal_management.commmercial_ticket_status_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.commmercial_ticket_status_id_seq
    OWNED BY internal_management.commmercial_ticket_status.id_status;

ALTER SEQUENCE internal_management.commmercial_ticket_status_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.commmercial_ticket_status
    ALTER COLUMN id_status SET DEFAULT nextval('internal_management.commmercial_ticket_status_id_seq'::regclass);



-----------------------------------------------------------------------------------------------------------------------------------------


CREATE TABLE internal_management.commercial_ticket_management
(
    id_management_commercial integer NOT NULL,
    code_management text,
    origin_id integer,
    type_solution_id integer,
    quoted_amount numeric(12, 2),
    probability_closing integer,
    closing_date timestamp without time zone,
    next_action text,
    responsible_next_action text,
    requires_technical boolean,
    requires_material boolean,
    -- scheduled_start_date timestamp without time zone,
    contract_received boolean,
    date_finish timestamp without time zone,
    reason_loss text,
    observations text,
    status_id integer,
    created_at timestamp without time zone DEFAULT now(),
    created_by text,
    updated_at timestamp without time zone DEFAULT now(),
    updated_by text,
    CONSTRAINT commercial_ticket_pkey PRIMARY KEY (id_management_commercial),
    CONSTRAINT origin_fkey FOREIGN KEY (origin_id)
        REFERENCES internal_management.commercial_origin (id_origin) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION,
    CONSTRAINT type_solution_fkey FOREIGN KEY (type_solution_id)
        REFERENCES internal_management.commercial_type_solution (id_solution) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION,
    CONSTRAINT status_fkey FOREIGN KEY (status_id)
        REFERENCES internal_management.commmercial_ticket_status (id_status) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.commercial_ticket_management
    OWNER to telearseg;


CREATE SEQUENCE internal_management.commercial_ticket_management_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.commercial_ticket_management_id_seq
    OWNED BY internal_management.commercial_ticket_management.id_management_commercial;

ALTER SEQUENCE internal_management.commercial_ticket_management_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.commercial_ticket_management
    ALTER COLUMN id_management_commercial SET DEFAULT nextval('internal_management.commercial_ticket_management_id_seq'::regclass);


--------------------------------------------------------------------------------------------------------------------------------------


ALTER TABLE IF EXISTS internal_management.commercial_ticket_management
    ADD COLUMN ticket_id integer;
ALTER TABLE IF EXISTS internal_management.commercial_ticket_management
    ADD CONSTRAINT ticket_fkey FOREIGN KEY (ticket_id)
    REFERENCES internal_management.tickets_management (id_ticket) MATCH SIMPLE
    ON UPDATE NO ACTION
    ON DELETE NO ACTION;
CREATE INDEX IF NOT EXISTS fki_ticket_fkey
    ON internal_management.commercial_ticket_management(ticket_id);

--------------------------------------------------------------------------------------------------------------------------------------


CREATE TABLE internal_management.commercial_followup
(
    id_followup integer NOT NULL,
    management_commercial_id integer,
    observations text,
    created_at timestamp without time zone DEFAULT now(),
    created_by text,
    CONSTRAINT commercial_followup_pkey PRIMARY KEY (id_followup),
    CONSTRAINT management_commercial_fkey FOREIGN KEY (management_commercial_id)
        REFERENCES internal_management.commercial_ticket_management (id_management_commercial) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.commercial_followup
    OWNER to telearseg;


CREATE SEQUENCE internal_management.commercial_followup_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.commercial_followup_id_seq
    OWNED BY internal_management.commercial_followup.id_followup;

ALTER SEQUENCE internal_management.commercial_followup_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.commercial_followup
    ALTER COLUMN id_followup SET DEFAULT nextval('internal_management.commercial_followup_id_seq'::regclass);

---------------------------------------------------------------------------------------------------------------------------------

CREATE TABLE internal_management.history_commercial_alerts
(
    id_alert integer NOT NULL,
    management_commercial_id integer,
    alert text,
    created_at timestamp without time zone DEFAULT now(),
    created_by text,
    PRIMARY KEY (id_alert)
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.history_commercial_alerts
    OWNER to telearseg;



CREATE SEQUENCE internal_management.history_commercial_alerts_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.history_commercial_alerts_id_seq
    OWNED BY internal_management.history_commercial_alerts.id_alert;

ALTER SEQUENCE internal_management.history_commercial_alerts_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.history_commercial_alerts
    ALTER COLUMN id_alert SET DEFAULT nextval('internal_management.history_commercial_alerts_id_seq'::regclass);


--------------------------------------------------------------------------------------------------------------------------

-- Paginación / ordenamiento para tabla technical_ticket_management
CREATE INDEX IF NOT EXISTS idx_technical_ticket_management_pagination
ON internal_management.technical_ticket_management
(created_at DESC, id_management_technical DESC);


CREATE EXTENSION IF NOT EXISTS pg_trgm;


CREATE INDEX IF NOT EXISTS idx_technical_ticket_management_code_trgm
ON internal_management.technical_ticket_management
USING gin (code_management gin_trgm_ops);


CREATE INDEX IF NOT EXISTS idx_technical_ticket_management_case_type_trgm
ON internal_management.technical_ticket_management
USING gin (case_type gin_trgm_ops);


-------------------------------------------------------------------------------------------------------------------------------------

CREATE TABLE internal_management.financial_ticket_management
(
    id_management_financial integer NOT NULL,
    ticket_id integer,
    code_management text,
    number_document text,
    type_management text,
    amount_pending numeric(12, 2),
    amount_paid numeric(12, 2),
    invoice_price numeric(12, 2),
    observations text,
    status text,
    date_document timestamp without time zone,
    created_at timestamp without time zone DEFAULT now(),
    created_by text,
    updated_at timestamp without time zone DEFAULT now(),
    updated_by text,
    CONSTRAINT financial_pkey PRIMARY KEY (id_management_financial),
    CONSTRAINT ticket_financial_fkey FOREIGN KEY (ticket_id)
        REFERENCES internal_management.tickets_management (id_ticket) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.financial_ticket_management
    OWNER to telearseg;


CREATE SEQUENCE internal_management.financial_ticket_management_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.financial_ticket_management_id_seq
    OWNED BY internal_management.financial_ticket_management.id_management_financial;

ALTER SEQUENCE internal_management.financial_ticket_management_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.financial_ticket_management
    ALTER COLUMN id_management_financial SET DEFAULT nextval('internal_management.financial_ticket_management_id_seq'::regclass);

---------------------------------------------------------------------------------------------------------------------------------


CREATE TABLE internal_management.material_tech_ticket
(
    id_material integer NOT NULL,
    tech_ticket integer,
    material_id integer,
    other text,
    material_description text,
    quantity integer,
    created_at timestamp without time zone DEFAULT now(),
    PRIMARY KEY (id_material),
    CONSTRAINT tech_material_fkey FOREIGN KEY (tech_ticket)
        REFERENCES internal_management.technical_ticket_management (id_management_technical) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION,
    CONSTRAINT material_fkey FOREIGN KEY (material_id)
        REFERENCES technical.technical_equipment (id_equipment) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.material_tech_ticket
    OWNER to telearseg;


CREATE SEQUENCE internal_management.material_tech_ticket_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.material_tech_ticket_id_seq
    OWNED BY internal_management.material_tech_ticket.id_material;

ALTER SEQUENCE internal_management.material_tech_ticket_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.material_tech_ticket
    ALTER COLUMN id_material SET DEFAULT nextval('internal_management.material_tech_ticket_id_seq'::regclass);

-------------------------------------------------------------------------------------------------------------------------------------

-- Solo un registro técnico por inspección
ALTER TABLE IF EXISTS internal_management.technical_ticket_management
    ADD CONSTRAINT technical_ticket_inspection_unique UNIQUE (inspection_id);

-------------------------------------------------------------------------------------------------------------------------------------

CREATE TABLE internal_management.providers_products
(
    id_provider integer NOT NULL,
    ruc text,
    provider text,
    address text,
    seller text,
    number_contact text,
    email text,
    status text,
    created_by text,
    created_at timestamp without time zone DEFAULT now(),
    PRIMARY KEY (id_provider)
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.providers_products
    OWNER to telearseg;

CREATE SEQUENCE internal_management.providers_products_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.providers_products_id_seq
    OWNED BY internal_management.providers_products.id_provider;

ALTER SEQUENCE internal_management.providers_products_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.providers_products
ALTER COLUMN id_provider SET DEFAULT nextval('internal_management.providers_products_id_seq'::regclass);


-----------------------------------------------------------------------------------------------------------------------------

ALTER TABLE IF EXISTS technical.technical_equipment
    ADD COLUMN provider_id integer;
ALTER TABLE IF EXISTS technical.technical_equipment
    ADD CONSTRAINT provider_fkey FOREIGN KEY (provider_id)
    REFERENCES internal_management.providers_products (id_provider) MATCH SIMPLE
    ON UPDATE NO ACTION
    ON DELETE NO ACTION;
CREATE INDEX IF NOT EXISTS fki_provider_fkey
    ON technical.technical_equipment(provider_id);


----------------------------------------------------------------------------------------------------------------------------


CREATE TABLE internal_management.equipment_images
(
    id_image integer NOT NULL,
    equipment_tech_id integer,
    image_path text,
    created_at timestamp without time zone DEFAULT now(),
    PRIMARY KEY (id_image),
    CONSTRAINT equipment_id_fkey FOREIGN KEY (equipment_tech_id)
        REFERENCES technical.technical_equipment (id_equipment) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.equipment_images
    OWNER to telearseg;


CREATE SEQUENCE internal_management.equipment_images_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.equipment_images_id_seq
    OWNED BY internal_management.equipment_images.id_image;

ALTER SEQUENCE internal_management.equipment_images_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.equipment_images
ALTER COLUMN id_image SET DEFAULT nextval('internal_management.equipment_images_id_seq'::regclass);

----------------------------------------------------------------------------------------------------------------------------------------

CREATE TABLE internal_management.inspection_documents
(
    id_document integer NOT NULL,
    inspection_id integer,
    document_path text,
    name_document text,
    type_document text,
    created_at timestamp without time zone DEFAULT now(),
    PRIMARY KEY (id_document),
    CONSTRAINT inspection_doc_fkey FOREIGN KEY (inspection_id)
        REFERENCES internal_management.inspection_technical (id_inspection) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.inspection_documents
    OWNER to telearseg;


CREATE SEQUENCE internal_management.inspection_documents_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.inspection_documents_id_seq
    OWNED BY internal_management.inspection_documents.id_document;

ALTER SEQUENCE internal_management.inspection_documents_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.inspection_documents
    ALTER COLUMN id_document SET DEFAULT nextval('internal_management.inspection_documents_id_seq'::regclass);


-------------------------------------------------------------------------------------------------------------------------------


ALTER TABLE IF EXISTS internal_management.inspection_technical
    ADD CONSTRAINT client_inspection_fkey FOREIGN KEY (client_id)
    REFERENCES technical.clients (id_client) MATCH SIMPLE
    ON UPDATE NO ACTION
    ON DELETE NO ACTION;
CREATE INDEX IF NOT EXISTS fki_client_inspection_fkey
    ON internal_management.inspection_technical(client_id);

ALTER TABLE IF EXISTS internal_management.inspection_technical
    ADD CONSTRAINT location_inspection_fkey FOREIGN KEY (ubication_id)
    REFERENCES technical.clients_location (id_location) MATCH SIMPLE
    ON UPDATE NO ACTION
    ON DELETE NO ACTION;
CREATE INDEX IF NOT EXISTS fki_location_inspection_fkey
    ON internal_management.inspection_technical(ubication_id);


------------------------------------------------------------------------------------------------------------------------------

CREATE TABLE internal_management.sale_quotation
(
    id_quote integer NOT NULL,
    inspection_id integer,
    client_company integer,
    iva numeric(15, 2),
    iva_rate numeric(15, 2),
    subtotal numeric(15, 2),
    total numeric(15, 2),
    quote_number text,
    delivery_time text,
    payment_terms text,
    validity_days integer,
    created_at timestamp without time zone DEFAULT now(),
    updated_at timestamp without time zone DEFAULT now(),
    created_by text,
    updated_by text,
    PRIMARY KEY (id_quote),
    CONSTRAINT client_company_quote_fkey FOREIGN KEY (client_company)
        REFERENCES technical.client_companies (id_company) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION,
    CONSTRAINT inspection_quote_fkey FOREIGN KEY (inspection_id)
        REFERENCES internal_management.inspection_technical (id_inspection) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.sale_quotation
    OWNER to telearseg;


CREATE SEQUENCE internal_management.sale_quotation_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.sale_quotation_id_seq
    OWNED BY internal_management.sale_quotation.id_quote;

ALTER SEQUENCE internal_management.sale_quotation_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.sale_quotation
    ALTER COLUMN id_quote SET DEFAULT nextval('internal_management.sale_quotation_id_seq'::regclass);


---------------------------------------------------------------------------------------------------------------------------------

CREATE TABLE internal_management.sale_quotation_item
(
    id_item integer NOT NULL,
    sale_quote_id integer,
    material_id integer,
    item_number integer,
    is_labor boolean,
    is_bundle boolean,
    base_price numeric(15, 2),
    profit_margin numeric(15, 2),
    profit_margin_dollar numeric(15, 2),
    quantity numeric(15, 2),
    total numeric(15, 2),
    created_at timestamp without time zone DEFAULT now(),
    updated_at timestamp without time zone DEFAULT now(),
    created_by text,
    updated_by text,
    PRIMARY KEY (id_item),
    CONSTRAINT sale_quote_fkey FOREIGN KEY (sale_quote_id)
        REFERENCES internal_management.sale_quotation (id_quote) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION,
    CONSTRAINT material_quote_fkey FOREIGN KEY (material_id)
        REFERENCES technical.technical_equipment (id_equipment) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.sale_quotation_item
    OWNER to telearseg;


CREATE SEQUENCE internal_management.sales_quotation_item_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.sales_quotation_item_id_seq
    OWNED BY internal_management.sale_quotation_item.id_item;

ALTER SEQUENCE internal_management.sales_quotation_item_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.sale_quotation_item
    ALTER COLUMN id_item SET DEFAULT nextval('internal_management.sales_quotation_item_id_seq'::regclass);


----------------------------------------------------------------------------------------------------------------------------

CREATE TABLE internal_management.sale_additional_materials
(
    id_extra integer NOT NULL,
    sale_quote_id integer,
    material_id integer,
    base_price numeric(15, 2),
    profit_margin numeric(15, 2),
    profit_margin_dollar numeric(15, 2),
    quantity numeric(15, 2),
    total numeric(15, 2),
    created_at timestamp without time zone DEFAULT now(),
    updated_at timestamp without time zone DEFAULT now(),
    created_by text,
    updated_by text,
    PRIMARY KEY (id_extra),
    CONSTRAINT sale_quote_fkey FOREIGN KEY (sale_quote_id)
        REFERENCES internal_management.sale_quotation (id_quote) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION,
    CONSTRAINT material_fkey FOREIGN KEY (material_id)
        REFERENCES technical.technical_equipment (id_equipment) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.sale_additional_materials
    OWNER to telearseg;


CREATE SEQUENCE internal_management.sale_additional_materials_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.sale_additional_materials_id_seq
    OWNED BY internal_management.sale_additional_materials.id_extra;

ALTER SEQUENCE internal_management.sale_additional_materials_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.sale_additional_materials
    ALTER COLUMN id_extra SET DEFAULT nextval('internal_management.sale_additional_materials_id_seq'::regclass);


--------------------------------------------------------------------------------------------------------------------------------

ALTER TABLE IF EXISTS internal_management.sale_quotation_item
    ADD COLUMN description text;

ALTER TABLE IF EXISTS internal_management.sale_quotation_item
    ADD COLUMN model text;

ALTER TABLE IF EXISTS internal_management.sale_quotation_item
    ADD COLUMN is_new boolean;

ALTER TABLE IF EXISTS internal_management.sale_additional_materials
    ADD COLUMN quotation_item_id integer;

ALTER TABLE IF EXISTS internal_management.sale_additional_materials
    ADD CONSTRAINT quotation_item_fkey FOREIGN KEY (quotation_item_id)
        REFERENCES internal_management.sale_quotation_item (id_item) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION;

--------------------------------------------------------------------------------------------------------------------------------------


CREATE TABLE internal_management.financial_followup
(
    id_followup integer NOT NULL,
    management_financial_id integer,
    observations text,
    type text,
    created_at timestamp without time zone DEFAULT now(),
    created_by text,
    CONSTRAINT financial_followup_pkey PRIMARY KEY (id_followup),
    CONSTRAINT management_financial_fkey FOREIGN KEY (management_financial_id)
        REFERENCES internal_management.financial_ticket_management (id_management_financial) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.financial_followup
    OWNER to telearseg;


CREATE SEQUENCE internal_management.financial_followup_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.financial_followup_id_seq
    OWNED BY internal_management.financial_followup.id_followup;

ALTER SEQUENCE internal_management.financial_followup_id_seq
    OWNER TO telearseg;

ALTER TABLE IF EXISTS internal_management.financial_followup
    ALTER COLUMN id_followup SET DEFAULT nextval('internal_management.financial_followup_id_seq'::regclass);

--------------------------------------------------------------------------------------------------------------------------------------
-- ENTREGA DE MATERIALES (BODEGA)
-- pending_material: productos nuevos de la proforma aprobada que aún no existen en el catálogo.
-- material_delivery_history: cabecera de cada entrega del bodeguero a un técnico del proyecto.
-- material_delivery_detail: materiales entregados en cada entrega.
--------------------------------------------------------------------------------------------------------------------------------------

CREATE SEQUENCE internal_management.pending_material_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.pending_material_id_seq
    OWNER TO telearseg;

CREATE TABLE internal_management.pending_material
(
    id_pending_material integer NOT NULL DEFAULT nextval('internal_management.pending_material_id_seq'::regclass),
    quote_id integer NOT NULL,
    quotation_item_id integer NOT NULL,
    name_material text,
    model text,
    quantity numeric(15,2),
    base_price numeric(15,2),
    profit_margin numeric(15,2),
    profit_margin_dollar numeric(15,2),
    -- Pendiente | Creado
    status text NOT NULL DEFAULT 'Pendiente',
    -- Producto creado en el catálogo a partir del pendiente
    material_id integer,
    created_at timestamp without time zone DEFAULT now(),
    created_by text,
    resolved_at timestamp without time zone,
    resolved_by text,
    CONSTRAINT pending_material_pkey PRIMARY KEY (id_pending_material),
    CONSTRAINT pending_material_quotation_item_unique UNIQUE (quotation_item_id),
    CONSTRAINT pending_material_quote_fkey FOREIGN KEY (quote_id)
        REFERENCES internal_management.sale_quotation (id_quote) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION,
    CONSTRAINT pending_material_quotation_item_fkey FOREIGN KEY (quotation_item_id)
        REFERENCES internal_management.sale_quotation_item (id_item) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION,
    CONSTRAINT pending_material_material_fkey FOREIGN KEY (material_id)
        REFERENCES technical.technical_equipment (id_equipment) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.pending_material
    OWNER to telearseg;

ALTER SEQUENCE internal_management.pending_material_id_seq
    OWNED BY internal_management.pending_material.id_pending_material;


CREATE SEQUENCE internal_management.material_delivery_history_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.material_delivery_history_id_seq
    OWNER TO telearseg;

CREATE TABLE internal_management.material_delivery_history
(
    id_history integer NOT NULL DEFAULT nextval('internal_management.material_delivery_history_id_seq'::regclass),
    task_id integer NOT NULL,
    quote_id integer NOT NULL,
    -- Usuario (username) del técnico que recibe los materiales
    delivered_to text NOT NULL,
    observation text,
    -- Registrada | Anulada (la anulación se implementará más adelante)
    status text NOT NULL DEFAULT 'Registrada',
    created_at timestamp without time zone DEFAULT now(),
    created_by text,
    CONSTRAINT material_delivery_history_pkey PRIMARY KEY (id_history),
    CONSTRAINT material_delivery_history_task_fkey FOREIGN KEY (task_id)
        REFERENCES technical.task_technical (id_task) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION,
    CONSTRAINT material_delivery_history_quote_fkey FOREIGN KEY (quote_id)
        REFERENCES internal_management.sale_quotation (id_quote) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.material_delivery_history
    OWNER to telearseg;

ALTER SEQUENCE internal_management.material_delivery_history_id_seq
    OWNED BY internal_management.material_delivery_history.id_history;

CREATE INDEX IF NOT EXISTS material_delivery_history_task_idx
    ON internal_management.material_delivery_history (task_id);


CREATE SEQUENCE internal_management.material_delivery_detail_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.material_delivery_detail_id_seq
    OWNER TO telearseg;

CREATE TABLE internal_management.material_delivery_detail
(
    id_delivery_material integer NOT NULL DEFAULT nextval('internal_management.material_delivery_detail_id_seq'::regclass),
    history_id integer NOT NULL,
    -- Línea de la proforma que se entrega: un ítem o un componente de "Materiales varios"
    quotation_item_id integer,
    additional_material_id integer,
    -- Producto del catálogo; nulo mientras el material siga pendiente de crear
    material_id integer,
    pending_material_id integer,
    quantity_delivered integer NOT NULL,
    -- Foto de lo que quedaba por entregar de la línea luego de esta entrega
    quantity_remaining numeric(15,2),
    created_at timestamp without time zone DEFAULT now(),
    CONSTRAINT material_delivery_detail_pkey PRIMARY KEY (id_delivery_material),
    CONSTRAINT material_delivery_detail_quantity_check CHECK (quantity_delivered > 0),
    CONSTRAINT material_delivery_detail_source_check CHECK (
        (quotation_item_id IS NOT NULL AND additional_material_id IS NULL)
        OR (quotation_item_id IS NULL AND additional_material_id IS NOT NULL)
    ),
    CONSTRAINT material_delivery_detail_material_check CHECK (
        material_id IS NOT NULL OR pending_material_id IS NOT NULL
    ),
    CONSTRAINT material_delivery_detail_history_fkey FOREIGN KEY (history_id)
        REFERENCES internal_management.material_delivery_history (id_history) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION,
    CONSTRAINT material_delivery_detail_quotation_item_fkey FOREIGN KEY (quotation_item_id)
        REFERENCES internal_management.sale_quotation_item (id_item) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION,
    CONSTRAINT material_delivery_detail_additional_fkey FOREIGN KEY (additional_material_id)
        REFERENCES internal_management.sale_additional_materials (id_extra) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION,
    CONSTRAINT material_delivery_detail_material_fkey FOREIGN KEY (material_id)
        REFERENCES technical.technical_equipment (id_equipment) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION,
    CONSTRAINT material_delivery_detail_pending_fkey FOREIGN KEY (pending_material_id)
        REFERENCES internal_management.pending_material (id_pending_material) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION
)

TABLESPACE pg_default;

ALTER TABLE IF EXISTS internal_management.material_delivery_detail
    OWNER to telearseg;

ALTER SEQUENCE internal_management.material_delivery_detail_id_seq
    OWNED BY internal_management.material_delivery_detail.id_delivery_material;

CREATE INDEX IF NOT EXISTS material_delivery_detail_history_idx
    ON internal_management.material_delivery_detail (history_id);

--------------------------------------------------------------------------------------------------------------------------------------
-- PENDIENTES DESDE EL REGISTRO TÉCNICO
-- Los productos nuevos del registro técnico generan su pendiente al guardarse; al aprobar la proforma
-- el pendiente se vincula a su ítem. Estados: Pendiente | Creado | Eliminado de proforma
--------------------------------------------------------------------------------------------------------------------------------------

ALTER TABLE internal_management.pending_material
    ADD COLUMN IF NOT EXISTS inspection_id integer,
    ADD COLUMN IF NOT EXISTS material_tech_ticket_id integer,
    ADD COLUMN IF NOT EXISTS description text,
    ALTER COLUMN quote_id DROP NOT NULL,
    ALTER COLUMN quotation_item_id DROP NOT NULL;

UPDATE internal_management.pending_material pending
SET inspection_id = quotation.inspection_id
FROM internal_management.sale_quotation quotation
WHERE quotation.id_quote = pending.quote_id
  AND pending.inspection_id IS NULL;

ALTER TABLE internal_management.pending_material
    ALTER COLUMN inspection_id SET NOT NULL,
    ADD CONSTRAINT pending_material_inspection_fkey FOREIGN KEY (inspection_id)
        REFERENCES internal_management.inspection_technical (id_inspection) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION,
    ADD CONSTRAINT pending_material_tech_ticket_unique UNIQUE (material_tech_ticket_id),
    ADD CONSTRAINT pending_material_tech_ticket_fkey FOREIGN KEY (material_tech_ticket_id)
        REFERENCES internal_management.material_tech_ticket (id_material) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS pending_material_inspection_idx
    ON internal_management.pending_material (inspection_id);

ALTER TABLE internal_management.sale_quotation_item
    ADD COLUMN IF NOT EXISTS material_tech_ticket_id integer,
    ADD CONSTRAINT sale_quotation_item_tech_ticket_fkey FOREIGN KEY (material_tech_ticket_id)
        REFERENCES internal_management.material_tech_ticket (id_material) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE SET NULL;

--------------------------------------------------------------------------------------------------------------------------------------

-- Seguimientos financieros para registros Pendientes (gestiones comerciales sin gestión financiera)
ALTER TABLE IF EXISTS internal_management.financial_followup
    ADD COLUMN management_commercial_id integer;

ALTER TABLE IF EXISTS internal_management.financial_followup
    ADD CONSTRAINT financial_followup_commercial_fkey FOREIGN KEY (management_commercial_id)
        REFERENCES internal_management.commercial_ticket_management (id_management_commercial) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION;

-- Los seguimientos existentes pertenecen a gestiones financieras registradas
UPDATE internal_management.financial_followup
    SET type = 'Registrado'
    WHERE type IS NULL;

--------------------------------------------------------------------------------------------------------------------------------------

-- PRODUCTOS NUEVOS EN MATERIALES VARIOS (ver docs/logica-negocio.md, sección 1)
ALTER TABLE internal_management.sale_additional_materials
    ADD COLUMN IF NOT EXISTS is_new boolean,
    ADD COLUMN IF NOT EXISTS model text,
    ADD COLUMN IF NOT EXISTS description text,
    ADD COLUMN IF NOT EXISTS material_tech_ticket_id integer,
    ADD CONSTRAINT sale_additional_materials_tech_ticket_fkey FOREIGN KEY (material_tech_ticket_id)
        REFERENCES internal_management.material_tech_ticket (id_material) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE SET NULL;

ALTER TABLE internal_management.pending_material
    ADD COLUMN IF NOT EXISTS additional_material_id integer,
    ADD CONSTRAINT pending_material_additional_unique UNIQUE (additional_material_id),
    ADD CONSTRAINT pending_material_additional_fkey FOREIGN KEY (additional_material_id)
        REFERENCES internal_management.sale_additional_materials (id_extra) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION;




-- AGREGANDO COLUMNA DE CHECK PARA sale_quotation_item
ALTER TABLE internal_management.sale_quotation_item
ADD COLUMN checked_item BOOLEAN DEFAULT FALSE;


-- TIPO DE INSPECCIÓN: Inspección | Soporte (ver docs/logica-negocio.md, sección 3)
-- NULL se trata como Inspección.
ALTER TABLE internal_management.inspection_technical
    ADD COLUMN IF NOT EXISTS type text,
    ADD COLUMN IF NOT EXISTS start_date timestamp without time zone,
    ADD COLUMN IF NOT EXISTS end_date timestamp without time zone;

-------------------------------------------------------------------------------------------------------------------------------------------------


-- DEVOLVER UN REGISTRO DE COMERCIAL A TÉCNICA (ver docs/logica-negocio.md, sección 6)
-- La gestión comercial queda congelada en este estado hasta que Técnica la vuelva a aprobar.
INSERT INTO internal_management.commmercial_ticket_status (id_status, name, created_by)
VALUES (9, 'Devuelto a Técnica', 'dmales')
ON CONFLICT (id_status) DO NOTHING;

-- Motivo de las devoluciones (a Comercial / a Técnica) en el historial de áreas
ALTER TABLE internal_management.history_area_ticket
    ADD COLUMN IF NOT EXISTS reason text;


-- ASISTENCIAS: VAN DIRECTO DE COMERCIAL A FINANCIERA (ver docs/logica-negocio.md, sección 3)
-- Al aprobar la proforma (estado 5) se registra una entrega automática que descuenta el stock.
-- La Asistencia no tiene proyecto ni técnico receptor: task_id y delivered_to quedan en NULL.
ALTER TABLE internal_management.material_delivery_history
    ALTER COLUMN task_id DROP NOT NULL,
    ALTER COLUMN delivered_to DROP NOT NULL;


-- MARGEN SOBRE LA VENTA (ver docs/logica-negocio.md, sección 7)
-- El precio de venta pasa a ser PVP = costo / (1 - margen) en lugar de costo * (1 + margen).
-- Recalcula el catálogo existente con la nueva fórmula; las proformas guardadas no se tocan.
UPDATE technical.technical_equipment
SET price = ROUND(base_price / (1 - profit_margin), 2),
    profit_margin_dollar = ROUND(base_price / (1 - profit_margin), 2) - base_price,
    updated_at = now(),
    updated_by = 'margen-sobre-venta'
WHERE base_price IS NOT NULL
  AND profit_margin IS NOT NULL
  AND profit_margin >= 0
  AND profit_margin < 1;


-- PERSONAL TÉCNICO DE SOPORTES / ASISTENCIAS (ver docs/logica-negocio.md, sección 3)
-- Equivalente a technical.task_technical_assignments de un proyecto: ids de public.users.
-- public.users es una tabla foránea (FDW): no admite FK, la API valida que el
-- usuario exista antes de guardar (_save_technicians).
CREATE SEQUENCE IF NOT EXISTS internal_management.inspection_technical_assignments_id_seq;

CREATE TABLE IF NOT EXISTS internal_management.inspection_technical_assignments
(
    id_assignment integer NOT NULL DEFAULT nextval('internal_management.inspection_technical_assignments_id_seq'::regclass),
    inspection_id integer NOT NULL,
    user_id uuid NOT NULL,
    created_by text,
    created_at timestamp without time zone DEFAULT now(),
    CONSTRAINT inspection_technical_assignments_pkey PRIMARY KEY (id_assignment),
    CONSTRAINT inspection_technical_assignments_unique UNIQUE (inspection_id, user_id),
    CONSTRAINT inspection_technical_assignments_inspection_fkey FOREIGN KEY (inspection_id)
        REFERENCES internal_management.inspection_technical (id_inspection) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE CASCADE
);

ALTER SEQUENCE internal_management.inspection_technical_assignments_id_seq
    OWNED BY internal_management.inspection_technical_assignments.id_assignment;

-- Registros técnicos hechos sobre un Soporte / Asistencia (sin proyecto)
ALTER TABLE technical.technical_record
    ADD COLUMN IF NOT EXISTS inspection_id integer,
    ADD CONSTRAINT technical_record_inspection_fkey FOREIGN KEY (inspection_id)
        REFERENCES internal_management.inspection_technical (id_inspection) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION;

CREATE INDEX IF NOT EXISTS technical_record_inspection_idx
    ON technical.technical_record (inspection_id);


-- REGISTROS TÉCNICOS DE CAMPO (APP) DE SOPORTES / ASISTENCIAS EN /register-technical
-- Una inspección puede tener varios registros de campo además de la gestión técnica
-- de la web. is_field_record los distingue: la lógica del flujo (pending_technical,
-- devolver a Técnica, materiales de la proforma) solo usa la gestión (false).
ALTER TABLE internal_management.technical_ticket_management
    DROP CONSTRAINT IF EXISTS technical_ticket_inspection_unique;

ALTER TABLE internal_management.technical_ticket_management
    ADD COLUMN IF NOT EXISTS vehicle text,
    -- Completado / Incompleto del registro de campo (status es el del flujo de aprobación)
    ADD COLUMN IF NOT EXISTS record_status text,
    ADD COLUMN IF NOT EXISTS is_field_record boolean NOT NULL DEFAULT false;

CREATE INDEX IF NOT EXISTS technical_ticket_management_inspection_idx
    ON internal_management.technical_ticket_management (inspection_id, is_field_record);

-- Personal del registro de campo: se reutiliza technical.tech_staff_record
ALTER TABLE technical.tech_staff_record
    ALTER COLUMN record_id DROP NOT NULL,
    ADD COLUMN IF NOT EXISTS inspection_id integer,
    ADD COLUMN IF NOT EXISTS management_technical_id integer,
    ADD CONSTRAINT tech_staff_record_inspection_fkey FOREIGN KEY (inspection_id)
        REFERENCES internal_management.inspection_technical (id_inspection) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION,
    ADD CONSTRAINT tech_staff_record_management_fkey FOREIGN KEY (management_technical_id)
        REFERENCES internal_management.technical_ticket_management (id_management_technical) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS tech_staff_record_management_idx
    ON technical.tech_staff_record (management_technical_id);

-- Imágenes de cada registro de campo (NULL en los documentos del resto del flujo)
ALTER TABLE internal_management.inspection_documents
    ADD COLUMN IF NOT EXISTS management_technical_id integer,
    ADD CONSTRAINT inspection_documents_management_fkey FOREIGN KEY (management_technical_id)
        REFERENCES internal_management.technical_ticket_management (id_management_technical) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION;

CREATE INDEX IF NOT EXISTS inspection_documents_management_idx
    ON internal_management.inspection_documents (management_technical_id);


-- TABLERO DE TRABAJOS (ver docs/logica-negocio.md, sección 9)
-- Reemplaza la hoja "Trabajos" de seguimiento.xlsx. El área de un trabajo es el ROL
-- que lo gestiona (jefe_tecnico, jefe_comercial, proyectos, jefe_sistemas, jefe_contable);
-- assigned_role NULL = "Por asignar". Estados, prioridades y roles se validan en la API
-- (WorkItemRepository); aquí solo se protegen las reglas que no deben romperse nunca.
CREATE SEQUENCE IF NOT EXISTS internal_management.work_item_id_seq;

CREATE TABLE IF NOT EXISTS internal_management.work_item
(
    id_work_item integer NOT NULL DEFAULT nextval('internal_management.work_item_id_seq'::regclass),
    code text,
    client_id integer NOT NULL,
    location_id integer,
    title text NOT NULL,
    description text,
    status text NOT NULL,
    assigned_role text,
    waiting_role text,
    assignee_id uuid,
    assignee_name text,
    priority text NOT NULL DEFAULT 'Media',
    scheduled_date date,
    commitment_date date,
    current_situation text,
    next_step text,
    next_step_date date,
    report_delivered boolean NOT NULL DEFAULT false,
    uploaded_to_vision boolean NOT NULL DEFAULT false,
    invoiced boolean NOT NULL DEFAULT false,
    closed_at timestamp without time zone,
    version integer NOT NULL DEFAULT 1,
    created_by text,
    updated_by text,
    created_at timestamp without time zone DEFAULT now(),
    updated_at timestamp without time zone DEFAULT now(),
    deleted_at timestamp without time zone,
    CONSTRAINT work_item_pkey PRIMARY KEY (id_work_item),
    CONSTRAINT work_item_code_unique UNIQUE (code),
    CONSTRAINT work_item_client_fkey FOREIGN KEY (client_id)
        REFERENCES technical.clients (id_client) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION,
    CONSTRAINT work_item_location_fkey FOREIGN KEY (location_id)
        REFERENCES technical.clients_location (id_location) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION,
    -- "Por asignar" si y solo si no tiene rol dueño
    CONSTRAINT work_item_unassigned_check CHECK ((assigned_role IS NULL) = (status = 'Por asignar')),
    -- No se cierra sin informe, Visión y facturación
    CONSTRAINT work_item_closed_check CHECK (
        status <> 'Cerrado' OR (report_delivered AND uploaded_to_vision AND invoiced)
    ),
    CONSTRAINT work_item_priority_check CHECK (priority IN ('Baja', 'Media', 'Alta', 'Crítica'))
);

ALTER SEQUENCE internal_management.work_item_id_seq
    OWNED BY internal_management.work_item.id_work_item;

ALTER TABLE IF EXISTS internal_management.work_item
    OWNER to telearseg;

-- Tablero por rol (dueño o en espera) y alertas de vencimiento
CREATE INDEX IF NOT EXISTS work_item_board_idx
    ON internal_management.work_item (assigned_role, status) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS work_item_waiting_idx
    ON internal_management.work_item (waiting_role) WHERE waiting_role IS NOT NULL;
CREATE INDEX IF NOT EXISTS work_item_assignee_idx
    ON internal_management.work_item (assignee_id);
CREATE INDEX IF NOT EXISTS work_item_client_idx
    ON internal_management.work_item (client_id);
CREATE INDEX IF NOT EXISTS work_item_due_idx
    ON internal_management.work_item (commitment_date, next_step_date) WHERE status <> 'Cerrado';

-- Bitácora del trabajo
CREATE SEQUENCE IF NOT EXISTS internal_management.work_item_event_id_seq;

CREATE TABLE IF NOT EXISTS internal_management.work_item_event
(
    id_event integer NOT NULL DEFAULT nextval('internal_management.work_item_event_id_seq'::regclass),
    work_item_id integer NOT NULL,
    -- created, edited, status, area, assignee, follow_up, comment, checklist, linked, unlinked
    event_type text NOT NULL,
    from_value text,
    to_value text,
    note text,
    inspection_id integer,
    created_by text,
    created_by_role text,
    created_at timestamp without time zone DEFAULT now(),
    CONSTRAINT work_item_event_pkey PRIMARY KEY (id_event),
    CONSTRAINT work_item_event_work_item_fkey FOREIGN KEY (work_item_id)
        REFERENCES internal_management.work_item (id_work_item) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE CASCADE
);

ALTER SEQUENCE internal_management.work_item_event_id_seq
    OWNED BY internal_management.work_item_event.id_event;

ALTER TABLE IF EXISTS internal_management.work_item_event
    OWNER to telearseg;

CREATE INDEX IF NOT EXISTS work_item_event_work_item_idx
    ON internal_management.work_item_event (work_item_id, created_at DESC);

-- Vínculo con el flujo actual: un trabajo tiene 0..N inspecciones / soportes / asistencias.
-- Es solo referencia: el estado de la inspección no mueve el trabajo (se mueve a mano).
ALTER TABLE internal_management.inspection_technical
    ADD COLUMN IF NOT EXISTS work_item_id integer,
    ADD CONSTRAINT inspection_technical_work_item_fkey FOREIGN KEY (work_item_id)
        REFERENCES internal_management.work_item (id_work_item) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS inspection_technical_work_item_idx
    ON internal_management.inspection_technical (work_item_id);

-- Cambios del técnico en los materiales de un registro con proforma (devuelto a
-- Técnica). Se aplican a la proforma al volver a aprobar el registro técnico
-- (docs/logica-negocio.md, sección 6).
CREATE SEQUENCE IF NOT EXISTS internal_management.technical_material_change_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.technical_material_change_id_seq
    OWNER TO telearseg;

CREATE TABLE IF NOT EXISTS internal_management.technical_material_change
(
    id_change integer NOT NULL DEFAULT nextval('internal_management.technical_material_change_id_seq'::regclass),
    inspection_id integer NOT NULL,
    -- Sin FK: el material puede eliminarse (action = 'Eliminado')
    material_tech_ticket_id integer NOT NULL,
    -- Agregado, Modificado, Eliminado
    action text NOT NULL,
    previous_material_id integer,
    previous_description text,
    previous_quantity integer,
    material_id integer,
    description text,
    quantity integer,
    -- Línea de la proforma del material eliminado (su vínculo se borra al eliminarlo)
    quotation_item_id integer,
    additional_material_id integer,
    applied_at timestamp without time zone,
    applied_by text,
    created_at timestamp without time zone DEFAULT now(),
    created_by text,
    CONSTRAINT technical_material_change_pkey PRIMARY KEY (id_change),
    CONSTRAINT technical_material_change_inspection_fkey FOREIGN KEY (inspection_id)
        REFERENCES internal_management.inspection_technical (id_inspection) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE NO ACTION
);

ALTER SEQUENCE internal_management.technical_material_change_id_seq
    OWNED BY internal_management.technical_material_change.id_change;

ALTER TABLE IF EXISTS internal_management.technical_material_change
    OWNER to telearseg;

CREATE INDEX IF NOT EXISTS technical_material_change_inspection_idx
    ON internal_management.technical_material_change (inspection_id, id_change);

------------------------------------------------------------------------------------------------------------------------------

-- Historial de versiones de la proforma: foto del documento (PDF) en cada
-- guardado con cambios (docs/logica-negocio.md, sección 7).
CREATE SEQUENCE IF NOT EXISTS internal_management.sale_quotation_version_id_seq
    INCREMENT 1
    START 1
    MINVALUE 1
    MAXVALUE 2147483647
    CACHE 1;

ALTER SEQUENCE internal_management.sale_quotation_version_id_seq
    OWNER TO telearseg;

CREATE TABLE IF NOT EXISTS internal_management.sale_quotation_version
(
    id_version integer NOT NULL DEFAULT nextval('internal_management.sale_quotation_version_id_seq'::regclass),
    quote_id integer NOT NULL,
    -- 1, 2, 3... por proforma
    version_number integer NOT NULL,
    -- Datos con los que se genera el PDF (montos como texto, fechas en ISO)
    snapshot jsonb NOT NULL,
    total numeric(15, 2),
    created_at timestamp without time zone DEFAULT now(),
    created_by text,
    CONSTRAINT sale_quotation_version_pkey PRIMARY KEY (id_version),
    CONSTRAINT sale_quotation_version_quote_number_key UNIQUE (quote_id, version_number),
    CONSTRAINT sale_quotation_version_quote_fkey FOREIGN KEY (quote_id)
        REFERENCES internal_management.sale_quotation (id_quote) MATCH SIMPLE
        ON UPDATE NO ACTION
        ON DELETE CASCADE
);

ALTER SEQUENCE internal_management.sale_quotation_version_id_seq
    OWNED BY internal_management.sale_quotation_version.id_version;

ALTER TABLE IF EXISTS internal_management.sale_quotation_version
    OWNER to telearseg;

CREATE INDEX IF NOT EXISTS sale_quotation_version_quote_idx
    ON internal_management.sale_quotation_version (quote_id);

-- Tablero de trabajos: la fecha de compromiso deja de ser obligatoria (el alta no la pide)
ALTER TABLE internal_management.work_item ALTER COLUMN commitment_date DROP NOT NULL;
