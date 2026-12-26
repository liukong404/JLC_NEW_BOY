import copy
import io
import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.request
from contextlib import redirect_stdout
from unittest import mock

from agentlens import cli, db, docs, evolve, mcp, search, web

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "fixtures")
CARDS = os.path.join(FIX, "handbook_board", "cards.json")
MANUALS = os.path.join(FIX, "handbook_board", "manuals")
HANDBOOKS = os.path.join(ROOT, "docs", "handbook")
SKILL = os.path.join(ROOT, "skills", "agentlens")
RUNS = os.path.join(ROOT, "examples", "skill_regression", "runs")
REG = os.path.join(ROOT, "examples", "skill_regression.json")


def _sync(db_path: str, **kw) -> dict:
    params = dict(runs=[RUNS], handbooks=[HANDBOOKS], cards=[CARDS], skills=[SKILL], root=ROOT, embedder="hashed")
    params.update(kw)
    return db.sync_db(db_path, **params)


class DbTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = os.path.join(cls.tmp.name, "agentlens.db")
        cls.sync = _sync(cls.db_path)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_sync_tables_counts_and_verify_pass(self):
        rep = self.sync
        self.assertEqual(rep["format"], db.SYNC_FORMAT)
        self.assertEqual(len(rep["cards"]), 1)
        self.assertEqual(rep["cards"][0]["cards"], 14)
        self.assertEqual(len(rep["handbooks"]), 2)
        self.assertEqual(len(rep["skills"]), 1)
        self.assertGreaterEqual(len(rep["runs"]), 3)
        s = rep["search"]
        self.assertGreaterEqual(s["docs"], 14 + 14 + 9)
        self.assertEqual(s["embeddings"], s["docs"])
        self.assertEqual(s["embed_model"], search.EMBED_MODEL)
        self.assertEqual(s["by_kind"]["card"], 14)
        self.assertEqual(s["by_kind"]["skill_rule"], 9)
        counts = rep["tables"]
        self.assertEqual(counts["knowledge_cards"], 14)
        self.assertEqual(counts["handbook_checks"], 14)
        self.assertEqual(counts["skill_ledger"], 3)
        self.assertEqual(counts["search_fts"], counts["search_docs"])
        ver = db.verify_db(self.db_path, root=ROOT)
        self.assertEqual(ver["status"], "PASS", ver["issues"][:3])
        self.assertEqual(ver["issues"], [])

    def test_query_tables_filters_and_errors(self):
        rep = db.query_db(self.db_path, "knowledge_cards", filters={"component": "U1"})
        self.assertEqual(rep["count"], 5)
        self.assertIn("params", rep["rows"][0])
        fails = db.query_db(self.db_path, "handbook_checks", filters={"status": "FAIL"})
        self.assertEqual(fails["count"], 5)
        self.assertEqual({r["code"] for r in fails["rows"]}, {
            "I2C_PULLUP_MISSING", "LDO_ENABLE_FLOATING", "LDO_OUTPUT_CAP_MISSING",
            "MCU_DECOUPLING_MISSING", "MCU_IO_OVER_VOLTAGE",
        })
        ledger = db.query_db(self.db_path, "skill_ledger")
        self.assertEqual([r["decision"] for r in ledger["rows"]], ["ADOPT", "ADOPT", "REJECT"])
        runs = db.query_db(self.db_path, "runs")
        self.assertTrue(any(r["verify_status"] == "FAIL" for r in runs["rows"]))
        with self.assertRaises(ValueError):
            db.query_db(self.db_path, "nope")
        with self.assertRaises(ValueError):
            db.query_db(self.db_path, "runs", filters={"no_such_col": "x"})

    def test_verify_detects_tamper(self):
        db2 = os.path.join(self.tmp.name, "tamper.db")
        shutil.copyfile(self.db_path, db2)
        conn = db.connect(db2)
        conn.execute("UPDATE knowledge_cards SET quote=? WHERE card_id=?", ("tampered quote", "mcu-io-voltage"))
        conn.commit()
        conn.close()
        ver = db.verify_db(db2, root=ROOT)
        self.assertEqual(ver["status"], "FAIL")
        self.assertTrue(any("card quote hash mismatch" in i for i in ver["issues"]), ver["issues"])

        db3 = os.path.join(self.tmp.name, "tamper_fts.db")
        shutil.copyfile(self.db_path, db3)
        conn = db.connect(db3)
        conn.execute("DELETE FROM search_fts WHERE id='card:mcu-io-voltage'")
        conn.commit()
        conn.close()
        ver = db.verify_db(db3, root=ROOT)
        self.assertEqual(ver["status"], "FAIL")
        self.assertTrue(any("search_fts out of sync" in i for i in ver["issues"]), ver["issues"])

    def test_verify_missing_db(self):
        res = db.verify_db(os.path.join(self.tmp.name, "nope.db"), root=ROOT)
        self.assertEqual(res["status"], "FAIL")

    def test_cli_db_sync_query_verify_stats(self):
        dbp = os.path.join(self.tmp.name, "cli.db")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["db", "sync", "--db", dbp, "--runs", RUNS, "--handbooks", HANDBOOKS, "--cards", CARDS, "--skills", SKILL, "--root", ROOT, "--json"])
        self.assertEqual(rc, 0, buf.getvalue()[:300])
        rep = json.loads(buf.getvalue())
        self.assertEqual(rep["search"]["by_kind"]["card"], 14)
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["db", "query", "--db", dbp, "--table", "knowledge_cards", "--where", "category=i2c", "--json"])
        self.assertEqual(rc, 0)
        q = json.loads(buf.getvalue())
        self.assertEqual(q["count"], 2)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["db", "verify", "--db", dbp, "--root", ROOT, "--json"]), 0)
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["db", "stats", "--db", dbp, "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(buf.getvalue())["counts"]["search_docs"], rep["search"]["docs"])
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["db", "query", "--db", dbp, "--table", "nope", "--json"])
        self.assertEqual(rc, 2)


class SearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = os.path.join(cls.tmp.name, "search.db")
        _sync(cls.db_path)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_embedder_deterministic_and_roundtrip(self):
        a = search.embed_text("I2C 上拉电阻 5V pull-up")
        b = search.embed_text("I2C 上拉电阻 5V pull-up")
        c = search.embed_text("LDO 输出电容")
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertAlmostEqual(sum(x * x for x in a), 1.0, places=5)
        blob = search.pack_vector(a)
        back = search.unpack_vector(blob, search.EMBED_DIM)
        self.assertEqual(len(back), search.EMBED_DIM)
        self.assertAlmostEqual(search.cosine(a, back), 1.0, places=4)
        self.assertEqual(search.unpack_vector(b"xx"), None)

    def test_hybrid_search_cards_with_citation_gate(self):
        res = search.search_db(self.db_path, "I2C 上拉电阻 5V", kind="card", top_k=5, root=ROOT)
        self.assertEqual(res["format"], search.SEARCH_FORMAT)
        self.assertEqual(res["backend"]["vector"], "sqlite-blob-cosine")
        self.assertGreater(res["count"], 0)
        top = res["hits"][0]
        self.assertEqual(top["ref_id"], "mcu-i2c-pullup")
        self.assertTrue(top["citation_gate"]["ok"], top["citation_gate"])
        self.assertTrue(top["citation_gate"]["applicable"])
        self.assertIsNotNone(top["vector_score"])
        self.assertIsNotNone(top["lexical_rank"])
        self.assertEqual(top["quote_sha256"], docs.sha256_text(top["quote"]))
        self.assertEqual(top["doc_path"], "fixtures/handbook_board/manuals/mcu_datasheet.md")
        # every manual hit carries page/section/quote/hashes and passes the verbatim gate
        for h in res["hits"]:
            self.assertTrue(h["citation_gate"]["ok"], h)
            self.assertIsInstance(h["page"], int)
            self.assertTrue(h["section"].startswith("§"))
            self.assertEqual(len(h["doc_sha256"]), 64)

    def test_short_cjk_query_and_other_kinds_and_modes(self):
        # 2-char CJK query has no trigram token -> LIKE/embedding fallback
        res = search.search_db(self.db_path, "上拉", kind="card", top_k=3, root=ROOT)
        self.assertGreater(res["count"], 0)
        self.assertIn("mcu-i2c-pullup", [h["ref_id"] for h in res["hits"]])
        # handbook check recall
        res = search.search_db(self.db_path, "LDO 输出电容缺失", kind="handbook_check", top_k=5, root=ROOT)
        self.assertIn("LDO_OUTPUT_CAP_MISSING", [h["meta"]["code"] for h in res["hits"]])
        # similar failure traces (no citation -> gate not applicable)
        res = search.search_db(self.db_path, "网表漂移", kind="failure", top_k=5, root=ROOT)
        self.assertGreater(res["count"], 0)
        self.assertEqual(res["hits"][0]["meta"]["failure_id"], "NETLIST_DRIFT")
        self.assertFalse(res["hits"][0]["citation_gate"]["applicable"])
        self.assertIsNone(res["hits"][0]["citation_gate"]["ok"])
        # skill rule recall with skill/manual citation gate
        res = search.search_db(self.db_path, "网表漂移 回滚", kind="skill_rule", top_k=5, root=ROOT)
        self.assertIn("R-NETLIST-DRIFT", [h["ref_id"] for h in res["hits"]])
        for h in res["hits"]:
            self.assertTrue(h["citation_gate"]["ok"], h)
        # modes
        r_fts = search.search_db(self.db_path, "I2C pull-up", kind="card", mode="fts", root=ROOT)
        self.assertGreater(r_fts["count"], 0)
        r_vec = search.search_db(self.db_path, "I2C pull-up", kind="card", mode="vector", root=ROOT)
        self.assertGreater(r_vec["count"], 0)
        with self.assertRaises(ValueError):
            search.search_db(self.db_path, "x", mode="bad")

    def test_citation_gate_detects_tampered_hit(self):
        res = search.search_db(self.db_path, "I2C 上拉电阻 5V", kind="card", top_k=1, root=ROOT)
        hit = res["hits"][0]
        bad = copy.deepcopy(hit)
        bad["quote"] = "SDA and SCL may be left floating forever."
        gate = search.verify_hit(bad, root=ROOT)
        self.assertFalse(gate["ok"])
        self.assertIn("quote_sha256", gate["reason"])
        bad2 = copy.deepcopy(hit)
        bad2["quote_sha256"] = docs.sha256_text(bad2["quote"])
        bq = "SDA and SCL may be left floating forever."
        bad2["quote"] = bq
        bad2["quote_sha256"] = docs.sha256_text(bq)
        gate2 = search.verify_hit(bad2, root=ROOT)
        self.assertFalse(gate2["ok"])
        self.assertIn("未在文档正文中逐字出现", gate2["reason"])
        bad3 = copy.deepcopy(hit)
        bad3["doc_sha256"] = "0" * 64
        gate3 = search.verify_hit(bad3, root=ROOT)
        self.assertFalse(gate3["ok"])
        self.assertIn("doc_sha256", gate3["reason"])
        bad4 = copy.deepcopy(hit)
        bad4["doc_path"] = "fixtures/handbook_board/manuals/missing.md"
        gate4 = search.verify_hit(bad4, root=ROOT)
        self.assertFalse(gate4["ok"])
        self.assertIn("不存在", gate4["reason"])

    def _baseline_skill(self, d: str) -> str:
        rules = json.load(open(os.path.join(SKILL, "rules.json"), encoding="utf-8"))
        base = [copy.deepcopy(r) for r in rules["rules"] if (r.get("provenance") or {}).get("origin") == "baseline"]
        sd = os.path.join(d, "skill")
        os.makedirs(sd)
        with open(os.path.join(sd, "rules.json"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps({"format": evolve.RULES_FORMAT, "skill": "agentlens", "version": "0.1.0", "rules": base}, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        text = open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()
        block = evolve.extract_rules_block(text)
        if block:
            text = text.replace(block, "").rstrip() + "\n"
        with open(os.path.join(sd, "SKILL.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        return sd

    def test_propose_requires_citation_and_regression_gates(self):
        sd = self._baseline_skill(self.tmp.name)
        rep = search.propose(
            self.db_path, "MCU_IO_OVER_VOLTAGE", query="IO 电压 过压 5V", cards_path=CARDS,
            skill_dir=sd, regression_manifest=REG, root=ROOT, top_k=2,
        )
        self.assertEqual(rep["format"], search.PROPOSE_FORMAT)
        self.assertEqual(rep["verdict"], "ADOPT_CANDIDATE")
        best = rep["best"]
        self.assertEqual(best["rule"]["id"], "R-MCU-IO-OVER-VOLTAGE")
        self.assertTrue(best["citation_gate"]["ok"])
        self.assertTrue(best["regression_gate"]["ok"])
        self.assertTrue(best["regression_gate"]["no_regression"])
        self.assertTrue(best["regression_gate"]["improved"])
        self.assertEqual(best["recall"]["ref_id"], "mcu-io-voltage")
        self.assertEqual(best["recall"]["id"], "card:mcu-io-voltage")
        # actual adoption still goes through evolve (byte-identical rules.json gate)
        self.assertEqual(evolve.evolve(sd, os.path.join(ROOT, "examples", "skill_regression", "cases", "flawed_board.json"), REG, cards_path=CARDS, apply=False, root=ROOT)["decision"] in ("ADOPT",), True)

    def test_propose_fail_closed(self):
        sd = self._baseline_skill(os.path.join(self.tmp.name, "b2"))
        # unknown code -> no fabricated citation
        rep = search.propose(self.db_path, "FORMAT_INVALID", query="格式错误", cards_path=CARDS, skill_dir=sd, regression_manifest=REG, root=ROOT)
        self.assertEqual(rep["verdict"], "NO_CANDIDATE")
        self.assertTrue(rep["reason"].startswith("NO_CARD"))
        # tampered card quote -> citation gate rejects
        cards_doc = docs.load_cards(CARDS)
        bad = copy.deepcopy(cards_doc)
        for c in bad["cards"]:
            if c["id"] == "mcu-io-voltage":
                c["quote"] = "Unrelated quote that is not in the manual."
                c["quote_sha256"] = docs.sha256_text(c["quote"])
        bad_path = os.path.join(self.tmp.name, "bad_cards.json")
        with open(bad_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(bad, ensure_ascii=False))
        rep2 = search.propose(self.db_path, "MCU_IO_OVER_VOLTAGE", query="IO 电压 过压 5V", cards_path=bad_path, skill_dir=sd, regression_manifest=REG, root=ROOT, top_k=1)
        self.assertEqual(rep2["verdict"], "REJECT_CITATION_GATE")
        self.assertFalse(rep2["best"]["citation_gate"]["ok"])
        self.assertIn("未在文档正文中逐字出现", rep2["best"]["citation_gate"]["reason"])
        # missing regression/skill -> fail-closed (needs regression gate)
        rep3 = search.propose(self.db_path, "MCU_IO_OVER_VOLTAGE", query="IO 电压 过压 5V", cards_path=CARDS, root=ROOT, top_k=1)
        self.assertEqual(rep3["verdict"], "NEEDS_REGRESSION_GATE")

    def test_regression_gate_rejects_overbroad_rule(self):
        sd = self._baseline_skill(os.path.join(self.tmp.name, "b3"))
        rule = {
            "id": "R-MCU-IO-OVER-VOLTAGE",
            "code": "MCU_IO_OVER_VOLTAGE",
            "title": "overbroad",
            "advice": "fires on unrelated drift",
            "when": {"codes_any": ["MCU_IO_OVER_VOLTAGE", "NETLIST_DRIFT"]},
            "citation": {"kind": "manual"},
            "provenance": {},
        }
        gate = search._regression_gate(rule, sd, REG, ROOT)
        self.assertTrue(gate["evaluated"])
        self.assertFalse(gate["ok"])
        self.assertFalse(gate["no_regression"])
        reg = {r["id"]: r for r in gate["regressions"]}
        self.assertIn("tc2-naive", reg)
        self.assertIn("MCU_IO_OVER_VOLTAGE", reg["tc2-naive"]["new_false_positives"])

    def test_cli_search_query_and_propose(self):
        sd = self._baseline_skill(os.path.join(self.tmp.name, "b4"))
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["search", "query", "--db", self.db_path, "--q", "I2C 上拉电阻", "--kind", "card", "--top-k", "2", "--root", ROOT, "--json"])
        self.assertEqual(rc, 0, buf.getvalue()[:300])
        rep = json.loads(buf.getvalue())
        self.assertGreater(rep["count"], 0)
        self.assertTrue(rep["hits"][0]["citation_gate"]["ok"])
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["search", "propose", "--db", self.db_path, "--code", "MCU_IO_OVER_VOLTAGE", "--q", "IO 电压 过压 5V", "--cards", CARDS, "--skill", sd, "--regression", REG, "--root", ROOT, "--json"])
        self.assertEqual(rc, 0, buf.getvalue()[:300])
        rep = json.loads(buf.getvalue())
        self.assertEqual(rep["verdict"], "ADOPT_CANDIDATE")
        with redirect_stdout(io.StringIO()):
            rc = cli.main(["search", "propose", "--db", self.db_path, "--code", "FORMAT_INVALID", "--cards", CARDS, "--root", ROOT, "--json"])
        self.assertEqual(rc, 1)

    def test_mcp_db_and_search_tools(self):
        tools = mcp.handle_message({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        names = [t["name"] for t in tools["result"]["tools"]]
        for n in ("agentlens_db_query", "agentlens_search", "agentlens_propose_rule"):
            self.assertIn(n, names)
        resp = mcp.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "agentlens_search", "arguments": {"db": self.db_path, "query": "I2C 上拉电阻", "kind": "card", "top_k": 2, "root": ROOT}}})
        payload = json.loads(resp["result"]["content"][0]["text"])
        self.assertFalse(resp["result"]["isError"])
        self.assertGreater(payload["count"], 0)
        self.assertTrue(payload["hits"][0]["citation_gate"]["ok"])
        resp = mcp.handle_message({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "agentlens_db_query", "arguments": {"db": self.db_path, "table": "handbook_checks", "filters": {"status": "FAIL"}, "limit": 10}}})
        payload = json.loads(resp["result"]["content"][0]["text"])
        self.assertFalse(resp["result"]["isError"])
        self.assertEqual(payload["count"], 5)
        resp = mcp.handle_message({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "agentlens_search", "arguments": {"db": self.db_path, "query": "x", "kind": "card"}}})
        self.assertFalse(resp["result"]["isError"])

    def test_web_db_endpoints(self):
        runs_tmp = os.path.join(self.tmp.name, "runs_ui")
        os.makedirs(runs_tmp, exist_ok=True)
        srv = web.create_server(runs_tmp, port=0, db_path=self.db_path, root=ROOT)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            def get_json(path):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=10) as r:
                    return r.status, json.loads(r.read().decode("utf-8"))

            status, summary = get_json("/api/db/summary")
            self.assertEqual(status, 200)
            self.assertEqual(summary["format"], "agentlens-ui-db-summary-v1")
            self.assertEqual(summary["counts"]["knowledge_cards"], 14)
            status, res = get_json("/api/db/search?q=I2C%20%E4%B8%8A%E6%8B%89&kind=card&top_k=2")
            self.assertEqual(status, 200)
            self.assertTrue(res["ok"])
            self.assertGreater(res["count"], 0)
            self.assertTrue(res["hits"][0]["citation_gate"]["ok"])
            status, cards_rep = get_json("/api/db/cards?limit=2")
            self.assertEqual(status, 200)
            self.assertEqual(cards_rep["count"], 2)
            status, checks_rep = get_json("/api/db/checks?status=FAIL&limit=10")
            self.assertEqual(status, 200)
            self.assertEqual(checks_rep["count"], 5)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
