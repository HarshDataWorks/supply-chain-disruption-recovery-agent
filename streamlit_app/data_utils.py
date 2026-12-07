"""
Data loading and deterministic lookup helpers for the Agentic AI Supply Chain
Disruption Response & Recovery dashboard.

These functions mirror, in pandas, the exact SQL queries executed by the six
Databricks SQL `Tool - * Lookup` sub-workflows (`prp.prp_project3.*`) and the
Orchestrator's six-part, risk-tagged recovery planning + re-plan loop.
"""
import json
import os
import re
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
if not os.path.isdir(DATA_DIR):
    DATA_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "data"))

WORKFLOWS_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "workflows"))

TODAY = pd.Timestamp("2026-09-30")  # Fixed date anchor baked into every agent prompt

DEFAULT_SYSTEM_PROMPTS = {
    "Orchestrator": (
        "Decide which specialized agents to delegate to (Inventory, Procurement, Production, "
        "Customer Impact, Logistics), assemble a six-part recovery plan using exact tool figures "
        "(never estimate), treat non-final past-due orders as highest urgency against 2026-09-30, "
        "and end with PROPOSED ACTIONS FOR APPROVAL tagged [RISK: Low/Medium/High]."
    ),
    "Inventory Agent": (
        "Call Tool - Inventory Lookup for component_id and report on-hand, safety stock, reserved, "
        "and available-to-promise per warehouse plus recomputed totals."
    ),
    "Procurement Agent": (
        "Require exact CMP-### format. Call Tool - Supplier Shipment Lookup first, then Tool - "
        "Procurement Lookup, reporting PO/shipment delays and approved backup suppliers."
    ),
    "Production Agent": (
        "Call Tool - Production Lookup and report every non-completed production order needing the "
        "component via BOM, flagging past-due non-final orders and recomputing totals fresh."
    ),
    "Customer Impact Agent": (
        "Require exact CMP-### format. Call Tool - Customer Impact Lookup and rank affected "
        "non-fulfilled customer orders by contractual_priority_rank and requested_delivery_date."
    ),
    "Logistics Agent": (
        "Call Tool - Logistics Lookup (no input), check capacity_units against required shipment "
        "quantity, and explicitly state when tracking/customs/container details are out of scope."
    ),
}


def sanitize_component_id(raw_id):
    """Mirror n8n's `String(id).toUpperCase().replace(/[^A-Z0-9-]/g, '')`."""
    return re.sub(r"[^A-Z0-9-]", "", str(raw_id or "").upper())


def load_all(data_dir=None):
    """Load all 12 supply-chain CSV tables as DataFrames."""
    target_dir = data_dir or DATA_DIR
    tables = {}
    for name in [
        "suppliers", "products", "bom", "purchase_orders", "supplier_shipments",
        "inventory", "production_orders", "customer_sla", "customer_orders",
        "alternative_suppliers", "transport_options", "disruption_events",
    ]:
        path = os.path.join(target_dir, f"{name}.csv")
        tables[name] = pd.read_csv(path)
    return tables


def load_workflow_prompts(workflows_dir=None):
    """Read real agent system/task prompts from `workflows/Orchestrator.json`."""
    wf_path = os.path.join(workflows_dir or WORKFLOWS_DIR, "Orchestrator.json")
    prompts = dict(DEFAULT_SYSTEM_PROMPTS)
    if not os.path.isfile(wf_path):
        return prompts
    try:
        with open(wf_path, "r", encoding="utf-8") as f:
            wf = json.load(f)
        node_map = {n.get("name"): n for n in wf.get("nodes", [])}
        if "AI Agent" in node_map:
            sys_msg = node_map["AI Agent"].get("parameters", {}).get("options", {}).get("systemMessage")
            if sys_msg:
                prompts["Orchestrator"] = sys_msg.strip()
        for specialist in [
            "Inventory Agent",
            "Procurement Agent",
            "Production Agent",
            "Customer Impact Agent",
            "Logistics Agent",
        ]:
            if specialist in node_map:
                txt = node_map[specialist].get("parameters", {}).get("text", "")
                if txt:
                    prompts[specialist] = txt.lstrip("=").strip()
    except Exception:
        pass
    return prompts


# ----------------------------------------------------------------------
# Per-tool lookups — pandas equivalents of the 6 Databricks SQL workflows
# ----------------------------------------------------------------------

def inventory_lookup(tables, component_id):
    cid = sanitize_component_id(component_id)
    inv = tables["inventory"]
    df = inv[inv["component_id"] == cid].copy()
    if df.empty:
        return df
    df["available_to_promise"] = df["on_hand_qty"] - df["safety_stock_qty"] - df["reserved_qty"]
    return df[[
        "component_id", "warehouse_location", "on_hand_qty",
        "safety_stock_qty", "reserved_qty", "available_to_promise",
    ]]


