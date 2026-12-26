"""Deterministically build the self-authored AgentLens handbook fixture boards.

Two variants are generated from one builder:
- fixtures/handbook_board/         clean board (0 injected flaws)
- fixtures/handbook_board_flawed/  same board with 5 injected flaws:
    F1 U2.EN left floating
    F2 C2 (1uF LDO output cap) removed
    F3 C1 (100nF MCU decoupling cap) removed
    F4 R1/R2 (I2C pull-ups) removed
    F5 U1.KEY GPIO wired directly to the 5V rail

The board is self-authored (not derived from any third-party project).  Netlists
are extracted later by the real lceda-pro CLI and stored next to each fixture.
"""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, "fixtures")

CLIENT = "agentlensfixture"
VERSION = "1795497188158"
UPDATETIME = 1795497188158


def _uuid(prefix: str, n: int) -> str:
    return f"{prefix}{n:015x}"


BOARD_UUID = _uuid("a", 1)
SCH_UUID = _uuid("a", 2)
PAGE_UUID = _uuid("a", 3)
OWNER_UUID = _uuid("a", 4)


def atom(type_: str, id_: str | None, body: dict | None, ticket: int) -> str:
    head = {"type": type_, "ticket": ticket}
    if id_ is not None:
        head["id"] = id_
    if body is None:
        return json.dumps(head, separators=(",", ":"), ensure_ascii=False) + "|||"
    return (
        json.dumps(head, separators=(",", ":"), ensure_ascii=False)
        + "||"
        + json.dumps(body, separators=(",", ":"), ensure_ascii=False)
        + "|"
    )


def dochead(doc_type: str, uuid: str, ticket: int = 1, version: str = VERSION) -> str:
    return (
        json.dumps({"type": "DOCHEAD", "ticket": ticket}, separators=(",", ":"))
        + "||"
        + json.dumps(
            {
                "docType": doc_type,
                "client": CLIENT,
                "uuid": uuid,
                "updateTime": UPDATETIME,
                "version": version,
                "editVersion": "4.1.140",
                "user": {},
            },
            separators=(",", ":"),
        )
        + "|"
    )


SYMBOLS = {
    "MCU_8P": {
        "designator": "U?",
        "box": [-12, -70, 12, 70],
        "pins": [
            (1, "VDD", -20, 60, 0),
            (2, "GND", -20, 20, 0),
            (3, "SDA", -20, -20, 0),
            (4, "SCL", -20, -60, 0),
            (5, "KEY", 20, 60, 180),
            (6, "LED", 20, 20, 180),
            (7, "INT", 20, -20, 180),
            (8, "NRST", 20, -60, 180),
        ],
    },
    "LDO_4P": {
        "designator": "U?",
        "box": [-12, -45, 12, 45],
        "pins": [
            (1, "VIN", -20, 30, 0),
            (2, "GND", 20, -30, 180),
            (3, "EN", -20, -30, 0),
            (4, "VOUT", 20, 30, 180),
        ],
    },
    "SENSOR_5P": {
        "designator": "U?",
        "box": [-12, -55, 12, 55],
        "pins": [
            (1, "VDD", -20, 40, 0),
            (2, "GND", -20, 0, 0),
            (3, "SDA", -20, -40, 0),
            (4, "SCL", 20, 20, 180),
            (5, "INT", 20, -20, 180),
        ],
    },
    "R_2P": {
        "designator": "R?",
        "box": [-10, -4, 10, 4],
        "pins": [(1, "1", -20, 0, 0), (2, "2", 20, 0, 180)],
    },
    "C_2P": {
        "designator": "C?",
        "box": [-10, -4, 10, 4],
        "pins": [(1, "1", -20, 0, 0), (2, "2", 20, 0, 180)],
    },
    "SW_2P": {
        "designator": "SW?",
        "box": [-10, -4, 10, 4],
        "pins": [(1, "1", -20, 0, 0), (2, "2", 20, 0, 180)],
    },
    "LED_2P": {
        "designator": "LED?",
        "box": [-10, -4, 10, 4],
        "pins": [(1, "A", -20, 0, 0), (2, "K", 20, 0, 180)],
    },
}

SYM_ORDER = list(SYMBOLS.keys())
SYM_UUIDS = {name: _uuid("b", 0x100 + i) for i, name in enumerate(SYM_ORDER)}
DEV_UUIDS = {name: _uuid("b", 0x200 + i) for i, name in enumerate(SYM_ORDER)}

