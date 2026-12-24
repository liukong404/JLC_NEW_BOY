import unittest

from agentlens import netlist


def make(pin_net: dict[str, str]) -> dict:
    pins = []
    for key, net in pin_net.items():
        ref, pin = key.split(".", 1)
        pins.append({"refdes": ref, "pin": pin, "pinName": "", "net": net})
    probe = {"pages": [{"name": "P1", "pins": pins}]}
    return netlist.canonicalize(probe)


class NetlistDiffTests(unittest.TestCase):
    def test_identical(self):
        base = make({"R1.1": "3V3", "R1.2": "KEY", "U1.5": "KEY", "C1.1": "3V3", "C1.2": "GND"})
        cand = make({"R1.1": "3V3", "R1.2": "KEY", "U1.5": "KEY", "C1.1": "3V3", "C1.2": "GND"})
        diff = netlist.diff_netlists(base, cand)
        self.assertTrue(diff["equivalent"])
        self.assertEqual(diff["counts"]["changed"], 0)

    def test_net_rename_is_equivalent(self):
        base = make({"R1.1": "3V3", "R1.2": "KEY", "U1.5": "KEY", "C1.1": "3V3", "C1.2": "GND"})
        cand = make({"R1.1": "VCC", "R1.2": "BTN", "U1.5": "BTN", "C1.1": "VCC", "C1.2": "0V"})
        diff = netlist.diff_netlists(base, cand)
        self.assertTrue(diff["equivalent"], diff)
        self.assertEqual(diff["counts"]["renamed"], 3)

    def test_changed_pin_detected(self):
        base = make({"R1.1": "3V3", "R1.2": "KEY", "U1.5": "KEY", "U1.7": "KEY"})
        cand = make({"R1.1": "3V3", "R1.2": "KEY", "U1.5": "KEY", "U1.7": "BOOT0"})
        diff = netlist.diff_netlists(base, cand)
        self.assertFalse(diff["equivalent"])
        self.assertEqual([c["pin"] for c in diff["changed"]], ["U1.7"])

    def test_missing_and_extra(self):
        base = make({"R1.1": "3V3", "R1.2": "KEY", "C1.1": "3V3"})
        cand = make({"R1.1": "3V3", "R1.2": "KEY", "C2.1": "3V3"})
        diff = netlist.diff_netlists(base, cand)
        self.assertEqual(diff["missing_pins"], ["C1.1"])
        self.assertEqual(diff["extra_pins"], ["C2.1"])
        self.assertFalse(diff["equivalent"])


class DriftTests(unittest.TestCase):
    def test_unstable_pin(self):
        r1 = make({"U1.7": "KEY", "C3.1": "3V3", "R1.1": "3V3"})
        r2 = make({"U1.7": "KEY", "C3.1": "3V3", "R1.1": "3V3"})
        r3 = make({"U1.7": "BOOT0", "C3.1": "3V3", "R1.1": "3V3"})
        d = netlist.drift([r1, r2, r3])
        self.assertEqual(d["runs"], 3)
        self.assertEqual(d["pins_total"], 3)
        self.assertEqual(d["unstable_count"], 1)
        self.assertEqual(d["unstable"][0]["pin"], "U1.7")
        self.assertAlmostEqual(d["unstable"][0]["support"], 2 / 3, places=3)

    def test_missing_run_counts_as_unstable(self):
        r1 = make({"U1.7": "KEY", "C3.1": "3V3"})
        r2 = make({"U1.7": "KEY"})
        d = netlist.drift([r1, r2])
        self.assertEqual(d["unstable_count"], 1)
        self.assertEqual(d["unstable"][0]["pin"], "C3.1")
        self.assertEqual(d["unstable"][0]["missing"], 1)


if __name__ == "__main__":
    unittest.main()
