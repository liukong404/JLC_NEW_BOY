import json
import os
import tempfile
import unittest

from agentlens import handbook


def _card(cid, component, category, **kw):
    c = {
        "id": cid,
        "component": component,
        "category": category,
        "pins": [],
        "power_pins": [],
        "params": {},
        "quote": "quote",
        "quote_sha256": "0" * 64,
        "doc": "test-doc",
        "doc_path": "test.md",
        "doc_sha256": "1" * 64,
        "page": 1,
        "section": "§1",
        "heading": "H",
        "rule": "rule",
        "fact": "fact",
        "quote_verified": True,
    }
    c.update(kw)
    return c


class CardDrivenHandbookTests(unittest.TestCase):
    def _ft_board(self):
        netlist = {
            "pins": {
                "U1.1": {"pin_name": "PB6", "net": "SCL1"},
                "U1.2": {"pin_name": "PB7", "net": "SDA1"},
                "U1.3": {"pin_name": "PA0", "net": "GPIOSIG"},
                "U1.4": {"pin_name": "VDD", "net": "3V3"},
                "R1.1": {"pin_name": "1", "net": "SCL1"},
                "R1.2": {"pin_name": "2", "net": "5V"},
                "R2.1": {"pin_name": "1", "net": "SDA1"},
                "R2.2": {"pin_name": "2", "net": "5V"},
                "C1.1": {"pin_name": "1", "net": "3V3"},
                "C1.2": {"pin_name": "2", "net": "GND"},
            },
            "nets": {
                "SCL1": ["U1.1", "R1.1"],
                "SDA1": ["U1.2", "R2.1"],
                "GPIOSIG": ["U1.3"],
                "5V": ["R1.2", "R2.2"],
                "3V3": ["U1.4", "C1.1"],
                "GND": ["C1.2"],
            },
        }
        cards = [
            _card("u1-pinout", "U1", "pinout", pins=[], power_pins=["VDD", "GND"], params={"VDD": "3.3V"}),
            _card("u1-iov", "U1", "io-voltage", ft_pins=["PB6", "PB7"], params={"VIO_MAX": "3.6V", "FT_MAX": "5.5V"}),
            _card("u1-i2c", "U1", "i2c", pins=["PB6", "PB7"]),
        ]
        return netlist, cards

    def test_ft_pins_allow_5v_i2c_pullup_and_non_ft_overvoltage_flags(self):
        netlist, cards = self._ft_board()
        bom = {"R1": {"ref": "R1", "value": "4.7k"}, "R2": {"ref": "R2", "value": "4.7k"}}
        rail = handbook.rail_voltage_map(netlist, cards)
        i2c = handbook.check_i2c_pullup(netlist, bom, cards, rail)
        self.assertEqual(i2c["status"], "PASS", i2c["message"])
        self.assertIn("FT", i2c["message"])
        self.assertIn("5.5V", i2c["message"])
        tol = i2c["evidence"]["nets"]["SCL1"]["i2c_tolerances"][0]
        self.assertTrue(tol["ft"])
        self.assertEqual(tol["ft_max_v"], 5.5)
        io = handbook.check_mcu_io_voltage(netlist, bom, cards, rail)
        # PA0 is on an unknown-voltage signal -> PASS, FT pins on 5V are tolerated
        self.assertEqual(io["status"], "PASS", io["message"])
        self.assertEqual(len(io["evidence"]["tolerated"]), 2)
        self.assertEqual({t["pin"] for t in io["evidence"]["tolerated"]}, {"U1.1", "U1.2"})

        # tie a non-FT pin (PA0) directly to 5V -> violation
        nl2 = json.loads(json.dumps(netlist))
        nl2["pins"]["U1.3"]["net"] = "5V"
        nl2["nets"]["5V"].append("U1.3")
        io2 = handbook.check_mcu_io_voltage(nl2, bom, cards, rail)
        self.assertEqual(io2["status"], "FAIL")
        self.assertEqual(io2["evidence"]["violations"][0]["pin"], "U1.3")
        self.assertEqual(io2["evidence"]["violations"][0]["limit_v"], 3.6)

    def test_5v_pullup_on_non_ft_pin_is_rejected(self):
        netlist, cards = self._ft_board()
        # only PB7 is FT -> PB6 (SCL1) pulling to 5V is rejected
        cards2 = [dict(c) for c in cards]
        for c in cards2:
            if c["id"] == "u1-iov":
                c["ft_pins"] = ["PB7"]
        bom = {"R1": {"ref": "R1", "value": "4.7k"}, "R2": {"ref": "R2", "value": "4.7k"}}
        rail = handbook.rail_voltage_map(netlist, cards2)
        i2c = handbook.check_i2c_pullup(netlist, bom, cards2, rail)
        self.assertEqual(i2c["status"], "FAIL")
        self.assertIn("SCL1", i2c["message"])
        self.assertIn("PB6", i2c["message"])
        io = handbook.check_mcu_io_voltage(netlist, bom, cards2, rail)
        self.assertEqual(io["status"], "FAIL")
        self.assertEqual(io["evidence"]["violations"][0]["pin"], "U1.1")

    def test_enable_pin_active_low_and_floating(self):
        cards = [_card("u4-en", "U4", "enable", pins=["CE"], params={"CE_HIGH": "1.0V"})]
        netlist = {
            "pins": {
                "U4.1": {"pin_name": "VIN", "net": "5V"},
                "U4.2": {"pin_name": "VSS", "net": "GND"},
                "U4.3": {"pin_name": "CE", "net": "5V"},
                "U4.5": {"pin_name": "VOUT", "net": "3V3"},
                "R1.1": {"pin_name": "1", "net": "5V"},
                "R1.2": {"pin_name": "2", "net": "GND"},
            },
            "nets": {"5V": ["U4.1", "U4.3", "R1.1"], "GND": ["U4.2", "R1.2"], "3V3": ["U4.5"]},
        }
        rail = handbook.rail_voltage_map(netlist, cards)
        res = handbook.check_ldo_enable(netlist, {}, cards, rail)
        self.assertEqual(res["status"], "PASS", res["message"])
        # CE grounded -> active-high enable is shut down
        nl_low = json.loads(json.dumps(netlist))
        nl_low["pins"]["U4.3"]["net"] = "GND"
        nl_low["nets"]["GND"].append("U4.3")
        nl_low["nets"]["5V"] = [m for m in nl_low["nets"]["5V"] if m != "U4.3"]
        rail_low = handbook.rail_voltage_map(nl_low, cards)
        res_low = handbook.check_ldo_enable(nl_low, {}, cards, rail_low)
        self.assertEqual(res_low["status"], "FAIL")
        self.assertIn("低电平", res_low["message"])
        # CE floating -> fail
        nl_fl = json.loads(json.dumps(netlist))
        nl_fl["pins"]["U4.3"]["net"] = "~unnamed~fl"
        nl_fl["nets"]["~unnamed~fl"] = ["U4.3"]
        nl_fl["nets"]["5V"] = [m for m in nl_fl["nets"]["5V"] if m != "U4.3"]
        res_fl = handbook.check_ldo_enable(nl_fl, {}, cards, handbook.rail_voltage_map(nl_fl, cards))
        self.assertEqual(res_fl["status"], "FAIL")
        self.assertIn("悬空", res_fl["message"])

    def test_multiple_decouple_cards(self):
        netlist = {
            "pins": {
                "U1.1": {"pin_name": "VDD", "net": "3V3"},
                "U5.1": {"pin_name": "VDD", "net": "3V3"},
                "U5.2": {"pin_name": "VDDIO", "net": "3V3"},
                "C1.1": {"pin_name": "1", "net": "3V3"},
                "C1.2": {"pin_name": "2", "net": "GND"},
            },
            "nets": {"3V3": ["U1.1", "U5.1", "U5.2", "C1.1"], "GND": ["C1.2"]},
        }
        cards = [
            _card("u1-pinout", "U1", "pinout", power_pins=["VDD"], params={"VDD": "3.3V"}),
            _card("u5-pinout", "U5", "pinout", power_pins=["VDD", "VDDIO"], params={"VDD": "3.3V"}),
            _card("u1-dec", "U1", "decouple", pins=["VDD"], params={"C": "100nF"}),
            _card("u5-dec", "U5", "decouple", pins=["VDD", "VDDIO"], params={"C": "100nF"}),
        ]
        rail = handbook.rail_voltage_map(netlist, cards)
        bom = {"C1": {"ref": "C1", "value": "100nF"}}
        res = handbook.check_mcu_decoupling(netlist, bom, cards, rail)
        self.assertEqual(res["status"], "PASS", res["message"])
        self.assertEqual(len(res["evidence"]["items"]), 2)
        self.assertEqual({i["component"] for i in res["evidence"]["items"]}, {"U1", "U5"})
        # wrong cap value -> both components fail in one check
        bom2 = {"C1": {"ref": "C1", "value": "1uF"}}
        res2 = handbook.check_mcu_decoupling(netlist, bom2, cards, rail)
        self.assertEqual(res2["status"], "FAIL")
        self.assertIn("U1", res2["message"])
        self.assertIn("U5", res2["message"])

    def test_bom_parses_mpn_supplier_and_keeps_legacy_shape(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [
                {"type": "ATTR", "id": "a1"},
                {"type": "ATTR", "id": "a2"},
                {"type": "ATTR", "id": "a3"},
                {"type": "ATTR", "id": "a4"},
                {"type": "ATTR", "id": "a5"},
                {"type": "ATTR", "id": "a6"},
            ]
            bodies = [
                {"parentId": "p1", "key": "Designator", "value": "U1"},
                {"parentId": "p1", "key": "Value", "value": ""},
                {"parentId": "p1", "key": "Manufacturer Part", "value": "CH32V203C8T6"},
                {"parentId": "p1", "key": "Supplier Part", "value": "C3001172"},
                {"parentId": "p2", "key": "Designator", "value": "C1"},
                {"parentId": "p2", "key": "Value", "value": "100nF"},
            ]
            sch = os.path.join(d, "sch", "P1.esch2")
            os.makedirs(os.path.dirname(sch))
            with open(sch, "w", encoding="utf-8", newline="\n") as fh:
                for h, b in zip(rows, bodies):
                    fh.write(json.dumps(h) + "||" + json.dumps(b) + "|\n")
            bom = handbook.bom_from_project(d)
            self.assertEqual(bom["U1"]["value"], "")
            self.assertEqual(bom["U1"]["mpn"], "CH32V203C8T6")
            self.assertEqual(bom["U1"]["supplier_part"], "C3001172")
            self.assertNotIn("mpn", bom["C1"])
            self.assertEqual(bom["C1"], {"ref": "C1", "value": "100nF"})


if __name__ == "__main__":
    unittest.main()