COMPONENTS = [
    {"ref": "U1", "sym": "MCU_8P", "value": "XM32F103", "x": 420, "y": 320},
    {"ref": "U2", "sym": "LDO_4P", "value": "LDO-33", "x": 120, "y": 320},
    {"ref": "U3", "sym": "SENSOR_5P", "value": "I2C-TEMP", "x": 720, "y": 320},
    {"ref": "R1", "sym": "R_2P", "value": "4.7k", "x": 420, "y": 100},
    {"ref": "R2", "sym": "R_2P", "value": "4.7k", "x": 570, "y": 100},
    {"ref": "R3", "sym": "R_2P", "value": "10k", "x": 720, "y": 100},
    {"ref": "R4", "sym": "R_2P", "value": "10k", "x": 120, "y": 100},
    {"ref": "R5", "sym": "R_2P", "value": "330", "x": 270, "y": 100},
    {"ref": "C1", "sym": "C_2P", "value": "100nF", "x": 420, "y": 560},
    {"ref": "C2", "sym": "C_2P", "value": "1uF", "x": 120, "y": 560},
    {"ref": "SW1", "sym": "SW_2P", "value": "KEY", "x": 270, "y": 560},
    {"ref": "LED1", "sym": "LED_2P", "value": "STATUS", "x": 570, "y": 560},
]

CLEAN_WIRING = {
    ("U1", 1): "3V3",
    ("U1", 2): "GND",
    ("U1", 3): "I2C_SDA",
    ("U1", 4): "I2C_SCL",
    ("U1", 5): "KEY",
    ("U1", 6): "LED_MCU",
    ("U1", 7): "INT",
    ("U1", 8): "NRST",
    ("U2", 1): "5V",
    ("U2", 2): "GND",
    ("U2", 3): "5V",
    ("U2", 4): "3V3",
    ("U3", 1): "3V3",
    ("U3", 2): "GND",
    ("U3", 3): "I2C_SDA",
    ("U3", 4): "I2C_SCL",
    ("U3", 5): "INT",
    ("R1", 1): "I2C_SDA",
    ("R1", 2): "3V3",
    ("R2", 1): "I2C_SCL",
    ("R2", 2): "3V3",
    ("R3", 1): "NRST",
    ("R3", 2): "3V3",
    ("R4", 1): "KEY",
    ("R4", 2): "3V3",
    ("R5", 1): "LED_MCU",
    ("R5", 2): "LED_A",
    ("C1", 1): "3V3",
    ("C1", 2): "GND",
    ("C2", 1): "3V3",
    ("C2", 2): "GND",
    ("SW1", 1): "KEY",
    ("SW1", 2): "GND",
    ("LED1", 1): "LED_A",
    ("LED1", 2): "GND",
}

FLAWED_REMOVED_REFS = {"R1", "R2", "C1", "C2"}
FLAWED_WIRING_OVERRIDES = {
    ("U1", 5): "5V",
    ("U2", 3): None,
}


