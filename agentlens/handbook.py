"""Board Handbook: manual-grounded, evidence-carrying user/maintenance manual.

Inputs:
- canonical netlist (from `agentlens verify --save-netlist` or a live EDA probe)
- BOM attributes parsed from `.esch2` component ATTR rows (ref -> value)
- compiled knowledge cards (`agentlens docs compile`)

Outputs (written by `write_handbook`):
- handbook.json  (deterministic, schema `agentlens-handbook-v1`)
- handbook.html  (offline single-file interactive manual)
- manifest.json  (sha256 of inputs/outputs + per-check evidence hashes)

Every conclusion carries: manual citation (doc + page/section + verbatim quote +
hashes), board evidence (pins/nets) and a conclusion hash.  Checks that the manual
does not cover are reported as INCONCLUSIVE (never guessed).
"""

from __future__ import annotations

import html
import json
import os
import re

from . import docs as docs_mod

FORMAT = "agentlens-handbook-v1"
MANIFEST_FORMAT = "agentlens-handbook-manifest-v1"

CODE_TO_CARD_FILTER = {
    "LDO_ENABLE_FLOATING": {"category": "enable"},
    "LDO_OUTPUT_CAP_MISSING": {"category": "cap-output"},
    "MCU_DECOUPLING_MISSING": {"category": "decouple"},
    "I2C_PULLUP_MISSING": {"category": "i2c"},
    "MCU_IO_OVER_VOLTAGE": {"category": "io-voltage"},
    "SENSOR_VDD_OVER_VOLTAGE": {"category": "abs-max"},
}


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #


def sha256_json(obj) -> str:
    return docs_mod.sha256_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


_BOM_EXTRA_ATTRS = {
    "Manufacturer Part": "mpn",
    "Manufacturer": "manufacturer",
    "Supplier Part": "supplier_part",
    "Supplier": "supplier",
    "LCSC Part Name": "lcsc_name",
    "Footprint": "footprint",
}
_BOM_ATTR_KEYS = {"Designator", "Value", *_BOM_EXTRA_ATTRS}


