import copy
import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from agentlens import cli, docs, evolve

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "skills", "agentlens")
CARDS = os.path.join(ROOT, "fixtures", "handbook_board", "cards.json")
REG = os.path.join(ROOT, "examples", "skill_regression.json")
REG_REJECT = os.path.join(ROOT, "examples", "skill_regression_reject.json")
CASES = os.path.join(ROOT, "examples", "skill_regression", "cases")

FLAW_CODES = [
    "I2C_PULLUP_MISSING",
    "LDO_ENABLE_FLOATING",
    "LDO_OUTPUT_CAP_MISSING",
    "MCU_DECOUPLING_MISSING",
    "MCU_IO_OVER_VOLTAGE",
]


def _strip_block(text: str) -> str:
    beg, end = evolve.BLOCK_BEGIN, evolve.BLOCK_END
    if beg in text and end in text:
        s = text.index(beg)
        e = text.index(end, s) + len(end)
        return text[:s].rstrip() + "\n"
    return text


def _baseline_rules() -> dict:
    rules = json.load(open(os.path.join(SKILL, "rules.json"), encoding="utf-8"))
    base = [copy.deepcopy(r) for r in rules["rules"] if (r.get("provenance") or {}).get("origin") == "baseline"]
    return {"format": evolve.RULES_FORMAT, "skill": "agentlens", "version": "0.1.0", "rules": base}


