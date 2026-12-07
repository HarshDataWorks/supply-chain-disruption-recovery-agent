# Complete Technical Working — Orchestrator & Sub-Workflows (v2)

This document details every node, expression, model binding, and execution branch across the 7 sanitized n8n workflows in [`workflows/`](../workflows/).

---

## 1. Workflow Inventory (`workflows/`)

| File | Nodes | Purpose |
|---|---:|---|
| `Orchestrator.json` | 30 | Main Slack-triggered supervisor agent, 5 specialist sub-agents, Slack HITL approval form, Google Sheets audit logging, and 3-attempt capped re-plan loop |
| `Tool - Inventory Lookup.json` | 2 | Parameterized Databricks SQL query over `prp.prp_project3.inventory` |
| `Tool - Procurement Lookup.json` | 2 | Parameterized Databricks SQL query over `suppliers`, `purchase_orders`, and `alternative_suppliers` |
| `Tool - Supplier Shipment Lookup.json` | 2 | Parameterized Databricks SQL query over `supplier_shipments`, `purchase_orders`, and `suppliers` |
| `Tool - Production Lookup.json` | 2 | Parameterized Databricks SQL query over `production_orders`, `bom`, and `products` |
| `Tool - Customer Impact Lookup.json` | 2 | Parameterized Databricks SQL query over `customer_orders`, `customer_sla`, `products`, and `bom` |
| `Tool - Logistics Lookup.json` | 2 | Read-only Databricks SQL lookup across `transport_options` (ranked by speed & cost) |

---

## 2. Node-by-Node Execution in `Orchestrator.json` (30 Nodes)

### Phase A: Slack Intake & Acknowledgement
1. **`Slack Trigger`** (`n8n-nodes-base.slackTrigger`, v1)  
   - Listens on `app_mention` inside channel `YOUR_SLACK_CHANNEL_ID` (`#supply-chain-alerts`).
   - Emits `$json.text`, user metadata, channel ID, and thread timestamp.
2. **`Acknowledge in Slack`** (`n8n-nodes-base.slack`, v2.4)  
   - Immediately posts a confirmation reply so planners know investigation has started while LLMs and SQL warehouses spin up.

### Phase B: Hierarchical Multi-Agent Reasoning
3. **`AI Agent`** (`@n8n/n8n-nodes-langchain.agent`, v3.1) backed by **`OpenAI Chat Model`** (`gpt-5-mini`):
   - **Prompt Source:** `={{ $json.chatInput || $('Slack Trigger').first().json.text }}` (supports both Slack mentions and internal re-plan feedback loop injections).
   - **Operational Rules:**
     - Fixed date reference **`2026-09-30`**.
     - Never guesses component specs or fabricates supplier numbers; only accepts **`CMP-###`** identifiers.
     - Always invokes all **5 domain specialist agents** before drafting the final plan.
     - Formats every output into 6 mandatory sections plus a risk-tagged **`PROPOSED ACTIONS FOR APPROVAL:`** block (`[RISK: Low]`, `[RISK: Medium]`, `[RISK: High]`).
   - **Fault Tolerance:** `maxIterations: 25`, `retryOnFail: true`, `maxTries: 2`, `waitBetweenTries: 5000`.
4. **Five Domain Specialist Agents (`agentTool` v3):**
   - **`Inventory Agent`** (`Anthropic Chat Model` — `Claude Haiku 4.5`) -> calls `Tool - Inventory Lookup`. Includes explicit recompute guardrail: uses tool-returned net ATP directly without re-calculating from aggregate on-hand totals.
   - **`Procurement Agent`** (`DeepSeek Chat Model` — `deepseek-v4-flash-0731`) -> calls both `Tool - Procurement Lookup` and `Tool - Supplier Shipment Lookup`. Evaluates delayed POs and alternate vendor lead time/capacity/cost trade-offs while surfacing `MOQ`/`ATP` gaps cleanly.
   - **`Production Agent`** (`Google Gemini Chat Model` — `3.1 Flash Lite`) -> calls `Tool - Production Lookup`. Computes BOM demand (`qty_per_unit × planned_qty`) and highlights non-final past-due orders (`planned_end < 2026-09-30` and `status NOT IN ('Completed','Cancelled')`).
   - **`Customer Impact Agent`** (`Qwen Cloud Chat Model` — `Qwen 3.7 Flash`) -> calls `Tool - Customer Impact Lookup`. Cross-joins BOM exposure to rank customer orders by SLA tier and penalty cost per day.
   - **`Logistics Agent`** (`Anthropic Chat Model1` — `Claude Haiku 4.5`) -> calls `Tool - Logistics Lookup`. Filters viable `transport_options` respecting capacity and mode restrictions (e.g., human `"avoid air freight"` instruction).

