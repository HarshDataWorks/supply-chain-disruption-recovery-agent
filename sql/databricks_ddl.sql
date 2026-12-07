-- =====================================================================
-- Agentic AI for Supply Chain Disruption Response & Recovery
-- Databricks SQL / Unity Catalog DDL — 12-table synthetic data model
-- Target namespace used by the 6 n8n Lookup workflows: prp.prp_project3
-- Note: The human-approval audit trail (action_log) is stored in
--       Google Sheets (`Supply Chain Action Log` -> tab `action_log`).
-- =====================================================================

CREATE CATALOG IF NOT EXISTS prp;
USE CATALOG prp;

CREATE SCHEMA IF NOT EXISTS prp_project3;
USE SCHEMA prp_project3;

-- 1. SUPPLIERS (20 rows) — PK: supplier_id
CREATE OR REPLACE TABLE prp.prp_project3.suppliers (
    supplier_id               STRING,
    supplier_name             STRING,
    country                   STRING,
    approved_status           STRING,
    reliability_score         DECIMAL(5,1),
    standard_lead_time_days   INT
);

-- 2. PRODUCTS (45 rows: 30 Components + 15 Finished Goods) — PK: product_id
CREATE OR REPLACE TABLE prp.prp_project3.products (
    product_id      STRING,
    product_name    STRING,
    product_type    STRING,        -- 'Component' or 'Finished Good'
    unit_cost       DECIMAL(12,2),
    unit_price      DECIMAL(12,2)  -- NULL for components
);

-- 3. BOM (36 rows) — PK: bom_id; FK: parent_product_id, component_id -> products(product_id)
CREATE OR REPLACE TABLE prp.prp_project3.bom (
    bom_id                  STRING,
    parent_product_id       STRING,
    component_id            STRING,
    qty_required_per_unit   INT
);

-- 4. PURCHASE ORDERS (301 rows) — PK: po_id; FK: supplier_id -> suppliers, component_id -> products
CREATE OR REPLACE TABLE prp.prp_project3.purchase_orders (
    po_id                    STRING,
    supplier_id              STRING,
    component_id             STRING,
    qty_ordered              INT,
    order_date               DATE,
    expected_delivery_date   DATE,
    status                   STRING   -- Open / Received / Delayed
);

-- 5. SUPPLIER SHIPMENTS (280 rows) — PK: shipment_id; FK: po_id -> purchase_orders
CREATE OR REPLACE TABLE prp.prp_project3.supplier_shipments (
    shipment_id     STRING,
    po_id           STRING,
    supplier_id     STRING,
    component_id    STRING,
    shipped_qty     INT,
    original_eta    DATE,
    revised_eta     DATE,
    delay_days      INT,
    status          STRING   -- Delivered / In Transit / Delayed
);

-- 6. INVENTORY (135 rows: 45 SKUs x 3 warehouses) — PK: inventory_id; FK: component_id -> products
CREATE OR REPLACE TABLE prp.prp_project3.inventory (
    inventory_id         STRING,
    component_id         STRING,
    warehouse_location   STRING,
    on_hand_qty          INT,
    safety_stock_qty     INT,
    reserved_qty         INT
);

-- 7. PRODUCTION ORDERS (202 rows) — PK: production_order_id; FK: product_id -> products
CREATE OR REPLACE TABLE prp.prp_project3.production_orders (
    production_order_id         STRING,
    product_id                  STRING,
    qty_planned                 INT,
    scheduled_start_date        DATE,
    scheduled_completion_date   DATE,
    status                      STRING  -- Scheduled / In Progress / Completed / At Risk
);

-- 8. CUSTOMER SLA (50 rows) — PK: customer_id
CREATE OR REPLACE TABLE prp.prp_project3.customer_sla (
    customer_id                  STRING,
    customer_name                STRING,
    sla_tier                     STRING,   -- Platinum / Gold / Standard
    contractual_priority_rank    INT,
    penalty_per_day_late         DECIMAL(12,2)
);

-- 9. CUSTOMER ORDERS (453 rows) — PK: customer_order_id; FK: customer_id -> customer_sla, product_id -> products
CREATE OR REPLACE TABLE prp.prp_project3.customer_orders (
    customer_order_id          STRING,
    customer_id                STRING,
    product_id                 STRING,
    qty_ordered                INT,
    order_date                 DATE,
    requested_delivery_date    DATE,
    status                     STRING   -- Open / Fulfilled / At Risk / Delayed
);

-- 10. ALTERNATIVE SUPPLIERS (21 rows) — PK: alt_supplier_id; FK: component_id -> products, supplier_id -> suppliers
CREATE OR REPLACE TABLE prp.prp_project3.alternative_suppliers (
    alt_supplier_id             STRING,
    component_id                STRING,
    supplier_id                 STRING,
    capacity_units_per_month    INT,
    cost_premium_pct            DECIMAL(5,1),
    lead_time_days              INT,
    approved_status             STRING
);

-- 11. TRANSPORT OPTIONS (10 rows) — PK: transport_option_id
CREATE OR REPLACE TABLE prp.prp_project3.transport_options (
    transport_option_id   STRING,
    mode                  STRING,   -- Standard / Expedited
    lane                  STRING,
    cost                  DECIMAL(12,2),
    eta_days              INT,
    capacity_units        INT
);

-- 12. DISRUPTION EVENTS (46 rows) — PK: event_id; FK: supplier_id -> suppliers, component_id -> products
CREATE OR REPLACE TABLE prp.prp_project3.disruption_events (
    event_id         STRING,
    event_type       STRING,
    supplier_id      STRING,
    component_id     STRING,
    affected_qty     INT,
    delay_days       INT,
    event_date       DATE,
    status           STRING,   -- Active / Resolved
    description      STRING
);