def _make_baseline_skill(d: str) -> str:
    sd = os.path.join(d, "skill")
    os.makedirs(sd)
    with open(os.path.join(sd, "rules.json"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(_baseline_rules(), ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    text = open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()
    with open(os.path.join(sd, "SKILL.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(_strip_block(text))
    return sd


class EvolveTests(unittest.TestCase):
    def test_committed_skill_eval_and_verify(self):
        rules = evolve.load_skill(SKILL)
        self.assertEqual(rules["version"], "0.3.0")
        self.assertEqual(len(rules["rules"]), 9)
        cases = evolve.load_regression(REG, root=ROOT)
        self.assertEqual([c["id"] for c in cases], ["clean-board", "flawed-board", "tc1-clean", "tc2-naive"])
        res = evolve.evaluate_cases(rules, cases)
        self.assertEqual(res["metrics"]["covered_total"], 7)
        self.assertEqual(res["metrics"]["expected_total"], 7)
        self.assertEqual(res["metrics"]["false_positives"], 0)
        self.assertTrue(res["metrics"]["all_ok"])
        ver = evolve.verify_skill(SKILL, root=ROOT)
        self.assertEqual(ver["status"], "PASS", ver["issues"])
        self.assertEqual((ver["rules"], ver["ledger_entries"], ver["version"]), (9, 3, "0.3.0"))
        entries = evolve.load_ledger(SKILL)
        self.assertEqual([e["decision"] for e in entries], ["ADOPT", "ADOPT", "REJECT"])
        prev = evolve.GENESIS
        for e in entries:
            self.assertEqual(e["prev_hash"], prev)
            self.assertEqual(evolve._ledger_entry_hash(e), e["hash"])
            prev = e["hash"]
        self.assertEqual(entries[0]["adopted_rules"], ["R-NETLIST-DRIFT"])
        self.assertEqual(sorted(entries[1]["adopted_rules"]), sorted("R-" + c.replace("_", "-") for c in FLAW_CODES))
        self.assertEqual(entries[2]["adopted_rules"], [])
        self.assertTrue(entries[2]["rejected_candidates"][0]["reason"].startswith("NO_CITATION"))
        for r in rules["rules"]:
            ok, why = evolve.validate_citation(r, ROOT, skill_dir=SKILL)
            self.assertTrue(ok, f"{r['id']}: {why}")

    def test_baseline_eval_adopt_flow(self):
        with tempfile.TemporaryDirectory() as d:
            sd = _make_baseline_skill(d)
            cases = evolve.load_regression(REG, root=ROOT)
            base = evolve.evaluate_cases(evolve.load_skill(sd), cases)
            self.assertEqual(base["metrics"]["covered_total"], 1)
            self.assertEqual(base["metrics"]["false_positives"], 0)
            self.assertEqual(evolve.verify_skill(sd, root=ROOT)["status"], "PASS")

            rep1 = evolve.evolve(sd, os.path.join(CASES, "tc2_naive.json"), REG, cards_path=CARDS, apply=True, root=ROOT)
            self.assertEqual(rep1["decision"], "ADOPT")
            self.assertEqual((rep1["from_version"], rep1["to_version"]), ("0.1.0", "0.2.0"))
            self.assertEqual(rep1["adopted_rules"], ["R-NETLIST-DRIFT"])
            self.assertTrue(rep1["gates"]["citation_gate"]["ok"])
            self.assertTrue(rep1["gates"]["regression_gate"]["no_regression"])
            self.assertEqual((rep1["regression"]["before"]["covered_total"], rep1["regression"]["after"]["covered_total"]), (1, 2))
            r1 = evolve.load_skill(sd)
            self.assertEqual((r1["version"], len(r1["rules"])), ("0.2.0", 4))
            rule = [r for r in r1["rules"] if r["id"] == "R-NETLIST-DRIFT"][0]
            self.assertEqual((rule["code"], rule["citation"]["kind"]), ("NETLIST_DRIFT", "skill"))
            self.assertEqual(rule["provenance"]["from_case"], "tc2-naive")
            self.assertTrue(os.path.exists(os.path.join(sd, "rules", "R-NETLIST-DRIFT.md")))
            md = open(os.path.join(sd, "SKILL.md"), encoding="utf-8").read()
            self.assertIn("R-NETLIST-DRIFT", md)
            self.assertIn("generated from rules.json v0.2.0", md)
            self.assertEqual(evolve.verify_skill(sd, root=ROOT)["status"], "PASS")

            rep2 = evolve.evolve(sd, os.path.join(CASES, "flawed_board.json"), REG, cards_path=CARDS, apply=True, root=ROOT)
            self.assertEqual(rep2["decision"], "ADOPT")
            self.assertEqual((rep2["from_version"], rep2["to_version"]), ("0.2.0", "0.3.0"))
            self.assertEqual(sorted(rep2["adopted_rules"]), sorted("R-" + c.replace("_", "-") for c in FLAW_CODES))
            after = evolve.evaluate_cases(evolve.load_skill(sd), cases)
            self.assertTrue(after["metrics"]["all_ok"])
            self.assertEqual((after["metrics"]["covered_total"], after["metrics"]["false_positives"]), (7, 0))
            r2 = evolve.load_skill(sd)
            self.assertEqual(len(r2["rules"]), 9)
            for rule in r2["rules"]:
                if (rule.get("provenance") or {}).get("from_case") == "flawed-board":
                    c = rule["citation"]
                    self.assertEqual(c["kind"], "manual")
                    ok, why = evolve.validate_citation(rule, ROOT, skill_dir=sd)
                    self.assertTrue(ok, why)
                    self.assertEqual(c["quote_sha256"], docs.sha256_text(c["quote"]))
                    self.assertIsInstance(c["page"], int)
            ver = evolve.verify_skill(sd, root=ROOT)
            self.assertEqual(ver["status"], "PASS", ver["issues"])
            self.assertEqual(ver["ledger_entries"], 2)
            ch = open(os.path.join(sd, "CHANGELOG.md"), encoding="utf-8").read()
            self.assertIn("## v0.2.0", ch)
            self.assertIn("## v0.3.0", ch)
            self.assertIn("coverage 2/7 → 7/7", ch)

            # nothing new to learn from the same target -> REJECT, no version bump
            rep3 = evolve.evolve(sd, os.path.join(CASES, "flawed_board.json"), REG, cards_path=CARDS, apply=True, root=ROOT)
            self.assertEqual(rep3["decision"], "REJECT")
            self.assertEqual(evolve.load_skill(sd)["version"], "0.3.0")
            entries = evolve.load_ledger(sd)
            self.assertEqual([e["decision"] for e in entries], ["ADOPT", "ADOPT", "REJECT"])
            self.assertEqual(evolve.verify_skill(sd, root=ROOT)["status"], "PASS")

    def test_reject_without_citation_keeps_skill_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            sd = _make_baseline_skill(d)
            before = open(os.path.join(sd, "rules.json"), encoding="utf-8").read()
            rep = evolve.evolve(sd, os.path.join(CASES, "format_invalid.json"), REG_REJECT, cards_path=CARDS, apply=True, root=ROOT)
            self.assertEqual(rep["decision"], "REJECT")
            self.assertIn("TARGET_NOT_COVERED", rep["reason"])
            rejected = {r["code"]: r["reason"] for r in rep["rejected"]}
            self.assertIn("FORMAT_INVALID", rejected)
            self.assertTrue(rejected["FORMAT_INVALID"].startswith("NO_CITATION"))
            self.assertEqual(open(os.path.join(sd, "rules.json"), encoding="utf-8").read(), before)
            self.assertNotIn(evolve.BLOCK_BEGIN, open(os.path.join(sd, "SKILL.md"), encoding="utf-8").read())
            entries = evolve.load_ledger(sd)
            self.assertEqual(len(entries), 1)
            self.assertEqual((entries[0]["decision"], entries[0]["adopted_rules"]), ("REJECT", []))
            self.assertTrue(os.path.exists(os.path.join(sd, entries[0]["evidence"])))
            ver = evolve.verify_skill(sd, root=ROOT)
            self.assertEqual(ver["status"], "PASS", ver["issues"])

    def test_reject_on_evolved_skill_after_adoption(self):
        with tempfile.TemporaryDirectory() as d:
            sd = os.path.join(d, "skill")
            shutil.copytree(SKILL, sd)
            rep = evolve.evolve(sd, os.path.join(CASES, "format_invalid.json"), REG_REJECT, cards_path=CARDS, apply=True, root=ROOT)
            self.assertEqual(rep["decision"], "REJECT")
            self.assertIn("NO_LEGAL_CANDIDATE", rep["reason"])
            self.assertEqual(evolve.load_skill(sd)["version"], "0.3.0")
            entries = evolve.load_ledger(sd)
            self.assertEqual(len(entries), 4)
            self.assertEqual(entries[-1]["decision"], "REJECT")
            ver = evolve.verify_skill(sd, root=ROOT)
            self.assertEqual(ver["status"], "PASS", ver["issues"])

    def test_overbroad_candidate_rejected_by_regression_gate(self):
        with tempfile.TemporaryDirectory() as d:
            sd = _make_baseline_skill(d)

            def broad(code, snapshot, cards_doc, target_case, target_sha, skill_dir, root):
                if code != "NETLIST_DRIFT":
                    return {"code": code, "rule": None, "rejection": f"NO_CITATION: {code}"}
                rule = {
                    "id": "R-NETLIST-DRIFT",
                    "code": "NETLIST_DRIFT",
                    "title": "overbroad rollback rule",
                    "advice": "any rollback-ish failure -> rollback",
                    "when": {"codes_any": ["NETLIST_DRIFT", "LDO_ENABLE_FLOATING"]},
                    "citation": {
                        "kind": "skill",
                        "doc": "skills/agentlens/SKILL.md",
                        "section": "Non-negotiable rules #4",
                        "quote": "On FAIL: roll back to the first-bad-step, fix, re-verify.",
                    },
                    "provenance": {"origin": "evolve", "from_case": target_case, "evidence_sha256": target_sha},
                }
                return {"code": code, "rule": rule, "rejection": None}

            with mock.patch.object(evolve, "build_candidate", side_effect=broad):
                rep = evolve.evolve(sd, os.path.join(CASES, "tc2_naive.json"), REG, cards_path=CARDS, apply=True, root=ROOT)
            self.assertEqual(rep["decision"], "REJECT")
            self.assertIn("REGRESSION", rep["reason"])
            self.assertFalse(rep["gates"]["regression_gate"]["no_regression"])
            reg = {r["id"]: r for r in rep["regression"]["regressions"]}
            self.assertIn("flawed-board", reg)
            self.assertEqual(reg["flawed-board"]["new_false_positives"], ["NETLIST_DRIFT"])
            self.assertEqual(evolve.load_skill(sd)["version"], "0.1.0")
            self.assertEqual(evolve.load_ledger(sd)[0]["decision"], "REJECT")
            self.assertEqual(evolve.verify_skill(sd, root=ROOT)["status"], "PASS")

    def test_verify_detects_tampering(self):
        with tempfile.TemporaryDirectory() as d:
            def fresh(name):
                dst = os.path.join(d, name)
                shutil.copytree(SKILL, dst)
                return dst

            a = fresh("evidence")
            with open(os.path.join(a, "evidence", "evolution-0002.json"), "a", encoding="utf-8") as fh:
                fh.write(" ")
            res = evolve.verify_skill(a, root=ROOT)
            self.assertEqual(res["status"], "FAIL")
            self.assertTrue(any("证据文件缺失或哈希不一致" in i or "证据" in i for i in res["issues"]), res["issues"])

            b = fresh("rules")
            rp = os.path.join(b, "rules.json")
            data = json.load(open(rp, encoding="utf-8"))
            for r in data["rules"]:
                if r["id"] == "R-LDO-ENABLE-FLOATING":
                    r["citation"]["quote"] = "EN may be left floating forever."
            with open(rp, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
            res = evolve.verify_skill(b, root=ROOT)
            self.assertEqual(res["status"], "FAIL")
            self.assertTrue(any("引用校验失败" in i for i in res["issues"]), res["issues"])
            self.assertTrue(any(i.startswith("产物 rules.json") for i in res["issues"]), res["issues"])

            c = fresh("skillmd")
            sp = os.path.join(c, "SKILL.md")
            text = open(sp, encoding="utf-8").read().replace("generated from rules.json v0.3.0", "generated from rules.json v9.9.9")
            with open(sp, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
            res = evolve.verify_skill(c, root=ROOT)
            self.assertEqual(res["status"], "FAIL")
            self.assertTrue(any("不同步" in i for i in res["issues"]), res["issues"])

            e = fresh("ledger")
            lp = os.path.join(e, "ledger.jsonl")
            lines = open(lp, encoding="utf-8").read().splitlines()
            entry = json.loads(lines[1])
            entry["decision"] = "REJECT"
            lines[1] = json.dumps(entry, ensure_ascii=False, sort_keys=True)
            with open(lp, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("\n".join(lines) + "\n")
            res = evolve.verify_skill(e, root=ROOT)
            self.assertEqual(res["status"], "FAIL")
            self.assertTrue(any("哈希链校验失败" in i for i in res["issues"]), res["issues"])

    def test_label_drift_and_citation_validation(self):
        with tempfile.TemporaryDirectory() as d:
            data = json.load(open(REG, encoding="utf-8"))
            data["cases"][0]["expected_codes"] = ["SOMETHING_ELSE"]
            mp = os.path.join(d, "m.json")
            with open(mp, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(json.dumps(data))
            with self.assertRaises(ValueError) as ctx:
                evolve.load_regression(mp, root=ROOT)
            self.assertIn("label drift", str(ctx.exception))

        rules = evolve.load_skill(SKILL)
        rule = [r for r in rules["rules"] if r["id"] == "R-LDO-ENABLE-FLOATING"][0]
        bad = copy.deepcopy(rule)
        bad["citation"]["quote"] = "EN may be left floating forever."
        bad["citation"]["quote_sha256"] = docs.sha256_text(bad["citation"]["quote"])
        ok, why = evolve.validate_citation(bad, ROOT, skill_dir=SKILL)
        self.assertFalse(ok)
        self.assertIn("未在文档正文中逐字出现", why)
        bad2 = copy.deepcopy(rule)
        bad2["citation"]["quote_sha256"] = "0" * 64
        ok2, why2 = evolve.validate_citation(bad2, ROOT, skill_dir=SKILL)
        self.assertFalse(ok2)
        self.assertIn("quote_sha256", why2)

    def test_snapshots(self):
        snap = evolve.snapshot_from_run(
            os.path.join(ROOT, "examples", "skill_regression", "runs", "tc2_naive"), "tc2-naive", root=ROOT
        )
        self.assertEqual(snap["format"], evolve.EVIDENCE_FORMAT)
        self.assertEqual(snap["codes"], ["CLAIM_WITHOUT_EVIDENCE", "NETLIST_DRIFT"])
        self.assertEqual(snap["source"]["run"], "examples/skill_regression/runs/tc2_naive")
        self.assertEqual(len(snap["source"]["trace_sha256"]), 64)

        hbs = evolve.snapshot_from_handbook(os.path.join(ROOT, "docs", "handbook", "flawed"), "flawed-board", root=ROOT)
        self.assertEqual(sorted(hbs["codes"]), sorted(FLAW_CODES))
        hb = json.load(open(os.path.join(ROOT, "docs", "handbook", "flawed", "handbook.json"), encoding="utf-8"))
        self.assertEqual(hbs["source"]["evidence_hash"], hb["evidence_hash"])
        committed = json.load(open(os.path.join(CASES, "flawed_board.json"), encoding="utf-8"))
        self.assertEqual(committed["codes"], hbs["codes"])
        self.assertEqual(committed["source"]["handbook_sha256"], hbs["source"]["handbook_sha256"])
        self.assertEqual(committed["source"]["cards_sha256"], hbs["source"]["cards_sha256"])

        clean = evolve.evaluate_cases(
            evolve.load_skill(SKILL), evolve.load_regression(REG, root=ROOT)
        )
        by = {c["id"]: c for c in clean["cases"]}
        self.assertEqual(by["clean-board"]["fired_codes"], [])
        self.assertEqual(by["tc1-clean"]["fired_codes"], [])

    def test_cli_skill_eval_and_verify(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["skill", "eval", "--skill", SKILL, "--regression", REG, "--json"])
        self.assertEqual(rc, 0, buf.getvalue()[:300])
        rep = json.loads(buf.getvalue())
        self.assertTrue(rep["metrics"]["all_ok"])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["skill", "verify", "--skill", SKILL, "--json"]), 0)
        with tempfile.TemporaryDirectory() as d:
            dst = os.path.join(d, "sk")
            shutil.copytree(SKILL, dst)
            with open(os.path.join(dst, "evidence", "evolution-0001.json"), "a", encoding="utf-8") as fh:
                fh.write("x")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["skill", "verify", "--skill", dst, "--json"]), 1)


if __name__ == "__main__":
    unittest.main()
