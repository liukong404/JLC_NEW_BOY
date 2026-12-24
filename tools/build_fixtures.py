from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(ROOT, "fixtures", "mini_board")

PROJECT = "mini_board"
BOARD_UUID = "a100000000000001"
SCH_UUID = "a100000000000002"
PAGE_UUID = "a100000000000003"
OWNER_UUID = "a1000000000000ff"

R_SYM_UUID = "b100000000000001"
R_DEV_UUID = "b100000000000002"
VCC_SYM_UUID = "b100000000000011"
VCC_DEV_UUID = "b100000000000012"
GND_SYM_UUID = "b100000000000021"
GND_DEV_UUID = "b100000000000022"
NF_PART = "pid8a0e77bacb214e"
R_PART = "R_2P.1"

CLIENT = "agentlensfixture"
VERSION = "1795497188158"
UPDATETIME = 1795497188158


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


def r_symbol() -> list[str]:
    lines = [dochead("SYMBOL", R_SYM_UUID)]
    t = 100
    lines.append(atom("META", "META", {"title": "R_2P", "description": "2-pin resistor (AgentLens fixture)", "tags": [], "docType": 2, "source": ""}, t))
    lines.append(atom("CANVAS", "CANVAS", {"originX": 0, "originY": 0, "yAxisDirection": "up"}, 1))
    lines.append(atom("PART", R_PART, {"BBOX": [-10, -4, 10, 4], "title": R_PART}, 2))
    lines.append(
        atom(
            "ATTR",
            "e1",
            {
                "partId": R_PART, "groupId": "", "locked": False, "zIndex": 1, "parentId": "",
                "key": "Symbol", "value": "R_2P", "keyVisible": False, "valueVisible": False,
                "x": None, "y": None, "rotation": 0, "color": None, "fillColor": None,
                "fontFamily": None, "fontSize": None, "strikeout": False, "underline": False,
                "italic": False, "fontWeight": False, "align": "LEFT_BOTTOM", "version": "2.0",
                "yAxisDirection": "up",
            },
            3,
        )
    )
    lines.append(
        atom(
            "ATTR",
            "e2",
            {
                "partId": R_PART, "groupId": "", "locked": False, "zIndex": 2, "parentId": "",
                "key": "Designator", "value": "R?", "keyVisible": False, "valueVisible": False,
                "x": None, "y": None, "rotation": 0, "color": None, "fillColor": None,
                "fontFamily": None, "fontSize": None, "strikeout": False, "underline": False,
                "italic": False, "fontWeight": False, "align": "LEFT_BOTTOM", "version": "2.0",
                "yAxisDirection": "up",
            },
            4,
        )
    )
    # pin 2 on the right (rotation 180), pin 1 on the left (rotation 0)
    for idx, (pin_id, pin_no, px, rot, name_x, num_x, align) in enumerate(
        [
            ("e3", 2, 20, 180, 5, 15, "RIGHT_BOTTOM"),
            ("e7", 1, -20, 0, -5, -15, "LEFT_BOTTOM"),
        ]
    ):
        lines.append(atom("ELE_PLACEHOLDER", f"placeholder{idx * 3 + 1}", {"dataType": "PIN", "max": 2 + idx * 3}, 5 + idx * 6))
        lines.append(
            atom(
                "PIN",
                pin_id,
                {
                    "partId": R_PART, "groupId": "", "locked": False, "zIndex": 3 + idx * 4,
                    "display": True, "x": px, "y": 0, "length": 10, "rotation": rot,
                    "color": None, "pinShape": "NONE", "yAxisDirection": "up",
                },
                6 + idx * 6,
            )
        )
        lines.append(
            atom(
                "ATTR",
                f"pn{idx}",
                {
                    "partId": R_PART, "groupId": "", "locked": False, "zIndex": 4 + idx * 4,
                    "parentId": pin_id, "key": "Pin Name", "value": str(pin_no), "keyVisible": False,
                    "valueVisible": False, "x": name_x, "y": -4.91498, "rotation": 0, "color": None,
                    "fillColor": None, "fontFamily": None, "fontSize": None, "strikeout": False,
                    "underline": False, "italic": False, "fontWeight": False, "align": align,
                    "version": "2.0", "yAxisDirection": "up",
                },
                7 + idx * 6,
            )
        )
        lines.append(
            atom(
                "ATTR",
                f"pnum{idx}",
                {
                    "partId": R_PART, "groupId": "", "locked": False, "zIndex": 5 + idx * 4,
                    "parentId": pin_id, "key": "Pin Number", "value": str(pin_no), "keyVisible": False,
                    "valueVisible": False, "x": num_x, "y": -0.91498, "rotation": 0, "color": None,
                    "fillColor": None, "fontFamily": None, "fontSize": None, "strikeout": False,
                    "underline": False, "italic": False, "fontWeight": False, "align": align,
                    "version": "2.0", "yAxisDirection": "up",
                },
                8 + idx * 6,
            )
        )
        lines.append(
            atom(
                "ATTR",
                f"ptype{idx}",
                {
                    "partId": R_PART, "groupId": "", "locked": False, "zIndex": 6 + idx * 4,
                    "parentId": pin_id, "key": "Pin Type", "value": "IN", "keyVisible": False,
                    "valueVisible": False, "x": px, "y": 0, "rotation": 0, "color": None,
                    "fillColor": None, "fontFamily": None, "fontSize": None, "strikeout": None,
                    "underline": None, "italic": None, "fontWeight": None, "align": "LEFT_BOTTOM",
                    "version": "2.0", "yAxisDirection": "up",
                },
                9 + idx * 6,
            )
        )
    lines.append(atom("ELE_PLACEHOLDER", "placeholder9", {"dataType": "RECT", "max": 10}, 15))
    lines.append(
        atom(
            "RECT",
            "e11",
            {
                "partId": R_PART, "groupId": "", "locked": False, "zIndex": 11, "dotX1": -10,
                "dotY1": -4, "dotX2": 10, "dotY2": 4, "radiusX": 0, "radiusY": 0, "rotation": 0,
                "strokeColor": None, "strokeStyle": None, "fillColor": None, "strokeWidth": None,
                "fillStyle": None, "yAxisDirection": "up",
            },
            16,
        )
    )
    return lines