def _make_symbol(sym_name: str) -> list[str]:
    spec = SYMBOLS[sym_name]
    sym_uuid = SYM_UUIDS[sym_name]
    part_id = f"{sym_name}.1"
    box = spec["box"]
    lines = [dochead("SYMBOL", sym_uuid)]
    lines.append(
        atom(
            "META",
            "META",
            {
                "title": sym_name,
                "description": f"{sym_name} (AgentLens handbook_board fixture, self-authored)",
                "tags": [],
                "docType": 2,
                "source": "",
            },
            1,
        )
    )
    lines.append(atom("CANVAS", "CANVAS", {"originX": 0, "originY": 0, "yAxisDirection": "up"}, 2))
    lines.append(atom("PART", part_id, {"BBOX": box, "title": part_id}, 3))
    lines.append(
        atom(
            "ATTR",
            "e1",
            {
                "partId": part_id, "groupId": "", "locked": False, "zIndex": 1, "parentId": "",
                "key": "Symbol", "value": sym_name, "keyVisible": False, "valueVisible": False,
                "x": None, "y": None, "rotation": 0, "color": None, "fillColor": None,
                "fontFamily": None, "fontSize": None, "strikeout": False, "underline": False,
                "italic": False, "fontWeight": False, "align": "LEFT_BOTTOM", "version": "2.0",
                "yAxisDirection": "up",
            },
            4,
        )
    )
    lines.append(
        atom(
            "ATTR",
            "e2",
            {
                "partId": part_id, "groupId": "", "locked": False, "zIndex": 2, "parentId": "",
                "key": "Designator", "value": spec["designator"], "keyVisible": False, "valueVisible": False,
                "x": None, "y": None, "rotation": 0, "color": None, "fillColor": None,
                "fontFamily": None, "fontSize": None, "strikeout": False, "underline": False,
                "italic": False, "fontWeight": False, "align": "LEFT_BOTTOM", "version": "2.0",
                "yAxisDirection": "up",
            },
            5,
        )
    )
    ticket = 10
    z = 3
    for idx, (no, name, px, py, rot) in enumerate(spec["pins"]):
        pin_id = f"pin_{idx}"
        lines.append(atom("ELE_PLACEHOLDER", f"ph_pin_{idx}", {"dataType": "PIN", "max": idx + 1}, ticket))
        ticket += 1
        lines.append(
            atom(
                "PIN",
                pin_id,
                {
                    "partId": part_id, "groupId": "", "locked": False, "zIndex": z, "display": True,
                    "x": px, "y": py, "length": 10, "rotation": rot, "color": None,
                    "pinShape": "NONE", "yAxisDirection": "up",
                },
                ticket,
            )
        )
        ticket += 1
        z += 1
        align = "LEFT_BOTTOM" if px < 0 else "RIGHT_BOTTOM"
        text_x = px + (5 if px < 0 else -5)
        lines.append(
            atom(
                "ATTR",
                f"pn_{idx}",
                {
                    "partId": part_id, "groupId": "", "locked": False, "zIndex": z,
                    "parentId": pin_id, "key": "Pin Name", "value": name, "keyVisible": False,
                    "valueVisible": False, "x": text_x, "y": py - 4.9, "rotation": 0, "color": None,
                    "fillColor": None, "fontFamily": None, "fontSize": None, "strikeout": False,
                    "underline": False, "italic": False, "fontWeight": False, "align": align,
                    "version": "2.0", "yAxisDirection": "up",
                },
                ticket,
            )
        )
        ticket += 1
        pnum_x = px - 5 if px < 0 else px + 5
        lines.append(
            atom(
                "ATTR",
                f"pnum_{idx}",
                {
                    "partId": part_id, "groupId": "", "locked": False, "zIndex": z,
                    "parentId": pin_id, "key": "Pin Number", "value": str(no), "keyVisible": False,
                    "valueVisible": False, "x": pnum_x, "y": py - 0.9, "rotation": 0, "color": None,
                    "fillColor": None, "fontFamily": None, "fontSize": None, "strikeout": False,
                    "underline": False, "italic": False, "fontWeight": False, "align": align,
                    "version": "2.0", "yAxisDirection": "up",
                },
                ticket,
            )
        )
        ticket += 1
        lines.append(
            atom(
                "ATTR",
                f"ptype_{idx}",
                {
                    "partId": part_id, "groupId": "", "locked": False, "zIndex": z,
                    "parentId": pin_id, "key": "Pin Type", "value": "IN", "keyVisible": False,
                    "valueVisible": False, "x": px, "y": py, "rotation": 0, "color": None,
                    "fillColor": None, "fontFamily": None, "fontSize": None, "strikeout": None,
                    "underline": None, "italic": None, "fontWeight": None, "align": "LEFT_BOTTOM",
                    "version": "2.0", "yAxisDirection": "up",
                },
                ticket,
            )
        )
        ticket += 1
        z += 1
    lines.append(atom("ELE_PLACEHOLDER", "ph_rect", {"dataType": "RECT", "max": len(spec["pins"]) + 1}, ticket))
    ticket += 1
    lines.append(
        atom(
            "RECT",
            "rect",
            {
                "partId": part_id, "groupId": "", "locked": False, "zIndex": z, "dotX1": box[0] + 2,
                "dotY1": box[1] + 2, "dotX2": box[2] - 2, "dotY2": box[3] - 2, "radiusX": 0, "radiusY": 0,
                "rotation": 0, "strokeColor": None, "strokeStyle": None, "fillColor": None,
                "strokeWidth": None, "fillStyle": None, "yAxisDirection": "up",
            },
            ticket,
        )
    )
    return lines


