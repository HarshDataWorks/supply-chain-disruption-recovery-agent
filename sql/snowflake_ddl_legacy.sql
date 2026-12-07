-- =====================================================================
-- Legacy Reference Only (v1 Architecture): Snowflake DDL
-- Kept for historical reference. The production v2 workflow queries
-- Databricks SQL (`sql/databricks_ddl.sql` -> `prp.prp_project3`) and
-- writes the `action_log` audit trail to Google Sheets.
-- =====================================================================

CREATE DATABASE IF NOT EXISTS SUPPLY_CHAIN_DISRUPTION;
USE DATABASE SUPPLY_CHAIN_DISRUPTION;
CREATE SCHEMA IF NOT EXISTS CORE;
USE SCHEMA CORE;

CREATE OR REPLACE TABLE suppliers (
    supplier_id               VARCHAR(20)  PRIMARY KEY,
    supplier_name             VARCHAR(150),
    country                   VARCHAR(50),
    approved_status           VARCHAR(10),
    reliability_score         NUMBER(5,1),
    standard_lead_time_days   NUMBER(5,0)
);

CREATE OR REPLACE TABLE products (
    product_id      VARCHAR(20)  PRIMARY KEY,
    product_name    VARCHAR(150),
    product_type    VARCHAR(20),
    unit_cost       NUMBER(12,2),
    unit_price      NUMBER(12,2)
);

CREATE OR REPLACE TABLE bom (
    bom_id                  VARCHAR(20)  PRIMARY KEY,
    parent_product_id       VARCHAR(20)  REFERENCES products(product_id),
    component_id            VARCHAR(20)  REFERENCES products(product_id),
    qty_required_per_unit   NUMBER(5,0)
);

CREATE OR REPLACE TABLE purchase_orders (
    po_id                    VARCHAR(20)  PRIMARY KEY,
    supplier_id              VARCHAR(20)  REFERENCES suppliers(supplier_id),
    component_id             VARCHAR(20)  REFERENCES products(product_id),
    qty_ordered              NUMBER(10,0),
    order_date               DATE,
    expected_delivery_date   DATE,
    status                   VARCHAR(20)
);

CREATE OR REPLACE TABLE supplier_shipments (
    shipment_id     VARCHAR(20)  PRIMARY KEY,
    po_id           VARCHAR(20)  REFERENCES purchase_orders(po_id),
    supplier_id     VARCHAR(20)  REFERENCES suppliers(supplier_id),
    component_id    VARCHAR(20)  REFERENCES products(product_id),
    shipped_qty     NUMBER(10,0),
    original_eta    DATE,
    revised_eta     DATE,
    delay_days      NUMBER(5,0),
    status          VARCHAR(20)
);

CREATE OR REPLACE TABLE inventory (
    inventory_id         VARCHAR(20)  PRIMARY KEY,
    component_id         VARCHAR(20)  REFERENCES products(product_id),
    warehouse_location   VARCHAR(50),
    on_hand_qty          NUMBER(10,0),
    safety_stock_qty     NUMBER(10,0),
    reserved_qty         NUMBER(10,0)
);

CREATE OR REPLACE TABLE production_orders (
    production_order_id         VARCHAR(20)  PRIMARY KEY,
    product_id                  VARCHAR(20)  REFERENCES products(product_id),
    qty_planned                 NUMBER(10,0),
    scheduled_start_date        DATE,
    scheduled_completion_date   DATE,
    status                      VARCHAR(20)
);

CREATE OR REPLACE TABLE customer_sla (
    customer_id                  VARCHAR(20)  PRIMARY KEY,
    customer_name                VARCHAR(150),
    sla_tier                     VARCHAR(20),
    contractual_priority_rank    NUMBER(5,0),
    penalty_per_day_late         NUMBER(12,2)
);

CREATE OR REPLACE TABLE customer_orders (
    customer_order_id          VARCHAR(20)  PRIMARY KEY,
    customer_id                VARCHAR(20)  REFERENCES customer_sla(customer_id),
    product_id                 VARCHAR(20)  REFERENCES products(product_id),
    qty_ordered                NUMBER(10,0),
    order_date                 DATE,
    requested_delivery_date    DATE,
    status                     VARCHAR(20)
);

CREATE OR REPLACE TABLE alternative_suppliers (
    alt_supplier_id             VARCHAR(20)  PRIMARY KEY,
    component_id                VARCHAR(20)  REFERENCES products(product_id),
    supplier_id                 VARCHAR(20)  REFERENCES suppliers(supplier_id),
    capacity_units_per_month    NUMBER(10,0),
    cost_premium_pct            NUMBER(5,1),
    lead_time_days              NUMBER(5,0),
    approved_status             VARCHAR(10)
);

CREATE OR REPLACE TABLE transport_options (
    transport_option_id   VARCHAR(20)  PRIMARY KEY,
    mode                  VARCHAR(20),
    lane                  VARCHAR(50),
    cost                  NUMBER(12,2),
    eta_days              NUMBER(5,0),
    capacity_units        NUMBER(10,0)
);

CREATE OR REPLACE TABLE disruption_events (
    event_id         VARCHAR(20)  PRIMARY KEY,
    event_type       VARCHAR(50),
    supplier_id      VARCHAR(20)  REFERENCES suppliers(supplier_id),
    component_id     VARCHAR(20)  REFERENCES products(product_id),
    affected_qty     NUMBER(10,0),
    delay_days       NUMBER(5,0),
    event_date       DATE,
    status           VARCHAR(20),
    description      VARCHAR(1000)
);
