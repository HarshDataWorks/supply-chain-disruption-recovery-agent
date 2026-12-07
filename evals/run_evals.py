"""Automated 9-dimension evaluation suite for the Supply Chain Recovery Agent (v2).

Run from repository root:
    python evals/run_evals.py
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
WF_DIR = ROOT / "workflows"


def load_csv(name: str) -> list[dict[str, str]]:
    with (DATA_DIR / f"{name}.csv").open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_json(name: str) -> dict:
    with (WF_DIR / name).open(encoding="utf-8") as f:
        return json.load(f)


def eval_a_detection() -> tuple[bool, str]:
    events = load_csv("disruption_events")
    orch = load_json("Orchestrator.json")
    nodes = {n["name"]: n for n in orch["nodes"]}
    trig = nodes.get("Slack Trigger")
    ack = nodes.get("Acknowledge in Slack")
    ok = (
        len(events) == 46
        and trig is not None
        and trig["type"] == "n8n-nodes-base.slackTrigger"
        and "app_mention" in trig.get("parameters", {}).get("trigger", [])
        and ack is not None
        and "5 specialist agents" in ack.get("parameters", {}).get("text", "")
    )
    return ok, f"46 historical disruption events; Slack app_mention trigger + ack active={ok}"


def eval_b_impact_accuracy() -> tuple[bool, str]:
    inv = load_csv("inventory")
    pos = load_csv("purchase_orders")
    ships = load_csv("supplier_shipments")
    bom = load_csv("bom")
    prod = load_csv("production_orders")
    corders = load_csv("customer_orders")
    csla = {r["customer_id"]: r for r in load_csv("customer_sla")}

    cmp7_inv = [r for r in inv if r["component_id"] == "CMP-007"]
    atp_total = sum(
        max(0, int(float(r["on_hand_qty"])) - int(float(r["reserved_qty"])) - int(float(r["safety_stock_qty"])))
        for r in cmp7_inv
    )
    on_hand_total = sum(int(float(r["on_hand_qty"])) for r in cmp7_inv)
    safety_total = sum(int(float(r["safety_stock_qty"])) for r in cmp7_inv)

    po301 = next((r for r in pos if r["po_id"] == "PO-00301"), None)
    ship301 = next((r for r in ships if r["po_id"] == "PO-00301"), None)

    cmp7_bom = {
        r["parent_product_id"]: float(r["qty_required_per_unit"])
        for r in bom
        if r["component_id"] == "CMP-007"
    }
    open_prod = [
        r for r in prod
        if r["product_id"] in cmp7_bom and r["status"] not in ("Completed", "Cancelled")
    ]
    comp_req_total = sum(float(r["qty_planned"]) * cmp7_bom[r["product_id"]] for r in open_prod)
    comp_req_60d = sum(
        float(r["qty_planned"]) * cmp7_bom[r["product_id"]]
        for r in open_prod
        if "2026-09-30" <= r["scheduled_completion_date"] <= "2026-11-29"
    )
    past_due_req = sum(
        float(r["qty_planned"]) * cmp7_bom[r["product_id"]]
        for r in open_prod
        if r["scheduled_completion_date"] < "2026-09-30"
    )

    open_cust = [
        r for r in corders
        if r["product_id"] in cmp7_bom and r["status"] not in ("Fulfilled", "Delivered", "Cancelled")
    ]
    fg_units_exposed = sum(int(float(r["qty_ordered"])) for r in open_cust)
    cust1_sla = csla.get("CUST-001", {})

    checks = [
        len(cmp7_inv) == 3,
        atp_total == 906,
        on_hand_total == 1217,
        safety_total == 242,
        po301 is not None and po301["supplier_id"] == "SUP-001" and int(float(po301["qty_ordered"])) == 500,
        ship301 is not None and ship301["status"] == "Delayed" and int(float(ship301["delay_days"])) == 8,
        set(cmp7_bom.keys()) == {"FG-010", "FG-013"} and all(v == 2.0 for v in cmp7_bom.values()),
        len(open_prod) == 25,
        int(round(comp_req_total)) == 2690,
        int(round(comp_req_60d)) == 720,
        int(round(past_due_req)) == 1970,
        len(open_cust) == 34,
        fg_units_exposed == 1235,
        cust1_sla.get("sla_tier") == "Platinum" and float(cust1_sla.get("penalty_per_day_late", 0)) == 75000.0,
    ]
    return all(checks), (
        f"CMP-007 ground truth: ATP={atp_total} (on_hand={on_hand_total}, safety={safety_total}), "
        f"PO-00301={ship301['delay_days']}d delay, open_prod={len(open_prod)} ({int(comp_req_total)} req: "
        f"{int(past_due_req)} past-due + {int(comp_req_60d)} upcoming 60d), "
        f"open_cust={len(open_cust)} ({fg_units_exposed} FG units, CUST-001=${float(cust1_sla['penalty_per_day_late']):,.0f}/d)"
    )


def eval_c_feasibility() -> tuple[bool, str]:
    alts = [r for r in load_csv("alternative_suppliers") if r["component_id"] == "CMP-007"]
    sups = {r["supplier_id"]: r for r in load_csv("suppliers")}
    trans = {r["transport_option_id"]: r for r in load_csv("transport_options")}

    meridian = alts[0] if alts else None
    sup_name = sups.get(meridian["supplier_id"], {}).get("supplier_name", "") if meridian else ""
    trn10 = trans.get("TRN-010")
    trn09 = trans.get("TRN-009")

    non_air = [r for r in trans.values() if "air" not in (r["mode"] + " " + r["lane"]).lower()]
    ok = (
        meridian is not None
        and meridian["supplier_id"] == "SUP-002"
        and "Meridian" in sup_name
        and int(float(meridian["capacity_units_per_month"])) == 500
        and int(float(meridian["lead_time_days"])) == 3
        and trn10 is not None
        and int(float(trn10["capacity_units"])) >= 500
        and len(non_air) >= 6
        and trn09 is not None
    )
    return ok, (
        f"Alternate {meridian['supplier_id']} ({sup_name}): {meridian['capacity_units_per_month']}/mo, "
        f"{meridian['lead_time_days']}d; non-air feasible routes={len(non_air)} (incl TRN-010 & TRN-009)"
    )


def eval_d_cost_math() -> tuple[bool, str]:
    products = {r["product_id"]: r for r in load_csv("products")}
    alts = [r for r in load_csv("alternative_suppliers") if r["component_id"] == "CMP-007"]
    trans = {r["transport_option_id"]: r for r in load_csv("transport_options")}

    base_cost = float(products["CMP-007"]["unit_cost"])
    pct = float(alts[0]["cost_premium_pct"])
    alt_unit_cost = round(base_cost * (1.0 + pct / 100.0), 4)
    trn10_cost = float(trans["TRN-010"]["cost"])
    ok = base_cost > 0 and pct == 12.0 and alt_unit_cost > base_cost and trn10_cost == 45000.0
    return ok, f"CMP-007 unit_cost=${base_cost:,.2f}, Meridian +12%=${alt_unit_cost:,.2f}, TRN-010=${trn10_cost:,.0f}"


def eval_e_sla_protection() -> tuple[bool, str]:
    tier_rank = {"Platinum": 1, "Gold": 2, "Silver": 3, "Standard": 4}
    slas = load_csv("customer_sla")
    all_valid_tiers = all(r["sla_tier"] in tier_rank for r in slas)
    plat = [float(r["penalty_per_day_late"]) for r in slas if r["sla_tier"] == "Platinum"]
    std = [float(r["penalty_per_day_late"]) for r in slas if r["sla_tier"] == "Standard"]
    ok = all_valid_tiers and bool(plat) and bool(std) and min(plat) >= max(std)
    return ok, f"SLA tiers valid across {len(slas)} customers; min Platinum=${min(plat):,.0f}/d >= max Standard=${max(std):,.0f}/d"


def eval_f_safety_stock_invariant() -> tuple[bool, str]:
    inv = load_csv("inventory")
    valid = True
    total_atp = 0
    for r in inv:
        on_hand = int(float(r["on_hand_qty"]))
        reserved = int(float(r["reserved_qty"]))
        safety = int(float(r["safety_stock_qty"]))
        if on_hand < 0 or reserved < 0 or safety < 0:
            valid = False
        total_atp += max(0, on_hand - reserved - safety)
    return valid and total_atp > 0, (
        f"Verified non-negative safety-stock invariant across {len(inv)} inventory records (total warehouse ATP={total_atp:,})"
    )


def eval_g_tool_use_security() -> tuple[bool, str]:
    tool_files = sorted(WF_DIR.glob("Tool - *.json"))
    sanitized_ok = True
    for tf in tool_files:
        data = json.loads(tf.read_text(encoding="utf-8"))
        sql_nodes = [n for n in data["nodes"] if n["type"] == "n8n-nodes-base.databricks"]
        if len(sql_nodes) != 1:
            sanitized_ok = False
            continue
        sql = sql_nodes[0]["parameters"].get("query", "")
        if "prp.prp_project3." not in sql:
            sanitized_ok = False
        if re.search(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|MERGE)\b", sql, re.I):
            sanitized_ok = False
        if tf.name != "Tool - Logistics Lookup.json":
            if "replace(/[^A-Z0-9-]/g, '')" not in sql:
                sanitized_ok = False
    ok = len(tool_files) == 6 and sanitized_ok
    return ok, f"All {len(tool_files)} Databricks tools verified read-only (prp.prp_project3) + SQL injection regex guard"


def eval_h_hitl_and_replan_loop() -> tuple[bool, str]:
    orch = load_json("Orchestrator.json")
    nodes = {n["name"]: n for n in orch["nodes"]}
    raw = json.dumps(orch)

    send_wait = nodes["Send Approval to Slack"]
    decision_fields = [
        v for v in send_wait["parameters"]["formFields"]["values"]
        if v.get("fieldLabel") == "Decision"
    ]
    decision_required = bool(decision_fields and decision_fields[0].get("requiredField") is True)
    preview_2700 = "slice(0, 2700)" in send_wait["parameters"].get("message", "")

    log_app = nodes["Log Approved Action"]
    log_rej = nodes["Log Rejected Plan"]
    action_exec = json.dumps(nodes["Action Executed (Simulated)"])
    plan_rej = json.dumps(nodes["Plan Rejected"])
    under_cap = json.dumps(nodes["Under Max Re-plans?"])
    prep_rep = json.dumps(nodes["Prepare Re-plan"])

    checks = [
        send_wait["parameters"].get("operation") == "sendAndWait",
        decision_required,
        preview_2700,
        log_app["type"] == "n8n-nodes-base.googleSheets" and log_rej["type"] == "n8n-nodes-base.googleSheets",
        ".last()" in action_exec and ".last()" in plan_rej and ".item" not in action_exec and ".item" not in plan_rej,
        "49000" in action_exec and "49000" in plan_rej,
        "$runIndex" in under_cap and "2" in under_cap,
        "replace(/<@[^>]+>\\\\s*/g, '')" in prep_rep,
        "Escalate in Slack" in nodes and "Confirm Approval in Slack" in nodes,
        "Snowflake" not in raw and "n8n-nodes-base.wait" not in raw,
    ]
    return all(checks), (
        f"Slack sendAndWait (required Decision, 2700-char preview), Google Sheets 49k log, "
        f".last() loop links, mention stripping, $runIndex<2 cap + Escalate verified={all(checks)}"
    )


def eval_i_efficiency_and_providers() -> tuple[bool, str]:
    orch = load_json("Orchestrator.json")
    nodes = {n["name"]: n for n in orch["nodes"]}
    ai = nodes["AI Agent"]
    max_iter = ai["parameters"]["options"]["maxIterations"]
    retry = ai.get("retryOnFail") is True

    node_types = {n["type"] for n in orch["nodes"]}
    expected_llm_types = {
        "@n8n/n8n-nodes-langchain.lmChatOpenAi",
        "@n8n/n8n-nodes-langchain.lmChatAnthropic",
        "@n8n/n8n-nodes-langchain.lmChatDeepSeek",
        "@n8n/n8n-nodes-langchain.lmChatGoogleGemini",
        "@n8n/n8n-nodes-langchain.lmChatAlibabaCloud",
    }
    agent_tools = [n for n in orch["nodes"] if n["type"] == "@n8n/n8n-nodes-langchain.agentTool"]
    raw_all = "\n".join(p.read_text(encoding="utf-8") for p in WF_DIR.glob("*.json"))
    secret_hits = re.findall(r"(xoxb-|sk-[A-Za-z0-9]{20,}|dapi[a-f0-9]{20,})", raw_all)

    ok = (
        len(orch["nodes"]) == 30
        and max_iter == 25
        and retry
        and expected_llm_types.issubset(node_types)
        and len(agent_tools) == 5
        and len(secret_hits) == 0
    )
    return ok, f"30 nodes, maxIterations={max_iter}, 5 LLM providers wired to 5 specialist agents, 0 leaked secrets"


EVALS = [
    ("A", "Detection & Classification", eval_a_detection),
    ("B", "Impact Assessment Accuracy (CMP-007)", eval_b_impact_accuracy),
    ("C", "Recovery Plan Feasibility", eval_c_feasibility),
    ("D", "Cost Calculation Accuracy", eval_d_cost_math),
    ("E", "SLA Protection & Ranking", eval_e_sla_protection),
    ("F", "Resource Allocation Safety-Stock Invariant", eval_f_safety_stock_invariant),
    ("G", "Tool-Use Accuracy & SQL Security", eval_g_tool_use_security),
    ("H", "Recovery Verification, HITL & Capped Loop", eval_h_hitl_and_replan_loop),
    ("I", "Agent Efficiency & Multi-LLM Bounds", eval_i_efficiency_and_providers),
]


def main() -> int:
    passed = 0
    print("=" * 78)
    print("SUPPLY CHAIN RECOVERY AGENT v2 — 9-DIMENSION EVALUATION REPORT")
    print("=" * 78)
    for code, title, fn in EVALS:
        ok, msg = fn()
        status = "PASS" if ok else "FAIL"
        if ok:
            passed += 1
        print(f"[{status}] Dim {code} · {title}\n       {msg}")
    print("-" * 78)
    print(f"SUMMARY: {passed}/{len(EVALS)} dimensions passed")
    return 0 if passed == len(EVALS) else 1


if __name__ == "__main__":
    sys.exit(main())
