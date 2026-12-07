# Setup & Deployment Guide (Databricks + Slack + Google Sheets + n8n + Streamlit)

Follow these exact steps to recreate the live production agent from the sanitized assets in this repository or run the local Streamlit demo offline.

---

## Option A — Fast Local Demo (Zero Cloud Accounts Required)

If you want to inspect the dataset, test the specialist recovery engine, view actual Orchestrator/Specialist system prompts, and simulate the Slack approval + Google Sheets audit loop locally:

```bash
cd streamlit_app
pip install -r requirements.txt
streamlit run app.py
```

The Streamlit app runs directly against the bundled 12 CSV files (`streamlit_app/data/` or fallback `../data/`) and reads agent system prompts dynamically from `../workflows/Orchestrator.json`.

---

## Option B — Full Live Agent Deployment (`n8n` + Databricks + Slack + Google Sheets)

### Step 1: Provision Databricks SQL Warehouse & 12 Delta Tables
1. Open your Databricks Workspace and start (or create) **`Serverless Starter Warehouse`**. Copy its **Warehouse ID** (`YOUR_DATABRICKS_WAREHOUSE_ID`).
2. Create a Personal Access Token (PAT) under **User Settings -> Developer -> Access Tokens**.
3. Open a Databricks SQL Editor and run [`sql/databricks_ddl.sql`](../sql/databricks_ddl.sql) to create:
   - Catalog **`prp`**
   - Schema **`prp.prp_project3`**
   - All **12 Delta tables** (`suppliers`, `products`, `bom`, `purchase_orders`, `supplier_shipments`, `inventory`, `production_orders`, `customer_sla`, `customer_orders`, `alternative_suppliers`, `transport_options`, `disruption_events`).
4. Upload all 12 CSV files from [`data/`](../data/) into their matching `prp.prp_project3.<table_name>` tables (via Databricks **Catalog -> Create / Upload Table**, Volume ingestion, or `COPY INTO`). Verify the combined row count equals **1,599 rows**.

### Step 2: Configure Google Sheets Audit Trail
1. Create a Google Sheet named **`Supply Chain Action Log`**.
2. Rename the first tab strictly to **`action_log`**.
3. Import [`docs/google_sheet_action_log_template.csv`](google_sheet_action_log_template.csv) into row 1 so the exact headers exist:
   ```text
   log_id | disruption_summary | approved_plan | decision | approved_at | notes
   ```
4. Copy the Spreadsheet ID from the URL (`https://docs.google.com/spreadsheets/d/<YOUR_GOOGLE_SHEET_ID>/edit`).

### Step 3: Configure the Slack App (`#supply-chain-alerts`)
1. Create a channel named **`#supply-chain-alerts`** and note its Channel ID (`YOUR_SLACK_CHANNEL_ID`, e.g., `C0XXXXXXX`).
2. Create an app at [api.slack.com/apps](https://api.slack.com/apps) with Bot Token Scopes:
   - `app_mentions:read`
   - `chat:write`
   - `channels:history` / `groups:history` (if private)
3. Enable **Event Subscriptions** pointing to n8n's `Slack Trigger` webhook URL and subscribe to the **`app_mention`** bot event.
4. Enable **Interactivity & Shortcuts** so n8n's `Send Approval to Slack` (`sendAndWait`) custom form button renders and returns responses back to n8n.
5. Invite your bot to `#supply-chain-alerts` (`/invite @recovery-bot`).

### Step 4: Configure Credentials & Import n8n Workflows
Create these credentials in n8n (matching placeholder names in [`.env.example`](../.env.example)):
- **Databricks API** (Host URL + PAT + HTTP Path for `Serverless Starter Warehouse`)
- **Slack OAuth2 API** (Bot Token)
- **Google Sheets OAuth2 API**
- **5 LLM Credentials:**
  - OpenAI (`gpt-5-mini` — Orchestrator)
  - Anthropic (`Claude Haiku 4.5` — Inventory & Logistics Agents)
  - DeepSeek (`deepseek-v4-flash-0731` — Procurement Agent)
  - Google Gemini (`3.1 Flash Lite` — Production Agent)
  - Alibaba Qwen Cloud (`Qwen 3.7 Flash` — Customer Impact Agent)

**Import Order (Important — Sub-Workflows First!):**
1. Import all **6 `Tool - *.json`** files from [`workflows/`](../workflows/).
2. In each imported tool workflow, attach your Databricks credential and replace `YOUR_DATABRICKS_WAREHOUSE_ID`, `YOUR_DATABRICKS_WAREHOUSE_NAME`, and `YOUR_DATABRICKS_CREDENTIAL_ID`. Copy each new workflow's n8n ID.
3. Import [`workflows/Orchestrator.json`](../workflows/Orchestrator.json).
4. Wire the placeholders in `Orchestrator.json`:
   - `YOUR_SLACK_CHANNEL_ID` / `YOUR_SLACK_CREDENTIAL_ID` on `Slack Trigger`, `Acknowledge in Slack`, `Send Approval to Slack`, `Confirm Approval in Slack`, and `Escalate in Slack`.
   - `YOUR_GOOGLE_SHEET_ID` / `YOUR_GOOGLE_SHEETS_CREDENTIAL_ID` on `Log Approved Action` and `Log Rejected Plan`.
   - Each of the 6 `Call 'Tool - ...'` node IDs (`YOUR_INVENTORY_TOOL_WORKFLOW_ID`, etc.) pointing to your newly imported tool workflows.
5. **Activate (Publish)** all workflows in n8n and test with the `CMP-007` sample prompt from [`docs/sample_disruption_prompts.txt`](sample_disruption_prompts.txt).

### Step 5: Verify Locally With Tests & Evals
Run the repository validation and 9-dimension evaluation scripts (Python 3.11+ standard library only):

```bash
python evals/run_evals.py
python tests/validate_repo.py
```