def _make_device(sym_name: str) -> list[str]:
    spec = SYMBOLS[sym_name]
    dev_uuid = DEV_UUIDS[sym_name]
    sym_uuid = SYM_UUIDS[sym_name]
    lines = [dochead("DEVICE", dev_uuid)]
    lines.append(
        atom(
            "META",
            "META",
            {
                "title": sym_name,
                "tags": [],
                "source": "",
                "images": [""],
                "attributes": {
                    "Symbol": sym_uuid,
                    "Designator": spec["designator"],
                    "Name": "={Value}",
                    "Value": "",
                    "Add into BOM": "yes",
                    "Convert to PCB": "yes",
                    "SymbolName": json.dumps({"name": sym_name, "uuid": sym_uuid, "source": ""}, separators=(",", ":")),
                    "Footprint": "",
                    "FootprintName": json.dumps({"name": "", "source": "", "uuid": ""}, separators=(",", ":")),
                },
            },
            60,
        )
    )
    return lines


NF_PART = "pid8a0e77bacb214e"


def _netflag_symbol(net: str, sym_uuid: str, idx: int) -> list[str]:
    title = f"Power-{net}"
    part = NF_PART
    tb = 500 + idx * 50
    lines = [dochead("SYMBOL", sym_uuid)]
    lines.append(atom("META", "META", {"title": title, "description": "", "tags": [], "docType": 18, "source": ""}, tb))
    for key, visible, z in [("Name", True, 9), ("Global Net Name", False, 11)]:
        lines.append(
            atom(
                "ATTR",
                f"{key[:3]}{tb}",
                {
                    "x": 0, "y": 10, "rotation": 0, "color": None, "fontFamily": None, "fontSize": None,
                    "fontWeight": None, "italic": None, "underline": None, "align": "CENTER_BOTTOM",
                    "value": net, "keyVisible": None, "valueVisible": visible, "key": key,
                    "fillColor": None, "parentId": part, "zIndex": z, "partId": part,
                    "yAxisDirection": "up",
                },
                tb + 1,
            )
        )
    lines.append(atom("CANVAS", "CANVAS", {"originX": 0, "originY": 0, "yAxisDirection": "up"}, 1))
    lines.append(atom("PART", part, {"BBOX": [-5, 10, 5, 5], "title": ""}, 2))
    lines.append(atom("ELE_PLACEHOLDER", f"pha{tb}", {"dataType": "ATTR", "max": 6}, 3))
    lines.append(
        atom(
            "ATTR",
            "e8",
            {
                "partId": part, "groupId": "", "locked": False, "zIndex": 1, "parentId": "",
                "key": "Symbol", "value": title, "keyVisible": False, "valueVisible": False,
                "x": 0, "y": -30, "rotation": 360, "color": None, "fillColor": None, "fontFamily": None,
                "fontSize": None, "strikeout": None, "underline": None, "italic": None, "fontWeight": None,
                "align": None, "yAxisDirection": "up",
            },
            tb + 5,
        )
    )
    lines.append(atom("ELE_PLACEHOLDER", f"phb{tb}", {"dataType": "PIN", "max": 10}, tb + 6))
    lines.append(
        atom(
            "PIN",
            "e11",
            {
                "partId": part, "groupId": "", "locked": False, "zIndex": 3, "display": True,
                "x": 0, "y": 0, "length": 5, "rotation": 90, "color": None, "pinShape": "NONE",
                "yAxisDirection": "up",
            },
            tb + 7,
        )
    )
    lines.append(
        atom(
            "ATTR",
            "e12",
            {
                "partId": part, "groupId": "", "locked": False, "zIndex": 4, "parentId": "e11",
                "key": "Pin Name", "value": "Pin1", "keyVisible": False, "valueVisible": False,
                "x": 0, "y": 5, "rotation": 90, "color": None, "fillColor": None, "fontFamily": None,
                "fontSize": None, "strikeout": None, "underline": None, "italic": None, "fontWeight": None,
                "align": "LEFT_MIDDLE", "yAxisDirection": "up",
            },
            tb + 8,
        )
    )
    lines.append(
        atom(
            "ATTR",
            "e15",
            {
                "partId": part, "groupId": "", "locked": False, "zIndex": 5, "parentId": "e11",
                "key": "Pin Number", "value": "1", "keyVisible": False, "valueVisible": False,
                "x": 0, "y": 4.5, "rotation": 90, "color": None, "fillColor": None, "fontFamily": None,
                "fontSize": None, "strikeout": None, "underline": None, "italic": None, "fontWeight": None,
                "align": None, "yAxisDirection": "up",
            },
            tb + 9,
        )
    )
    lines.append(
        atom(
            "ATTR",
            "e20",
            {
                "partId": part, "groupId": "", "locked": False, "zIndex": 6, "parentId": "e11",
                "key": "Pin Type", "value": "IN", "keyVisible": False, "valueVisible": False,
                "x": -14, "y": -2, "rotation": 90, "color": None, "fillColor": None, "fontFamily": None,
                "fontSize": None, "strikeout": None, "underline": None, "italic": None, "fontWeight": None,
                "align": None, "yAxisDirection": "up",
            },
            tb + 10,
        )
    )
    lines.append(atom("ELE_PLACEHOLDER", f"phc{tb}", {"dataType": "POLY", "max": 22}, tb + 11))
    for i, pts in enumerate([[[-5, 10], [5, 10]], [[0, 10], [0, 5]]]):
        lines.append(
            atom(
                "POLY",
                f"e2{3 + i}",
                {
                    "partId": part, "groupId": "", "locked": False, "zIndex": 7 + i,
                    "points": [{"x": x, "y": y} for x, y in pts], "closed": False,
                    "strokeColor": None, "strokeStyle": None, "fillColor": None, "strokeWidth": None,
                    "fillStyle": None, "yAxisDirection": "up",
                },
                tb + 12 + i,
            )
        )
    return lines