def procurement_lookup(tables, component_id):
    cid = sanitize_component_id(component_id)
    alt = tables["alternative_suppliers"]
    sup = tables["suppliers"]
    df = alt[alt["component_id"] == cid].copy()
    if df.empty:
        return df
    df = df.merge(
        sup[["supplier_id", "supplier_name", "country"]],
        on="supplier_id", how="left",
    )
    return df[[
        "alt_supplier_id", "supplier_id", "supplier_name", "country",
        "capacity_units_per_month", "cost_premium_pct", "lead_time_days", "approved_status",
    ]]


def supplier_shipment_lookup(tables, component_id):
    """Mirror `SELECT po..., sh... FROM purchase_orders po JOIN suppliers s LEFT JOIN supplier_shipments sh`."""
    cid = sanitize_component_id(component_id)
    po = tables["purchase_orders"]
    sup = tables["suppliers"]
    ship = tables["supplier_shipments"]
    df = po[po["component_id"] == cid].copy()
    if df.empty:
        return df
    df = df.merge(sup[["supplier_id", "supplier_name", "country"]], on="supplier_id", how="left")
    df = df.merge(
        ship[["po_id", "shipment_id", "shipped_qty", "original_eta", "revised_eta", "delay_days", "status"]],
        on="po_id", how="left", suffixes=("_po", "_shipment"),
    )
    df = df.rename(columns={"status_po": "po_status", "status_shipment": "shipment_status"})
    df = df.sort_values("order_date", ascending=False, na_position="last")
    return df[[
        "po_id", "supplier_id", "supplier_name", "component_id", "qty_ordered",
        "order_date", "expected_delivery_date", "po_status", "shipment_id",
        "shipped_qty", "original_eta", "revised_eta", "delay_days",
        "shipment_status", "country",
    ]]


def production_lookup(tables, component_id):
    cid = sanitize_component_id(component_id)
    bom = tables["bom"]
    po = tables["production_orders"]
    prod = tables["products"]
    affected = bom[bom["component_id"] == cid]
    if affected.empty:
        return pd.DataFrame()
    merged = po.merge(affected[["parent_product_id", "qty_required_per_unit"]],
                      left_on="product_id", right_on="parent_product_id", how="inner")
    merged = merged.merge(prod[["product_id", "product_name"]], on="product_id", how="left")
    merged = merged[merged["status"] != "Completed"].copy()
    merged["component_qty_required"] = merged["qty_planned"] * merged["qty_required_per_unit"]
    merged = merged.sort_values("scheduled_start_date", ascending=True, na_position="last")
    return merged[[
        "production_order_id", "product_id", "product_name", "qty_planned",
        "scheduled_start_date", "scheduled_completion_date", "status",
        "qty_required_per_unit", "component_qty_required",
    ]]


def customer_impact_lookup(tables, component_id):
    cid = sanitize_component_id(component_id)
    bom = tables["bom"]
    co = tables["customer_orders"]
    sla = tables["customer_sla"]
    prod = tables["products"]
    affected_products = bom[bom["component_id"] == cid]["parent_product_id"].unique()
    if len(affected_products) == 0:
        return pd.DataFrame()
    df = co[co["product_id"].isin(affected_products) & (co["status"] != "Fulfilled")].copy()
    if df.empty:
        return df
    df = df.merge(sla, on="customer_id", how="left")
    df = df.merge(prod[["product_id", "product_name"]], on="product_id", how="left")
    df = df.sort_values(
        ["contractual_priority_rank", "requested_delivery_date"],
        ascending=[True, True], na_position="last",
    )
    return df[[
        "customer_order_id", "customer_id", "customer_name", "sla_tier",
        "contractual_priority_rank", "penalty_per_day_late", "product_id",
        "product_name", "qty_ordered", "order_date", "requested_delivery_date", "status",
    ]]


def logistics_lookup(tables):
    df = tables["transport_options"].copy()
    return df.sort_values(["lane", "eta_days"], ascending=[True, True])


# ----------------------------------------------------------------------
# Deterministic Recovery-Plan Simulator (mirrors Orchestrator v2 + Re-plan)
# ----------------------------------------------------------------------

