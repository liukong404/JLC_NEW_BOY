import io
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout

from agentlens import cli, docs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANUALS = os.path.join(ROOT, "fixtures", "handbook_board", "manuals")


class DocsTests(unittest.TestCase):
    def test_compile_fixture_manuals(self):
        rep = docs.compile_manuals(MANUALS, root=ROOT)
        self.assertEqual(rep["status"], "PASS", rep["errors"])
        self.assertEqual(rep["stats"]["docs"], 4)
        self.assertEqual(rep["stats"]["cards"], 14)
        self.assertEqual(rep["stats"]["quotes_verified"], 14)
        by_id = {c["id"]: c for c in rep["cards"]}
        for card in rep["cards"]:
            self.assertTrue(card["quote_verified"], card["id"])
            self.assertEqual(card["quote_sha256"], docs.sha256_text(card["quote"]))
            src = os.path.join(ROOT, card["doc_path"])
            raw = open(src, encoding="utf-8").read()
            self.assertIn(card["quote"], docs.narrative_text(raw))
            self.assertNotIn(card["quote"], "")  # sanity
            self.assertEqual(card["doc_sha256"], docs.sha256_file(src))
            self.assertIsInstance(card["page"], int)
            self.assertTrue(card["section"].startswith("§"))
            self.assertTrue(card["rule"] or card["fact"])
        c = by_id["mcu-io-voltage"]
        self.assertEqual((c["component"], c["category"], c["page"]), ("U1", "io-voltage", 2))
        self.assertEqual(c["params"]["VIO_MAX"], "3.6V")
        self.assertEqual(c["section"], "§5.1")
        self.assertEqual(by_id["mcu-i2c-pullup"]["pins"], ["SDA", "SCL"])
        self.assertEqual(by_id["ldo-enable"]["pins"], ["EN"])
        self.assertEqual(by_id["ldo-output-cap"]["pins"], ["VOUT"])
        self.assertEqual(by_id["ldo-output-cap"]["params"]["C_MIN"], "1uF")
        self.assertEqual(len(by_id["user-power-up"]["steps"]), 5)
        self.assertIn("reset", by_id["mcu-reset-gap"]["tags"])
        self.assertEqual(
            {d["id"] for d in rep["docs"]},
            {"mcu-datasheet", "ldo-datasheet", "sensor-datasheet", "board-user-manual"},
        )

    def test_quote_mismatch_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(MANUALS, os.path.join(d, "manuals"))
            p = os.path.join(d, "manuals", "mcu_datasheet.md")
            text = open(p, encoding="utf-8").read()
            old = "    > All GPIO pins are 3.3 V only; absolute maximum pin voltage is VDD + 0.3 V."
            new = "    > All GPIO pins are 5 V tolerant and may be tied to 5 V."
            self.assertIn(old, text)
            open(p, "w", encoding="utf-8", newline="\n").write(text.replace(old, new))
            rep = docs.compile_manuals(os.path.join(d, "manuals"), root=ROOT)
            self.assertEqual(rep["status"], "FAIL")
            self.assertEqual(rep["stats"]["quotes_verified"], 13)
            self.assertTrue(any("引用未在原文中逐字出现" in e for e in rep["errors"]), rep["errors"])

    def test_missing_header_unverified_quote_and_duplicate_id(self):
        with tempfile.TemporaryDirectory() as d:
            md = os.path.join(d, "m1.md")
            body = "# T\n\n## [p.1] §1 X\n\n- **card `c1`** — 分类 x · 标签 y\n  - 事实: f\n  - 依据原文:\n    > q\n"
            open(md, "w", encoding="utf-8", newline="\n").write(body)
            rep = docs.compile_manuals(d, root=ROOT)
            self.assertEqual(rep["status"], "FAIL")
            self.assertTrue(any("文档 ID" in e for e in rep["errors"]), rep["errors"])
            self.assertTrue(any("未在原文中逐字出现" in e for e in rep["errors"]), rep["errors"])
            open(os.path.join(d, "m2.md"), "w", encoding="utf-8", newline="\n").write(body.replace("§1 X", "§2 Y"))
            rep2 = docs.compile_manuals(d, root=ROOT)
            self.assertTrue(any("重复" in e for e in rep2["errors"]), rep2["errors"])

    def test_cli_compile(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "cards.json")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli.main(["docs", "compile", "--manuals", MANUALS, "--out", out])
            self.assertEqual(rc, 0, buf.getvalue())
            self.assertTrue(os.path.exists(out))
            data = docs.load_cards(out)
            self.assertEqual(len(data["cards"]), 14)
            self.assertEqual(data["status"], "PASS")


if __name__ == "__main__":
    unittest.main()