def _netflag_device(net: str, dev_uuid: str, sym_uuid: str, idx: int) -> list[str]:
    title = f"Power-{net}"
    lines = [dochead("DEVICE", dev_uuid)]
    lines.append(
        atom(
            "META",
            "META",
            {
                "title": title,
                "tags": [],
                "source": "",
                "images": [""],
                "attributes": {
                    "Global Net Name": net,
                    "Name": net,
                    "Description": title,
                    "Symbol": sym_uuid,
                    "3D Model": "",
                    "3D Model Title": "",
                    "3D Model Transform": "",
                    "SymbolName": json.dumps({"name": title, "uuid": sym_uuid, "source": ""}, separators=(",", ":")),
                },
            },
            840 + idx * 10,
        )
    )
    return lines


class PageBuilder:
    def __init__(self) -> None:
        self.lines: list[str] = []
        self.ticket = 100
        self.attr_seq = 0
        self.comp_seq = 0
        self.wire_seq = 0
        self.line_seq = 0
        self._ticket_seq = 0

    def _next_ticket(self) -> int:
        self._ticket_seq += 1
        return 1000 + self._ticket_seq

    def _page_attr(self, parent: str, key: str, value, **extra) -> str:
        self.attr_seq += 1
        aid = _uuid("f", self.attr_seq)
        body = {
            "x": None, "y": None, "rotation": 0, "color": None, "fontFamily": None, "fontSize": None,
            "fontWeight": None, "italic": None, "underline": None, "align": None, "value": value,
            "keyVisible": None, "valueVisible": None, "key": key, "fillColor": None, "parentId": parent,
            "zIndex": None, "locked": False, "yAxisDirection": "up",
        }
        body.update(extra)
        return atom("ATTR", aid, body, self._next_ticket())

    def component(self, part_id: str, x: float, y: float, attrs: list[tuple[str, object]], z: int, attrs_json: dict | None = None) -> str:
        self.comp_seq += 1
        cid = _uuid("c", self.comp_seq)
        body = {
            "partId": part_id, "x": x, "y": y, "rotation": 0, "isMirror": False,
            "attrs": attrs_json
            or {
                "Footprints": "[]", "Devices": "[]", "DeviceName": None, "FootprintName": None,
                "pinClass": {}, "differentialPairClass": {}, "Symbols": "[]",
            },
            "zIndex": z, "yAxisDirection": "up",
        }
        self.lines.append(atom("COMPONENT", cid, body, self._next_ticket()))
        for key, value in attrs:
            extra = {}
            if key in ("Designator", "Name"):
                extra = {"x": x - 10, "y": y + 5, "valueVisible": True}
            self.lines.append(self._page_attr(cid, key, value, **extra))
        return cid

    def wire(self, pts: list[tuple[float, float]], net: str, z: int) -> None:
        self.wire_seq += 1
        wid = _uuid("e", self.wire_seq)
        self.lines.append(atom("WIRE", wid, {"zIndex": z}, self._next_ticket()))
        for i in range(len(pts) - 1):
            (x1, y1), (x2, y2) = pts[i], pts[i + 1]
            self.line_seq += 1
            lid = _uuid("d", self.line_seq)
            self.lines.append(
                atom(
                    "LINE",
                    lid,
                    {
                        "fillColor": None, "fillStyle": None, "strokeColor": None, "strokeStyle": None,
                        "strokeWidth": None, "startX": x1, "startY": y1, "endX": x2, "endY": y2,
                        "lineGroup": wid, "yAxisDirection": "up",
                    },
                    self._next_ticket(),
                )
            )
        self.lines.append(
            self._page_attr(
                wid, "NET", net,
                x=(pts[0][0] + pts[-1][0]) / 2, y=pts[0][1], keyVisible=False, valueVisible=True,
            )
        )
        self.lines.append(self._page_attr(wid, "Relevance", "[]"))


