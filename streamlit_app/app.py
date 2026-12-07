import time
from datetime import datetime

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from data_utils import (
    load_all,
    load_workflow_prompts,
    build_recovery_plan,
    TODAY,
)

st.set_page_config(
    page_title="Agentic AI — Supply Chain Disruption Response & Recovery",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ----------------------------------------------------------------------
# Global style
# ----------------------------------------------------------------------
st.markdown("""
<style>
    .block-container {padding-top: 1.6rem;}
    .metric-card {
        background: linear-gradient(135deg, #10172a 0%, #1b2742 100%);
        border: 1px solid #2a3758;
        border-radius: 12px;
        padding: 1rem 1.2rem;
    }
    .agent-card {
        border-radius: 14px;
        padding: 1rem 1.1rem;
        border: 1px solid rgba(255,255,255,0.08);
        background: rgba(255,255,255,0.03);
        height: 100%;
    }
    .risk-low {color:#22c55e; font-weight:600;}
    .risk-medium {color:#f59e0b; font-weight:600;}
    .risk-high {color:#ef4444; font-weight:600;}
    .pill {
        display:inline-block; padding:2px 10px; border-radius:999px;
        font-size:0.78rem; font-weight:600; margin-right:6px;
    }
    .pill-done {background:rgba(34,197,94,.15); color:#22c55e;}
    .pill-wip {background:rgba(245,158,11,.15); color:#f59e0b;}
    .pill-planned {background:rgba(99,102,241,.15); color:#818cf8;}
    footer {visibility:hidden;}
</style>
""", unsafe_allow_html=True)

tables = load_all()
REAL_PROMPTS = load_workflow_prompts()

if "action_log" not in st.session_state:
    st.session_state.action_log = pd.DataFrame(columns=[
        "log_id", "disruption_summary", "approved_plan", "decision", "approved_at", "notes",
    ])
if "last_plan" not in st.session_state:
    st.session_state.last_plan = None
if "plan_round" not in st.session_state:
    st.session_state.plan_round = 0
if "sim_exec_id" not in st.session_state:
    st.session_state.sim_exec_id = None
if "escalated" not in st.session_state:
    st.session_state.escalated = False

AGENTS = [
    dict(
        name="Orchestrator",
        model="OpenAI gpt-5-mini",
        role="Stateless ReAct manager (max 25 iterations) that delegates to 5 specialists, builds a 6-part recovery plan, and routes human approval via Slack.",
        tools=["Inventory Agent", "Procurement Agent", "Production Agent", "Customer Impact Agent", "Logistics Agent"],
    ),
    dict(
        name="Inventory Agent",
        model="Anthropic Claude Haiku 4.5",
        role="Reports on-hand, safety stock, reserved, and available-to-promise (ATP) per warehouse across Pune, Chennai, and Bhiwandi DCs.",
        tools=["Tool - Inventory Lookup (Databricks SQL)"],
    ),
    dict(
        name="Procurement Agent",
        model="DeepSeek · deepseek-v4-flash-0731",
        role="Checks PO/shipment status first, then approved backup suppliers by capacity, cost premium %, and lead time. Enforces strict CMP-### format.",
        tools=["Tool - Supplier Shipment Lookup", "Tool - Procurement Lookup"],
    ),
    dict(
        name="Production Agent",
        model="Google Gemini 3.1 Flash Lite",
        role="Explodes the BOM to find every non-completed production order needing the component, flagging past-due orders and recomputing totals fresh.",
        tools=["Tool - Production Lookup (Databricks SQL)"],
    ),
    dict(
        name="Customer Impact Agent",
        model="Alibaba Qwen 3.7 Flash",
        role="Ranks non-fulfilled customer orders by contractual SLA priority and daily penalty exposure. Enforces strict CMP-### format.",
        tools=["Tool - Customer Impact Lookup (Databricks SQL)"],
    ),
    dict(
        name="Logistics Agent",
        model="Anthropic Claude Haiku 4.5",
        role="Evaluates all 10 transport options on cost, ETA, and capacity vs. required quantity while refusing to invent tracking/customs data.",
        tools=["Tool - Logistics Lookup (Databricks SQL)"],
    ),
]

# ----------------------------------------------------------------------
# Sidebar navigation
# ----------------------------------------------------------------------
st.sidebar.markdown("## 🛡️ Supply Chain Recovery")
st.sidebar.caption("Agentic AI v2 — Slack · Databricks · Sheets")
page = st.sidebar.radio(
    "Navigate",
    [
        "🏠 Executive Overview",
        "🧠 Agent Network",
        "📊 Data Explorer",
        "🚨 Disruption Console",
        "✅ Approval & Audit Trail",
        "📁 Sample Runs (EXEC-44 & #326)",
        "ℹ️ About & Deployment",
    ],
    label_visibility="collapsed",
)

st.sidebar.markdown("---")
st.sidebar.info(
    "**Live Workflow Trigger:** Mention `@bot` in Slack `#supply-chain-alerts`. "
    "Use the **Disruption Console** below to simulate the exact Databricks SQL + capped re-plan pipeline offline."
)
st.sidebar.caption(f"Dataset baseline date: **{TODAY.date()}**")
st.sidebar.caption("Databricks namespace: `prp.prp_project3`")
st.sidebar.caption("Audit log: Google Sheets (`action_log`)")
st.sidebar.caption("Author: Harsh Kumar Sharma")


def risk_class(level):
    return {"Low": "risk-low", "Medium": "risk-medium", "High": "risk-high"}.get(level, "")


# =======================================================================
# PAGE: Executive Overview
# =======================================================================
if page == "🏠 Executive Overview":
    st.title("Agentic AI for Supply Chain Disruption Response & Recovery")
    st.caption(
        "A 3-layer hierarchical multi-agent system (n8n + Slack HITL + Databricks SQL + Google Sheets + 5 LLM Providers) "
        "that converts a Slack alert into a human-governed, auditable recovery plan."
    )

    c1, c2, c3, c4, c5 = st.columns(5)
    n_suppliers = tables["suppliers"][tables["suppliers"]["approved_status"].astype(str).str.lower() == "yes"].shape[0]
    n_components = tables["products"][tables["products"]["product_type"] == "Component"].shape[0]
    n_fg = tables["products"][tables["products"]["product_type"] != "Component"].shape[0]
    n_customers = tables["customer_sla"].shape[0]
    total_rows = sum(df.shape[0] for df in tables.values())

    for col, label, value, help_ in zip(
        [c1, c2, c3, c4, c5],
        ["Approved Suppliers", "Components Tracked", "Finished Goods", "Customers (SLA)", "Total Dataset Rows"],
        [n_suppliers, n_components, n_fg, n_customers, total_rows],
        ["suppliers.csv (approved=Yes)", "products.csv (Component)", "products.csv (Finished Good)", "customer_sla.csv", "across 12 Databricks tables"],
    ):
        with col:
            st.markdown('<div class="metric-card">', unsafe_allow_html=True)
            st.metric(label, f"{value:,}")
            st.caption(help_)
            st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("")
    left, right = st.columns([1.3, 1])

    with left:
        st.subheader("Open Risk: Purchase Orders")
        po = tables["purchase_orders"].copy()
        po_counts = po["status"].value_counts().reset_index()
        po_counts.columns = ["Status", "Count"]
        fig = px.bar(
            po_counts, x="Status", y="Count", color="Status",
            color_discrete_map={"Received": "#22c55e", "Open": "#3b82f6", "Delayed": "#ef4444"},
            text="Count",
        )
        fig.update_layout(showlegend=False, height=320, margin=dict(t=10, b=0, l=0, r=0))
        st.plotly_chart(fig, use_container_width=True)

        st.subheader("Disruption Events by Type")
        de = tables["disruption_events"].copy()
        type_counts = de["event_type"].value_counts().reset_index()
        type_counts.columns = ["Event Type", "Count"]
        fig2 = px.pie(type_counts, names="Event Type", values="Count", hole=0.45)
        fig2.update_layout(height=340, margin=dict(t=10, b=0, l=0, r=0))
        st.plotly_chart(fig2, use_container_width=True)

    with right:
        st.subheader("Customer Orders — Status Mix")
        co = tables["customer_orders"].copy()
        status_counts = co["status"].value_counts().reset_index()
        status_counts.columns = ["Status", "Count"]
        fig3 = px.pie(
            status_counts, names="Status", values="Count", hole=0.5,
            color="Status",
            color_discrete_map={
                "Fulfilled": "#22c55e",
                "Open": "#3b82f6",
                "At Risk": "#ef4444",
                "Delayed": "#f59e0b",
            },
        )
        fig3.update_layout(height=320, margin=dict(t=10, b=0, l=0, r=0))
        st.plotly_chart(fig3, use_container_width=True)

        st.subheader("Active / Flagship Disruptions")
        active = de[de["status"].isin(["Active", "Re-planned"])]
        st.dataframe(
            active[["event_id", "event_type", "component_id", "affected_qty", "delay_days", "event_date", "status"]]
            .sort_values("event_date", ascending=False),
            use_container_width=True, height=260, hide_index=True,
        )

    st.markdown("---")
    st.subheader("End-to-end Orchestrator v2 workflow (30 nodes)")
    steps = st.columns(6)
    flow = [
        ("💬", "Slack Trigger", "@bot mention in #supply-chain-alerts + instant Ack"),
        ("🧭", "Orchestrator", "OpenAI gpt-5-mini coordinates 5 specialists (<=25 steps)"),
        ("🛰️", "5 Specialists", "Read-only Databricks SQL (`prp.prp_project3`) lookups"),
        ("📋", "Slack HITL", "2,700-char preview + Approve/Reject custom form"),
        ("🔁", "Capped Re-plan", "Max 2 re-plans (3 plans total), then Slack escalation"),
        ("📊", "Google Sheets", "Up to 49,000 chars logged to `action_log` + Slack confirm"),
    ]
    for col, (icon, title, desc) in zip(steps, flow):
        with col:
            st.markdown(
                f"<div class='agent-card'><div style='font-size:1.6rem'>{icon}</div>"
                f"<b>{title}</b><div style='font-size:0.82rem;opacity:0.8;margin-top:4px'>{desc}</div></div>",
                unsafe_allow_html=True,
            )

# =======================================================================
# PAGE: Agent Network
# =======================================================================
elif page == "🧠 Agent Network":
    st.title("Agent Network & 3-Layer Architecture")
    st.caption(
        "Layer 1: Orchestrator workflow (30 nodes) | Layer 2: 6 parameterized Databricks SQL sub-workflows | "
        "Layer 3: Databricks Serverless Starter Warehouse (`prp.prp_project3`) + Google Sheets `action_log`."
    )

    fig = go.Figure()
    node_x = {
        "Orchestrator": 0,
        "Inventory Agent": -2,
        "Procurement Agent": -1.1,
        "Production Agent": 1.1,
        "Customer Impact Agent": 2,
        "Logistics Agent": 0,
    }
    node_y = {
        "Orchestrator": 1,
        "Inventory Agent": 0,
        "Procurement Agent": 0,
        "Production Agent": 0,
        "Customer Impact Agent": 0,
        "Logistics Agent": -1,
    }
    for name in list(node_x.keys())[1:]:
        fig.add_trace(go.Scatter(
            x=[node_x["Orchestrator"], node_x[name]],
            y=[node_y["Orchestrator"], node_y[name]],
            mode="lines",
            line=dict(color="rgba(130,150,200,0.5)", width=2),
            showlegend=False,
            hoverinfo="skip",
        ))
    colors = {
        "Orchestrator": "#6366f1",
        "Inventory Agent": "#22c55e",
        "Procurement Agent": "#f59e0b",
        "Production Agent": "#06b6d4",
        "Customer Impact Agent": "#ec4899",
        "Logistics Agent": "#a855f7",
    }
    for name, x in node_x.items():
        fig.add_trace(go.Scatter(
            x=[x], y=[node_y[name]], mode="markers+text", text=[name], textposition="bottom center",
            marker=dict(size=38, color=colors[name], line=dict(width=2, color="white")),
            showlegend=False, hovertext=name, hoverinfo="text",
        ))
    fig.update_layout(
        height=400, margin=dict(t=10, b=10, l=10, r=10),
        xaxis=dict(visible=False), yaxis=dict(visible=False),
        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
    )
    st.plotly_chart(fig, use_container_width=True)

    st.markdown("### Specialist Roster (5 LLM Providers)")
    cols = st.columns(3)
    for i, agent in enumerate(AGENTS):
        with cols[i % 3]:
            st.markdown(f"""<div class="agent-card">
                <h4 style="margin-bottom:2px">{agent['name']}</h4>
                <span class="pill pill-done">{agent['model']}</span>
                <p style="font-size:0.88rem; margin-top:8px; opacity:0.9">{agent['role']}</p>
                <p style="font-size:0.78rem; opacity:0.65">🔧 {', '.join(agent['tools'])}</p>
            </div>""", unsafe_allow_html=True)
            st.markdown("<br>", unsafe_allow_html=True)

    st.markdown("---")
    st.subheader("Human-in-the-Loop Slack Approval & Capped Re-Plan Flow")
    st.markdown("""
1. **Slack Trigger → Acknowledge:** `@bot` mention in `#supply-chain-alerts` triggers an immediate acknowledgement.
2. **Send Approval to Slack (`sendAndWait`):** Posts a `2,700`-char summary + **Respond** button opening the `Approve Recovery Plan` form (full plan in `responseFormDescription`, `Decision`: Approve/Reject, `Notes`: textarea).
3. **Approve (`decision === "approve"`):** `Action Executed (Simulated)` → `Log Approved Action` appends up to `49,000` chars to Google Sheets (`EXEC-<id>`) → `Confirm Approval in Slack`.
4. **Reject (`false` branch):** `Plan Rejected` → `Log Rejected Plan` appends `EXEC-<id>-R<runIndex>` to Google Sheets → `Under Max Re-plans?` checks `$runIndex < 2`.
   - **`true` (Rejections #1 & #2, `$runIndex = 0, 1`):** `Prepare Re-plan` feeds original disruption + rejected plan + approver notes back to `AI Agent` (up to 3 total plans: v1 + 2 revisions).
   - **`false` (Rejection #3, `$runIndex = 2`):** `Escalate in Slack` halts automated re-planning and alerts `#supply-chain-alerts`.
    """)
    st.info(
        "Risk definitions — **Low**: report/info only. **Medium**: reallocating inventory or rescheduling production. "
        "**High**: placing a PO, selecting a new supplier, or booking/expediting a shipment."
    )

    with st.expander("🔍 View exact system prompts (loaded from `workflows/Orchestrator.json`)"):
        tab_names = [a["name"] for a in AGENTS]
        tabs = st.tabs(tab_names)
        for t, name in zip(tabs, tab_names):
            with t:
                st.code(REAL_PROMPTS.get(name, ""), language="text")

# =======================================================================
# PAGE: Data Explorer
# =======================================================================
elif page == "📊 Data Explorer":
    st.title("Data Explorer")
    st.caption("Direct view into the 12 source tables queried by the Databricks SQL tools (`prp.prp_project3`).")

    table_name = st.selectbox("Choose a table", list(tables.keys()), format_func=lambda x: x.replace("_", " ").title())
    df = tables[table_name]

    c1, c2, c3 = st.columns(3)
    c1.metric("Rows", f"{df.shape[0]:,}")
    c2.metric("Columns", df.shape[1])
    c3.metric("Namespace", f"prp.prp_project3.{table_name}")

    search = st.text_input("🔎 Filter rows (matches any column, case-insensitive)")
    view = df
    if search:
        mask = df.apply(lambda row: row.astype(str).str.contains(search, case=False, na=False).any(), axis=1)
        view = df[mask]

    st.dataframe(view, use_container_width=True, height=460, hide_index=True)
    st.download_button("⬇️ Download filtered CSV", view.to_csv(index=False), file_name=f"{table_name}_filtered.csv")

    if table_name == "inventory":
        st.markdown("### Available-to-Promise by SKU")
        inv = df.copy()
        inv["atp"] = inv["on_hand_qty"] - inv["safety_stock_qty"] - inv["reserved_qty"]
        agg = inv.groupby("component_id")["atp"].sum().reset_index().sort_values("atp").head(20)
        fig = px.bar(
            agg, x="component_id", y="atp", color="atp",
            color_continuous_scale="RdYlGn", title="20 lowest Available-to-Promise SKUs",
        )
        st.plotly_chart(fig, use_container_width=True)
    elif table_name == "suppliers":
        st.markdown("### Supplier Reliability Distribution")
        fig = px.histogram(df, x="reliability_score", nbins=20, title="Reliability score distribution")
        st.plotly_chart(fig, use_container_width=True)

# =======================================================================
# PAGE: Disruption Console
# =======================================================================
elif page == "🚨 Disruption Console":
    st.title("Disruption Console (Databricks SQL Logic Simulator)")
    st.caption(
        "Simulate the Orchestrator + 5 Specialists against the exact 12 CSVs backing `prp.prp_project3` "
        "(mirrors the 6 Databricks SQL queries and sanitizes `component_id` identically)."
    )

    examples = {
        "Flagship: Suntech delayed PO-00301 for CMP-007 (500 units) by 8 days": (
            "Suntech delayed PO-00301 (500 units of CMP-007) by 8 days. Investigate impact and propose a recovery plan.",
            "CMP-007",
        ),
        "Warehouse fire: 200 units of CMP-012 destroyed at Chennai DC": (
            "A warehouse fire destroyed 200 units of CMP-012 at the Chennai DC. Assess downstream impact and recommend sourcing + transport.",
            "CMP-012",
        ),
        "Custom component_id lookup": ("", ""),
    }
    choice = st.selectbox("Example disruptions", list(examples.keys()))
    default_text, default_cmp = examples[choice]
    disruption_text = st.text_area(
        "Disruption description (as posted via `@bot` in Slack `#supply-chain-alerts`)",
        value=default_text, height=90,
        placeholder="e.g. Suntech delayed CMP-007 by 14 days affecting 500 units.",
    )
    component_id = st.text_input("Component ID (`CMP-###` enforced by Procurement & Customer Impact)", value=default_cmp)

    run = st.button("🚀 Run Multi-Agent Recovery Analysis", type="primary", use_container_width=True)

    if run:
        if not component_id.strip():
            st.warning("Enter an exact component_id (e.g. `CMP-007`). Procurement and Customer Impact agents refuse to query without `CMP-###`.")
        else:
            with st.spinner("Running Inventory, Procurement, Production, Customer Impact & Logistics lookups..."):
                time.sleep(0.4)
                plan = build_recovery_plan(tables, component_id, disruption_text)
                st.session_state.last_plan = plan
                st.session_state.plan_round = 0
                st.session_state.sim_exec_id = str(int(time.time()))[-4:]
                st.session_state.escalated = False

    plan = st.session_state.last_plan
    if plan:
        st.markdown("---")
        round_label = f"v{st.session_state.plan_round + 1}"
        st.success(f"Recovery plan **{round_label}** assembled for `{plan['component_id']}` (Execution `EXEC-{st.session_state.sim_exec_id}`)")

        t1, t2, t3, t4, t5, t6 = st.tabs([
            "1️⃣ Summary", "2️⃣ Inventory Coverage", "3️⃣ Sourcing Plan",
            "4️⃣ Customer Risk", "5️⃣ Transport", "6️⃣ Actions & Slack Form",
        ])
        with t1:
            st.write(f"**Disruption:** {plan['disruption_summary']}")
            st.write(f"**Component affected:** `{plan['component_id']}`")
            st.write(f"**Total open production requirement:** {plan['total_required']:,} units ({plan['window_60d_required']:,} in next 60 days)")
            st.write(f"**Total available-to-promise (ATP):** {plan['total_atp']:,} units")
            st.write(
                f"**Net open shortfall:** {plan['shortfall']:,} units"
                if plan["shortfall"] > 0
                else "**No shortfall** — existing ATP fully covers open demand."
            )

        with t2:
            if plan["inventory"].empty:
                st.warning("No inventory rows found for this component_id.")
            else:
                st.dataframe(plan["inventory"], use_container_width=True, hide_index=True)
                fig = px.bar(
                    plan["inventory"], x="warehouse_location", y="available_to_promise",
                    color="available_to_promise", color_continuous_scale="RdYlGn", title="ATP by warehouse",
                )
                st.plotly_chart(fig, use_container_width=True)

        with t3:
            st.markdown("**Purchase orders & supplier shipments (`purchase_orders LEFT JOIN supplier_shipments`)**")
            if plan["shipments"].empty:
                st.caption("No purchase order / shipment records for this component_id.")
            else:
                st.dataframe(plan["shipments"], use_container_width=True, hide_index=True)
            st.markdown("**Alternative suppliers (`alternative_suppliers JOIN suppliers`)**")
            if plan["procurement"].empty:
                st.caption("No alternative suppliers on file for this component_id.")
            else:
                st.dataframe(
                    plan["procurement"].sort_values(["approved_status", "lead_time_days", "cost_premium_pct"], ascending=[False, True, True]),
                    use_container_width=True, hide_index=True,
                )
                if plan["best_alt_supplier"] is not None:
                    b = plan["best_alt_supplier"]
                    st.info(
                        f"✅ Recommended approved alternate: **{b['supplier_name']}** — {b['capacity_units_per_month']:.0f} units/month, "
                        f"+{b['cost_premium_pct']:.1f}% cost premium, {b['lead_time_days']:.0f}-day lead time."
                    )

        with t4:
            if plan["customer_impact"].empty:
                st.caption("No non-fulfilled customer orders depend on this component.")
            else:
                st.dataframe(
                    plan["customer_impact"][[
                        "customer_order_id", "customer_name", "sla_tier", "contractual_priority_rank",
                        "penalty_per_day_late", "product_name", "qty_ordered", "requested_delivery_date", "status",
                    ]],
                    use_container_width=True, hide_index=True,
                )
                top = plan["at_risk_customers"]
                if not top.empty:
                    st.warning("🔺 Highest-priority customers to protect first: " + ", ".join(top["customer_name"].dropna().unique()[:5]))

        with t5:
            st.dataframe(plan["transport_options"], use_container_width=True, hide_index=True)
            if plan["best_transport"] is not None:
                b = plan["best_transport"]
                st.info(
                    f"✅ Primary transport: **{b['transport_option_id']} — {b['mode']} ({b['lane']})** · "
                    f"INR {b['cost']:,.0f} · {b['eta_days']:.0f}-day ETA · {b['capacity_units']:,.0f} cap"
                )

        with t6:
            st.markdown("#### PROPOSED ACTIONS FOR APPROVAL")
            for level, desc in plan["risk_rows"]:
                st.markdown(f"<span class='{risk_class(level)}'>[RISK: {level}]</span> {desc}", unsafe_allow_html=True)
            with st.expander("📄 View full Slack `Approve Recovery Plan` form payload"):
                st.markdown(plan["plan_markdown"])
            st.caption("Go to **✅ Approval & Audit Trail** to Approve, Reject (with feedback re-plan), or trigger Slack Escalation.")
    else:
        st.info("Run an analysis above to inspect the six-part recovery plan.")

# =======================================================================
# PAGE: Approval & Audit Trail
# =======================================================================
elif page == "✅ Approval & Audit Trail":
    st.title("Slack Approval & Google Sheets Audit Trail")
    st.caption(
        "Mirrors `Send Approval to Slack` (`Approve Recovery Plan`), `Under Max Re-plans?` (`$runIndex < 2`), "
        "`Prepare Re-plan`, and Google Sheets `Supply Chain Action Log` (`action_log`, up to 49,000 chars)."
    )

    plan = st.session_state.last_plan
    if st.session_state.escalated:
        st.error(
            f"⚠️ **Escalation Required:** Recovery plan was rejected 3 times (`EXEC-{st.session_state.sim_exec_id}-R0`, `-R1`, `-R2`). "
            "Automated re-planning stopped — matching `Escalate in Slack`. Run a new analysis in the Disruption Console to reset."
        )
    elif not plan:
        st.info("No pending recovery plan. Go to **🚨 Disruption Console** and run an analysis first.")
    else:
        round_num = st.session_state.plan_round
        st.subheader(f"Pending Decision — `{plan['component_id']}` (Plan v{round_num + 1} · Rejection round `$runIndex = {round_num}`)")
        for level, desc in plan["risk_rows"]:
            st.markdown(f"<span class='{risk_class(level)}'>[RISK: {level}]</span> {desc}", unsafe_allow_html=True)

        with st.form("approval_form"):
            decision = st.selectbox("Decision (required)", ["Approve", "Reject"])
            notes = st.text_area("Notes", placeholder="e.g. avoid air freight")
            submitted = st.form_submit_button("Submit Decision", type="primary")

        if submitted:
            exec_id = st.session_state.sim_exec_id or str(int(time.time()))[-4:]
            is_approve = decision.strip().lower() == "approve"
            if is_approve:
                log_id = f"EXEC-{exec_id}"
            else:
                log_id = f"EXEC-{exec_id}-R{round_num}"

            new_row = {
                "log_id": log_id,
                "disruption_summary": plan["disruption_summary"][:2000],
                "approved_plan": plan["plan_markdown"][:49000],
                "decision": "Approved" if is_approve else "Rejected",
                "approved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "notes": notes[:2000],
            }
            st.session_state.action_log = pd.concat(
                [st.session_state.action_log, pd.DataFrame([new_row])], ignore_index=True
            )

            if is_approve:
                st.success(f"✅ Recovery plan **APPROVED** and logged in Google Sheets (`{log_id}`). Action Executed (Simulated).")
                st.session_state.last_plan = None
                st.session_state.plan_round = 0
            else:
                if round_num < 2:
                    st.session_state.plan_round = round_num + 1
                    st.session_state.last_plan = build_recovery_plan(
                        tables, plan["component_id"], plan["disruption_summary"], approver_notes=notes or "(no notes given)"
                    )
                    st.warning(
                        f"🔁 Logged `{log_id}` (`Rejected`) → `$runIndex = {round_num} < 2` passed `Under Max Re-plans?` → "
                        f"`Prepare Re-plan` generated **Plan v{st.session_state.plan_round + 1}** incorporating `{notes or '(no notes given)'}`."
                    )
                else:
                    st.session_state.escalated = True
                    st.session_state.last_plan = None
                    st.error(
                        f"⚠️ Logged `{log_id}` (`Rejected`, 3rd rejection) → `Under Max Re-plans?` returned `false` → "
                        f"Routed to `Escalate in Slack` (`EXEC-{exec_id}`)."
                    )

    st.markdown("---")
    st.subheader("Google Sheets Audit Log Preview (`action_log`)")
    if st.session_state.action_log.empty:
        st.caption("No decisions logged yet this session.")
    else:
        st.dataframe(st.session_state.action_log, use_container_width=True, hide_index=True)
        st.download_button("⬇️ Export action_log.csv", st.session_state.action_log.to_csv(index=False), "action_log.csv")

# =======================================================================
# PAGE: Sample Runs
# =======================================================================
elif page == "📁 Sample Runs (EXEC-44 & #326)":
    st.title("Tested End-to-End Runs — Slack, Databricks & Google Sheets")
    st.caption("Real production executions captured from the live n8n Orchestrator v2 workflow and v1 flagship baseline.")

    st.markdown("### Live v2 Runs (Slack + Databricks SQL + Google Sheets `action_log`)")
    runs_df = pd.DataFrame([
        {
            "log_id": "EXEC-13",
            "disruption_summary": "Component CMP-007 — delayed shipment & alternate supplier check",
            "decision": "Approved",
            "approved_at": "2026-12-05 01:02:03",
            "notes": "",
        },
        {
            "log_id": "EXEC-28",
            "disruption_summary": "Component CMP-007 — delayed shipment status & sourcing",
            "decision": "Approved",
            "approved_at": "2026-12-06 13:03:00",
            "notes": "",
        },
        {
            "log_id": "EXEC-44-R0",
            "disruption_summary": "Suntech delayed PO-00301 for CMP-007",
            "decision": "Rejected",
            "approved_at": "2026-12-06 15:23:16",
            "notes": "avoid air freight",
        },
        {
            "log_id": "EXEC-44-R1",
            "disruption_summary": "Suntech delayed PO-00301 for CMP-007",
            "decision": "Rejected",
            "approved_at": "2026-12-06 15:30:21",
            "notes": "",
        },
    ])
    st.dataframe(runs_df, use_container_width=True, hide_index=True)

    st.markdown("---")
    st.markdown("### Flagship Baseline Metrics (`CMP-007` Ground Truth)")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total ATP (3 DCs)", "906 units")
    c2.metric("Open Production Need", "2,690 units (25 orders)")
    c3.metric("60-Day Prod Window", "720 units")
    c4.metric("Open Customer Orders", "34 orders / 1,235 FG units")

    st.markdown("### How v2 Resolved Every v1 Limitation")
    st.markdown("""
| Limitation in v1 | How v2 Fixed It |
|---|---|
| Wait form link missing in chat after re-plan | Slack `sendAndWait` posts the **Respond** approval button directly inside `#supply-chain-alerts` on every round |
| Plans truncated at 8,000 chars in Snowflake | Google Sheets `action_log` stores up to **49,000 chars** per cell (`50,000` Sheets max) |
| Unbounded re-plan loop | `Under Max Re-plans?` (`$runIndex < 2`) caps at 3 total plans (initial + 2 revisions), then routes to `Escalate in Slack` |
| Snowflake trial expired | All 6 lookup tools migrated to **Databricks SQL** (`Serverless Starter Warehouse`, `prp.prp_project3`) with input sanitization |
    """)

# =======================================================================
# PAGE: About & Deployment
# =======================================================================
elif page == "ℹ️ About & Deployment":
    st.title("About & Architecture Summary")
    st.markdown("""
**Agentic AI for Supply Chain Disruption Response & Recovery (v2)** is a 3-layer hierarchical multi-agent system
for a mid-size industrial equipment manufacturer (20 suppliers, 45 SKUs across 3 DCs, 50 SLA-tiered customers,
1,599 rows across 12 Databricks tables).
    """)

    st.subheader("Technology Stack (v2)")
    st.table(pd.DataFrame({
        "Layer": [
            "Workflow Orchestration",
            "Trigger & Human-in-the-Loop",
            "Data Warehouse (Read-Only)",
            "Audit Trail",
            "Orchestrator LLM",
            "Specialist LLMs (4 Providers)",
            "Dashboard & Simulator",
        ],
        "Technology": [
            "n8n (30-node Orchestrator + 6 Tool sub-workflows)",
            "Slack Trigger (`#supply-chain-alerts`) + Slack `sendAndWait` Custom Form",
            "Databricks SQL (`Serverless Starter Warehouse`, `prp.prp_project3`)",
            "Google Sheets (`Supply Chain Action Log` -> `action_log`, 49k char limit)",
            "OpenAI `gpt-5-mini`",
            "Claude Haiku 4.5 (Inventory & Logistics) · DeepSeek `deepseek-v4-flash-0731` (Procurement) · Gemini 3.1 Flash Lite (Production) · Qwen 3.7 Flash (Customer Impact)",
            "Streamlit + Plotly + Pandas",
        ],
    }))

    st.subheader("Deployment Status")
    st.markdown("""
<span class="pill pill-done">Done</span> 12-table synthetic dataset migrated to Databricks SQL (`prp.prp_project3`)<br><br>
<span class="pill pill-done">Done</span> 6 sanitized Databricks SQL sub-workflows with `CMP-###` input sanitization<br><br>
<span class="pill pill-done">Done</span> Slack-triggered Orchestrator v2 + `sendAndWait` HITL approval + 3-plan escalation cap<br><br>
<span class="pill pill-done">Done</span> Google Sheets `action_log` audit trail (`49,000`-char capacity)<br><br>
<span class="pill pill-done">Done</span> Updated Streamlit Executive Dashboard + 9-dimension evaluation suite
    """, unsafe_allow_html=True)

    st.subheader("Guardrails & Safety")
    st.markdown("""
- **Read-only AI:** Specialist tools execute fixed parameterized-style Databricks queries (`toUpperCase().replace(/[^A-Z0-9-]/g, '')`) — never free-form SQL.
- **Strict Component IDs:** Procurement & Customer Impact refuse to call tools without an exact `CMP-###` ID.
- **Fixed Date Anchor & Overdue Rule:** `2026-09-30` anchor with non-final past-due orders treated as highest urgency.
- **Recompute Fresh & Anti-Fabrication:** Specialists recompute totals from current rows and state explicit scope limits (e.g., Logistics has no tracking/customs data).
- **Human-in-the-Loop + Capped Loops:** Every action is risk-tagged (`Low`/`Medium`/`High`), execution is simulated only, and loops escalate after 3 rejections.
    """)

    st.caption("Author: Harsh Kumar Sharma · Supply Chain Disruption Recovery Agent v2")
