# Supply Chain Disruption Response & Recovery Agent (v2)

[![n8n Orchestrator](https://img.shields.io/badge/n8n-30%20Nodes%20%2B%206%20Sub--Workflows-EA4B71?logo=n8n&logoColor=white)](workflows/Orchestrator.json)
[![Databricks SQL](https://img.shields.io/badge/Databricks%20SQL-prp.prp__project3%20(12%20Tables)-FF3621?logo=databricks&logoColor=white)](sql/databricks_ddl.sql)
[![Multi-LLM](https://img.shields.io/badge/Multi--LLM-5%20Providers-4F46E5)](#multi-agent-architecture--model-allocation)
[![Slack HITL](https://img.shields.io/badge/Slack%20HITL-sendAndWait%20%2B%203x%20Cap-4A154B?logo=slack&logoColor=white)](docs/USER_GUIDE.md)
[![Google Sheets Audit](https://img.shields.io/badge/Audit%20Log-Google%20Sheets%20action__log-34A853?logo=googlesheets&logoColor=white)](docs/google_sheet_action_log_template.csv)
[![Live Demo](https://img.shields.io/badge/Streamlit-Live%20Demo-FF4B4B?logo=streamlit&logoColor=white)](https://supply-chain-recovery-agent-hks.streamlit.app/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

An enterprise-inspired, human-governed **Agentic AI system** that detects supply chain disruptions in **Slack**, orchestrates **5 domain specialist AI agents** across **5 different LLM providers**, queries **12 Databricks Delta tables (`1,599` synthetic rows)** through read-only parameterized SQL sub-workflows, pauses on a **Slack `sendAndWait` approval modal**, logs every accepted and rejected plan version to **Google Sheets (`action_log`)**, and caps autonomous re-planning at **3 attempts (`$runIndex < 2`)** before escalating cleanly to human planners.

> **Live Interactive Workbench Included:** Open the hosted [**Streamlit Live Demo**](https://supply-chain-recovery-agent-hks.streamlit.app/) directly in your browser (no login or credentials required), or run the bundled [**Streamlit Workbench**](streamlit_app/app.py) locally (`streamlit run streamlit_app/app.py`) to inspect all 12 CSVs, browse live Orchestrator/Specialist system prompts, and simulate the entire Slack `Approve` / `Reject` + re-plan audit loop.

---

## Animated Workflow Walkthrough

![Animated Supply Chain Disruption Recovery Workflow Demo](assets/workflow-demo.gif)

> **HD Video for LinkedIn / Presentations:** Download or upload [`assets/workflow-demo.mp4`](assets/workflow-demo.mp4) (`1280×720`, 14.5s H.264).

---

## Why This Matters vs. Static Dashboards

Traditional BI dashboards stop at *"these orders are late."* When a shipment or vendor stalls, recovery requires simultaneous cross-domain reasoning across warehouse buffers, alternate vendor lead times/premiums, BOM assembly shortages, customer SLA penalty exposure, and transport capacity constraints—with a **human** holding final sign-off.

| Capability | Traditional Dashboard | Supply Chain Recovery Agent (v2) |
|---|---|---|
| **Disruption Triage** | Static status table | Real-time Slack `@bot` mention intake (`#supply-chain-alerts`) + instant acknowledgement |
| **Root-Cause & Impact Math** | Manual CSV / SQL lookups | **5 domain agents** execute **6 sanitized Databricks SQL** sub-workflows in parallel |
| **Recovery Synthesis** | Human spreadsheet consolidation | 6-part structured recovery plan + **`[RISK: Low / Medium / High]`** action tags |
| **Human Authority & Loop** | Email threads | **Slack `sendAndWait` approval form**; rejections + feedback notes trigger automated re-planning (capped at **3 plans**) |
| **Compliance Audit Trail** | Ad-hoc notes | Full `EXEC-<id>` / `-R0/-R1/-R2` history (up to **49,000 chars/plan**) persisted in Google Sheets `action_log` |

---

## Multi-Agent Architecture & Model Allocation

Distributing 10+ nested ReAct steps per disruption across **5 specialized LLM providers** eliminates single-provider rate-limit bottlenecks while matching each cognitive role to an efficient model tier:

```text
  Slack (#supply-chain-alerts) ──(@bot mention)──▶ Slack Trigger ──▶ Acknowledge in Slack
                                                                            │
                                                                            ▼
                                                AI Agent Orchestrator (OpenAI gpt-5-mini)
                                                maxIterations: 25 · 2x retry · Date anchor 2026-09-30
                                                                            │
        ┌─────────────────────┬──────────────────────┬──────────────────────┼──────────────────────┐
        ▼                     ▼                      ▼                      ▼                      ▼
  Inventory Agent     Procurement Agent      Production Agent    Customer Impact Agent     Logistics Agent
  Claude Haiku 4.5    DeepSeek v4 Flash     Gemini 3.1 Flash     Qwen 3.7 Flash            Claude Haiku 4.5
        │                     │                      │                      │                      │
        ▼                     ▼                      ▼                      ▼                      ▼
  Inventory Lookup   Procurement + Shipment  Production Lookup   Customer Impact Lookup    Logistics Lookup
  (Databricks SQL)     (Databricks SQL)      (Databricks SQL)      (Databricks SQL)        (Databricks SQL)
                                                                            │
                                                                            ▼
                                                  Send Approval to Slack (sendAndWait Modal)
                                                 (2,700-char preview + full form + Decision*)
                                                                            │
                                             ┌──────────────────────────────┴──────────────────────────────┐
                                             ▼ (Decision = Approve)                                        ▼ (Decision = Reject)
                               Action Executed (Simulated)                                        Plan Rejected (-R0 / -R1 / -R2)
                                             │                                                             │
                                             ▼                                                             ▼
                                Log Approved Action (Sheets)                                   Log Rejected Plan (Sheets)
                                             │                                                             │
                                             ▼                                                             ▼
                               Confirm Approval in Slack                                  Under Max Re-plans? ($runIndex < 2)
                                                                                            ├── True  ──▶ Prepare Re-plan ──▶ AI Agent
                                                                                            └── False ──▶ Escalate in Slack (after 3rd reject)
```

| Role | Provider & Model | Sub-Workflow Tool(s) | Core Responsibility & Guardrail |
|---|---|---|---|
| **Orchestrator (`AI Agent`)** | OpenAI `gpt-5-mini` | 5 Specialist Agents | Pinned timeline anchor `2026-09-30`; refuses to fabricate metrics; emits 6-part plan + Low/Medium/High risk tags |
| **Inventory Agent** | Anthropic `Claude Haiku 4.5` | `Tool - Inventory Lookup` | Checks on-hand, reserved, safety stock, and net **ATP** per warehouse (never recomputes ATP from aggregate sums) |
| **Procurement Agent** | DeepSeek `deepseek-v4-flash-0731` | `Tool - Procurement Lookup` + `Tool - Supplier Shipment Lookup` | Evaluates delayed POs, active shipments, and backup vendor capacities/premiums; surfaces `MOQ`/vendor `ATP` gaps |
| **Production Agent** | Google `Gemini 3.1 Flash Lite` | `Tool - Production Lookup` | Calculates BOM exposure (`FG-xxx`) and flags non-final past-due work orders (`planned_end < 2026-09-30`) as top urgency |
| **Customer Impact Agent** | Alibaba `Qwen 3.7 Flash` | `Tool - Customer Impact Lookup` | Joins BOM demand to unfulfilled sales orders; ranks customers strictly by `Platinum > Gold > Silver > Standard` & penalty/day |
| **Logistics Agent** | Anthropic `Claude Haiku 4.5` | `Tool - Logistics Lookup` | Ranks feasible `transport_options` respecting capacity limits and human mode constraints; never invents tracking/customs IDs |

---

## Live Production Screenshots

### 1. Updated 30-Node n8n Orchestrator Canvas
![n8n v2 Orchestrator Canvas](assets/n8n-orchestrator-canvas.jpg)

### 2. Slack `#supply-chain-alerts` Approval Prompt (`sendAndWait`)
![Slack Approval Prompt](assets/slack-approval-prompt.jpg)

### 3. Google Sheets `Supply Chain Action Log` (`action_log` Tab)
![Google Sheets Action Log](assets/google-sheets-action-log.png)

> Notice real execution trace **`EXEC-44-R0`** above: approver rejected the initial recovery plan with `"avoid air freight"` — triggering `Prepare Re-plan` to revise transport routing to **Regional Road (`TRN-010`)**.

---

## Data Lakehouse (`prp.prp_project3` — 12 Tables, 1,599 Synthetic Rows)

All SQL tools execute read-only `SELECT` statements against Delta tables defined in [`sql/databricks_ddl.sql`](sql/databricks_ddl.sql) using sanitized `component_id` filtering (`toUpperCase().replace(/[^A-Z0-9-]/g, '')`):

- **`suppliers`** (20) · **`products`** (45) · **`bom`** (36) · **`purchase_orders`** (301) · **`supplier_shipments`** (280) · **`inventory`** (135)
- **`production_orders`** (202) · **`customer_sla`** (50) · **`customer_orders`** (453) · **`alternative_suppliers`** (21) · **`transport_options`** (10) · **`disruption_events`** (46)

Zero proprietary data is included (`0` orphan foreign keys across all 12 tables — verified in [`tests/validate_repo.py`](tests/validate_repo.py)). Legacy Snowflake DDL is retained for reference in [`sql/snowflake_ddl_legacy.sql`](sql/snowflake_ddl_legacy.sql).

---

## 9-Dimension Evaluation & Verification Suite

Run both the 9-dimension evaluation framework and repository integrity tests locally using Python 3.11+ standard library (zero API keys needed):

```bash
python evals/run_evals.py
python tests/validate_repo.py
```

Covers Dimensions **A–I** ([`evals/README.md`](evals/README.md)): Detection & Classification, `CMP-007` Benchmark Ground Truth Accuracy (`906 ATP`, `+8d PO-00301`, `25` prod orders / `2,690` req / `720` 60d, `34` cust orders / `CUST-001` `$75k/d`), Alternate Sourcing & Non-Air Road Switch (`Meridian SUP-002`, `TRN-010`/`TRN-009`), Cost & SLA Penalty Math, Safety-Stock Invariants across all `135` inventory rows, Databricks SQL Sanitization, Slack `sendAndWait` + `.last()` Loop Linking + `$runIndex < 2` Escalation Guard, and Secret Hygiene.

---

## Interactive Streamlit Workbench

Run the local simulation & dataset explorer without cloud dependencies:

```bash
cd streamlit_app
pip install -r requirements.txt
streamlit run app.py
```

Features 4 interactive tabs (**Disruption Triage Simulator**, **Slack HITL & Audit Log**, **Databricks 12-Table Explorer**, **Live n8n Architecture & Prompt Inspector**). See [`streamlit_app/README.md`](streamlit_app/README.md) for Streamlit Community Cloud deployment steps.

---

## Repository Structure

```text
supply-chain-disruption-recovery-agent/
├── README.md                                  # Portfolio overview & architecture showcase
├── LICENSE                                    # MIT License (Harsh Kumar Sharma)
├── .env.example                               # Sanitized environment/placeholder template
├── assets/
│   ├── workflow-demo.gif                      # Embedded animated workflow walkthrough
│   ├── workflow-demo.mp4                      # HD 1280x720 animated demo (LinkedIn-ready)
│   ├── n8n-orchestrator-canvas.jpg            # Updated v2 n8n Orchestrator canvas screenshot
│   ├── slack-approval-prompt.jpg              # Live Slack #supply-chain-alerts approval prompt
│   └── google-sheets-action-log.png           # Live Google Sheets action_log screenshot
├── workflows/
│   ├── Orchestrator.json                      # 30-node hardened v2 Orchestrator workflow
│   ├── Tool - Inventory Lookup.json           # Databricks SQL read-only lookup
│   ├── Tool - Procurement Lookup.json         # Databricks SQL read-only lookup
│   ├── Tool - Supplier Shipment Lookup.json   # Databricks SQL read-only lookup
│   ├── Tool - Production Lookup.json          # Databricks SQL read-only lookup
│   ├── Tool - Customer Impact Lookup.json     # Databricks SQL read-only lookup
│   └── Tool - Logistics Lookup.json           # Databricks SQL read-only lookup
├── data/                                      # 12 synthetic CSV datasets (1,599 rows total)
│   └── README.md
├── sql/
│   ├── databricks_ddl.sql                     # Primary Databricks SQL DDL (prp.prp_project3)
│   └── snowflake_ddl_legacy.sql               # Archived v1 Snowflake DDL reference
├── docs/
│   ├── USER_GUIDE.md                          # Updated v2 User Guide (Markdown)
│   ├── Agentic_AI_SupplyChain_User_Guide.pdf  # Formatted v2 User Guide (PDF)
│   ├── AgenticAI_SupplyChain_FinalDeliverable.pptx  # Updated 20-slide v2 Executive Deck
│   ├── ARCHITECTURE_WORKING.md                # Node-by-node technical execution reference
│   ├── SETUP_AND_IMPORT_GUIDE.md              # Step-by-step Databricks/Slack/Sheets/n8n deployment
│   ├── GITHUB_DESKTOP_UPLOAD_GUIDE.md         # GitHub Desktop + LinkedIn publishing walkthrough
│   ├── google_sheet_action_log_template.csv   # Header template for Google Sheets action_log
│   └── sample_disruption_prompts.txt          # Test prompt library for Slack
├── streamlit_app/
│   ├── app.py                                 # Updated v2 Streamlit workbench UI
│   ├── data_utils.py                          # Deterministic calculation & prompt loader module
│   ├── data/                                  # Standalone mirrored CSV bundle for Cloud deploy
│   ├── requirements.txt
│   └── README.md
├── evals/
│   ├── README.md                              # 9-dimension evaluation specification
│   └── run_evals.py                           # Automated stdlib evaluation runner
└── tests/
    └── validate_repo.py                       # Repo integrity, FK, XML/PDF, & workflow unit tests
```

---

## Documentation & Quick Links

- [User Guide (Markdown)](docs/USER_GUIDE.md) · [User Guide (PDF)](docs/Agentic_AI_SupplyChain_User_Guide.pdf)
- [Executive Presentation Deck (PPTX)](docs/AgenticAI_SupplyChain_FinalDeliverable.pptx)
- [Technical Working (30 Nodes & Guardrails)](docs/ARCHITECTURE_WORKING.md)
- [Live Setup & Import Guide](docs/SETUP_AND_IMPORT_GUIDE.md)
- [GitHub Desktop & LinkedIn Publishing Guide](docs/GITHUB_DESKTOP_UPLOAD_GUIDE.md)