def _page(variant: str) -> list[str]:
    removed = FLAWED_REMOVED_REFS if variant == "flawed" else set()
    wiring = dict(CLEAN_WIRING)
    if variant == "flawed":
        wiring.update(FLAWED_WIRING_OVERRIDES)

    nets_used = sorted({n for k, n in wiring.items() if n is not None and k[0] not in removed})
    nf_sym = {net: _uuid("b", 0x400 + i) for i, net in enumerate(nets_used)}
    nf_dev = {net: _uuid("b", 0x500 + i) for i, net in enumerate(nets_used)}
    nf_sym_idx = {net: i for i, net in enumerate(nets_used)}

    components = [c for c in COMPONENTS if c["ref"] not in removed]
    comp_by_ref = {c["ref"]: c for c in components}

    lines = [dochead("SCH_PAGE", PAGE_UUID)]
    lines.append(atom("META", "META", {"title": "P1", "schematic": SCH_UUID, "source": "", "zIndex": 1}, 3))
    lines.append(atom("CANVAS", "CANVAS", {"originX": 0, "originY": 0, "yAxisDirection": "up"}, 2))

    pb = PageBuilder()
    endpoints: dict[tuple[str, int], tuple[float, float, int]] = {}
    z = 10
    for comp in components:
        sym = comp["sym"]
        cid = pb.component(
            f"{sym}.1", comp["x"], comp["y"],
            [
                ("Symbol", SYM_UUIDS[sym]),
                ("Device", DEV_UUIDS[sym]),
                ("Unique ID", comp["ref"].lower()),
                ("Add into BOM", "yes"),
                ("Convert to PCB", "yes"),
                ("Footprint", None),
                ("Designator", comp["ref"]),
                ("Name", "={Value}"),
                ("Value", comp["value"]),
            ],
            z,
        )
        del cid
        z += 1
        for no, _name, px, py, _rot in SYMBOLS[sym]["pins"]:
            endpoints[(comp["ref"], no)] = (comp["x"] + px, comp["y"] + py, 1 if px < 0 else -1)

    nf_common = {"Footprints": "[]", "Devices": "[]", "DeviceName": None, "FootprintName": None}
    z = 100
    for (ref, pin_no), net in sorted(wiring.items()):
        if net is None or ref not in comp_by_ref:
            continue
        ex, ey, side = endpoints[(ref, pin_no)]
        nx = ex + side * 30
        pb.component(
            NF_PART, nx, ey,
            [("Symbol", nf_sym[net]), ("Device", nf_dev[net]), ("Relevance", "[]"), ("Name", net), ("Global Net Name", net)],
            z, attrs_json=nf_common,
        )
        z += 1
        pb.wire([(nx, ey), (ex, ey)], net, 1)

    lines += pb.lines
    return lines