def netflag_symbol(sym_uuid: str, title: str, net: str, ticket_base: int) -> list[str]:
    lines = [dochead("SYMBOL", sym_uuid)]
    t = ticket_base
    lines.append(atom("META", "META", {"title": title, "description": "", "tags": [], "docType": 18, "source": ""}, t))
    for key, visible, z in [("Name", True, 9), ("Global Net Name", False, 11)]:
        lines.append(
            atom(
                "ATTR",
                f"{key[:3]}{ticket_base}",
                {
                    "x": 0, "y": 10, "rotation": 0, "color": None, "fontFamily": None, "fontSize": None,
                    "fontWeight": None, "italic": None, "underline": None, "align": "CENTER_BOTTOM",
                    "value": net, "keyVisible": None, "valueVisible": visible, "key": key,
                    "fillColor": None, "parentId": NF_PART, "zIndex": z, "partId": NF_PART,
                    "yAxisDirection": "up",
                },
                ticket_base + 1,
            )
        )
    lines.append(atom("CANVAS", "CANVAS", {"originX": 0, "originY": 0, "yAxisDirection": "up"}, 1))
    lines.append(atom("PART", NF_PART, {"BBOX": [-5, 10, 5, 5], "title": ""}, 2))
    lines.append(atom("ELE_PLACEHOLDER", f"ph{ticket_base}a", {"dataType": "ATTR", "max": 6}, 3))
    lines.append(
        atom(
            "ATTR",
            "e8",
            {
                "partId": NF_PART, "groupId": "", "locked": False, "zIndex": 1, "parentId": "",
                "key": "Symbol", "value": title, "keyVisible": False, "valueVisible": False,
                "x": 0, "y": -30, "rotation": 360, "color": None, "fillColor": None, "fontFamily": None,
                "fontSize": None, "strikeout": None, "underline": None, "italic": None, "fontWeight": None,
                "align": None, "yAxisDirection": "up",
            },
            5,
        )
    )
    lines.append(atom("ELE_PLACEHOLDER", f"ph{ticket_base}b", {"dataType": "PIN", "max": 10}, 6))
    lines.append(
        atom(
            "PIN",
            "e11",
            {
                "partId": NF_PART, "groupId": "", "locked": False, "zIndex": 3, "display": True,
                "x": 0, "y": 0, "length": 5, "rotation": 90, "color": None, "pinShape": "NONE",
                "yAxisDirection": "up",
            },
            7,
        )
    )
    lines.append(
        atom(
            "ATTR",
            "e12",
            {
                "partId": NF_PART, "groupId": "", "locked": False, "zIndex": 4, "parentId": "e11",
                "key": "Pin Name", "value": "Pin1", "keyVisible": False, "valueVisible": False,
                "x": 0, "y": 5, "rotation": 90, "color": None, "fillColor": None, "fontFamily": None,
                "fontSize": None, "strikeout": None, "underline": None, "italic": None, "fontWeight": None,
                "align": "LEFT_MIDDLE", "yAxisDirection": "up",
            },
            8,
        )
    )
    lines.append(
        atom(
            "ATTR",
            "e15",
            {
                "partId": NF_PART, "groupId": "", "locked": False, "zIndex": 5, "parentId": "e11",
                "key": "Pin Number", "value": "1", "keyVisible": False, "valueVisible": False,
                "x": 0, "y": 4.5, "rotation": 90, "color": None, "fillColor": None, "fontFamily": None,
                "fontSize": None, "strikeout": None, "underline": None, "italic": None, "fontWeight": None,
                "align": None, "yAxisDirection": "up",
            },
            9,
        )
    )
    lines.append(
        atom(
            "ATTR",
            "e20",
            {
                "partId": NF_PART, "groupId": "", "locked": False, "zIndex": 6, "parentId": "e11",
                "key": "Pin Type", "value": "IN", "keyVisible": False, "valueVisible": False,
                "x": -14, "y": -2, "rotation": 90, "color": None, "fillColor": None, "fontFamily": None,
                "fontSize": None, "strikeout": None, "underline": None, "italic": None, "fontWeight": None,
                "align": None, "yAxisDirection": "up",
            },
            10,
        )
    )
    lines.append(atom("ELE_PLACEHOLDER", f"ph{ticket_base}c", {"dataType": "POLY", "max": 22}, 11))
    for i, pts in enumerate([[[-5, 10], [5, 10]], [[0, 10], [0, 5]]]):
        lines.append(
            atom(
                "POLY",
                f"e2{3 + i}",
                {
                    "partId": NF_PART, "groupId": "", "locked": False, "zIndex": 7 + i,
                    "points": [{"x": x, "y": y} for x, y in pts], "closed": False,
                    "strokeColor": None, "strokeStyle": None, "fillColor": None, "strokeWidth": None,
                    "fillStyle": None, "yAxisDirection": "up",
                },
                12 + i,
            )
        )
    return lines


