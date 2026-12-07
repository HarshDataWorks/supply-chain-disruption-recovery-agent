"""Repository integrity, workflow sanitization, data FK, docs, and Streamlit validation suite."""

from __future__ import annotations

import ast
import csv
import json
import py_compile
import re
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

EXPECTED_TABLE_COUNTS = {
    "suppliers": 20,
    "products": 45,
    "bom": 36,
    "purchase_orders": 301,
    "supplier_shipments": 280,
    "inventory": 135,
    "production_orders": 202,
    "customer_sla": 50,
    "customer_orders": 453,
    "alternative_suppliers": 21,
    "transport_options": 10,
    "disruption_events": 46,
}


class TestSupplyChainRepo(unittest.TestCase):
    def test_workflows_valid_and_sanitized(self) -> None:
        wf_files = sorted((ROOT / "workflows").glob("*.json"))
        self.assertEqual(len(wf_files), 7)
        secret_pat = re.compile(
            r"(xoxb-|sk-[A-Za-z0-9]{20,}|dapi[a-f0-9]{20,}|dbc-[a-z0-9-]+\.cloud\.databricks\.com|"
            r"1p3531f3a6f75983|C0AJP6386M0|U0CQRFQGTNC|7c768e08710fc631|AIza[0-9A-Za-z\-_]{20,})"
        )
        for wf in wf_files:
            raw = wf.read_text(encoding="utf-8")
            self.assertIsNone(secret_pat.search(raw), f"Credential pattern found in {wf.name}")
            data = json.loads(raw)
            names = {n["name"] for n in data["nodes"]}
            for src, conns in data.get("connections", {}).items():
                self.assertIn(src, names, f"Connection source missing node: {src} in {wf.name}")
                for branch_groups in conns.values():
                    for grp in branch_groups:
                        for target in grp:
                            self.assertIn(target["node"], names, f"Broken edge target {target['node']} in {wf.name}")

    def test_orchestrator_loop_fixes(self) -> None:
        orch = json.loads((ROOT / "workflows" / "Orchestrator.json").read_text(encoding="utf-8"))
        nodes = {n["name"]: n for n in orch["nodes"]}
        self.assertEqual(len(nodes), 30)
        for nm in ("Action Executed (Simulated)", "Plan Rejected"):
            txt = json.dumps(nodes[nm])
            self.assertIn(".last()", txt)
            self.assertNotIn(".item", txt)
        self.assertIn("replace(/<@[^>]+>\\\\s*/g, '')", json.dumps(nodes["Prepare Re-plan"]))
        dec = [v for v in nodes["Send Approval to Slack"]["parameters"]["formFields"]["values"] if v["fieldLabel"] == "Decision"][0]
        self.assertTrue(dec.get("requiredField"))

    def test_datasets_mirrored_counts_and_fk_integrity(self) -> None:
        total = 0
        tables: dict[str, list[dict[str, str]]] = {}
        for tbl, exp_count in EXPECTED_TABLE_COUNTS.items():
            p_main = ROOT / "data" / f"{tbl}.csv"
            p_app = ROOT / "streamlit_app" / "data" / f"{tbl}.csv"
            self.assertTrue(p_main.exists(), f"Missing {p_main}")
            self.assertTrue(p_app.exists(), f"Missing {p_app}")
            self.assertEqual(p_main.read_bytes(), p_app.read_bytes(), f"Mirror mismatch on {tbl}.csv")
            with p_main.open(newline="", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), exp_count, f"Row count mismatch in {tbl}.csv")
            tables[tbl] = rows
            total += len(rows)
        self.assertEqual(total, 1599)

        sup_ids = {r["supplier_id"] for r in tables["suppliers"]}
        prod_ids = {r["product_id"] for r in tables["products"]}
        po_ids = {r["po_id"] for r in tables["purchase_orders"]}
        cust_ids = {r["customer_id"] for r in tables["customer_sla"]}

        self.assertTrue(all(r["component_id"] in prod_ids and r["parent_product_id"] in prod_ids for r in tables["bom"]))
        self.assertTrue(all(r["supplier_id"] in sup_ids and r["component_id"] in prod_ids for r in tables["purchase_orders"]))
        self.assertTrue(all(r["po_id"] in po_ids for r in tables["supplier_shipments"]))
        self.assertTrue(all(r["component_id"] in prod_ids for r in tables["inventory"]))
        self.assertTrue(all(r["product_id"] in prod_ids for r in tables["production_orders"]))
        self.assertTrue(all(r["customer_id"] in cust_ids and r["product_id"] in prod_ids for r in tables["customer_orders"]))
        self.assertTrue(all(r["supplier_id"] in sup_ids and r["component_id"] in prod_ids for r in tables["alternative_suppliers"]))

    def test_sql_ddl_covers_all_tables(self) -> None:
        ddl = (ROOT / "sql" / "databricks_ddl.sql").read_text(encoding="utf-8")
        for tbl in EXPECTED_TABLE_COUNTS:
            self.assertIn(f"prp.prp_project3.{tbl}", ddl)

    def test_streamlit_syntax_and_clean_v2_references(self) -> None:
        app_py = ROOT / "streamlit_app" / "app.py"
        du_py = ROOT / "streamlit_app" / "data_utils.py"
        for pyf in (app_py, du_py):
            src = pyf.read_text(encoding="utf-8")
            ast.parse(src, filename=str(pyf))
            py_compile.compile(str(pyf), doraise=True)
            self.assertNotIn("gpt-oss-120b", src)
            self.assertNotIn("snowflake-connector", src)
            self.assertNotIn("Groq", src)

        app_src = app_py.read_text(encoding="utf-8")
        self.assertIn("Databricks SQL", app_src)
        self.assertIn("DeepSeek", app_src)
        self.assertIn("Google Sheets", app_src)

        reqs = (ROOT / "streamlit_app" / "requirements.txt").read_text(encoding="utf-8")
        self.assertNotIn("requests", reqs)

    def test_deliverables_and_media_exist_and_valid(self) -> None:
        for rel in (
            "assets/n8n-orchestrator-canvas.jpg",
            "assets/slack-approval-prompt.jpg",
            "assets/google-sheets-action-log.png",
            "assets/workflow-demo.mp4",
            "assets/workflow-demo.gif",
            "docs/Agentic_AI_SupplyChain_User_Guide.pdf",
            "docs/AgenticAI_SupplyChain_FinalDeliverable.pptx",
            "docs/USER_GUIDE.md",
            "docs/ARCHITECTURE_WORKING.md",
            "docs/SETUP_AND_IMPORT_GUIDE.md",
            "docs/GITHUB_DESKTOP_UPLOAD_GUIDE.md",
            "docs/google_sheet_action_log_template.csv",
            "docs/sample_disruption_prompts.txt",
        ):
            p = ROOT / rel
            self.assertTrue(p.exists() and p.stat().st_size > 0, f"Missing or empty {rel}")

        pdf_bytes = (ROOT / "docs" / "Agentic_AI_SupplyChain_User_Guide.pdf").read_bytes()
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))

        pptx_path = ROOT / "docs" / "AgenticAI_SupplyChain_FinalDeliverable.pptx"
        with zipfile.ZipFile(pptx_path, "r") as z:
            self.assertIsNone(z.testzip())
            for nm in z.namelist():
                if nm.endswith(".xml") or nm.endswith(".rels"):
                    ET.fromstring(z.read(nm))

    def test_readme_links_resolve(self) -> None:
        readme = ROOT / "README.md"
        self.assertTrue(readme.exists())
        txt = readme.read_text(encoding="utf-8")
        self.assertIn("assets/workflow-demo.gif", txt)
        links = re.findall(r"\[[^\]]+\]\(([^)]+)\)", txt)
        for link in links:
            if link.startswith(("http://", "https://", "#", "mailto:")):
                continue
            target = (ROOT / link.split("#")[0]).resolve()
            self.assertTrue(target.exists(), f"Broken README link: {link}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