def load_netlist(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or "pins" not in data or "nets" not in data:
        raise ValueError(f"not an agentlens netlist: {path}")
    return data


def bom_from_project(project: str) -> dict:
    """Parse component Designator/Value attrs from schematic .esch2 sources."""
    project = os.path.abspath(project)
    if not os.path.isdir(project):
        raise ValueError(f"project directory not found: {project}")
    attrs: dict[str, dict] = {}
    for base, dirs, names in os.walk(project):
        dirs[:] = sorted(d for d in dirs if d not in (".git", "__pycache__", "node_modules"))
        for name in sorted(names):
            if not name.lower().endswith(".esch2"):
                continue
            path = os.path.join(base, name)
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    line = line.rstrip("\r\n")
                    if "||" not in line:
                        continue
                    head_s, rest = line.split("||", 1)
                    if rest.endswith("|"):
                        rest = rest[:-1]
                    try:
                        head = json.loads(head_s)
                        if head.get("type") != "ATTR":
                            continue
                        body = json.loads(rest)
                    except Exception:
                        continue
                    pid = body.get("parentId")
                    key = body.get("key")
                    if pid and key in _BOM_ATTR_KEYS:
                        attrs.setdefault(pid, {})[key] = body.get("value")
    bom: dict[str, dict] = {}
    for d in attrs.values():
        ref = d.get("Designator")
        if not ref or str(ref).endswith("?"):
            continue
        row = {"ref": str(ref), "value": "" if d.get("Value") is None else str(d.get("Value"))}
        for key, field in _BOM_EXTRA_ATTRS.items():
            val = d.get(key)
            if val is not None and str(val).strip():
                row[field] = str(val).strip()
        bom[str(ref)] = row
    return {k: bom[k] for k in sorted(bom, key=_natural_key)}


def _natural_key(ref: str):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", str(ref))]


def _parse_volts(value) -> float | None:
    if value is None:
        return None
    m = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*V\s*$", str(value), re.I)
    return float(m.group(1)) if m else None


def _parse_cap(value) -> float | None:
    """Return capacitance in microfarads (uF)."""
    if not value:
        return None
    s = str(value).strip().lower().replace("µ", "u").replace("μ", "u").replace(" ", "")
    m = re.match(r"^([0-9]+(?:\.[0-9]+)?)(pf|nf|uf|f)$", s)
    if not m:
        return None
    mult = {"pf": 1e-6, "nf": 1e-3, "uf": 1.0, "f": 1e6}[m.group(2)]
    return float(m.group(1)) * mult


def _is_capacitor(ref: str) -> bool:
    return bool(re.match(r"^C\d+$", ref or "", re.I))


def _is_resistor(ref: str) -> bool:
    return bool(re.match(r"^R\d+$", ref or "", re.I))


def _name_voltage(net: str) -> float | None:
    n = (net or "").upper().strip()
    compact = n.replace("_", "").replace("-", "").replace("+", "").replace(" ", "")
    if compact in ("GND", "AGND", "DGND", "VSS", "0V") or compact.endswith("GND"):
        return 0.0
    if compact in ("5V", "VCC5", "VIN5", "VBUS", "USB5V", "P5V"):
        return 5.0
    if re.search(r"(^|[^0-9])5V([^0-9]|$)", n):
        return 5.0
    if compact in ("3V3", "3.3V", "VCC3V3", "VDD3V3", "VDD33", "VCC33", "VDD3", "V3V3"):
        return 3.3
    return None


def _pin_records(netlist: dict, ref: str) -> list[dict]:
    out = []
    for key, rec in sorted((netlist.get("pins") or {}).items()):
        if key.split(".", 1)[0] == ref:
            out.append(
                {
                    "key": key,
                    "pin": key.split(".", 1)[1],
                    "pin_name": rec.get("pin_name") or rec.get("pinName") or "",
                    "net": rec.get("net") or "",
                    "page": rec.get("page"),
                }
            )
    return out


def find_pins(netlist: dict, ref: str, name: str | None = None) -> list[dict]:
    recs = _pin_records(netlist, ref)
    if name is None:
        return recs
    return [r for r in recs if (r["pin_name"] or "").upper() == name.upper()]


def _members(netlist: dict, net: str) -> list[str]:
    return list((netlist.get("nets") or {}).get(net) or [])


def _display_net(net: str) -> str:
    if not net:
        return "(无网络)"
    if net.startswith("~unnamed~"):
        return f"{net}（未命名/悬空）"
    return net


def _cards_for(cards: list[dict], category: str | None = None, component: str | None = None, tags: list[str] | None = None) -> list[dict]:
    out = []
    for c in cards:
        if category and c.get("category") != category:
            continue
        if component and c.get("component") != component:
            continue
        if tags and not all(t in (c.get("tags") or []) for t in tags):
            continue
        out.append(c)
    return out


def _first_card(cards: list[dict], **filters):
    found = _cards_for(cards, **filters)
    return found[0] if found else None


def citation(card: dict | None) -> dict | None:
    if not card:
        return None
    return {
        "kind": "manual",
        "card_id": card.get("id"),
        "doc": card.get("doc"),
        "doc_path": card.get("doc_path"),
        "doc_sha256": card.get("doc_sha256"),
        "page": card.get("page"),
        "section": card.get("section"),
        "heading": card.get("heading"),
        "quote": card.get("quote"),
        "quote_sha256": card.get("quote_sha256"),
        "quote_verified": card.get("quote_verified"),
    }


def rail_voltage_map(netlist: dict, cards: list[dict]) -> dict[str, float]:
    out: dict[str, float] = {}
    for net in (netlist.get("nets") or {}):
        v = _name_voltage(net)
        if v is not None:
            out[net] = v
    for card in cards:
        if card.get("category") != "pinout":
            continue
        ref = card.get("component")
        for pin_name, val in (card.get("params") or {}).items():
            v = _parse_volts(val)
            if v is None:
                continue
            for pr in find_pins(netlist, ref, pin_name):
                net = pr["net"]
                if net and not net.startswith("~unnamed~"):
                    out.setdefault(net, v)
    return out


def _infer_net_voltage(net: str, netlist: dict, rail_map: dict[str, float]) -> tuple[float | None, str | None]:
    if net in rail_map:
        return rail_map[net], "rail/pinout"
    best: float | None = None
    for m in _members(netlist, net):
        rref = m.split(".", 1)[0]
        if not _is_resistor(rref):
            continue
        for pr in _pin_records(netlist, rref):
            if pr["net"] != net and pr["net"] in rail_map:
                v = rail_map[pr["net"]]
                if best is None or v > best:
                    best = v
    if best is not None:
        return best, "resistor-to-rail"
    return None, None


def _base_check(cid: str, code: str, title: str, status: str, message: str, citations: list[dict], evidence: dict) -> dict:
    d = {
        "id": cid,
        "code": code,
        "title": title,
        "status": status,
        "message": message,
        "citations": citations,
        "evidence": evidence,
    }
    d["evidence_sha256"] = sha256_json({k: d[k] for k in ("id", "code", "title", "status", "message", "citations", "evidence")})
    return d


# --------------------------------------------------------------------------- #
# doc-grounded checks (card-driven: no hard-coded component refs)
# --------------------------------------------------------------------------- #


def _find_pins_loose(netlist: dict, ref: str, name: str) -> list[dict]:
    exact = find_pins(netlist, ref, name)
    if exact:
        return exact
    u = (name or "").upper()
    return [r for r in _pin_records(netlist, ref) if (r["pin_name"] or "").upper().startswith(u)]


def _power_pins_for(cards: list[dict], component: str) -> set[str]:
    pinout = _first_card(cards, category="pinout", component=component)
    names = (pinout or {}).get("power_pins") or ["VDD", "GND", "VSS", "VSSA", "VDDA", "VBAT"]
    return {str(p).upper() for p in names}


def _ldo_pinout_card(cards: list[dict]):
    for c in _cards_for(cards, category="pinout"):
        params = {str(k).upper(): v for k, v in (c.get("params") or {}).items()}
        if "VIN" in params and "VOUT" in params:
            return c
    return None


def _supply_net_for(netlist: dict, cards: list[dict], component: str) -> str | None:
    pinout = _first_card(cards, category="pinout", component=component)
    if pinout:
        for key, val in (pinout.get("params") or {}).items():
            if _parse_volts(val) is None and not any(tok in str(key).upper() for tok in ("VDD", "VCC")):
                continue
            if _parse_volts(val) is None:
                continue
            for r in _find_pins_loose(netlist, component, str(key)):
                if r["net"] and not r["net"].startswith("~unnamed~"):
                    return r["net"]
    for pname in ("VDD", "VDDIO", "VCC", "VIO"):
        for r in _find_pins_loose(netlist, component, pname):
            if r["net"] and not r["net"].startswith("~unnamed~"):
                return r["net"]
    return None


def check_ldo_enable(netlist: dict, bom: dict, cards: list[dict], rail_map: dict) -> dict | None:
    cid, code, title = "ldo_enable", "LDO_ENABLE_FLOATING", "电源使能脚（EN/CE）"
    ecs = _cards_for(cards, category="enable")
    if not ecs:
        return None
    cites = [citation(c) for c in ecs]
    items = []
    failing = []
    missing_refs = set()
    for card in ecs:
        ref = card.get("component")
        ldo = _ldo_pinout_card(cards)
        vin_net = None
        if ldo and ldo.get("component") == ref:
            pi = _pin_info(netlist, ref, "VIN", rail_map)
            vin_net = (pi or {}).get("net")
        for pname in card.get("pins") or ["EN"]:
            precs = _find_pins_loose(netlist, ref, pname)
            if not precs:
                missing_refs.add(f"{ref}.{pname}")
                items.append({"component": ref, "pin": None, "pin_name": pname, "net": None, "net_members": [], "floating": True, "note": "网表中找不到该引脚"})
                continue
            for p in precs:
                net = p["net"]
                members = _members(netlist, net)
                floating = (not net) or net.startswith("~unnamed~") or len(members) < 2
                voltage = rail_map.get(net)
                low = voltage is not None and voltage == 0.0
                items.append(
                    {
                        "component": ref,
                        "pin": p["key"],
                        "pin_name": pname,
                        "net": net,
                        "net_members": members,
                        "voltage": voltage,
                        "vin_net": vin_net,
                        "floating": floating,
                        "pulled_low": low,
                    }
                )
                if floating:
                    failing.append(f"{p['key']}（{pname}）悬空：网络 {_display_net(net)} 只有 {len(members)} 个引脚")
                elif low:
                    failing.append(f"{p['key']}（{pname}）接到 GND（低电平，芯片被关断）")
    evidence = {"items": items, "components": [c.get("component") for c in ecs], "rule_params": [c.get("params") or {} for c in ecs]}
    if missing_refs:
        return _base_check(cid, code, title, "INCONCLUSIVE", f"网表中找不到 {', '.join(sorted(missing_refs))}，无法判定使能脚", cites, evidence)
    if failing:
        return _base_check(cid, code, title, "FAIL", "；".join(failing) + "（手册要求使能脚不得悬空；常开应用应接高/接 VIN）", cites, evidence)
    summary = "；".join(f"{i['pin']}（{i['pin_name']}）→ {_display_net(i['net'])}（成员 {len(i['net_members'])}）" for i in items if i.get("pin"))
    return _base_check(cid, code, title, "PASS", f"使能脚非悬空：{summary}", cites, evidence)


def _caps_between(netlist: dict, bom: dict, a_net: str, gnd_nets: set[str]) -> list[dict]:
    refs = sorted(set(bom) | {k.split(".", 1)[0] for k in (netlist.get("pins") or {})}, key=_natural_key)
    caps = []
    for ref in refs:
        if not _is_capacitor(ref):
            continue
        recs = _pin_records(netlist, ref)
        nets = {r["net"] for r in recs}
        if a_net in nets and (nets & gnd_nets):
            val = (bom.get(ref) or {}).get("value") or ""
            caps.append({"ref": ref, "value": val, "uf": _parse_cap(val), "pins": [r["key"] for r in recs], "nets": sorted(nets)})
    return caps


def check_ldo_output_cap(netlist: dict, bom: dict, cards: list[dict], rail_map: dict) -> dict | None:
    cid, code, title = "ldo_output_cap", "LDO_OUTPUT_CAP_MISSING", "LDO 输出电容"
    ccs = _cards_for(cards, category="cap-output")
    if not ccs:
        return None
    cites = [citation(c) for c in ccs]
    gnd_nets = {n for n, v in rail_map.items() if v == 0.0}
    items, failing, missing = [], [], []
    for card in ccs:
        ref = card.get("component")
        pname = (card.get("pins") or ["VOUT"])[0]
        c_min = _parse_cap((card.get("params") or {}).get("C_MIN", "1uF")) or 1.0
        precs = find_pins(netlist, ref, pname)
        if not precs:
            missing.append(f"{ref}.{pname}")
            continue
        pin = precs[0]
        vout_net = pin["net"]
        caps = _caps_between(netlist, bom, vout_net, gnd_nets)
        matching = [c for c in caps if c["uf"] is not None and c["uf"] >= c_min - 1e-9]
        unknown = [c for c in caps if c["uf"] is None]
        item = {"component": ref, "pin_name": pname, "pin": pin["key"], "vout_net": vout_net, "gnd_nets": sorted(gnd_nets), "caps": caps, "c_min_uF": c_min}
        if matching:
            item["status"] = "PASS"
            item["message"] = f"{ref}.{pname}（{vout_net}–GND）输出电容满足 ≥{c_min:g}µF：{', '.join(c['ref'] + '=' + (c['value'] or '?') for c in matching)}"
        elif caps and unknown and not matching:
            item["status"] = "INCONCLUSIVE"
            item["message"] = f"{ref}.{pname}（{vout_net}–GND）有电容但容值无法识别，需人工确认：{', '.join(c['ref'] + '=' + (c['value'] or '?') for c in caps)}"
        else:
            item["status"] = "FAIL"
            item["message"] = f"{ref}.{pname}（{vout_net}–GND）未发现 ≥{c_min:g}µF 输出电容（找到：{', '.join(c['ref'] for c in caps) or '无'}）"
            failing.append(item["message"])
        items.append(item)
    evidence = {"items": items, "rule_params": [c.get("params") or {} for c in ccs]}
    if failing:
        return _base_check(cid, code, title, "FAIL", "；".join(failing), cites, evidence)
    if missing:
        return _base_check(cid, code, title, "INCONCLUSIVE", f"网表中找不到 {', '.join(missing)}，无法判定输出电容", cites, evidence)
    if any(i["status"] == "INCONCLUSIVE" for i in items):
        return _base_check(cid, code, title, "INCONCLUSIVE", "；".join(i["message"] for i in items if i["status"] == "INCONCLUSIVE"), cites, evidence)
    return _base_check(cid, code, title, "PASS", "；".join(i["message"] for i in items), cites, evidence)


def check_mcu_decoupling(netlist: dict, bom: dict, cards: list[dict], rail_map: dict) -> dict | None:
    cid, code, title = "mcu_decoupling", "MCU_DECOUPLING_MISSING", "芯片电源去耦"
    ccs = _cards_for(cards, category="decouple")
    if not ccs:
        return None
    cites = [citation(c) for c in ccs]
    gnd_nets = {n for n, v in rail_map.items() if v == 0.0}
    items, failing, inconclusive, missing = [], [], [], []
    for card in ccs:
        ref = card.get("component")
        target = _parse_cap((card.get("params") or {}).get("C", "100nF")) or 0.1
        pins: list[dict] = []
        for pname in card.get("pins") or ["VDD"]:
            pins.extend(_find_pins_loose(netlist, ref, pname))
        seen_keys = set()
        pins = [p for p in pins if not (p["key"] in seen_keys or seen_keys.add(p["key"]))]
        if not pins:
            missing.append(f"{ref}.{'/'.join(card.get('pins') or ['VDD'])}")
            continue
        nets = sorted({p["net"] for p in pins if p["net"] and not p["net"].startswith("~unnamed~")})
        for net in nets:
            caps = _caps_between(netlist, bom, net, gnd_nets)
            matching = [c for c in caps if c["uf"] is not None and target * 0.5 <= c["uf"] <= target * 2.0]
            unknown = [c for c in caps if c["uf"] is None]
            item = {"component": ref, "net": net, "pins": [p["key"] for p in pins if p["net"] == net], "target_uF": target, "gnd_nets": sorted(gnd_nets), "caps": caps}
            if matching:
                item["status"] = "PASS"
                item["message"] = f"{ref}（{net}–GND）去耦电容满足 {target:g}µF：{', '.join(c['ref'] + '=' + (c['value'] or '?') for c in matching)}"
            elif caps and unknown:
                item["status"] = "INCONCLUSIVE"
                item["message"] = f"{ref}（{net}–GND）有电容但容值无法识别，需人工确认：{', '.join(c['ref'] + '=' + (c['value'] or '?') for c in caps)}"
                inconclusive.append(item["message"])
            else:
                item["status"] = "FAIL"
                item["message"] = f"{ref}（{net}–GND）未发现 {target:g}µF 去耦电容（找到：{', '.join(c['ref'] + '=' + (c['value'] or '?') for c in caps) or '无'}）"
                failing.append(item["message"])
            items.append(item)
        if not nets:
            missing.append(f"{ref}（无有效电源网络）")
    evidence = {"items": items, "rule_params": [c.get("params") or {} for c in ccs]}
    if failing:
        return _base_check(cid, code, title, "FAIL", "；".join(failing), cites, evidence)
    if missing:
        return _base_check(cid, code, title, "INCONCLUSIVE", f"网表中找不到电源引脚 {', '.join(missing)}，无法判定去耦", cites, evidence)
    if inconclusive:
        return _base_check(cid, code, title, "INCONCLUSIVE", "；".join(inconclusive), cites, evidence)
    return _base_check(cid, code, title, "PASS", "；".join(i["message"] for i in items), cites, evidence)


def _pin_voltage_tolerance(netlist: dict, cards: list[dict], rail_map: dict, ref: str, pname: str) -> dict:
    """Return nominal supply voltage and FT (5V-tolerant) limit for a pin."""
    supply_net = _supply_net_for(netlist, cards, ref)
    supply_v = rail_map.get(supply_net) if supply_net else None
    pinout = _first_card(cards, category="pinout", component=ref)
    if supply_v is None and pinout:
        for key, val in (pinout.get("params") or {}).items():
            if str(key).upper() in ("VDD", "VIO", "VCC", "VDDIO") and _parse_volts(val) is not None:
                supply_v = _parse_volts(val)
                break
    ft_pins: set[str] = set()
    ft_max: float | None = None
    for card in cards:
        if card.get("component") != ref:
            continue
        for p in card.get("ft_pins") or []:
            ft_pins.add(str(p).upper())
        val = (card.get("params") or {}).get("FT_MAX")
        if _parse_volts(val) is not None:
            ft_max = _parse_volts(val)
    first = (pname or "").upper().split("/")[0]
    return {
        "supply_net": supply_net,
        "supply_v": supply_v,
        "ft": first in ft_pins,
        "ft_max_v": ft_max if ft_max is not None else supply_v,
    }


def check_i2c_pullup(netlist: dict, bom: dict, cards: list[dict], rail_map: dict) -> dict | None:
    cid, code, title = "i2c_pullup", "I2C_PULLUP_MISSING", "I2C 总线上拉"
    i2c_cards = _cards_for(cards, category="i2c")
    if not i2c_cards:
        return None
    cites = [citation(c) for c in i2c_cards]
    pairs: list[tuple[str, str]] = []
    supply_net = None
    for card in i2c_cards:
        ref = card.get("component")
        for p in card.get("pins") or ["SDA", "SCL"]:
            if (ref, p) not in pairs:
                pairs.append((ref, p))
        if supply_net is None:
            supply_net = _supply_net_for(netlist, cards, ref)
    if supply_net is None:
        supply_net = next((n for n, v in rail_map.items() if abs(v - 3.3) < 1e-6), "3V3")
    supply_v = rail_map.get(supply_net, 3.3)
    net_rows: dict[str, dict] = {}
    missing_pins = []
    for ref, pname in pairs:
        precs = find_pins(netlist, ref, pname)
        if not precs:
            missing_pins.append(f"{ref}.{pname}")
            continue
        for p in precs:
            net = p["net"]
            row = net_rows.setdefault(net, {"net": net, "pins": [], "resistors": [], "wrong_rail": []})
            row["pins"].append(p["key"])
            row.setdefault("i2c_pins", []).append({"component": ref, "pin": p["key"], "pin_name": p["pin_name"]})
    for net, row in net_rows.items():
        if not net or net.startswith("~unnamed~"):
            continue
        row["members"] = _members(netlist, net)
        pin_tols = [
            {
                "pin": ip["pin"],
                "component": ip["component"],
                "pin_name": ip["pin_name"],
                **_pin_voltage_tolerance(netlist, cards, rail_map, ip["component"], ip["pin_name"]),
            }
            for ip in row.get("i2c_pins") or []
        ]
        row["i2c_tolerances"] = pin_tols
        for m in row["members"]:
            rref = m.split(".", 1)[0]
            if not _is_resistor(rref):
                continue
            recs = _pin_records(netlist, rref)
            others = [r for r in recs if r["key"] != m]
            other_nets = [r["net"] for r in others]
            for on in other_nets:
                ov = rail_map.get(on)
                if ov is None or ov == 0.0:
                    continue
                bad = []
                notes = []
                for tol in pin_tols:
                    if tol["supply_v"] is not None and ov <= tol["supply_v"] + 1e-6:
                        continue
                    if tol["ft"] and tol["ft_max_v"] is not None and ov <= tol["ft_max_v"] + 1e-6:
                        notes.append(f"{tol['pin']}({tol['pin_name']}) 为 FT 引脚，耐受 {tol['ft_max_v']:g}V")
                        continue
                    bad.append(f"{tol['pin']}({tol['pin_name']}) 上限 {tol['supply_v']}V")
                if bad:
                    row["wrong_rail"].append({"ref": rref, "pin": m, "other_net": on, "voltage": ov, "blocked_by": bad})
                elif notes:
                    row["resistors"].append({"ref": rref, "pin": m, "pullup_net": on, "pullup_voltage": ov, "other_nets": other_nets, "value": (bom.get(rref) or {}).get("value") or "", "tolerance": "；".join(notes)})
                elif on == supply_net:
                    row["resistors"].append({"ref": rref, "pin": m, "pullup_net": on, "pullup_voltage": ov, "other_nets": other_nets, "value": (bom.get(rref) or {}).get("value") or "", "tolerance": ""})
                else:
                    row["wrong_rail"].append({"ref": rref, "pin": m, "other_net": on, "voltage": ov, "blocked_by": [f"非 {supply_net} 上拉轨"]})
                break
    evidence = {
        "supply_net": supply_net,
        "supply_voltage": supply_v,
        "nets": net_rows,
        "missing_pins": missing_pins,
        "rule_params": i2c_cards[0].get("params") or {},
    }
    if not net_rows:
        return _base_check(cid, code, title, "INCONCLUSIVE", "网表中找不到 I2C 引脚（SDA/SCL），无法判定上拉", cites, evidence)
    failing = []
    for net, row in sorted(net_rows.items()):
        if row["wrong_rail"]:
            w = row["wrong_rail"][0]
            failing.append(
                f"{_display_net(net)} 的上拉接到 {w['other_net']}（{w['voltage']}V），超过 I2C 引脚耐压（{'；'.join(w.get('blocked_by') or [])}）"
            )
        elif not row["resistors"]:
            failing.append(f"{_display_net(net)} 缺少到 {supply_net} 的上拉电阻（成员：{', '.join(row.get('members') or [])}）")
    if failing:
        return _base_check(cid, code, title, "FAIL", "；".join(failing), cites, evidence)
    parts = []
    for net, row in sorted(net_rows.items()):
        desc = ", ".join(
            r["ref"] + ("=" + r["value"] if r["value"] else "") + "→" + str(r.get("pullup_net") or supply_net)
            + (f"（{r['tolerance']}）" if r.get("tolerance") else "")
            for r in row["resistors"]
        )
        parts.append(f"{net}: {desc}")
    return _base_check(cid, code, title, "PASS", "I2C 上拉满足手册要求：" + "；".join(parts), cites, evidence)


def check_mcu_io_voltage(netlist: dict, bom: dict, cards: list[dict], rail_map: dict) -> dict | None:
    cid, code, title = "mcu_io_voltage", "MCU_IO_OVER_VOLTAGE", "IO 电压域"
    iov_cards = _cards_for(cards, category="io-voltage")
    if not iov_cards:
        return None
    cites = [citation(c) for c in iov_cards]
    items = []
    all_violations: list[dict] = []
    all_checked: list[dict] = []
    all_tolerated: list[dict] = []
    all_unknown: list[dict] = []
    for card in iov_cards:
        ref = card.get("component")
        vmax = _parse_volts((card.get("params") or {}).get("VIO_MAX", "3.6V")) or 3.6
        ft_max = _parse_volts((card.get("params") or {}).get("FT_MAX", "")) or vmax
        ft_pins = {str(p).upper() for p in (card.get("ft_pins") or [])}
        power_pins = _power_pins_for(cards, ref)
        checked, violations, tolerated, unknown = [], [], [], []
        for p in _pin_records(netlist, ref):
            pname = (p["pin_name"] or "").upper()
            if pname in power_pins or pname.startswith(("VSS", "VDD")) or pname in ("GND", "VBAT", "VDDA"):
                continue
            v, basis = _infer_net_voltage(p["net"], netlist, rail_map)
            first_name = pname.split("/")[0]
            is_ft = first_name in ft_pins
            item = {"component": ref, "pin": p["key"], "pin_name": p["pin_name"], "net": p["net"], "voltage": v, "basis": basis, "ft": is_ft}
            if v is None:
                unknown.append(item)
                continue
            if is_ft and v > vmax + 1e-6:
                if v <= ft_max + 1e-6:
                    tolerated.append({**item, "limit_v": ft_max, "note": "FT 引脚按手册可耐受更高输入电压"})
                else:
                    violations.append({**item, "limit_v": ft_max})
                continue
            checked.append({**item, "limit_v": vmax})
            if v > vmax + 1e-6:
                violations.append({**item, "limit_v": vmax})
        items.append({"component": ref, "vio_max_v": vmax, "ft_max_v": ft_max, "ft_pins": sorted(ft_pins), "power_pins": sorted(power_pins), "checked": checked, "violations": violations, "tolerated": tolerated, "unknown": unknown})
        all_violations.extend(violations)
        all_checked.extend(checked)
        all_tolerated.extend(tolerated)
        all_unknown.extend(unknown)
    evidence = {"violations": all_violations, "checked": all_checked, "tolerated": all_tolerated, "unknown": all_unknown, "items": items}
    if all_violations:
        v0 = all_violations[0]
        msg = f"{v0['pin']}（{v0['pin_name']}）接在 {_display_net(v0['net'])}（{v0['voltage']}V，依据 {v0['basis']}），超过 {v0['component']} IO 电压上限 {v0['limit_v']}V"
        if len(all_violations) > 1:
            msg += f"；另有 {len(all_violations) - 1} 个 IO 超限"
        return _base_check(cid, code, title, "FAIL", msg, cites, evidence)
    msg = f"{len(all_checked)} 个 IO 引脚在电压上限内"
    if all_tolerated:
        msg += f"；{len(all_tolerated)} 个 5V/超压网络接在手册标注的 FT（耐受）引脚上，按手册放行：" + ", ".join(f"{t['pin']}({t['net']}={t['voltage']}V≤{t['limit_v']}V)" for t in all_tolerated[:6])
    if all_unknown:
        msg += f"；另有 {len(all_unknown)} 个信号网络电压未知，未据此判定"
    return _base_check(cid, code, title, "PASS", msg, cites, evidence)


def check_sensor_vdd_limit(netlist: dict, bom: dict, cards: list[dict], rail_map: dict) -> dict | None:
    cid, code, title = "sensor_vdd_limit", "SENSOR_VDD_OVER_VOLTAGE", "电源引脚耐压（绝对最大/推荐上限）"
    cards_abs = _cards_for(cards, category="abs-max")
    if not cards_abs:
        return None
    cites = [citation(c) for c in cards_abs]
    items, failing, inconclusive, missing = [], [], [], []
    for card in cards_abs:
        ref = card.get("component")
        vmax = _parse_volts((card.get("params") or {}).get("VDD_MAX", "3.6V")) or 3.6
        for pname in card.get("pins") or ["VDD"]:
            precs = _find_pins_loose(netlist, ref, pname)
            if not precs:
                missing.append(f"{ref}.{pname}")
                continue
            for pin in precs:
                net = pin["net"]
                v = rail_map.get(net)
                item = {"component": ref, "pin": pin["key"], "pin_name": pin["pin_name"], "net": net, "voltage": v, "vdd_max_v": vmax}
                if v is None:
                    item["status"] = "INCONCLUSIVE"
                    item["message"] = f"{pin['key']}（{pin['pin_name']}）接 {_display_net(net)}，无法从网名/手册判定该网络电压"
                    inconclusive.append(item["message"])
                elif v > vmax + 1e-6:
                    item["status"] = "FAIL"
                    item["message"] = f"{pin['key']}（{pin['pin_name']}）接 {_display_net(net)}（{v}V），超过手册上限 {vmax}V"
                    failing.append(item["message"])
                else:
                    item["status"] = "PASS"
                    item["message"] = f"{pin['key']}（{pin['pin_name']}）接 {_display_net(net)}（{v}V）≤ {vmax}V"
                items.append(item)
    evidence = {"items": items, "rule_params": [c.get("params") or {} for c in cards_abs]}
    if failing:
        return _base_check(cid, code, title, "FAIL", "；".join(failing), cites, evidence)
    if missing and not items:
        return _base_check(cid, code, title, "INCONCLUSIVE", f"网表中找不到 {', '.join(missing)}，无法判定耐压", cites, evidence)
    if inconclusive:
        return _base_check(cid, code, title, "INCONCLUSIVE", "；".join(inconclusive), cites, evidence)
    return _base_check(cid, code, title, "PASS", "；".join(i["message"] for i in items), cites, evidence)


def check_mcu_reset_filter(netlist: dict, bom: dict, cards: list[dict], rail_map: dict) -> dict | None:
    cid, code, title = "mcu_reset_filter", "MCU_RESET_FILTER_UNVERIFIED", "复位/未覆盖项"
    gap_cards = _cards_for(cards, category="gap")
    card = next((c for c in gap_cards if "reset" in (c.get("tags") or [])), None)
    if card is None:
        return None
    cites = [citation(card)]
    ref = card.get("component")
    pname = (card.get("pins") or ["NRST"])[0]
    precs = find_pins(netlist, ref, pname)
    evidence = {"component": ref, "pin_name": pname, "manual_coverage": "not covered", "pin": precs[0]["key"] if precs else None, "net": precs[0]["net"] if precs else None, "rule_params": card.get("params") or {}}
    fact = card.get("fact") or "手册未覆盖"
    return _base_check(cid, code, title, "INCONCLUSIVE", f"手册未覆盖：{fact}", cites, evidence)


CHECK_FUNCS = [
    check_ldo_enable,
    check_ldo_output_cap,
    check_mcu_decoupling,
    check_i2c_pullup,
    check_mcu_io_voltage,
    check_sensor_vdd_limit,
    check_mcu_reset_filter,
]


def evaluate_checks(netlist: dict, cards_doc: dict, bom: dict) -> list[dict]:
    cards = cards_doc.get("cards") or []
    rail_map = rail_voltage_map(netlist, cards)
    out = []
    for fn in CHECK_FUNCS:
        res = fn(netlist, bom, cards, rail_map)
        if res is not None:
            out.append(res)
    return out


# --------------------------------------------------------------------------- #
# handbook sections
# --------------------------------------------------------------------------- #


def _component_types(cards_doc: dict) -> dict:
    out = {}
    for doc in cards_doc.get("docs") or []:
        if doc.get("component") and doc.get("type") not in (None, "board"):
            out[doc["component"]] = doc
    return out


def build_blocks(netlist: dict, cards_doc: dict, bom: dict) -> list[dict]:
    docs_by_comp = _component_types(cards_doc)
    refs = set(bom) | {k.split(".", 1)[0] for k in (netlist.get("pins") or {})}
    prefix_types = [(r"^R\d", "resistor"), (r"^C\d", "capacitor"), (r"^SW\d", "button"), (r"^LED\d", "led"), (r"^TP\d", "test-point")]
    blocks = []
    for ref in sorted(refs, key=_natural_key):
        doc = docs_by_comp.get(ref)
        if doc:
            typ = doc.get("type")
        else:
            typ = "other"
            for rx, t in prefix_types:
                if re.match(rx, ref, re.I):
                    typ = t
                    break
        pins = _pin_records(netlist, ref)
        nets = sorted({p["net"] for p in pins if p["net"] and not p["net"].startswith("~")})
        brow = bom.get(ref) or {}
        block = {
            "ref": ref,
            "type": typ,
            "value": brow.get("value") or "",
            "model": (doc or {}).get("model"),
            "doc": (doc or {}).get("id"),
            "pins": len(pins),
            "nets": nets,
        }
        for key in ("mpn", "manufacturer", "supplier_part", "lcsc_name"):
            if brow.get(key):
                block[key] = brow[key]
        blocks.append(block)
    return blocks


def _pin_info(netlist: dict, ref: str, pin_name: str, rail_map: dict) -> dict | None:
    precs = find_pins(netlist, ref, pin_name)
    if not precs:
        precs = _find_pins_loose(netlist, ref, pin_name)
    if not precs:
        return None
    p = precs[0]
    return {
        "pin": p["key"],
        "pin_name": p["pin_name"],
        "net": p["net"],
        "voltage": rail_map.get(p["net"]),
        "net_members": _members(netlist, p["net"]),
    }


def build_power(netlist: dict, cards: list[dict], rail_map: dict) -> dict:
    ldo_card = _ldo_pinout_card(cards)
    ldo_ref = (ldo_card or {}).get("component") or "U2"
    enable_card = _first_card(cards, category="enable", component=ldo_ref) or _first_card(cards, category="enable")
    en_pin = ((enable_card or {}).get("pins") or ["EN"])[0]
    tree = {
        "component": ldo_ref,
        "model": (ldo_card or {}).get("model"),
        "input": _pin_info(netlist, ldo_ref, "VIN", rail_map),
        "output": _pin_info(netlist, ldo_ref, "VOUT", rail_map),
        "enable": _pin_info(netlist, ldo_ref, en_pin, rail_map),
        "enable_pin_name": en_pin,
        "citation": citation(ldo_card),
    }
    out_net = (tree.get("output") or {}).get("net")
    consumers = []
    if out_net:
        for m in _members(netlist, out_net):
            ref = m.split(".", 1)[0]
            if ref == ldo_ref:
                continue
            pin = (netlist.get("pins") or {}).get(m) or {}
            consumers.append({"pin": m, "ref": ref, "pin_name": pin.get("pin_name") or "", "net": out_net})
    tree["consumers"] = consumers
    rails = [
        {"net": n, "voltage": v, "members": _members(netlist, n)}
        for n, v in sorted(rail_map.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    return {"tree": tree, "rails": rails}


def build_power_up_sequence(cards: list[dict]) -> dict:
    card = _first_card(cards, category="power-up")
    if not card:
        return {"available": False, "steps": [], "citation": None, "note": "手册未提供上电顺序"}
    steps = [
        {"index": i + 1, "text": s, "citation": citation(card)}
        for i, s in enumerate(card.get("steps") or ([card.get("rule")] if card.get("rule") else []))
    ]
    return {"available": bool(steps), "card_id": card.get("id"), "citation": citation(card), "steps": steps}


def _status_from_check(check: dict | None) -> str:
    if check is None:
        return "ok"
    st = check.get("status")
    if st == "FAIL":
        return "suspect"
    if st == "PASS":
        return "ok"
    if st == "INCONCLUSIVE":
        return "unverified"
    return "unverified"


def build_measurements(netlist: dict, cards: list[dict], checks: list[dict], rail_map: dict) -> list[dict]:
    by_card = {c["id"]: c for c in cards}
    by_check = {c["id"]: c for c in checks}
    ldo_pinout = _ldo_pinout_card(cards)
    rail_card_id = (ldo_pinout or {}).get("id")

    def add(cid, label, expected, probe, card_id, linked_check, note=""):
        card = by_card.get(card_id)
        linked = by_check.get(linked_check) if linked_check else None
        return {
            "id": cid,
            "label": label,
            "expected": expected,
            "probe": probe,
            "status": _status_from_check(linked),
            "note": note,
            "citation": citation(card),
            "linked_check": linked_check,
        }

    out: list[dict] = []
    # power rails
    for cid, net, expected, linked in [
        ("rail_5v0", "5V", "5.0 V ±5%（4.75–5.25 V）", None),
        ("rail_3v3", "3V3", "3.3 V ±2%（3.23–3.37 V）", "ldo_output_cap"),
        ("rail_gnd", "GND", "0 V（参考地）", None),
    ]:
        if net in (netlist.get("nets") or {}):
            out.append(
                add(
                    cid, f"{net} 电源轨对 GND 电压", expected,
                    {"net": net, "members": _members(netlist, net)},
                    rail_card_id, linked,
                    "断电时用万用表二极管档测对地阻值，确认无明显短路后再上电。",
                )
            )
    # enable pins (EN / CE ...)
    for card in _cards_for(cards, category="enable"):
        ref = card.get("component")
        for pname in card.get("pins") or ["EN"]:
            pi = _pin_info(netlist, ref, pname, rail_map)
            if not pi:
                continue
            expected = "高电平（使能有效；常开应用接 VIN）"
            if ldo_pinout and ldo_pinout.get("component") == ref:
                vin = (ldo_pinout.get("params") or {}).get("VIN")
                if vin:
                    expected = f"高电平（≈{vin}，等于 VIN；不得悬空）"
            out.append(add(f"{ref.lower()}_{pname.lower()}", f"{ref}.{pname} 使能脚对 GND 电压", expected, pi, card.get("id"), "ldo_enable", str(card.get("rule") or "")))
    # I2C lines (dedupe by pin name)
    seen_i2c: set[str] = set()
    for card in _cards_for(cards, category="i2c"):
        ref = card.get("component")
        for pname in card.get("pins") or ["SDA", "SCL"]:
            key = pname.lower()
            if key in seen_i2c:
                continue
            pi = _pin_info(netlist, ref, pname, rail_map)
            if not pi:
                continue
            seen_i2c.add(key)
            out.append(add(f"i2c_{key}", f"I2C {pname}（{ref}.{pname}）空载对 GND 电压", "空闲 ≈3.3 V（通过上拉电阻拉到逻辑高）", pi, card.get("id"), "i2c_pullup", str(card.get("rule") or "")))
    # per-component VDD / supply from pinout cards
    decouple_comps = {c.get("component") for c in _cards_for(cards, category="decouple")}
    absmax_comps = {c.get("component") for c in _cards_for(cards, category="abs-max")}
    for card in _cards_for(cards, category="pinout"):
        ref = card.get("component")
        params = card.get("params") or {}
        if "VDD" not in {str(k).upper() for k in params} and "VDD" not in (card.get("power_pins") or []):
            continue
        precs = _find_pins_loose(netlist, ref, "VDD")
        if not precs:
            continue
        pi = _pin_info(netlist, ref, precs[0]["pin_name"], rail_map)
        if not pi:
            continue
        if len(precs) > 1:
            pi = {**pi, "pins": [r["key"] for r in precs]}
        linked = "mcu_decoupling" if ref in decouple_comps else ("sensor_vdd_limit" if ref in absmax_comps else None)
        note = "；".join(str(c.get("rule") or "") for c in _cards_for(cards, category="decouple", component=ref)) or f"{ref} 电源引脚（手册 pinout）"
        out.append(add(f"{ref.lower()}_vdd", f"{ref}.VDD/VIO 对 GND 电压", "3.3 V（手册推荐范围内）", pi, card.get("id"), linked, note))
    # KEY input (fixture/board with a pin literally named KEY)
    for card in _cards_for(cards, category="io-voltage"):
        ref = card.get("component")
        key_pi = _pin_info(netlist, ref, "KEY", rail_map)
        if key_pi and (netlist.get("pins") or {}).get(key_pi["pin"], {}).get("pin_name", "").upper() == "KEY":
            out.append(add(f"{ref.lower()}_key", f"{ref}.KEY 对 GND 电压", "松开约为上拉电压，按下 0 V；不得超过手册 IO 上限", key_pi, card.get("id"), "mcu_io_voltage", str(card.get("rule") or "")))
    # reset gap (manual not covering external RC)
    for card in _cards_for(cards, category="gap"):
        if "reset" not in (card.get("tags") or []):
            continue
        ref = card.get("component")
        pname = (card.get("pins") or ["NRST"])[0]
        pi = _pin_info(netlist, ref, pname, rail_map)
        if pi:
            out.append(add(f"{ref.lower()}_{pname.lower()}", f"{ref}.{pname} 对 GND 电压", "≈3.3 V（内部上拉；外部滤波取值待人工确认）", pi, card.get("id"), "mcu_reset_filter", str(card.get("fact") or "")))
    return out


def build_fault_tree(cards: list[dict], checks: list[dict]) -> list[dict]:
    by_card = {c["id"]: c for c in cards}
    by_check = {c["id"]: c for c in checks}
    failed_codes = {c["code"] for c in checks if c.get("status") == "FAIL"}

    def sus(cause: str, card_id: str, check_id: str | None = None, code: str | None = None) -> dict:
        card = by_card.get(card_id)
        triggered = bool((code and code in failed_codes) or (check_id and (by_check.get(check_id) or {}).get("status") == "FAIL"))
        return {
            "cause": cause,
            "card_id": card_id,
            "check": check_id,
            "code": code,
            "status": "suspect" if triggered else "idle",
            "citation": citation(card),
        }

    def tst(step: str, expected: str, card_id: str) -> dict:
        return {"step": step, "expected": expected, "citation": citation(by_card.get(card_id))}

    all_faults = [
        {
            "id": "no_3v3",
            "symptom": "上电后 3V3 无输出 / 整板不工作",
            "required": ["ldo-enable", "ldo-pinout"],
            "suspects": [
                sus("LDO 使能脚悬空/未拉高（使能无效）", "ldo-enable", "ldo_enable", "LDO_ENABLE_FLOATING"),
                sus("LDO 输出电容缺失或不足", "ldo-output-cap", "ldo_output_cap", "LDO_OUTPUT_CAP_MISSING"),
                sus("3V3 去耦电容缺失/不足", "mcu-decouple", "mcu_decoupling", "MCU_DECOUPLING_MISSING"),
                sus("输入电源未到达 LDO VIN", "ldo-pinout"),
            ],
            "tests": [
                tst("上电测 LDO 使能脚对 GND 电压；断电测使能脚与 VIN 是否连通", "高电平（≈VIN）/ 导通", "ldo-enable"),
                tst("上电测 LDO.VIN 对 GND 应为输入电压；VOUT 对 GND 应为 3.3V", "VIN=5V，VOUT≈3.3V", "ldo-pinout"),
                tst("断电测 LDO.VOUT–GND 之间的输出电容", "满足手册要求（ME6211 典型应用 CL=1uF）", "ldo-output-cap"),
                tst("检查芯片 VDD 与 GND 之间是否就近放置去耦电容", "0.1µF 级去耦电容", "mcu-decouple"),
            ],
        },
        {
            "id": "i2c_fail",
            "symptom": "I2C 扫描不到从设备 / 通信失败",
            "required": ["mcu-i2c-pullup"],
            "suspects": [
                sus("I2C_SDA / I2C_SCL 缺少到供电轨的上拉电阻", "mcu-i2c-pullup", "i2c_pullup", "I2C_PULLUP_MISSING"),
                sus("从设备 VDD 供电异常或超压", "sensor-vdd-limit", "sensor_vdd_limit", "SENSOR_VDD_OVER_VOLTAGE"),
                sus("GPIO 被 5V 直连（过压/电平不兼容）", "mcu-io-voltage", "mcu_io_voltage", "MCU_IO_OVER_VOLTAGE"),
            ],
            "tests": [
                tst("断电测 SDA/SCL 到供电轨的上拉电阻", "手册推荐值（典型 4.7kΩ）", "mcu-i2c-pullup"),
                tst("上电测 SDA/SCL 空载对 GND 电压", "约为上拉供电电压", "sensor-i2c" if "sensor-i2c" in by_card else "mcu-i2c-pullup"),
                tst("上电测从设备 VDD 对 GND", "手册推荐电压（≤3.6V）", "sensor-vdd-limit"),
            ],
        },
        {
            "id": "mcu_io_overvoltage",
            "symptom": "GPIO/按键异常或器件发热（5V 串入 3.3V 域）",
            "required": ["mcu-io-voltage"],
            "suspects": [
                sus("非 FT 的 GPIO 直连 5V 网络", "mcu-io-voltage", "mcu_io_voltage", "MCU_IO_OVER_VOLTAGE"),
                sus("器件 VDD 接到超出耐压的电源", "sensor-vdd-limit", "sensor_vdd_limit", "SENSOR_VDD_OVER_VOLTAGE"),
            ],
            "tests": [
                tst("逐脚核对 IO 网络电压与手册 IO 电平/耐压（FT 引脚才可耐受 5V）", "≤IO 上限；FT 引脚按手册", "mcu-io-voltage"),
                tst("上电测器件 VDD 对 GND", "手册推荐电压", "sensor-vdd-limit"),
            ],
        },
    ]
    faults = []
    for f in all_faults:
        if not all(k in by_card for k in f.get("required") or []):
            continue
        f["suspects"] = [s for s in f["suspects"] if s["card_id"] in by_card]
        f["tests"] = [t for t in f["tests"] if t["citation"] and t["citation"].get("card_id") in by_card]
        f["triggered_by"] = [s["code"] for s in f["suspects"] if s["status"] == "suspect" and s["code"]]
        f["status"] = "suspect" if f["triggered_by"] else "idle"
        faults.append(f)
    return faults


def build_manual_gaps(cards: list[dict]) -> list[dict]:
    out = []
    for c in _cards_for(cards, category="gap"):
        out.append(
            {
                "card_id": c.get("id"),
                "component": c.get("component"),
                "title": c.get("title") or c.get("heading"),
                "fact": c.get("fact"),
                "rule": c.get("rule"),
                "status": "unverified",
                "citation": citation(c),
            }
        )
    return out


def build_handbook(
    netlist: dict,
    cards_doc: dict,
    bom: dict,
    project_name: str,
    title: str | None = None,
    sources_extra: dict | None = None,
) -> dict:
    cards = cards_doc.get("cards") or []
    checks = evaluate_checks(netlist, cards_doc, bom)
    rail_map = rail_voltage_map(netlist, cards)
    failed = [c for c in checks if c["status"] == "FAIL"]
    counts = {
        "checks_total": len(checks),
        "pass": sum(1 for c in checks if c["status"] == "PASS"),
        "fail": len(failed),
        "inconclusive": sum(1 for c in checks if c["status"] == "INCONCLUSIVE"),
        "error": sum(1 for c in checks if c["status"] == "ERROR"),
    }
    if counts["error"]:
        status = "ERROR"
    elif counts["fail"]:
        status = "FAIL"
    else:
        status = "PASS"
    stat = netlist.get("stats") or {}
    sources = {
        "netlist_sha256": sha256_json(netlist),
        "cards_sha256": docs_mod.cards_sha256(cards_doc),
        "bom_sha256": sha256_json(bom),
        "docs": [{"id": d.get("id"), "path": d.get("path"), "sha256": d.get("sha256")} for d in cards_doc.get("docs") or []],
    }
    if sources_extra:
        sources.update(sources_extra)
    conclusion_input = {
        "project": project_name,
        "sources": sources,
        "checks": [
            {"id": c["id"], "code": c["code"], "status": c["status"], "message": c["message"], "citations": c["citations"], "evidence": c["evidence"]}
            for c in checks
        ],
    }
    evidence_hash = sha256_json(conclusion_input)
    summary = {
        **counts,
        "discrepancy_count": len(failed),
        "manual_gap_count": sum(1 for c in checks if c["status"] == "INCONCLUSIVE"),
        "cards": len(cards),
        "docs": len(cards_doc.get("docs") or []),
        "components": stat.get("components"),
        "pins": stat.get("pins"),
        "nets": stat.get("nets"),
    }
    return {
        "format": FORMAT,
        "title": title or f"{project_name} Board Handbook",
        "project": project_name,
        "status": status,
        "summary": summary,
        "evidence_hash": evidence_hash,
        "sources": sources,
        "blocks": build_blocks(netlist, cards_doc, bom),
        "power": build_power(netlist, cards, rail_map),
        "power_up_sequence": build_power_up_sequence(cards),
        "measurements": build_measurements(netlist, cards, checks, rail_map),
        "fault_tree": build_fault_tree(cards, checks),
        "manual_gaps": build_manual_gaps(cards),
        "discrepancies": failed,
        "checks": checks,
        "cards": cards,
        "docs": cards_doc.get("docs") or [],
    }


# --------------------------------------------------------------------------- #
# HTML rendering (offline single file)
# --------------------------------------------------------------------------- #

_CSS = """
:root{--bg:#0b1020;--panel:#121a2f;--panel2:#0f1628;--border:#24304d;--text:#e6ecff;--muted:#93a4c8;--accent:#6b9bff;--ok:#34d399;--bad:#f87171;--warn:#fbbf24;--dim:#64748b}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.6 system-ui,-apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
code,.mono{font-family:ui-monospace,SFMono-Regular,Consolas,"Cascadia Mono",monospace;font-size:12.5px}
.side{position:fixed;left:0;top:0;bottom:0;width:244px;background:linear-gradient(180deg,#101831,#0b1020);border-right:1px solid var(--border);padding:20px 16px;display:flex;flex-direction:column;gap:16px;z-index:5}
.brand{font-weight:700;font-size:15px;display:flex;align-items:center;gap:8px}
.dot{width:10px;height:10px;border-radius:50%;background:var(--accent);box-shadow:0 0 12px var(--accent)}
.proj{color:var(--muted);font-size:12.5px;word-break:break-all}
.side nav{display:flex;flex-direction:column;gap:2px}
.side nav a{color:var(--muted);text-decoration:none;padding:7px 10px;border-radius:8px;font-size:13.5px}
.side nav a:hover{background:#1a2440;color:var(--text)}
.ev{margin-top:auto;border-top:1px solid var(--border);padding-top:12px;font-size:12px;color:var(--muted)}
.ev code{color:var(--text);word-break:break-all}
main{margin-left:244px;padding:28px 36px 80px;max-width:1280px}
section{margin-top:34px;scroll-margin-top:18px}
h1{font-size:27px;line-height:1.25;margin:0 0 8px}
h2{font-size:19px;margin:0 0 14px;display:flex;align-items:center;gap:10px}
h2 .num{font-size:12px;color:var(--accent);border:1px solid #2f4470;border-radius:6px;padding:1px 7px;font-weight:600}
h3{font-size:15px;margin:0 0 8px}
.lead{color:var(--muted);margin:0 0 14px}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}
.chip{background:var(--panel);border:1px solid var(--border);border-radius:999px;padding:4px 11px;font-size:12.5px;color:var(--muted)}
.chip b{color:var(--text)}
.chip.ok b{color:var(--ok)} .chip.bad b{color:var(--bad)} .chip.warn b{color:var(--warn)}
.grid{display:grid;gap:12px}
.g4{grid-template-columns:repeat(4,minmax(0,1fr))} .g3{grid-template-columns:repeat(3,minmax(0,1fr))} .g2{grid-template-columns:repeat(2,minmax(0,1fr))}
.panel{background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:14px 16px}
.kpi{font-size:24px;font-weight:800;letter-spacing:-.02em}
.kpi.ok{color:var(--ok)} .kpi.bad{color:var(--bad)} .kpi.warn{color:var(--warn)}
.kpi-label{color:var(--muted);font-size:12.5px}
.badge{display:inline-block;font-size:11px;font-weight:700;padding:2px 8px;border-radius:999px;border:1px solid;letter-spacing:.02em;white-space:nowrap}
.badge.ok{color:var(--ok);border-color:#1f6f57;background:#0e2a22}
.badge.bad{color:var(--bad);border-color:#7f2d2d;background:#2a1214}
.badge.warn{color:var(--warn);border-color:#7a5a13;background:#2a2110}
.badge.err{color:#fff;border-color:#991b1b;background:#7f1d1d}
.badge.dim{color:var(--dim);border-color:#334155;background:#111827}
.tag{font-size:10.5px;font-weight:700;letter-spacing:.04em;color:var(--accent);border:1px solid #2f4470;border-radius:5px;padding:1px 5px;vertical-align:1px}
.gear{display:inline-block;font-size:10.5px;font-weight:700;color:#7dd3fc;border:1px solid #1e5a75;border-radius:5px;padding:1px 5px;margin-left:6px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--border);vertical-align:top}
th{color:var(--muted);font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.04em}
tr.clickable{cursor:pointer} tr.clickable:hover{background:#18223c}
.cite{margin:8px 0 0;padding:8px 12px;border-left:3px solid var(--accent);background:#0d1528;border-radius:0 8px 8px 0}
.cite-h{font-size:11.5px;color:var(--muted);display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.cite .quote{margin-top:4px;font-family:ui-monospace,Consolas,monospace;font-size:12.5px;color:#cdd9f5;white-space:pre-wrap}
.check{background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:14px 16px;margin-bottom:10px}
.check.fail{border-color:#7f2d2d;background:linear-gradient(180deg,#1d1218,#121a2f)}
.check-head{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.check-code{color:var(--muted);font-size:12px}
.check-msg{margin:8px 0 0}
.evidence{margin-top:10px;background:#0a1020;border:1px solid #1d2942;border-radius:8px;padding:10px 12px;font-size:12px;overflow:auto;max-height:230px;white-space:pre-wrap}
.hashline{display:flex;flex-wrap:wrap;gap:10px;margin-top:8px;font-size:11.5px;color:var(--muted)}
.hashline code{color:#9fb6e8}
.block h3{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}
.block .val{color:var(--muted);font-size:12.5px}
.pillrow{display:flex;flex-wrap:wrap;gap:5px;margin-top:8px}
.pill{font-size:11.5px;background:#0d1528;border:1px solid #223052;border-radius:999px;padding:1px 8px;color:var(--muted)}
.flow{display:flex;align-items:stretch;gap:10px;flex-wrap:wrap;margin:6px 0 4px}
.node{background:var(--panel2);border:1px solid var(--border);border-radius:10px;padding:10px 13px;min-width:120px}
.node .n-title{font-weight:700} .node .n-sub{font-size:12px;color:var(--muted)}
.arrow{display:flex;align-items:center;color:var(--accent);font-size:20px}
.ol{margin:0;padding:0;list-style:none;counter-reset:step}
.ol li{counter-increment:step;position:relative;padding:10px 0 10px 42px;border-bottom:1px dashed var(--border)}
.ol li:before{content:counter(step);position:absolute;left:0;top:10px;width:26px;height:26px;border-radius:50%;background:#17264a;border:1px solid #2f4470;color:var(--accent);font-weight:700;font-size:12.5px;display:flex;align-items:center;justify-content:center}
details.fault{background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:10px 14px;margin-bottom:10px}
details.fault[open]{border-color:#2f4470}
details.fault.suspect{border-color:#7f2d2d}
details.fault summary{cursor:pointer;list-style:none;display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-weight:600}
details.fault summary::-webkit-details-marker{display:none}
details.fault summary:before{content:"▸";color:var(--accent);font-size:12px}
details.fault[open] summary:before{content:"▾"}
.fsub{font-size:12px;color:var(--muted);font-weight:400}
.fault-body{margin-top:10px;display:grid;gap:10px}
.toolbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:12px}
.toolbar input{background:#0d1528;border:1px solid var(--border);color:var(--text);border-radius:8px;padding:7px 10px;min-width:220px;font:inherit}
.toolbar button{background:#0d1528;border:1px solid var(--border);color:var(--muted);border-radius:8px;padding:6px 11px;cursor:pointer;font:inherit;font-size:12.5px}
.toolbar button.active{background:#17264a;color:var(--text);border-color:#3b5aa0}
label.inline{display:flex;align-items:center;gap:6px;color:var(--muted);font-size:12.5px}
dialog{background:var(--panel);color:var(--text);border:1px solid #3b5aa0;border-radius:14px;padding:0;max-width:820px;width:calc(100vw - 40px);max-height:85vh}
dialog::backdrop{background:rgba(4,8,18,.72)}
.dlg-head{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:14px 18px;border-bottom:1px solid var(--border)}
.dlg-title{font-weight:700;font-size:16px}
.dlg-close{background:#0d1528;border:1px solid var(--border);color:var(--muted);border-radius:8px;padding:4px 10px;cursor:pointer;font:inherit}
.dlg-body{padding:14px 18px 18px;overflow:auto;max-height:calc(85vh - 56px);display:grid;gap:12px}
.kv{display:grid;grid-template-columns:132px 1fr;gap:6px 12px;font-size:13px}
.kv dt{color:var(--muted)} .kv dd{margin:0;word-break:break-word}
footer{margin-top:44px;color:var(--dim);font-size:12px;border-top:1px solid var(--border);padding-top:14px}
a{color:var(--accent)}
@media(max-width:920px){.side{position:static;width:auto;border-right:0;border-bottom:1px solid var(--border);padding:14px}.side nav{flex-direction:row;flex-wrap:wrap}.ev{margin-top:0;border-top:0;padding-top:0}main{margin-left:0;padding:20px 16px 60px}.g4,.g3,.g2{grid-template-columns:1fr}}
@media print{.side{display:none}main{margin:0;max-width:none}body{background:#fff;color:#000}.panel,.check,details.fault{border-color:#999;background:#fff}}
"""

_JS = """
(function(){
  const DATA = JSON.parse(document.getElementById('hb-data').textContent);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const badge = (st) => {
    const k = String(st || '').toLowerCase();
    const cls = (k === 'pass' || k === 'ok') ? 'ok' : (k === 'fail' || k === 'suspect' || k === 'error') ? 'bad' : (k === 'inconclusive' || k === 'unverified') ? 'warn' : 'dim';
    return '<span class="badge ' + cls + '">' + esc(String(st).toUpperCase()) + '</span>';
  };
  const dlg = document.getElementById('dlg');
  const dlgTitle = dlg.querySelector('.dlg-title');
  const dlgBody = dlg.querySelector('.dlg-body');
  const citeHtml = (c) => {
    if (!c) return '<div class="cite"><div class="cite-h">无手册引用</div></div>';
    const kind = c.kind === 'manual' ? '手册' : (c.kind === 'skill' ? '技能条款' : '引用');
    return '<div class="cite"><div class="cite-h"><span class="tag">' + esc(kind) + '</span><span>' + esc(c.doc || '') + (c.page != null ? ' · p.' + esc(c.page) : '') + ' ' + esc(c.section || '') + ' ' + esc(c.heading || '') + '</span><code>' + esc(String(c.quote_sha256 || '').slice(0, 16)) + '</code></div><div class="quote">' + esc(c.quote || '') + '</div></div>';
  };
  const openMeas = (id) => {
    const m = (DATA.measurements || []).find(x => x.id === id);
    if (!m) return;
    const chk = m.linked_check ? (DATA.checks || []).find(c => c.id === m.linked_check) : null;
    let html = '<dl class="kv">';
    html += '<dt>判定状态</dt><dd>' + badge(m.status) + '</dd>';
    html += '<dt>期望值</dt><dd>' + esc(m.expected) + '</dd>';
    html += '<dt>说明</dt><dd>' + esc(m.note || '—') + '</dd>';
    html += '<dt>探测点</dt><dd>' + esc(m.probe && (m.probe.pin || m.probe.net) || '—') + '</dd>';
    html += '</dl>';
    html += '<div><h3>手册依据</h3>' + citeHtml(m.citation) + '</div>';
    if (chk) {
      html += '<div><h3>关联核对 ' + esc(chk.code) + ' ' + badge(chk.status) + '</h3><p>' + esc(chk.message) + '</p>';
      html += '<div class="hashline"><span>结论哈希 <code>' + esc(chk.evidence_sha256 || '') + '</code></span></div>';
      html += '<div class="evidence">' + esc(JSON.stringify(chk.evidence, null, 2)) + '</div></div>';
    }
    html += '<div><h3>探测点证据</h3><div class="evidence">' + esc(JSON.stringify(m.probe, null, 2)) + '</div></div>';
    dlgTitle.textContent = m.label;
    dlgBody.innerHTML = html;
    if (typeof dlg.showModal === 'function') dlg.showModal(); else dlg.setAttribute('open', 'open');
  };
  document.querySelectorAll('[data-meas]').forEach(el => el.addEventListener('click', () => openMeas(el.getAttribute('data-meas'))));
  dlg.querySelector('.dlg-close').addEventListener('click', () => dlg.close());
  dlg.addEventListener('click', (e) => { if (e.target === dlg) dlg.close(); });

  const checkSearch = document.getElementById('checkSearch');
  const level = document.getElementById('checkLevel');
  const applyChecks = () => {
    const q = (checkSearch.value || '').toLowerCase();
    const lv = level.value || 'ALL';
    document.querySelectorAll('[data-check]').forEach(el => {
      const st = el.getAttribute('data-status') || '';
      const okLevel = lv === 'ALL' || st === lv;
      const okText = !q || el.textContent.toLowerCase().includes(q);
      el.style.display = (okLevel && okText) ? '' : 'none';
    });
  };
  checkSearch.addEventListener('input', applyChecks);
  level.addEventListener('change', applyChecks);
  document.querySelectorAll('[data-check-filter]').forEach(btn => btn.addEventListener('click', () => {
    document.querySelectorAll('[data-check-filter]').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    level.value = btn.getAttribute('data-check-filter');
    applyChecks();
  }));
  const measSearch = document.getElementById('measSearch');
  if (measSearch) measSearch.addEventListener('input', () => {
    const q = measSearch.value.toLowerCase();
    document.querySelectorAll('[data-meas-row]').forEach(el => { el.style.display = !q || el.textContent.toLowerCase().includes(q) ? '' : 'none'; });
  });
})();
"""


def _esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def _badge(status) -> str:
    st = str(status or "").upper()
    if st in ("PASS", "OK"):
        cls = "ok"
    elif st in ("FAIL", "SUSPECT", "ERROR"):
        cls = "bad"
    elif st in ("INCONCLUSIVE", "UNVERIFIED", "WARN"):
        cls = "warn"
    else:
        cls = "dim"
    return f'<span class="badge {cls}">{_esc(st)}</span>'


def _cite_html(c: dict | None) -> str:
    if not c:
        return '<div class="cite"><div class="cite-h">无引用</div></div>'
    kind = {"manual": "手册", "skill": "技能条款"}.get(c.get("kind"), "引用")
    head = f'<span class="tag">{_esc(kind)}</span>'
    head += f'<span>{_esc(c.get("doc") or "")}'
    if c.get("page") is not None:
        head += f' · p.{_esc(c.get("page"))}'
    head += f' {_esc(c.get("section") or "")} {_esc(c.get("heading") or "")}</span>'
    head += f'<code>{_esc(str(c.get("quote_sha256") or "")[:16])}</code>'
    return f'<blockquote class="cite"><div class="cite-h">{head}</div><div class="quote">{_esc(c.get("quote") or "")}</div></blockquote>'


def render_html(hb: dict) -> str:
    e = _esc
    s = hb.get("summary") or {}
    h: list[str] = []
    h.append("<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">")
    h.append('<meta name="viewport" content="width=device-width, initial-scale=1">')
    h.append(f"<title>{e(hb.get('title'))} · AgentLens Board Handbook</title>")
    h.append(f"<style>{_CSS}</style></head><body>")

    # sidebar
    h.append('<aside class="side"><div class="brand"><span class="dot"></span> AgentLens · Board Handbook</div>')
    h.append(f'<div class="proj">{e(hb.get("project"))}<br>{e(s.get("components"))} 器件 · {e(s.get("pins"))} 引脚 · {e(s.get("nets"))} 网络</div>')
    h.append(
        '<nav><a href="#overview">01 · 总览</a><a href="#blocks">02 · 功能框图</a><a href="#power">03 · 电源与上电顺序</a>'
        '<a href="#measure">04 · 测量点</a><a href="#faults">05 · 故障树</a><a href="#checks">06 · 手册核对与疑点</a>'
        '<a href="#gaps">07 · 手册未覆盖</a><a href="#appendix">08 · 手册知识卡</a></nav>'
    )
    h.append(f'<div class="ev">证据哈希<div><code>{e(hb.get("evidence_hash"))}</code></div></div></aside>')

    h.append("<main>")
    # hero
    h.append('<header class="hero">')
    h.append(f'<h1>{e(hb.get("title"))}</h1>')
    h.append(f'<p class="lead">由手册（数据手册 + 用户手册摘要）编译为知识卡，再对照工程网表生成。<b>每条结论都挂手册出处 + 工程证据 + 哈希</b>；手册没写到的标为「手册未覆盖 / 待人工确认」，不猜。</p>')
    h.append('<div class="chips">')
    h.append(f'<span class="chip">板级状态 <b>{e(hb.get("status"))}</b></span>')
    h.append(f'<span class="chip ok">PASS <b>{e(s.get("pass"))}</b></span>')
    h.append(f'<span class="chip bad">FAIL <b>{e(s.get("fail"))}</b></span>')
    h.append(f'<span class="chip warn">INCONCLUSIVE <b>{e(s.get("inconclusive"))}</b></span>')
    h.append(f'<span class="chip">知识卡 <b>{e(s.get("cards"))}</b> / 文档 <b>{e(s.get("docs"))}</b></span>')
    h.append(f'<span class="chip">工程证据哈希 <b class="mono">{e(str(hb.get("evidence_hash"))[:16])}…</b></span>')
    h.append("</div></header>")

    # overview
    h.append('<section id="overview"><h2><span class="num">01</span>总览与证据链</h2>')
    h.append('<div class="grid g4">')
    h.append(f'<div class="panel"><div class="kpi ok">{e(s.get("pass"))}</div><div class="kpi-label">PASS 核对项</div></div>')
    h.append(f'<div class="panel"><div class="kpi bad">{e(s.get("fail"))}</div><div class="kpi-label">FAIL · 与手册不一致疑点</div></div>')
    h.append(f'<div class="panel"><div class="kpi warn">{e(s.get("inconclusive"))}</div><div class="kpi-label">INCONCLUSIVE · 手册未覆盖</div></div>')
    h.append(f'<div class="panel"><div class="kpi">{e(s.get("cards"))}</div><div class="kpi-label">已校验知识卡（引用逐字命中）</div></div>')
    h.append("</div>")
    h.append('<div class="panel" style="margin-top:12px"><h3>证据链</h3>')
    h.append(
        '<div class="flow"><div class="node"><div class="n-title">数据手册 / 用户手册</div><div class="n-sub">原文引用 + 页/节 + sha256</div></div>'
        '<div class="arrow">→</div><div class="node"><div class="n-title">知识卡</div><div class="n-sub">逐字校验引用 · 规则/参数/步骤</div></div>'
        '<div class="arrow">→</div><div class="node"><div class="n-title">工程证据</div><div class="n-sub">网表引脚/网络 · BOM 值 · sha256</div></div>'
        '<div class="arrow">→</div><div class="node"><div class="n-title">结论</div><div class="n-sub">PASS / FAIL / INCONCLUSIVE + 哈希</div></div></div>'
    )
    h.append('<table><thead><tr><th>文档</th><th>ID / 类型</th><th>器件</th><th>页数节选</th><th>sha256</th></tr></thead><tbody>')
    for d in hb.get("docs") or []:
        h.append(
            f'<tr><td>{e(d.get("title"))}</td><td><code>{e(d.get("id"))}</code> · {e(d.get("type"))}</td>'
            f'<td>{e(d.get("component"))} {e(d.get("model") or "")}</td><td>{len(d.get("cards") or [])} 张卡</td>'
            f'<td><code>{e(str(d.get("sha256"))[:16])}…</code></td></tr>'
        )
    h.append("</tbody></table>")
    h.append(f'<div class="hashline"><span>netlist sha256 <code>{e(hb["sources"].get("netlist_sha256"))}</code></span>'
             f'<span>cards sha256 <code>{e(hb["sources"].get("cards_sha256"))}</code></span></div>')
    h.append("</div></section>")

    # blocks
    h.append('<section id="blocks"><h2><span class="num">02</span>功能框图（BOM + 手册器件类型）</h2>')
    h.append('<p class="lead">器件类型来自手册文档头（U1 MCU / U2 LDO / U3 传感器），其余按位号前缀归类；网络列表来自网表。</p>')
    h.append('<div class="grid g3">')
    no_nets_html = '<span class="pill">无网络</span>'
    for b in hb.get("blocks") or []:
        nets = "".join(f'<span class="pill">{e(n)}</span>' for n in b.get("nets") or [])
        val = f' · {e(b.get("value"))}' if b.get("value") else ""
        model = f'<span class="gear">手册 {e(b.get("doc"))}</span>' if b.get("doc") else ""
        h.append(
            f'<div class="panel block"><h3>{e(b.get("ref"))} <span class="val">{e(b.get("type"))}{val}</span>{model}</h3>'
            f'<div class="pie"><span class="kpi-label">{e(b.get("pins"))} 引脚</span></div><div class="pillrow">{nets or no_nets_html}</div></div>'
        )
    h.append("</div></section>")

    # power + power-up
    h.append('<section id="power"><h2><span class="num">03</span>电源树与上电顺序</h2>')
    tree = (hb.get("power") or {}).get("tree") or {}
    inp, out, en = tree.get("input") or {}, tree.get("output") or {}, tree.get("enable") or {}

    def node_html(title, sub):
        return f'<div class="node"><div class="n-title">{e(title)}</div><div class="n-sub">{e(sub)}</div></div>'

    h.append('<div class="panel"><h3>电源树</h3><div class="flow">')
    h.append(node_html(f"{inp.get('net', '?')} 输入", f"{(inp.get('voltage') if inp.get('voltage') is not None else '?')}V · {inp.get('pin') or ''} VIN"))
    h.append('<div class="arrow">→</div>')
    h.append(node_html(f"{tree.get('component', 'U2')} {tree.get('model') or 'LDO'}", f"EN: {en.get('net') or '?'} · {en.get('pin') or ''}"))
    h.append('<div class="arrow">→</div>')
    h.append(node_html(f"{out.get('net', '?')} 输出", f"{(out.get('voltage') if out.get('voltage') is not None else '?')}V · {out.get('pin') or ''} VOUT"))
    h.append("</div>")
    h.append('<div class="pillrow">' + "".join(f'<span class="pill">{e(c.get("pin"))} {e(c.get("pin_name"))}</span>' for c in tree.get("consumers") or []) + "</div>")
    h.append(_cite_html(tree.get("citation")))
    h.append("</div>")

    seq = hb.get("power_up_sequence") or {}
    h.append('<div class="panel" style="margin-top:12px"><h3>上电与操作顺序</h3>')
    if seq.get("steps"):
        h.append('<ol class="ol">')
        for st in seq["steps"]:
            h.append(f'<li><b>步骤 {e(st.get("index"))}</b>：{e(st.get("text"))}<div class="hashline"><span>来源：{e((seq.get("citation") or {}).get("doc"))} · p.{e((seq.get("citation") or {}).get("page"))} {e((seq.get("citation") or {}).get("section"))}</span></div></li>')
        h.append("</ol>")
        h.append(_cite_html(seq.get("citation")))
        h.append('<p class="lead" style="margin-top:8px">上电前建议：先看 <a href="#measure">测量点</a> 做断电对地阻值检查；上电后按顺序核验 5V → EN → 3V3。</p>')
    else:
        h.append('<p class="lead">手册未提供上电顺序。</p>')
    h.append("</div></section>")

    # measurements
    h.append('<section id="measure"><h2><span class="num">04</span>测量点（点击行查看证据）</h2>')
    h.append('<div class="toolbar"><input id="measSearch" placeholder="搜索测量点 / 网络 / 引脚…"></div>')
    h.append('<div class="panel" style="padding:4px 6px"><table><thead><tr><th>测量点</th><th>期望值</th><th>探测（网络/引脚）</th><th>状态</th><th>关联核对</th></tr></thead><tbody>')
    for m in hb.get("measurements") or []:
        probe = m.get("probe") or {}
        probe_s = probe.get("pin") or probe.get("net") or "—"
        h.append(
            f'<tr class="clickable" data-meas="{e(m.get("id"))}" data-meas-row="1">'
            f'<td><b>{e(m.get("label"))}</b></td><td>{e(m.get("expected"))}</td><td><code>{e(probe_s)}</code></td>'
            f'<td>{_badge(m.get("status"))}</td><td><code>{e(m.get("linked_check") or "—")}</code></td></tr>'
        )
    h.append("</tbody></table></div>")
    h.append('<p class="lead" style="margin-top:8px">状态为 suspect 表示关联的手册核对项为 FAIL：先看 <a href="#checks">手册核对</a>。</p>')
    h.append("</section>")

    # faults
    h.append('<section id="faults"><h2><span class="num">05</span>故障树（现象 → 嫌疑 → 怎么测）</h2>')
    h.append('<p class="lead">症状、嫌疑与测量步骤由手册知识卡组合生成；若当前板的核对项 FAIL，对应嫌疑会标为 SUSPECT。点击展开。</p>')
    for f in hb.get("fault_tree") or []:
        open_attr = " open" if f.get("status") == "suspect" else ""
        h.append(f'<details class="fault {e(f.get("status"))}"{open_attr}><summary>{_badge(f.get("status"))} <span>{e(f.get("symptom"))}</span>')
        if f.get("triggered_by"):
            h.append(f'<span class="fsub">命中：{e(", ".join(f.get("triggered_by") or []))}</span>')
        h.append("</summary><div class=\"fault-body\">")
        h.append('<div><h3>嫌疑</h3><table><thead><tr><th>可能原因</th><th>手册卡</th><th>相关核对</th><th>状态</th></tr></thead><tbody>')
        for su in f.get("suspects") or []:
            h.append(f'<tr><td>{e(su.get("cause"))}</td><td><code>{e(su.get("card_id"))}</code></td><td><code>{e(su.get("code") or "—")}</code></td><td>{_badge(su.get("status"))}</td></tr>')
        h.append("</tbody></table></div>")
        h.append('<div><h3>怎么测</h3><table><thead><tr><th>步骤</th><th>期望</th><th>手册依据</th></tr></thead><tbody>')
        for t in f.get("tests") or []:
            c = t.get("citation") or {}
            h.append(f'<tr><td>{e(t.get("step"))}</td><td><b>{e(t.get("expected"))}</b></td><td><code>{e(c.get("card_id"))}</code> · p.{e(c.get("page"))} {e(c.get("section"))}</td></tr>')
        h.append("</tbody></table></div>")
        # citations for suspects (unique card ids)
        seen = []
        for su in f.get("suspects") or []:
            c = su.get("citation")
            if c and c.get("card_id") not in seen:
                seen.append(c.get("card_id"))
                h.append(_cite_html(c))
        h.append("</div></details>")
    h.append("</section>")

    # checks
    h.append('<section id="checks"><h2><span class="num">06</span>手册核对与疑点（与手册不一致的疑点）</h2>')
    h.append('<p class="lead">只做能引用手册条款的少量核对（不做通用 DRC/DFM/安规）：每条给出出处、网表证据、结论哈希；四态 PASS / FAIL / INCONCLUSIVE / ERROR。</p>')
    h.append('<div class="toolbar">')
    h.append('<button data-check-filter="ALL" class="active">全部</button><button data-check-filter="PASS">PASS</button><button data-check-filter="FAIL">FAIL</button><button data-check-filter="INCONCLUSIVE">INCONCLUSIVE</button>')
    h.append('<input id="checkSearch" placeholder="搜索核对该 / 代码 / 引脚…">')
    h.append('<input id="checkLevel" type="hidden" value="ALL">')
    h.append("</div>")
    if hb.get("discrepancies"):
        h.append('<div class="panel" style="border-color:#7f2d2d;margin-bottom:12px"><h3>与手册不一致的疑点（' + str(len(hb["discrepancies"])) + '）</h3>')
        for c in hb["discrepancies"]:
            h.append(f'<div>• <code>{e(c.get("code"))}</code>：{e(c.get("message"))}</div>')
        h.append("</div>")
    for c in hb.get("checks") or []:
        cln = "fail" if c.get("status") == "FAIL" else ""
        h.append(f'<article class="check {cln}" data-check="1" data-status="{e(c.get("status"))}">')
        h.append(f'<div class="check-head">{_badge(c.get("status"))}<b>{e(c.get("title"))}</b><span class="check-code">{e(c.get("id"))} · <code>{e(c.get("code"))}</code></span></div>')
        h.append(f'<div class="check-msg">{e(c.get("message"))}</div>')
        for ci in c.get("citations") or []:
            h.append(_cite_html(ci))
        h.append(f'<div class="hashline"><span>结论哈希 <code>{e(c.get("evidence_sha256"))}</code></span><span>工程证据 <code>{e(json.dumps(c.get("evidence"), ensure_ascii=False, sort_keys=True)[:120])}…</code></span></div>')
        h.append('<details><summary class="fsub" style="cursor:pointer;color:var(--muted);margin-top:6px">展开工程证据</summary>')
        h.append(f'<div class="evidence">{e(json.dumps(c.get("evidence"), ensure_ascii=False, indent=2, sort_keys=True))}</div></details>')
        h.append("</article>")
    h.append("</section>")

    # manual gaps
    h.append('<section id="gaps"><h2><span class="num">07</span>手册未覆盖 / 待人工确认</h2>')
    if hb.get("manual_gaps"):
        h.append('<div class="grid g2">')
        for g in hb["manual_gaps"]:
            h.append(f'<div class="panel"><h3>{_badge("INCONCLUSIVE")} {e(g.get("title"))}</h3><div>{e(g.get("fact"))}</div><div class="hashline"><span>规则：{e(g.get("rule"))}</span></div>{_cite_html(g.get("citation"))}</div>')
        h.append("</div>")
    else:
        h.append('<p class="lead">手册对所有相关项均有覆盖。</p>')
    h.append("</section>")

    # appendix
    h.append('<section id="appendix"><h2><span class="num">08</span>附录：手册知识卡（可审阅、可复算）</h2>')
    h.append('<div class="panel" style="padding:4px 6px"><table><thead><tr><th>卡片</th><th>器件 / 分类</th><th>出处</th><th>原文引用（逐字校验）</th><th>规则</th><th>quote sha256</th></tr></thead><tbody>')
    for c in hb.get("cards") or []:
        h.append(
            f'<tr><td><code>{e(c.get("id"))}</code></td><td>{e(c.get("component"))} · {e(c.get("category"))}</td>'
            f'<td>{e(c.get("doc"))} p.{e(c.get("page"))} {e(c.get("section"))} {e(c.get("heading"))}</td>'
            f'<td style="font-family:ui-monospace,Consolas,monospace;font-size:12px">{e(c.get("quote"))}</td>'
            f'<td>{e(c.get("rule") or c.get("fact"))}</td><td><code>{e(str(c.get("quote_sha256"))[:12])}</code></td></tr>'
        )
    h.append("</tbody></table></div></section>")

    h.append(
        f'<footer>AgentLens Board Handbook · 离线单文件（无外部依赖）· 由 <code>agentlens handbook</code> 生成 · '
        f'evidence_hash <code>{e(hb.get("evidence_hash"))}</code> · 证据清单见同目录 manifest.json（含输入/输出 sha256）。</footer>'
    )
    h.append("</main>")

    # dialog
    h.append('<dialog id="dlg"><div class="dlg-head"><div class="dlg-title"></div><button class="dlg-close">关闭</button></div><div class="dlg-body"></div></dialog>')

    data = json.dumps(hb, ensure_ascii=False).replace("</", "<\\/")
    h.append(f'<script id="hb-data" type="application/json">{data}</script>')
    h.append(f"<script>{_JS}</script>")
    h.append("</body></html>\n")
    return "".join(h)


# --------------------------------------------------------------------------- #
# writer + verification
# --------------------------------------------------------------------------- #


def write_handbook(hb: dict, out_dir: str, command: str | None = None) -> dict:
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    hb_text = json.dumps(hb, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    html_text = render_html(hb)
    hb_path = os.path.join(out_dir, "handbook.json")
    html_path = os.path.join(out_dir, "handbook.html")
    with open(hb_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(hb_text)
    with open(html_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(html_text)
    manifest = {
        "format": MANIFEST_FORMAT,
        "title": hb.get("title"),
        "project": hb.get("project"),
        "status": hb.get("status"),
        "evidence_hash": hb.get("evidence_hash"),
        "sources": hb.get("sources"),
        "outputs": {
            "handbook.json": {"sha256": docs_mod.sha256_file(hb_path), "bytes": os.path.getsize(hb_path)},
            "handbook.html": {"sha256": docs_mod.sha256_file(html_path), "bytes": os.path.getsize(html_path)},
        },
        "checks": [
            {"id": c["id"], "code": c["code"], "status": c["status"], "evidence_sha256": c["evidence_sha256"]}
            for c in hb.get("checks") or []
        ],
        "summary": hb.get("summary"),
        "command": command,
    }
    manifest_path = os.path.join(out_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return manifest


def verify_handbook_dir(out_dir: str) -> dict:
    out_dir = os.path.abspath(out_dir)
    issues: list[str] = []
    mp = os.path.join(out_dir, "manifest.json")
    hp = os.path.join(out_dir, "handbook.json")
    htmlp = os.path.join(out_dir, "handbook.html")
    for p in (mp, hp, htmlp):
        if not os.path.exists(p):
            issues.append(f"缺少文件: {os.path.basename(p)}")
    if issues:
        return {"format": "agentlens-handbook-verify-v1", "status": "FAIL", "issues": issues, "checked": []}
    manifest = json.load(open(mp, "r", encoding="utf-8"))
    hb = json.load(open(hp, "r", encoding="utf-8"))
    checked: list[dict] = []
    for name, p in (("handbook.json", hp), ("handbook.html", htmlp)):
        exp = ((manifest.get("outputs") or {}).get(name) or {}).get("sha256")
        got = docs_mod.sha256_file(p)
        ok = exp == got
        checked.append({"file": name, "expected": exp, "actual": got, "ok": ok})
        if not ok:
            issues.append(f"{name} sha256 与 manifest 不一致")
    for c in hb.get("checks") or []:
        recomputed = sha256_json({k: c.get(k) for k in ("id", "code", "title", "status", "message", "citations", "evidence")})
        ok = recomputed == c.get("evidence_sha256")
        checked.append({"check": c.get("id"), "ok": ok})
        if not ok:
            issues.append(f"check {c.get('id')} 的 evidence_sha256 与内容不一致")
    return {"format": "agentlens-handbook-verify-v1", "status": "PASS" if not issues else "FAIL", "issues": issues, "checked": checked}