def r_device() -> list[str]:
    lines = [dochead("DEVICE", R_DEV_UUID)]
    lines.append(
        atom(
            "META",
            "META",
            {
                "title": "R_2P",
                "tags": [],
                "source": "",
                "images": [""],
                "attributes": {
                    "Symbol": R_SYM_UUID,
                    "Designator": "R?",
                    "Name": "={Value}",
                    "Value": "10k",
                    "Add into BOM": "yes",
                    "Convert to PCB": "yes",
                    "SymbolName": json.dumps({"name": "R_2P", "uuid": R_SYM_UUID, "source": ""}, separators=(",", ":")),
                    "Footprint": "",
                    "FootprintName": json.dumps({"name": "", "source": "", "uuid": ""}, separators=(",", ":")),
                },
            },
            60,
        )
    )
    return lines


def nf_device(dev_uuid: str, sym_uuid: str, title: str, net: str, ticket: int) -> list[str]:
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
            ticket,
        )
    )
    return lines


_ATTR_SEQ = 0


def _attr_row(ticket: int, body: dict) -> str:
    global _ATTR_SEQ
    _ATTR_SEQ += 1
    return atom("ATTR", f"a2{_ATTR_SEQ:014x}", body, ticket)


def page_attr(ticket: int, parent: str, key: str, value, **extra) -> str:
    base = {
        "x": None, "y": None, "rotation": 0, "color": None, "fontFamily": None, "fontSize": None,
        "fontWeight": None, "italic": None, "underline": None, "align": None, "value": value,
        "keyVisible": None, "valueVisible": None, "key": key, "fillColor": None, "parentId": parent,
        "zIndex": None, "locked": False, "yAxisDirection": "up",
    }
    base.update(extra)
    return _attr_row(ticket, base)