### Phase C: Human-in-the-Loop Approval Gate
5. **`Send Approval to Slack`** (`n8n-nodes-base.slack`, v2.4, `operation: sendAndWait`, `responseType: customForm`):
   - Pauses execution at zero compute cost while posting a **2,700-character preview** to `#supply-chain-alerts`.
   - Clicking **Respond** reveals the full recovery plan (`responseFormDescription`) alongside:
     - `Decision` (`dropdown`, `requiredField: true`): `Approve` or `Reject`
     - `Notes` (`textarea`, optional): Operational feedback or constraint overrides.

### Phase D: Conditional Routing, Audit Trail & Re-Plan Cap
6. **`If`** (`n8n-nodes-base.if`, v2.3): Evaluates `$json.data.Decision === 'Approve'`.
   - **Branch True (Approved):**
     - **`Action Executed (Simulated)`**: Sets `log_id = EXEC-{{ $execution.id }}`, extracts original disruption via `$('Slack Trigger').first().json.text`, extracts full plan safely using `$('AI Agent').last().json.output.slice(0, 49000)`, records `decision = 'Approved'`, ISO timestamp (`approved_at`), and reviewer `notes`.
     - **`Log Approved Action`**: Appends row to Google Sheets (`Supply Chain Action Log` / `action_log`).
     - **`Confirm Approval in Slack`**: Posts green confirmation banner in `#supply-chain-alerts`.
   - **Branch False (Rejected):**
     - **`Plan Rejected`**: Assigns `log_id = EXEC-{{ $execution.id }}-R{{ $runIndex }}`, preserves the full rejected plan (`49,000`-char slice via `$('AI Agent').last()`), records `decision = 'Rejected'`, and captures human `notes` via `$('Send Approval to Slack').last()`.
     - **`Log Rejected Plan`**: Appends rejected plan + feedback to `action_log`.
     - **`Under Max Re-plans?`** (`n8n-nodes-base.if`): Evaluates `$runIndex < 2`.
       - **True (rounds `0` and `1`):** Flows into **`Prepare Re-plan`**, which strips raw Slack user/bot mentions (`.replace(/<@[^>]+>\s*/g, '')`), constructs an enriched prompt (`ORIGINAL DISRUPTION` + `YOUR PREVIOUS RECOVERY PLAN WAS REJECTED` + `APPROVER FEEDBACK`), and loops directly back into **`AI Agent`**.
       - **False (round `2`, i.e., after 3 total attempts `-R0`, `-R1`, `-R2`):** Terminates the loop safely by routing to **`Escalate in Slack`** for manual executive escalation.

---

## 3. Databricks SQL Sub-Workflow Security & Sanitization

All 6 tool sub-workflows share an identical defense-in-depth SQL query pattern:

1. **Sub-Workflow Trigger (`executeWorkflowTrigger`):** Enforces explicit `component_id` schema input (except `Tool - Logistics Lookup`, which takes no component argument and reads `transport_options` directly).
2. **Alphanumeric Sanitization:** Before SQL template substitution, inputs pass through:
   ```javascript
   {{ String($json.component_id || '').toUpperCase().replace(/[^A-Z0-9-]/g, '') }}
   ```
   This guarantees quotes, semicolons, comments (`--`), and whitespace cannot alter SQL structure.
3. **Explicit Project Namespace:** Every `FROM` / `JOIN` clause targets `prp.prp_project3.<table_name>` on `n8n-nodes-base.databricks` (`typeVersion: 1.1`), guaranteeing warehouse independence from session defaults.

---

## 4. Hardening Fixes Applied During Portfolio Sanitization

During repository preparation, five subtle reliability defects present in early exports were identified and fixed in [`workflows/Orchestrator.json`](../workflows/Orchestrator.json):

1. **Multi-Round Loop Linking Fix (`.item` -> `.last()`):** Replaced fragile `.item` selectors in `Action Executed (Simulated)` and `Plan Rejected` with `.last()`, ensuring rejected -> re-planned -> approved multi-iteration runs always read the newest `AI Agent` output and `Send Approval to Slack` form data.
2. **Slack Mention Stripping in `Prepare Re-plan`:** Added `.replace(/<@[^>]+>\s*/g, '')` when re-injecting the original disruption prompt so raw `<@U...>` user tokens don't clutter re-planning prompts.
3. **Mandatory Decision Enforcement:** Set `"requiredField": true` on the Slack modal `Decision` field in `Send Approval to Slack` to prevent blank form submissions.
4. **Inventory Recompute Guardrail Alignment:** Standardized the `Inventory Agent` prompt guardrail so net ATP values returned by `Tool - Inventory Lookup` are never silently recalculated.
5. **Credential Sanitization:** Replaced all live Slack workspace IDs, Databricks warehouse IDs, Google Sheet document IDs, and credential references with clean `YOUR_*` placeholders matching [`.env.example`](../.env.example).
