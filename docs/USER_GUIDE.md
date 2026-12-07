# Supply Chain Disruption Response & Recovery Agent — User Guide (v2)

> **Author:** Harsh Kumar Sharma  
> **Architecture:** n8n (30-Node Orchestrator + 6 Databricks Sub-Workflows) · 5 LLM Providers · Databricks SQL (`prp.prp_project3`) · Slack App HITL · Google Sheets Audit Log · Streamlit Executive Workbench

---

## 1. Executive Overview & Business Purpose

Unexpected supply chain disruptions — such as delayed supplier shipments, raw material shortages, transit bottlenecks, or urgent production stalls — require fast, cross-functional impact analysis. Manually querying ERP tables, calculating safety-stock buffers, evaluating alternate vendors, prioritizing at-risk customer SLAs, and picking optimal freight routes often takes hours of spreadsheet reconciliation.

This **Supply Chain Disruption Response & Recovery Agent** automates end-to-end disruption triage inside Slack using a **3-layer hierarchical multi-agent architecture**:

1. **Layer 1 — Orchestration, Human-in-the-Loop & Audit Governance (`n8n` + Slack + Google Sheets):**  
   Monitors `#supply-chain-alerts` for `@bot` mentions, posts an immediate acknowledgement, coordinates five domain agents, pauses execution via Slack `sendAndWait` until a human approves or rejects the plan, appends every decision (`Approved` / `Rejected`) to Google Sheets (`Supply Chain Action Log`), and caps autonomous re-planning at **3 total plan attempts** before escalating to human review.
2. **Layer 2 — Hierarchical Multi-LLM Reasoning (1 Manager + 5 Specialists):**  
   Uses specialized LLMs matched to each reasoning domain:
   - **Orchestrator (`AI Agent`):** OpenAI `gpt-5-mini`
   - **Inventory Agent:** Anthropic `Claude Haiku 4.5`
   - **Procurement Agent:** DeepSeek `deepseek-v4-flash-0731`
   - **Production Agent:** Google Gemini `3.1 Flash Lite`
   - **Customer Impact Agent:** Alibaba `Qwen 3.7 Flash`
   - **Logistics Agent:** Anthropic `Claude Haiku 4.5`
3. **Layer 3 — Read-Only Lakehouse Grounding (Databricks SQL + 6 Sanitized Sub-Workflows):**  
   Each specialist queries parameterized read-only SQL sub-workflows against 12 Delta tables in `prp.prp_project3` (**1,599 synthetic rows, 0 orphan foreign keys**) on `Serverless Starter Warehouse`. Inputs are uppercased and stripped via regex (`[^A-Z0-9-]`) before SQL execution. No autonomous ERP or database writes are permitted.

---

## 2. System Architecture & Live Integrations

```text
  Slack (#supply-chain-alerts)
    │  @bot <disruption alert>
    ▼
  Slack Trigger ──▶ Acknowledge in Slack ──▶ AI Agent Orchestrator (OpenAI gpt-5-mini, maxIterations=25)
                                                  │
                ┌───────────────┬─────────────────┼─────────────────┬───────────────┐
                ▼               ▼                 ▼                 ▼               ▼
         Inventory Agent  Procurement Agent  Production Agent  Customer Impact   Logistics Agent
         (Claude Haiku)   (DeepSeek v4)      (Gemini 3.1)      (Qwen 3.7)        (Claude Haiku)
                │               │                 │                 │               │
                ▼               ▼                 ▼                 ▼               ▼
           [Tool: Inv]   [Tool: Proc + Ship]  [Tool: Prod]     [Tool: Cust]     [Tool: Logis]
                └───────────────┴─────────────────┴─────────────────┴───────────────┘
                                                  │  Read-only Databricks SQL (prp.prp_project3)
                                                  ▼
                                      Send Approval to Slack (sendAndWait form)
                                                  │
                              ┌───────────────────┴───────────────────┐
                              ▼ (Approve)                             ▼ (Reject)
                  Action Executed (Simulated)                   Plan Rejected (-R0/-R1/-R2)
                              │                                       │
                              ▼                                       ▼
                     Log Approved Action                      Log Rejected Plan
                   (Google Sheets: action_log)              (Google Sheets: action_log)
                              │                                       │
                              ▼                                       ▼
                  Confirm Approval in Slack                 Under Max Re-plans? ($runIndex < 2)
                                                                ├── True  ──▶ Prepare Re-plan ──▶ Loops to AI Agent
                                                                └── False ──▶ Escalate in Slack (after 3rd rejection)
```

---

## 3. Data Foundation (`prp.prp_project3` — 12 Tables, 1,599 Rows)

All SQL sub-workflows read from the Databricks catalog/schema **`prp.prp_project3`**:

| # | Table | Rows | Primary Purpose in Agent Queries |
|---|---|---:|---|
| 1 | `suppliers` | 20 | Primary vendor profiles, tiers, quality scores, lead times, countries |
| 2 | `products` | 45 | Finished goods (`FG-xxx`) and components (`CMP-xxx`), unit costs |
| 3 | `bom` | 36 | Finished-good-to-component ratios (`qty_per_unit`) |
| 4 | `purchase_orders` | 301 | Open/delivered POs, supplier assignments, expected vs actual dates |
| 5 | `supplier_shipments` | 280 | Shipment tracking, status (`In Transit`, `Delayed`, `Delivered`, `Customs Hold`), delays |
| 6 | `inventory` | 135 | Warehouse stock, reserved qty, safety stock, **available-to-promise (ATP)** |
| 7 | `production_orders` | 202 | Scheduled manufacturing jobs, priorities, planned start/end dates |
| 8 | `customer_sla` | 50 | Customer tiers (`Platinum`, `Gold`, `Silver`, `Standard`) and daily SLA penalty rates |
| 9 | `customer_orders` | 453 | Open customer demand, due dates, priority scores |
| 10 | `alternative_suppliers` | 21 | Pre-vetted backup suppliers, monthly capacities, lead times, unit price deltas |
| 11 | `transport_options` | 10 | Freight modes (`Air`, `Rail`, `Road`, `Sea`), costs, durations, capacity caps |
| 12 | `disruption_events` | 46 | Historical reference disruption scenarios |

---

## 4. How to Trigger & Interact With the Agent (Step-by-Step)

### Step 1: Post a Disruption Alert in Slack
1. Open the **`#supply-chain-alerts`** channel in Slack.
2. Mention the configured Slack App (`@recovery-bot` or your workspace bot name) alongside the disruption context and component ID (`CMP-###`).

Example prompt:
```text
@recovery-bot Suntech delayed PO-00301 (500 units of CMP-007) by 8 days due to a customs hold. Investigate the full impact and build a recovery plan.
```

3. Within 1–2 seconds, the bot replies in Slack:
   > *"Investigating disruption across 5 specialist agents (Inventory, Procurement, Production, Customer Impact, Logistics)..."*

### Step 2: Automated Multi-Agent Investigation (~15–35 Seconds)
- The Orchestrator (`AI Agent`) fixes its timeline anchor to **`2026-09-30`** (matching the simulated disruption horizon).
- It invokes **all 5 specialist agents** in a disciplined ReAct sequence (`maxIterations: 25`, 2× retry on transient LLM timeouts):
  - **Inventory** verifies warehouse stock, safety stock, and net ATP (never re-deriving ATP manually from aggregate totals).
  - **Procurement** inspects PO timelines, active shipment delays, and backup suppliers + MOQ/ATP data gaps.
  - **Production** joins `bom` + `products` + `production_orders` and flags any non-final past-due work orders (`planned_end < 2026-09-30`) as highest urgency.
  - **Customer Impact** ranks downstream sales orders by tier (`Platinum > Gold > Silver > Standard`), daily SLA penalty cost, and delivery due date.
  - **Logistics** selects qualifying `transport_options` matching urgency and capacity limits.

### Step 3: Review & Decide in Slack (`Send Approval to Slack`)
1. n8n sends an approval message into `#supply-chain-alerts` displaying up to a **2,700-character preview** of the 6-part recovery plan plus a green **`Respond`** button.
2. Click **`Respond`** to open the modal approval form containing:
   - **Full recovery plan** (`responseFormDescription`) including all 6 sections and risk-tagged **`PROPOSED ACTIONS FOR APPROVAL:`** (`[RISK: Low]`, `[RISK: Medium]`, `[RISK: High]`).
   - **Decision** *(required dropdown)*: `Approve` or `Reject`.
   - **Notes** *(optional text)*: Operational constraints or instructions (e.g., `"avoid air freight"`).