def component(ticket_base: int, cid: str, part_id: str, x: float, y: float, attrs: list[tuple[str, object]], z: int, attrs_json: dict | None = None) -> list[str]:
    lines = []
    lines.append(
        atom(
            "COMPONENT",
            cid,
            {
                "partId": part_id, "x": x, "y": y, "rotation": 0, "isMirror": False,
                "attrs": attrs_json
                or {
                    "Footprints": "[]", "Devices": "[]", "DeviceName": None, "FootprintName": None,
                    "pinClass": {}, "differentialPairClass": {}, "Symbols": "[]",
                },
                "zIndex": z, "yAxisDirection": "up",
            },
            ticket_base,
        )
    )
    for i, (key, value) in enumerate(attrs):
        extra = {}
        if key in ("Designator", "Name"):
            extra = {"x": x - 10, "y": y + 5, "valueVisible": True}
        lines.append(page_attr(ticket_base + 1 + i, cid, key, value, **extra))
    return lines


def wire(ticket_base: int, wid: str, pts: list[tuple[float, float]], net: str, z: int) -> list[str]:
    lines = [atom("WIRE", wid, {"zIndex": z}, ticket_base)]
    for i in range(len(pts) - 1):
        (x1, y1), (x2, y2) = pts[i], pts[i + 1]
        lines.append(
            atom(
                "LINE",
                f"d2{ticket_base:06x}{i:06x}",
                {
                    "fillColor": None, "fillStyle": None, "strokeColor": None, "strokeStyle": None,
                    "strokeWidth": None, "startX": x1, "startY": y1, "endX": x2, "endY": y2,
                    "lineGroup": wid, "yAxisDirection": "up",
                },
                ticket_base + 1 + i,
            )
        )
    lines.append(page_attr(ticket_base + 20, wid, "NET", net, x=(pts[0][0] + pts[-1][0]) / 2, y=pts[0][1], keyVisible=False, valueVisible=True))
    lines.append(page_attr(ticket_base + 21, wid, "Relevance", "[]"))
    return lines


