# 9-Dimension Evaluation Framework

This evaluation suite verifies the **Supply Chain Disruption Response & Recovery Agent (v2)** across **9 concrete evaluation dimensions (A–I)** anchored on the 12 synthetic Databricks Delta tables (`1,599` rows, `prp.prp_project3`) and the 7 n8n JSON workflows.

## Evaluation Dimensions

| Dim | Dimension | What Is Tested |
|---|---|---|
| **A** | **Detection & Classification** | Disruption catalog coverage (`disruption_events.csv`, 46 rows) & Slack trigger intake (`app_mention` + immediate `Acknowledge in Slack`) |
| **B** | **Impact Assessment Accuracy** | Exact benchmark verification for `CMP-007` (ATP across 3 warehouses, `PO-00301` delay, BOM `FG-010`/`FG-013`, 25 open prod orders, 34 customer orders, `CUST-001` Platinum SLA) & `CMP-012` integrity |
| **C** | **Recovery Plan Feasibility** | Alternate supplier capacity/lead-time verification (`SUP-002` Meridian), capacity-respecting logistics selection, and constraint-driven road switch (`TRN-010` / `TRN-009` when avoiding air freight) |
| **D** | **Cost Calculation Accuracy** | Component cost baseline, alternate supplier `+12%` unit cost premium, freight cost lookup, and daily SLA penalty exposure math |
| **E** | **SLA Protection** | Priority tier ranking consistency (`Platinum > Gold > Silver > Standard`) across `customer_sla.csv` + `customer_orders.csv` |
| **F** | **Resource Allocation Accuracy** | Safety-stock preservation invariant (`available_qty == max(0, on_hand - reserved - safety_stock)`) verified across every row in `inventory.csv` (135 rows) |
| **G** | **Tool-Use Accuracy & Security** | All 6 `Tool - *.json` workflows use read-only `SELECT` Databricks queries against `prp.prp_project3`, enforce alphanumeric `component_id` sanitization, and exclude mutating SQL statements |
| **H** | **Recovery Verification & HITL Loop** | `Orchestrator.json` enforces `Send Approval to Slack` (`sendAndWait`, `requiredField: true`), `.last()` loop stability, `49,000`-char Google Sheets `action_log` logging, `<@USERID>` stripping, `$runIndex < 2` 3-plan cap, and `Escalate in Slack` |
| **I** | **Agent Efficiency & Multi-LLM Bounds** | Bounded `maxIterations = 25`, transient retry config, 5-provider LLM specialization (OpenAI, Anthropic, DeepSeek, Gemini, Qwen), 0 unreachable nodes, 0 leaked secrets |

## Running the Suite

Zero external dependencies are required (Python 3.11+ standard library only):

```bash
python evals/run_evals.py
```