def _select_transport(log_df, qty_to_move, approver_notes=""):
    if log_df.empty:
        return None, None
    notes_lower = (approver_notes or "").lower()
    pool = log_df.copy()

    # Respect approver feedback constraints (e.g. "avoid air freight", "no air", "cheaper")
    if any(k in notes_lower for k in ["avoid air", "no air", "without air"]):
        non_air = pool[~pool["lane"].str.contains("air", case=False, na=False)]
        if not non_air.empty:
            pool = non_air
    if "rail" in notes_lower:
        rail = pool[pool["lane"].str.contains("rail", case=False, na=False)]
        if not rail.empty:
            pool = rail

    needed = max(int(qty_to_move), 1)
    feasible = pool[pool["capacity_units"] >= needed]
    if feasible.empty:
        feasible = pool

    if any(k in notes_lower for k in ["cheap", "cost", "budget", "lower cost", "save"]):
        ranked = feasible.sort_values(["cost", "eta_days"], ascending=[True, True])
    else:
        ranked = feasible.sort_values(["eta_days", "cost"], ascending=[True, True])

    best = ranked.iloc[0]
    fallback = ranked.iloc[1] if len(ranked) > 1 else None
    return best, fallback


def build_recovery_plan(tables, component_id, disruption_text="", approver_notes=""):
    """Produce a six-part, risk-tagged recovery plan matching the Orchestrator v2 prompt."""
    cid = sanitize_component_id(component_id)
    inv = inventory_lookup(tables, cid)
    proc = procurement_lookup(tables, cid)
    ship = supplier_shipment_lookup(tables, cid)
    prod = production_lookup(tables, cid)
    cust = customer_impact_lookup(tables, cid)
    log = logistics_lookup(tables)

    total_atp = int(inv["available_to_promise"].sum()) if not inv.empty else 0
    total_required = int(prod["component_qty_required"].sum()) if not prod.empty else 0

    horizon_cutoff = (TODAY + pd.Timedelta(days=60)).strftime("%Y-%m-%d")
    window_60d_required = (
        int(prod[prod["scheduled_start_date"] <= horizon_cutoff]["component_qty_required"].sum())
        if not prod.empty else 0
    )

    shortfall = max(total_required - total_atp, 0)
    shortfall_60d = max(window_60d_required - total_atp, 0)

    best_alt = None
    if not proc.empty:
        approved = proc[proc["approved_status"].astype(str).str.lower() == "yes"]
        if not approved.empty:
            best_alt = approved.sort_values(["lead_time_days", "cost_premium_pct"]).iloc[0]

    # Size transport to cover shortfall or affected PO/60d buffer
    move_qty = shortfall if shortfall > 0 else min(500, max(total_required, 1))
    best_transport, fallback_transport = _select_transport(log, move_qty, approver_notes)
    at_risk_customers = cust.head(5) if not cust.empty else pd.DataFrame()

    risk_rows = [
        ("Low", f"Publish consolidated impact assessment for {cid} across inventory, production, and customer SLAs."),
    ]
    if total_atp > 0:
        risk_rows.append((
            "Medium",
            f"Allocate {min(total_atp, total_required):,} ATP units across warehouses to Platinum/Gold production & customer orders first; re-sequence past-due non-final orders as highest urgency.",
        ))
    if best_alt is not None and (shortfall > 0 or not ship.empty):
        order_qty = min(shortfall if shortfall > 0 else 330, int(best_alt["capacity_units_per_month"]))
        risk_rows.append((
            "High",
            f"Place contingency PO for {order_qty:,} units of {cid} with approved alternate {best_alt['supplier_name']} "
            f"({best_alt['lead_time_days']:.0f}-day lead time, +{best_alt['cost_premium_pct']:.1f}% cost premium).",
        ))
    if best_transport is not None:
        risk_rows.append((
            "High",
            f"Book {best_transport['transport_option_id']} ({best_transport['mode']} — {best_transport['lane']}, "
            f"{best_transport['eta_days']:.0f}-day ETA, INR {best_transport['cost']:,.0f}, {best_transport['capacity_units']:,.0f} cap).",
        ))

    plan = {
        "component_id": cid,
        "disruption_summary": disruption_text or f"Disruption affecting component {cid}.",
        "approver_notes": approver_notes,
        "inventory": inv,
        "total_atp": total_atp,
        "procurement": proc,
        "shipments": ship,
        "best_alt_supplier": best_alt,
        "production": prod,
        "total_required": total_required,
        "window_60d_required": window_60d_required,
        "shortfall": shortfall,
        "shortfall_60d": shortfall_60d,
        "customer_impact": cust,
        "at_risk_customers": at_risk_customers,
        "transport_options": log,
        "best_transport": best_transport,
        "fallback_transport": fallback_transport,
        "risk_rows": risk_rows,
    }
    plan["plan_markdown"] = format_recovery_plan_markdown(plan)
    return plan


