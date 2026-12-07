# Synthetic Supply-Chain Dataset — Databricks Load Guide

This folder contains **12 synthetic CSVs** (**1,599 data rows total**) modeling a mid-size industrial equipment manufacturer, paired with [`../sql/databricks_ddl.sql`](../sql/databricks_ddl.sql) for **Databricks Unity Catalog (`prp.prp_project3`)**.

| Table | Rows | Description |
|---|---:|---|
| `suppliers` | 20 | Vendor master data (country, approval status, reliability score, lead time) |
| `products` | 45 | 30 purchased Components + 15 Finished Goods (`unit_cost`, `unit_price`) |
| `bom` | 36 | Bill of Materials mapping Finished Goods to required Components |
| `purchase_orders` | 301 | Commercial orders placed with suppliers (`Open` / `Received` / `Delayed`) |
| `supplier_shipments` | 280 | Physical shipment status tied to POs (original & revised ETA, delay days) |
| `inventory` | 135 | Stock per SKU × 3 warehouses (`Pune DC`, `Chennai DC`, `Bhiwandi DC`) |
| `production_orders` | 202 | Manufacturing jobs for finished goods (`Scheduled` / `In Progress` / `Completed` / `At Risk`) |
| `customer_sla` | 50 | Customer master SLA tiers (`Platinum` / `Gold` / `Standard`), priority rank, daily penalty |
| `customer_orders` | 453 | Customer demand (`Open` / `Fulfilled` / `At Risk` / `Delayed`) |
| `alternative_suppliers` | 21 | Pre-vetted backup suppliers for 15 critical components (14 approved, 7 unapproved) |
| `transport_options` | 10 | Shipping menu across Domestic, Regional, and International Air/Sea/Rail/Road |
| `disruption_events` | 46 | Disruption history (45 `Resolved` + 1 `Active` seeded scenario `EVT-0046`) |
| **Total** | **1,599** | Audited with **0 orphan foreign-key references** |

> Note: Human approval and rejection audit logs (`action_log`) are stored in **Google Sheets** (`Supply Chain Action Log`, tab `action_log`) rather than Databricks. See [`../docs/google_sheet_action_log_template.csv`](../docs/google_sheet_action_log_template.csv).

---

## 1. Create the Catalog, Schema & Tables in Databricks

1. Open your **Databricks SQL Editor**.
2. Paste and run [`../sql/databricks_ddl.sql`](../sql/databricks_ddl.sql). This creates `prp.prp_project3` and all 12 Delta tables.

## 2. Upload the 12 CSVs

In Databricks Catalog Explorer:
1. Navigate to **Catalog → `prp` → `prp_project3`**.
2. Click **Create or modify table** (or open each table and choose **Upload data**).
3. Upload the matching CSV (`suppliers.csv` → `suppliers`, etc.) with **First row contains header** enabled.

## 3. Verify Row Counts

```sql
SELECT 'suppliers' AS tbl, COUNT(*) AS rows FROM prp.prp_project3.suppliers
UNION ALL SELECT 'products', COUNT(*) FROM prp.prp_project3.products
UNION ALL SELECT 'bom', COUNT(*) FROM prp.prp_project3.bom
UNION ALL SELECT 'purchase_orders', COUNT(*) FROM prp.prp_project3.purchase_orders
UNION ALL SELECT 'supplier_shipments', COUNT(*) FROM prp.prp_project3.supplier_shipments
UNION ALL SELECT 'inventory', COUNT(*) FROM prp.prp_project3.inventory
UNION ALL SELECT 'production_orders', COUNT(*) FROM prp.prp_project3.production_orders
UNION ALL SELECT 'customer_sla', COUNT(*) FROM prp.prp_project3.customer_sla
UNION ALL SELECT 'customer_orders', COUNT(*) FROM prp.prp_project3.customer_orders
UNION ALL SELECT 'alternative_suppliers', COUNT(*) FROM prp.prp_project3.alternative_suppliers
UNION ALL SELECT 'transport_options', COUNT(*) FROM prp.prp_project3.transport_options
UNION ALL SELECT 'disruption_events', COUNT(*) FROM prp.prp_project3.disruption_events;
```

## 4. Seeded Flagship Scenario (`EVT-0046` / `CMP-007`)

- **Disruption:** `EVT-0046` — Supplier `SUP-001` (Suntech Circuits Pvt Ltd) delays `PO-00301` (`CMP-007`, Control PCB Board Rev A) by **8 days**, **500 units** (`revised_eta = 2026-10-10`).
- **Inventory (`CMP-007`):** **906 ATP** across 3 warehouses (`Pune DC`: 300, `Chennai DC`: 298, `Bhiwandi DC`: 308).
- **Production (`CMP-007`):** 25 non-completed production orders totaling **2,690 component units** (`PRO-00201` and `PRO-00202` flagged `At Risk`).
- **Customer Impact (`FG-010`, `FG-013`):** 34 non-fulfilled customer orders totaling **1,235 finished units** (**2,470 component units** equivalent), led by Platinum `CUST-001` (`CO-00451`, penalty `75,000/day`) and Gold `CUST-002` (`CO-00452`).
- **Alternative Supplier:** `ALT-0021` — `SUP-002` (Meridian Electronics Manufacturing), capacity **500/month**, lead time **3 days**, cost premium **+12.0%**, `approved_status = Yes`.
- **Transport:** `TRN-010` Expedited Regional Road (1 day, `45,000`, 900 capacity) vs `TRN-009` Standard Regional Road (4 days, `20,000`, 1,500 capacity).
