# Beginner Guide: Uploading to GitHub (via GitHub Desktop) & Posting on LinkedIn

Everything in this zipped folder is already cleaned, sanitized (zero leaked keys), verified, and structured as a complete GitHub portfolio repository. Follow these steps to publish it cleanly using **GitHub Desktop**.

---

## Part 1 — Extract Your Project Folder

1. Right-click **`supply-chain-disruption-recovery-agent.zip`** and click **Extract All...**.
2. Choose a permanent folder path you won't accidentally move later, for example:
   - `D:\Projects\supply-chain-disruption-recovery-agent`  
   *(Make sure you open the inner folder containing `README.md`, `workflows/`, `data/`, `streamlit_app/`, etc. — not a double-nested folder!)*

---

## Part 2 — Publish to GitHub Using GitHub Desktop

1. Open **GitHub Desktop** and sign in to your GitHub account (**File -> Options -> Accounts**).
2. Click **File -> Add local repository...**
   - Browse to your extracted **`supply-chain-disruption-recovery-agent`** folder.
   - GitHub Desktop will say: *"This directory does not appear to be a Git repository. Would you like to create a repository here instead?"*
   - Click **Create a repository**.
3. Configure the new repository dialog:
   - **Name:** `supply-chain-disruption-recovery-agent` *(recommended)*
   - **Description:** `Multi-agent Supply Chain Disruption Recovery AI with n8n, 5 LLM providers, Databricks SQL, Slack HITL approval loop, Google Sheets audit trail, and Streamlit workbench.`
   - **Local Path:** Parent folder containing `supply-chain-disruption-recovery-agent`
   - **Git Ignore:** **None** *(important: `.gitignore` is already included cleanly inside your folder!)*
   - **License:** **None** *(important: `LICENSE` (MIT) is already included!)*
   - Click **Create Repository**.
4. Review the **Changes** tab on the left in GitHub Desktop:
   - Verify no personal keys, `.env`, or temporary `.pyc` files appear (`.gitignore` already blocks them).
   - You should see `README.md`, `assets/workflow-demo.gif`, `assets/workflow-demo.mp4`, 7 workflows in `workflows/`, 12 CSVs in `data/`, `sql/`, `docs/`, `evals/`, `tests/`, and `streamlit_app/`.
5. Commit your initial snapshot:
   - Summary (bottom-left): `feat: initial release of multi-agent supply chain recovery system (v2)`
   - Click **Commit to main**.
6. Publish to GitHub:
   - Click the blue **Publish repository** button at the top bar.
   - Uncheck **"Keep this code private"** if you want recruiters and LinkedIn visitors to view your portfolio repo publicly.
   - Click **Publish repository**.

---

## Part 3 — Polish Your GitHub Repository Page (2 Minutes)

Once published, click **Repository -> View on GitHub** in GitHub Desktop:

1. Check **`README.md`** renders cleanly — the animated workflow demo (`assets/workflow-demo.gif`), architecture table, Slack approval screenshot, and Google Sheets audit screenshot will automatically appear on the homepage!
2. On the top-right **About** section (gear icon):
   - Add **Website** (optional Streamlit Community Cloud URL if you deploy `streamlit_app/app.py` later).
   - Add **Topics** (comma/space tags):
     `agentic-ai` `multi-agent-systems` `n8n` `databricks-sql` `slack-bot` `human-in-the-loop` `streamlit` `supply-chain` `llm-orchestration`

### Optional Bonus: Deploy Free Live Streamlit App
1. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
2. Click **Create app** -> select your `supply-chain-disruption-recovery-agent` repository.
3. Set **Main file path** to `streamlit_app/app.py` -> **Deploy**.
4. Paste your live Streamlit link into the GitHub **About** section and top of `README.md`!

---

## Part 4 — Sharing on LinkedIn (Upload `workflow-demo.mp4` Natively!)

LinkedIn gives native MP4 videos much higher reach and autoplay quality than static images:

1. Start a new LinkedIn post and click the **Video** upload icon.
2. Select **`assets/workflow-demo.mp4`** from your extracted repository folder (`1280x720`, 14.5s HD animated n8n workflow walkthrough).
3. You can also attach carousel slides exported from `docs/AgenticAI_SupplyChain_FinalDeliverable.pptx` or screenshot `assets/n8n-orchestrator-canvas.jpg`.
4. Include a concise post highlight covering:
   - **Problem:** Slow, manual supply chain disruption triage across fragmented ERP/warehouse tables.
   - **Solution:** Hierarchical **1 Manager + 5 Specialist Multi-LLM Agentic AI** built in **n8n**, grounded via read-only **Databricks SQL** (`1,599` rows / `12` tables), governed by **Slack `sendAndWait` Human-in-the-Loop approval** + **Google Sheets audit logging** + **3-attempt escalation guard**.
   - **Tech Stack:** OpenAI `gpt-5-mini`, Anthropic `Claude Haiku 4.5`, DeepSeek `v4 Flash`, Gemini `3.1 Flash Lite`, Alibaba `Qwen 3.7 Flash`, Databricks SQL, Slack API, Google Sheets, Streamlit.
   - **Link:** Direct URL to your public GitHub repository (`README.md` + reproducible CSVs & sanitized n8n JSONs included!).