def format_recovery_plan_markdown(plan):
    """Render the exact six-part recovery plan + PROPOSED ACTIONS FOR APPROVAL text."""
    cid = plan["component_id"]
    lines = []
    if plan.get("approver_notes"):
        lines.append(f"**REVISED PLAN — INCORPORATING APPROVER FEEDBACK:** `{plan['approver_notes']}`\n")

    lines.append("### 1. Disruption Summary")
    lines.append(f"- **Reported event:** {plan['disruption_summary']}")
    lines.append(f"- **Component:** `{cid}` | **Baseline date:** `{TODAY.date()}`")
    if not plan["shipments"].empty:
        delayed = plan["shipments"][plan["shipments"]["po_status"].isin(["Delayed", "Open"])]
        if not delayed.empty:
            top_po = delayed.iloc[0]
            lines.append(
                f"- **Latest active/delayed PO:** `{top_po['po_id']}` ({top_po['supplier_name']}, "
                f"{int(top_po['qty_ordered']):,} units, PO status: `{top_po['po_status']}`, "
                f"revised ETA: `{top_po['revised_eta']}`, delay: `{int(top_po['delay_days']) if pd.notna(top_po['delay_days']) else 0}` days)"
            )

    lines.append("\n### 2. Existing Inventory Coverage")
    lines.append(
        f"- **Total Available-to-Promise (ATP):** **{plan['total_atp']:,} units** across "
        f"{len(plan['inventory'])} warehouses (safety stock and reserved stock preserved)."
    )
    lines.append(
        f"- **Production Demand:** **{plan['total_required']:,} total open units** across {len(plan['production'])} non-completed orders "
        f"(**{plan['window_60d_required']:,} units** scheduled within the next 60 days through 2026-11-29)."
    )
    lines.append(f"- **Net Open Shortfall:** **{plan['shortfall']:,} units** (60-day window shortfall: **{plan['shortfall_60d']:,} units**).")

    lines.append("\n### 3. Shortfall Sourcing Plan")
    if plan["best_alt_supplier"] is not None:
        b = plan["best_alt_supplier"]
        lines.append(
            f"- **Recommended approved alternate:** **{b['supplier_name']}** (`{b['alt_supplier_id']}`) — "
            f"capacity **{int(b['capacity_units_per_month']):,}/mo**, lead time **{int(b['lead_time_days'])} days**, "
            f"cost premium **+{b['cost_premium_pct']:.1f}%**."
        )
    else:
        lines.append("- No approved alternative supplier on file for this component.")

    lines.append("\n### 4. Customer Commitments Protected vs. At Risk")
    cust = plan["customer_impact"]
    if cust.empty:
        lines.append("- No open/at-risk customer orders depend on this component.")
    else:
        lines.append(
            f"- **{len(cust)} non-fulfilled customer orders** totaling **{int(cust['qty_ordered'].sum()):,} finished-good units**."
        )
        for _, row in cust.head(5).iterrows():
            lines.append(
                f"  - `{row['customer_order_id']}` · **{row['customer_name']}** (`{row['sla_tier']}`, rank {int(row['contractual_priority_rank'])}) "
                f"— {int(row['qty_ordered'])} units, penalty INR {row['penalty_per_day_late']:,.2f}/day, req `{row['requested_delivery_date']}`"
            )

    lines.append("\n### 5. Recommended Transport Option")
    if plan["best_transport"] is not None:
        t = plan["best_transport"]
        lines.append(
            f"- **Primary:** `{t['transport_option_id']}` — **{t['mode']} ({t['lane']})**, "
            f"**{int(t['eta_days'])}-day ETA**, cost **INR {t['cost']:,.0f}**, capacity **{int(t['capacity_units']):,} units**."
        )
    if plan["fallback_transport"] is not None:
        fb = plan["fallback_transport"]
        lines.append(
            f"- **Fallback:** `{fb['transport_option_id']}` — **{fb['mode']} ({fb['lane']})**, "
            f"**{int(fb['eta_days'])}-day ETA**, cost **INR {fb['cost']:,.0f}**, capacity **{int(fb['capacity_units']):,} units**."
        )

    lines.append("\n### 6. Final Recommended Action Plan")
    lines.append("Protect highest-priority Platinum/Gold orders with existing ATP, trigger approved backup sourcing where short, and confirm transport prior to dispatch.")

    lines.append("\n### PROPOSED ACTIONS FOR APPROVAL")
    for level, desc in plan["risk_rows"]:
        lines.append(f"[RISK: {level}] {desc}")

    return "\n".join(lines)