def page() -> list[str]:
    lines = [dochead("SCH_PAGE", PAGE_UUID)]
    lines.append(atom("META", "META", {"title": "P1", "schematic": SCH_UUID, "source": "", "zIndex": 1}, 3))
    lines.append(atom("CANVAS", "CANVAS", {"originX": 0, "originY": 0, "yAxisDirection": "up"}, 2))

    # R1 at (100,100), R2 at (100,200)
    lines += component(
        100, "c000000000000001", R_PART, 100, 100,
        [("Symbol", R_SYM_UUID), ("Device", R_DEV_UUID), ("Unique ID", "r1"), ("Add into BOM", "yes"),
         ("Convert to PCB", "yes"), ("Footprint", None), ("Designator", "R1"), ("Name", "={Value}"), ("Value", "10k")],
        10,
    )
    lines += component(
        140, "c000000000000002", R_PART, 100, 300,
        [("Symbol", R_SYM_UUID), ("Device", R_DEV_UUID), ("Unique ID", "r2"), ("Add into BOM", "yes"),
         ("Convert to PCB", "yes"), ("Footprint", None), ("Designator", "R2"), ("Name", "={Value}"), ("Value", "10k")],
        11,
    )

    # netflags: VCC at (60,100), GND at (160,200)
    nf_common = {"Footprints": "[]", "Devices": "[]", "DeviceName": None, "FootprintName": None}
    lines += component(
        200, "c000000000000011", NF_PART, 60, 100,
        [("Symbol", VCC_SYM_UUID), ("Device", VCC_DEV_UUID), ("Relevance", "[]"), ("Name", "VCC"), ("Global Net Name", "VCC")],
        12, attrs_json=nf_common,
    )
    lines += component(
        220, "c000000000000021", NF_PART, 160, 300,
        [("Symbol", GND_SYM_UUID), ("Device", GND_DEV_UUID), ("Relevance", "[]"), ("Name", "GND"), ("Global Net Name", "GND")],
        13, attrs_json=nf_common,
    )

    lines += wire(300, "e200000000000001", [(60, 100), (80, 100)], "VCC", 1)
    lines += wire(320, "e200000000000002", [(120, 100), (120, 200), (40, 200), (40, 300), (80, 300)], "MID", 2)
    lines += wire(360, "e200000000000004", [(120, 300), (160, 300)], "GND", 4)

    # ensure unique ATTR ids in page: our page_attr uses ticket-based ids unique by ticket
    return lines


def build() -> dict[str, str]:
    sch_lines: list[str] = []
    sch_lines += r_symbol()
    sch_lines += netflag_symbol(VCC_SYM_UUID, "Power-VCC", "VCC", 500)
    sch_lines += netflag_symbol(GND_SYM_UUID, "Power-GND", "GND", 700)
    sch_lines += r_device()
    sch_lines += nf_device(VCC_DEV_UUID, VCC_SYM_UUID, "Power-VCC", "VCC", 800)
    sch_lines += nf_device(GND_DEV_UUID, GND_SYM_UUID, "Power-GND", "GND", 840)
    sch_lines += page()

    ecfg = "\n".join(
        [
            dochead("SCH", SCH_UUID, ticket=1).replace('"docType":"SCH"', '"docType":"SCH"'),
            json.dumps({"type": "META", "ticket": 2, "id": "META"}, separators=(",", ":"))
            + "||"
            + json.dumps({"title": "Schematic1", "source": "", "board": BOARD_UUID, "zIndex": None}, separators=(",", ":"))
            + "|",
        ]
    )
    # ecfg DOCHEAD has no ticket field in the reference implementation
    ecfg = ecfg.replace('"ticket":1,', "")

    proj = {
        "name": PROJECT,
        "owner_uuid": OWNER_UUID,
        "creator_uuid": OWNER_UUID,
        "created_at": "2026-12-25 00:00:00",
        "updated_at": "2026-12-25 00:00:00",
        "modifier_uuid": OWNER_UUID,
        "content": "AgentLens self-authored minimal fixture: 2 resistors, 3 nets (VCC/MID/GND)",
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
        f"{PROJECT}.eprj3": json.dumps(proj, ensure_ascii=False, indent=2) + "\n",
    }


def main() -> int:
    files = build()
    for rel, content in files.items():
        path = os.path.join(FIXTURE, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        print("wrote", path, len(content))
    return 0


if __name__ == "__main__":
    sys.exit(main())
