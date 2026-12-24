"""Real lceda-pro integration tests.

Skipped by default (CI has no EasyEDA Pro). Run locally with:
    set AGENTLENS_EDA_TESTS=1  (PowerShell: $env:AGENTLENS_EDA_TESTS='1')
    python -m unittest tests.test_eda_integration -v
"""

import os
import unittest

from agentlens import lceda, verify

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = os.path.join(ROOT, "fixtures", "mini_board")


def _enabled() -> bool:
    if os.environ.get("AGENTLENS_EDA_TESTS") not in ("1", "true", "yes"):
        return False
    try:
        lceda.find_cli()
        return True
    except Exception:
        return False


@unittest.skipUnless(_enabled(), "set AGENTLENS_EDA_TESTS=1 and run lceda-pro to enable EDA integration tests")
class EdaIntegrationTests(unittest.TestCase):
    def test_mini_board_strict_verify(self):
        rep, nl = verify.verify_project(lceda.find_cli(), PROJECT, lenient=False)
        self.assertEqual(rep["status"], "PASS", rep)
        fmt = next(r for r in rep["results"] if r["id"] == "format_validate")
        self.assertTrue(all(f["errors"] == 0 and f["warnings"] == 0 for f in fmt["files"]), fmt)
        self.assertEqual(nl["stats"], {"components": 2, "pins": 4, "nets": 3, "unnamed_nets": 0})
        self.assertEqual(nl["pins"]["R1.1"]["net"], "VCC")
        self.assertEqual(nl["pins"]["R1.2"]["net"], "MID")
        self.assertEqual(nl["pins"]["R2.1"]["net"], "MID")
        self.assertEqual(nl["pins"]["R2.2"]["net"], "GND")


if __name__ == "__main__":
    unittest.main()
