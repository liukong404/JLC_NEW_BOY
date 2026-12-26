import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from agentlens import cli, docs, handbook

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "fixtures")
MANUALS = os.path.join(FIX, "handbook_board", "manuals")
CARDS = os.path.join(FIX, "handbook_board", "cards.json")
FLAW_CODES = {
    "I2C_PULLUP_MISSING",
    "LDO_ENABLE_FLOATING",
    "LDO_OUTPUT_CAP_MISSING",
    "MCU_DECOUPLING_MISSING",
    "MCU_IO_OVER_VOLTAGE",
}


class HandbookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cards = docs.load_cards(CARDS)
        cls.clean = cls._build("handbook_board", "handbook_board.json")
        cls.flawed = cls._build("handbook_board_flawed", "handbook_board_flawed.json")

    @classmethod
    def _build(cls, project, netlist_name):
        nl = handbook.load_netlist(os.path.join(FIX, "netlists", netlist_name))
        bom = handbook.bom_from_project(os.path.join(FIX, project))
        hb = handbook.build_handbook(nl, cls.cards, bom, project)
        return {"hb": hb, "nl": nl, "bom": bom}

    def test_bom_from_project(self):
        bom = self.clean["bom"]
        self.assertEqual(len(bom), 12)
        self.assertEqual(bom["U1"]["value"], "XM32F103")
        self.assertEqual(bom["C1"]["value"], "100nF")
        self.assertEqual(bom["C2"]["value"], "1uF")
        self.assertEqual(bom["R1"]["value"], "4.7k")
        self.assertEqual(len(self.flawed["bom"]), 8)
        self.assertNotIn("C1", self.flawed["bom"])
        self.assertNotIn("R1", self.flawed["bom"])

    def test_clean_board_passes_with_honest_gap(self):
        hb = self.clean["hb"]
        self.assertEqual(hb["status"], "PASS")
        s = hb["summary"]
        self.assertEqual((s["checks_total"], s["pass"], s["fail"], s["inconclusive"], s["error"]), (7, 6, 0, 1, 0))
        self.assertEqual(hb["discrepancies"], [])
        statuses = {c["code"]: c["status"] for c in hb["checks"]}
        self.assertEqual(statuses["LDO_ENABLE_FLOATING"], "PASS")
        self.assertEqual(statuses["LDO_OUTPUT_CAP_MISSING"], "PASS")
        self.assertEqual(statuses["MCU_DECOUPLING_MISSING"], "PASS")
        self.assertEqual(statuses["I2C_PULLUP_MISSING"], "PASS")
        self.assertEqual(statuses["MCU_IO_OVER_VOLTAGE"], "PASS")
        self.assertEqual(statuses["SENSOR_VDD_OVER_VOLTAGE"], "PASS")
        self.assertEqual(statuses["MCU_RESET_FILTER_UNVERIFIED"], "INCONCLUSIVE")
        self.assertEqual({g["card_id"] for g in hb["manual_gaps"]}, {"user-led-resistor", "mcu-reset-gap"})
        self.assertTrue(all(f["status"] == "idle" for f in hb["fault_tree"]))
        self.assertEqual([m["id"] for m in hb["measurements"] if m["status"] != "ok"], ["u1_nrst"])

    def test_clean_board_blocks_power_and_sequence(self):
        hb = self.clean["hb"]
        blocks = {b["ref"]: b for b in hb["blocks"]}
        self.assertEqual((blocks["U1"]["type"], blocks["U1"]["value"]), ("mcu", "XM32F103"))
        self.assertEqual((blocks["U2"]["type"], blocks["U2"]["value"]), ("ldo", "LDO-33"))
        self.assertEqual((blocks["U3"]["type"], blocks["U3"]["value"]), ("sensor", "I2C-TEMP"))
        self.assertEqual((blocks["C1"]["type"], blocks["C1"]["value"]), ("capacitor", "100nF"))
        self.assertEqual(blocks["LED1"]["type"], "led")
        tree = hb["power"]["tree"]
        self.assertEqual((tree["component"], tree["input"]["net"], tree["output"]["net"], tree["enable"]["net"]), ("U2", "5V", "3V3", "5V"))
        self.assertIn("U1.1", [c["pin"] for c in tree["consumers"]])
        seq = hb["power_up_sequence"]
        self.assertTrue(seq["available"])
        self.assertEqual(len(seq["steps"]), 5)
        self.assertEqual(seq["citation"]["card_id"], "user-power-up")

    def test_flawed_board_detects_all_injected_flaws(self):
        hb = self.flawed["hb"]
        self.assertEqual(hb["status"], "FAIL")
        s = hb["summary"]
        self.assertEqual((s["checks_total"], s["pass"], s["fail"], s["inconclusive"]), (7, 1, 5, 1))
        failed = {c["code"] for c in hb["checks"] if c["status"] == "FAIL"}
        # recall on injected flaws = 5/5, false positives on clean board = 0
        self.assertEqual(failed, FLAW_CODES)
        clean_failed = {c["code"] for c in self.clean["hb"]["checks"] if c["status"] == "FAIL"}
        self.assertEqual(clean_failed, set())
        self.assertEqual({c["code"] for c in hb["discrepancies"]}, FLAW_CODES)
        by_id = {c["id"]: c for c in hb["checks"]}
        self.assertEqual(by_id["sensor_vdd_limit"]["status"], "PASS")
        self.assertEqual(by_id["mcu_reset_filter"]["status"], "INCONCLUSIVE")
        self.assertEqual(by_id["mcu_io_voltage"]["evidence"]["violations"][0]["pin"], "U1.5")
        self.assertEqual(by_id["mcu_io_voltage"]["evidence"]["violations"][0]["net"], "5V")
        meas = {m["id"]: m["status"] for m in hb["measurements"]}
        for mid in ("u2_en", "rail_3v3", "i2c_sda", "i2c_scl", "u1_vdd", "u1_key"):
            self.assertEqual(meas[mid], "suspect", mid)
        self.assertEqual(meas["u3_vdd"], "ok")
        self.assertEqual(meas["u1_nrst"], "unverified")
        faults = {f["id"]: f for f in hb["fault_tree"]}
        self.assertEqual(faults["no_3v3"]["status"], "suspect")
        self.assertIn("LDO_ENABLE_FLOATING", faults["no_3v3"]["triggered_by"])
        self.assertEqual(faults["i2c_fail"]["status"], "suspect")
        self.assertIn("I2C_PULLUP_MISSING", faults["i2c_fail"]["triggered_by"])

    def test_every_conclusion_has_citation_evidence_and_hash(self):
        for board in (self.clean, self.flawed):
            hb = board["hb"]
            for c in hb["checks"]:
                self.assertTrue(c["citations"], c["id"])
                for cite in c["citations"]:
                    self.assertEqual(cite["kind"], "manual")
                    self.assertTrue(cite["quote_verified"])
                    self.assertEqual(cite["quote_sha256"], docs.sha256_text(cite["quote"]))
                    raw = open(os.path.join(ROOT, cite["doc_path"]), encoding="utf-8").read()
                    self.assertEqual(cite["doc_sha256"], docs.sha256_file(os.path.join(ROOT, cite["doc_path"])))
                    self.assertIn(cite["quote"], docs.narrative_text(raw))
                    self.assertIsInstance(cite["page"], int)
                    self.assertTrue(cite["section"].startswith("§"))
                recomputed = handbook.sha256_json(
                    {k: c[k] for k in ("id", "code", "title", "status", "message", "citations", "evidence")}
                )
                self.assertEqual(recomputed, c["evidence_sha256"])
            self.assertEqual(len(hb["evidence_hash"]), 64)
            self.assertEqual(hb["sources"]["cards_sha256"], docs.cards_sha256(self.cards))

    def test_write_verify_html_and_determinism(self):
        with tempfile.TemporaryDirectory() as d:
            out1 = os.path.join(d, "hb1")
            man1 = handbook.write_handbook(self.flawed["hb"], out1)
            self.assertEqual(man1["format"], "agentlens-handbook-manifest-v1")
            self.assertEqual(man1["evidence_hash"], self.flawed["hb"]["evidence_hash"])
            res = handbook.verify_handbook_dir(out1)
            self.assertEqual(res["status"], "PASS", res["issues"])
            html = open(os.path.join(out1, "handbook.html"), encoding="utf-8").read()
            for needle in (
                "手册核对与疑点",
                "与手册不一致的疑点（5）",
                "LDO_ENABLE_FLOATING",
                "证据链",
                "测量点（点击行查看证据）",
                "故障树",
                "手册知识卡",
                'id="hb-data"',
                "<dialog",
                self.flawed["hb"]["evidence_hash"],
            ):
                self.assertIn(needle, html)
            self.assertNotIn("<script src", html)
            self.assertNotIn("http://", html)
            self.assertNotIn("https://", html)
            # determinism: rebuild + rewrite to a second dir
            hb2 = handbook.build_handbook(
                self.flawed["nl"], self.cards, self.flawed["bom"], "handbook_board_flawed"
            )
            self.assertEqual(hb2["evidence_hash"], self.flawed["hb"]["evidence_hash"])
            out2 = os.path.join(d, "hb2")
            handbook.write_handbook(hb2, out2)
            self.assertEqual(
                open(os.path.join(out1, "handbook.json"), encoding="utf-8").read(),
                open(os.path.join(out2, "handbook.json"), encoding="utf-8").read(),
            )
            # tamper detection
            p = os.path.join(out1, "handbook.json")
            with open(p, "a", encoding="utf-8") as fh:
                fh.write(" ")
            res2 = handbook.verify_handbook_dir(out1)
            self.assertEqual(res2["status"], "FAIL")
            self.assertTrue(any("handbook.json" in i for i in res2["issues"]), res2["issues"])

    def test_cli_handbook_and_verify(self):
        with tempfile.TemporaryDirectory() as d:
            out_c = os.path.join(d, "clean")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli.main([
                    "handbook", "--project", os.path.join(FIX, "handbook_board"),
                    "--netlist", os.path.join(FIX, "netlists", "handbook_board.json"),
                    "--cards", CARDS, "--out", out_c, "--json",
                ])
            self.assertEqual(rc, 0, buf.getvalue()[:400])
            rep = json.loads(buf.getvalue())
            self.assertEqual(rep["status"], "PASS")
            self.assertEqual(rep["summary"]["inconclusive"], 1)
            self.assertTrue(os.path.exists(os.path.join(out_c, "handbook.html")))
            out_f = os.path.join(d, "flawed")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli.main([
                    "handbook", "--project", os.path.join(FIX, "handbook_board_flawed"),
                    "--netlist", os.path.join(FIX, "netlists", "handbook_board_flawed.json"),
                    "--manuals", MANUALS, "--out", out_f, "--json",
                ])
            self.assertEqual(rc, 1, buf.getvalue()[:400])
            rep = json.loads(buf.getvalue())
            self.assertEqual(rep["status"], "FAIL")
            self.assertEqual(rep["summary"]["fail"], 5)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["handbook-verify", "--dir", out_f, "--json"]), 0)
            with open(os.path.join(out_f, "manifest.json"), "a", encoding="utf-8") as fh:
                fh.write("\n")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["handbook-verify", "--dir", out_f, "--json"]), 0)
            hb_path = os.path.join(out_f, "handbook.json")
            with open(hb_path, "a", encoding="utf-8") as fh:
                fh.write(" ")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["handbook-verify", "--dir", out_f, "--json"]), 1)


if __name__ == "__main__":
    unittest.main()