def build(variant: str) -> dict[str, str]:
    project = "handbook_board" if variant == "clean" else "handbook_board_flawed"
    sch_lines: list[str] = []
    for sym_name in SYM_ORDER:
        sch_lines += _make_symbol(sym_name)
    nets_used = sorted({n for k, n in CLEAN_WIRING.items() if n is not None}) if variant == "clean" else sorted(
        {n for k, n in {**CLEAN_WIRING, **FLAWED_WIRING_OVERRIDES}.items() if n is not None and k[0] not in FLAWED_REMOVED_REFS}
    )
    nf_sym = {net: _uuid("b", 0x400 + i) for i, net in enumerate(nets_used)}
    nf_dev = {net: _uuid("b", 0x500 + i) for i, net in enumerate(nets_used)}
    for i, net in enumerate(nets_used):
        sch_lines += _netflag_symbol(net, nf_sym[net], i)
    for sym_name in SYM_ORDER:
        sch_lines += _make_device(sym_name)
    for i, net in enumerate(nets_used):
        sch_lines += _netflag_device(net, nf_dev[net], nf_sym[net], i)
    sch_lines += _page(variant)

    ecfg = "\n".join(
        [
            dochead("SCH", SCH_UUID, ticket=1).replace('"docType":"SCH"', '"docType":"SCH"'),
            json.dumps({"type": "META", "ticket": 2, "id": "META"}, separators=(",", ":"))
            + "||"
            + json.dumps({"title": "Schematic1", "source": "", "board": BOARD_UUID, "zIndex": None}, separators=(",", ":"))
            + "|",
        ]
    )
    ecfg = ecfg.replace('"ticket":1,', "")

    content = "AgentLens self-authored handbook_board fixture: MCU + LDO + I2C sensor + pull-ups + key/LED"
    if variant == "flawed":
        content += " (5 injected flaws: floating EN, missing caps, missing pull-ups, 5V on 3.3V GPIO)"
    proj = {
        "name": project,
        "owner_uuid": OWNER_UUID,
        "creator_uuid": OWNER_UUID,
        "created_at": "2026-12-26 00:00:00",
        "updated_at": "2026-12-26 00:00:00",
        "modifier_uuid": OWNER_UUID,
        "content": content,
        "archive": False,
        "cbb_project": 0,
        "thumb": "",
        "ticket": 1,
        "g_ticket": 1,
        "boards": [],
        "block_symbol_attrs_groups": {},
        "default_sheet": "",
        "branch_uuid": "",
        "pcb_count": 0,
        "format": "folder",
        "profile": {
            "boards": {BOARD_UUID: {"uuid": BOARD_UUID, "title": "Board1", "zIndex": 1}},
            "schematics": {
                SCH_UUID: {"uuid": SCH_UUID, "name": "Schematic1", "board": BOARD_UUID, "source": "", "version": VERSION, "updateTime": UPDATETIME}
            },
            "sheets": {
                PAGE_UUID: {"uuid": PAGE_UUID, "title": "P1", "schematic_uuid": SCH_UUID, "zIndex": 1, "source": "", "version": VERSION, "updateTime": UPDATETIME}
            },
            "pcbs": {},
            "panels": {},
            "blockSymbols": {},
            "owner": {"uuid": OWNER_UUID},
            "simSchematics": {},
            "simulations": {},
        },
        "config": {
            "defaultSheet": "",
            "settings": {
                "UNIVERSAL": {
                    "dataType": "UNIVERSAL",
                    "data": {
                        "allowLibRename": True,
                        "defaultNetName": True,
                        "wireMultipleNet": True,
                        "netFlagCrossLayerConnection": True,
                        "netLabelCrossPageConnection": True,
                        "busGenerateNetClass": True,
                        "relevanceDisplayRow": "SINGLE",
                        "relevanceBelongSchPage": "NAME",
                        "relevanceLocation": "ZONE",
                        "multipartCrossLayer": True,
                        "nonElectronicAddIntoBom": False,
                        "nonElectronicUpdatePcb": False,
                    },
                }
            },
        },
    }
    return {
        os.path.join("sch", "Schematic1", "Schematic1.ecfg"): ecfg + "\n",
        os.path.join("sch", "Schematic1", "P1.esch2"): "\n".join(sch_lines) + "\n",
        f"{project}.eprj3": json.dumps(proj, ensure_ascii=False, indent=2) + "\n",
    }


def write_variant(variant: str) -> None:
    project = "handbook_board" if variant == "clean" else "handbook_board_flawed"
    base = os.path.join(FIXTURES, project)
    files = build(variant)
    for rel, content in files.items():
        path = os.path.join(base, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        print("wrote", path, len(content))


def main() -> int:
    write_variant("clean")
    write_variant("flawed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