### Step 4A: Approve Path
When **Decision = `Approve`**:
1. `Action Executed (Simulated)` formats `EXEC-<execution_id>` and safely truncates the plan text at **49,000 characters** (respecting Google Sheets' 50,000-character cell limit).
2. `Log Approved Action` appends a new row to Google Sheets (`Supply Chain Action Log`, tab `action_log`).
3. `Confirm Approval in Slack` posts a confirmation message with the exact `log_id`.

### Step 4B: Reject & Capped Re-Plan Path
When **Decision = `Reject`**:
1. `Plan Rejected` tags the attempt as `EXEC-<execution_id>-R0` (or `-R1`, `-R2`).
2. `Log Rejected Plan` records both the rejected plan and your human **Notes** into `action_log`.
3. `Under Max Re-plans?` checks `$runIndex < 2`:
   - **Attempts 1 & 2 (`$runIndex` 0 and 1):** Routes to `Prepare Re-plan`, strips Slack bot mentions (`<@USERID>`), merges your feedback notes (e.g., *"avoid air freight"*), and re-invokes `AI Agent` to produce a revised plan (up to **3 total plans** generated).
   - **After 3rd Rejection (`$runIndex` = 2):** Stops looping and triggers `Escalate in Slack` so planners take manual ownership.

---

## 5. Worked End-to-End Walkthrough (`CMP-007` Benchmark)

For a real test prompt (*"Suntech delayed PO-00301 for 500 units of CMP-007 by 8 days"*):

| Agent / Step | Verified Output From Dataset (`prp.prp_project3`) |
|---|---|
| **Inventory (`Claude Haiku 4.5`)** | **906 ATP** across 3 warehouses (`Pune`: 300, `Chennai`: 298, `Bhiwandi`: 308); total on-hand `1,217`, reserved `69`, safety stock `242` — zero safety stock breach. |
| **Procurement (`DeepSeek v4 Flash`)** | Confirms `PO-00301` (`SUP-001`, Suntech, 500 units of `CMP-007`) delayed +8d to `2026-10-10`. Alternate `SUP-002` (**Meridian Electronics Manufacturing**) provides `500 units/mo` capacity, `3-day` lead time, `+12%` cost premium (`MOQ` & vendor ATP noted as unconfirmed). |
| **Production (`Gemini 3.1 Flash Lite`)** | Identifies `FG-010` (`2x CMP-007` per unit) and `FG-013` (`2x CMP-007` per unit) spanning **25 open production orders** requiring `2,690` total component units (`720` upcoming in 60d + `1,970` past-due). Covers upcoming 60d demand cleanly using `906 ATP + 500 PO-00301 = 1,406` (or `1,906` with Meridian). |
| **Customer Impact (`Qwen 3.7 Flash`)** | Evaluates **34 open customer orders** (`1,235` FG units); prioritizes **Platinum customer `CUST-001`** (`$75,000/day` SLA penalty). |
| **Logistics (`Claude Haiku 4.5`)** | Recommends `TRN-004` / `TRN-005` Air Freight initially OR switches on human rejection (`"avoid air freight"`) to **`TRN-010` Regional Road** (`1-day` transit, `45,000` cost, `900-unit` capacity). |
| **Google Sheets Audit (`action_log`)** | Logged as `EXEC-44-R0` (`Rejected`, `"avoid air freight"`) followed by `EXEC-44-R1` / `Approve` completion. |

---

## 6. Supported Disruption Scenarios & Prompt Library

Ready-to-paste alerts (covering single-component delays, dual-component disruptions, vendor shutdowns, customs holds, and logistics mode constraints) are provided in [`docs/sample_disruption_prompts.txt`](sample_disruption_prompts.txt):

- **PO Delay (`CMP-007`):** `@recovery-bot Suntech delayed PO-00301 (500 units of CMP-007) by 8 days...`
- **Urgent Shortage (`CMP-012`):** `@recovery-bot Emergency factory shutdown halted CMP-012 deliveries...`
- **Multi-Warehouse Coverage Check (`CMP-015` / `CMP-003`):** `@recovery-bot Quality hold placed on incoming shipment of CMP-015...`
- **Logistics Constraint Follow-Up (via Reject Notes):** `avoid air freight; prioritize zero-penalty Platinum SLA protection.`

---

## 7. Operational Guardrails & Troubleshooting

| Guardrail / Behavior | Technical Enforcement Mechanism |
|---|---|
| **SQL Injection Prevention** | All 6 Databricks workflows apply `String($json.component_id || '').toUpperCase().replace(/[^A-Z0-9-]/g, '')` before interpolation. |
| **Strict Component ID Scope** | Orchestrator enforces `^CMP-\d{3}$` naming and never fabricates data outside Databricks query outputs. |
| **Zero Autonomous ERP Writes** | All external actions stay simulated (`Action Executed (Simulated)` node); no ERP, PO, or DB tables are mutated. |
| **Infinite Loop Prevention** | `maxIterations: 25` on `AI Agent` + `Under Max Re-plans?` (`$runIndex < 2`) bounds total iterations to 3 plans. |
| **Loop Linking Reliability** | Terminal nodes use `$('AI Agent').last()` and `$('Send Approval to Slack').last()` instead of `.item` so multi-round loops never drop references. |
| **Slack Preview vs Full Form** | Slack channel messages truncate cleanly at `2,700` chars while Google Sheets retains up to `49,000` chars (`action_log`). |

### Common Troubleshooting Checks
1. **Slack Trigger doesn't fire:** Ensure Slack App Event Subscriptions subscribe to `app_mention`, n8n workflow is **Active** (Published), and `CHANNEL_ID` matches `#supply-chain-alerts`.
2. **Databricks SQL query returns permission error:** Verify `Serverless Starter Warehouse` is running and the PAT token has `SELECT` privilege on `prp.prp_project3.*`.
3. **Google Sheets append fails:** Confirm tab is named exact `action_log` with headers `log_id`, `disruption_summary`, `approved_plan`, `decision`, `approved_at`, `notes` (see [`docs/google_sheet_action_log_template.csv`](google_sheet_action_log_template.csv)).
4. **Offline Testing & Demo:** Run `streamlit run streamlit_app/app.py` to explore the 12 CSVs, inspect real Orchestrator prompts, and simulate the `Send Approval to Slack` + `Google Sheets action_log` loop offline without paid cloud keys.
