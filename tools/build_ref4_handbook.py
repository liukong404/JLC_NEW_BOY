"""Real-board validation harness for AgentLens Board Handbook.

Runs the card-driven handbook pipeline against the local real reference board
(`fixtures/_work/ref4`, 294 components, LCSC parts; not distributed) using manual
summaries derived verbatim from public vendor datasheets:

  - WCH CH32V203 datasheet V3.0 (U1, MCU)
  - MICRONE ME6211 datasheet V22 (U4, LDO)
  - ST LSM6DS3TR-C datasheet DocID030071 Rev 3 (U5, IMU)

It writes summaries/cards/handbooks under `runs/ref4/` (git-ignored) and checks:
  1) all manual quotes appear verbatim (whitespace-insensitive) in the extracted
     PDF page text when `%TEMP%\\opencode\\ds\\*.txt` is available;
  2) the clean board has 0 FAIL (5V I2C pull-ups are allowed because CH32V203
     PB6/PB7/PB10/PB11 are FT 5V-tolerant pins; CE is active-high tied to VIN);
  3) a mutated board with 5 injected defects catches 5/5 codes with 0 false
     positives on the clean board:
       LDO_ENABLE_FLOATING, LDO_OUTPUT_CAP_MISSING, MCU_DECOUPLING_MISSING,
       I2C_PULLUP_MISSING, MCU_IO_OVER_VOLTAGE.

Usage:
    python tools/build_ref4_handbook.py
    python tools/build_ref4_handbook.py --out runs/ref4
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from agentlens import docs, handbook  # noqa: E402

REF4_PROJECT = os.path.join(ROOT, "fixtures", "_work", "ref4")
REF4_NETLIST = os.path.join(ROOT, "fixtures", "_work", "ref4_netlist.json")

CH32_MD = """# CH32V203C8T6 微控制器数据手册（摘要）

> 文档 ID: ch32v203-datasheet
> 类型: mcu
> 适用器件: U1
> 型号: CH32V203C8T6
> 说明: 基于 WCH《CH32V203 数据手册 V3.0》PDF 原文整理的自编摘要（引用逐字来自 PDF 抽取文本，按页标注；非厂商原文全文）。

## [p.9] §2.5.3 供电方案

原文摘录：VDD = 2.4～3.6V：为部分I/O 引脚和内部调压器供电。

- **card `ch32-pinout`** — 分类 pinout · 标签 pinout, power
  - 事实: CH32V203C8T6 工作电压 2.4～3.6V；VDD/VIO 决定 IO 电平且 VIO 不得高于 VDD；3.3V 供电在推荐范围内。
  - 规则: U1 的 VDD/VIO/VDDA/VBAT 按手册接 3.3V 电源域；VIO 不得高于 VDD。
  - 引脚: VDD_VIO, VDD, VDDA, VBAT
  - 电源引脚: VDD_VIO, VDD, VDDA, VSS, VSSA, VBAT
  - 参数: VDD=3.3V, VIO=3.3V
  - 依据原文:
    > VDD = 2.4～3.6V：为部分I/O 引脚和内部调压器供电。

## [p.32] §4.1 测试条件（常规供电典型电路）

原文摘录：供电方案：图 4-1 常规供电典型电路 0.1uF

- **card `ch32-decouple`** — 分类 decouple · 标签 decoupling, capacitor
  - 事实: 手册图 4-1 常规供电典型电路在电源引脚配置 0.1uF 去耦电容；U1 的多个 VDD/VIO 引脚共接 3V3 时需保证 3V3–GND 有 100nF 去耦。
  - 规则: U1 的 VDD/VIO/VDDA/VBAT 所接电源网络与 GND 之间必须有 100nF 级去耦电容。
  - 引脚: VDD_VIO, VDD, VDDA, VBAT
  - 参数: C=100nF
  - 依据原文:
    > 供电方案：图 4-1 常规供电典型电路 0.1uF

## [p.32] §4.2 绝对最大值

原文摘录：VIN FT（耐受 5V）引脚上的输入电压 VSS-0.3 5.5 V 其他引脚上的输入电压 VSS-0.3 VDD+0.3

- **card `ch32-io-voltage`** — 分类 io-voltage · 标签 io-voltage, overvoltage, ft, 5v
  - 事实: 非 FT 引脚输入上限为 VDD+0.3（3.3V 供电时约 3.6V）；FT 引脚可耐受 5.5V。引脚定义表标注 PB6/PB7/PB10/PB11 为 FT。
  - 规则: U1 非 FT 的 IO 引脚不得接 5V 或超过 VDD+0.3；标注 FT 的引脚（PB6/PB7/PB10/PB11）在 ≤5.5V 内按手册允许（例如 5V 上拉 I2C）。
  - 耐受引脚: PB6, PB7, PB10, PB11
  - 参数: VIO_MAX=3.6V, FT_MAX=5.5V
  - 依据原文:
    > VIN FT（耐受 5V）引脚上的输入电压 VSS-0.3 5.5 V 其他引脚上的输入电压 VSS-0.3 VDD+0.3

## [p.24] §3.1 引脚定义（I2C1）

原文摘录：- 27 PB6 I/O FT PB6 I2C1_SCL TIM4_CH1 USART1_TX_1 - 28 PB7 I/O FT PB7 I2C1_SDA TIM4_CH2 USART1_RX_1

- **card `ch32-i2c1`** — 分类 i2c · 标签 i2c, pullup, open-drain, ft
  - 事实: PB6/PB7 复用为 I2C1_SCL/I2C1_SDA，且引脚表 I/O 电平列标为 FT（耐受 5V）。
  - 规则: I2C1 的 SCL/SDA 为开漏总线，必须有外部上拉电阻；本芯片 PB6/PB7 为 FT 引脚，上拉到 5V 总线（≤5.5V）按手册允许。
  - 引脚: PB6, PB7
  - 依据原文:
    > - 27 PB6 I/O FT PB6 I2C1_SCL TIM4_CH1 USART1_TX_1 - 28 PB7 I/O FT PB7 I2C1_SDA TIM4_CH2 USART1_RX_1

## [p.18] §3.1 引脚定义（I2C2）

原文摘录：10 - - 21 PB10 I/O/A FT PB10 I2C2_SCL USART3_TX OPA2_CH0N TIM2_CH3_2 TIM2_CH3_3 11 - - 22 PB11 I/O/A FT PB11 I2C2_SDA USART3_RX OPA1_CH0N TIM2_CH4_2 TIM2_CH4_3

- **card `ch32-i2c2`** — 分类 i2c · 标签 i2c, pullup, open-drain, ft
  - 事实: PB10/PB11 复用为 I2C2_SCL/I2C2_SDA，且引脚表 I/O 电平列标为 FT（耐受 5V）。
  - 规则: I2C2 的 SCL/SDA 为开漏总线，必须有外部上拉电阻；本芯片 PB10/PB11 为 FT 引脚，上拉到 5V 总线（≤5.5V）按手册允许。
  - 引脚: PB10, PB11
  - 依据原文:
    > 10 - - 21 PB10 I/O/A FT PB10 I2C2_SCL USART3_TX OPA2_CH0N TIM2_CH3_2 TIM2_CH3_3 11 - - 22 PB11 I/O/A FT PB11 I2C2_SDA USART3_RX OPA1_CH0N TIM2_CH4_2 TIM2_CH4_3

## [p.43] §4.3.11 NRST 引脚特性

原文摘录：图 4-7 外部复位引脚典型电路 VIO RPU NRST 0.1uF Filter

- **card `ch32-reset-gap`** — 分类 gap · 标签 reset, gap
  - 事实: 手册给出外部复位引脚典型电路（NRST 对地 0.1uF 滤波、内部弱上拉），但未规定具体板级 RC 时间常数/走线要求，需人工确认。
  - 规则: 手册未给出外部复位滤波的完整取值约束，待人工确认；不得据此自动判定复位电路合格或不合格。
  - 引脚: NRST
  - 依据原文:
    > 图 4-7 外部复位引脚典型电路 VIO RPU NRST 0.1uF Filter
"""

ME6211_MD = """# ME6211C33M5G-N LDO 数据手册（摘要）

> 文档 ID: me6211-datasheet
> 类型: ldo
> 适用器件: U4
> 型号: ME6211C33M5G-N
> 说明: 基于 MICRONE《ME6211》数据手册 V22（中文版 23 页）PDF 原文整理的自编摘要（引用逐字来自 PDF 抽取文本，按页标注；非厂商原文全文）。

## [p.3] §选购指南

原文摘录：ME6211C33M5G-N CE 端外置，高电平有效 3.3V SOT23-5

- **card `me6211-pinout`** — 分类 pinout · 标签 pinout, power
  - 事实: ME6211C33M5G-N 为 SOT23-5 封装、3.3V 输出、CE 端外置且高电平有效的 LDO；第 4 脚为 NC；工作电压范围 1.2V～6.0V。
  - 规则: U4.VIN 接输入电源（本板 5V），U4.VOUT 输出 3V3，U4.VSS 接地，U4.CE 为高电平有效使能。
  - 电源引脚: VIN, VSS, VOUT, CE
  - 参数: VIN=5V, VOUT=3.3V, CE=5V
  - 依据原文:
    > ME6211C33M5G-N CE 端外置，高电平有效 3.3V SOT23-5

## [p.9] §电气参数（ME6211C33）

原文摘录：CE 端“高”电平 VCEH Start up 1.0 V CE 端“低”电平 VCEL Shut down 0.5 V

- **card `me6211-enable`** — 分类 enable · 标签 enable, floating, active-high
  - 事实: ME6211C33 的 CE 为高电平有效：VCEH ≥1.0V 启动，VCEL ≤0.5V 关断；CE 悬空会令使能状态不确定。
  - 规则: U4.CE 不得悬空；常开应用应接高电平（接到 VIN），关断应用应拉低到 GND。
  - 引脚: CE
  - 参数: CE_HIGH=1.0V, CE_LOW=0.5V
  - 依据原文:
    > CE 端“高”电平 VCEH Start up 1.0 V CE 端“低”电平 VCEL Shut down 0.5 V

## [p.9] §电气参数（ME6211C33 测试条件）

原文摘录：ME6211C33 (VIN= VOUT+1V，VCE = VIN，CIN=CL=1uF，Ta=25OC,除特别指定)

- **card `me6211-output-cap`** — 分类 cap-output · 标签 output-cap, capacitor, stability
  - 事实: ME6211C33 的电气参数测试条件为 CIN=CL=1uF；典型应用图（p.2）亦标注 CIN 1uF、CL 1uF。
  - 规则: U4.VOUT（3V3 网络）对 GND 必须存在 ≥1µF 的输出电容。
  - 引脚: VOUT
  - 参数: C_MIN=1uF
  - 依据原文:
    > ME6211C33 (VIN= VOUT+1V，VCE = VIN，CIN=CL=1uF，Ta=25OC,除特别指定)
"""

LSM_MD = """# LSM6DS3TR-C 惯性测量单元数据手册（摘要）

> 文档 ID: lsm6ds3tr-c-datasheet
> 类型: sensor
> 适用器件: U5
> 型号: LSM6DS3TR-C
> 说明: 基于 ST《LSM6DS3TR-C》Datasheet DocID030071 Rev 3（115 页）PDF 原文整理的自编摘要（引用逐字来自 PDF 抽取文本，按页标注；非厂商原文全文）。

## [p.20] §2.2 Pin description

原文摘录：5 VDDIO(1) 1. Recommended 100 nF filter capacitor. Power supply for I/O pins

- **card `lsm-pinout`** — 分类 pinout · 标签 pinout, power
  - 事实: LSM6DS3TR-C 的 VDD 为主电源、VDDIO 为 IO 电源（引脚说明建议 100nF 滤波电容）；GND 为地。
  - 规则: U5.VDD 与 U5.VDDIO 接 3.3V 电源域，U5.GND 接地。
  - 引脚: VDDIO, VDD
  - 电源引脚: VDD, VDDIO, GND
  - 参数: VDD=3.3V, VDDIO=3.3V
  - 依据原文:
    > 5 VDDIO(1) 1. Recommended 100 nF filter capacitor. Power supply for I/O pins

## [p.24] §4.2 Electrical characteristics

原文摘录：Vdd Supply voltage 1.71 1.8 3.6 V

- **card `lsm-abs-max`** — 分类 abs-max · 标签 abs-max, overvoltage, 5v
  - 事实: LSM6DS3TR-C 推荐供电 Vdd=1.71～3.6V（典型 1.8V）；3.3V 在允许范围内，不可接 5V。
  - 规则: U5.VDD 的网络电压必须 ≤3.6V。
  - 引脚: VDD
  - 参数: VDD_MAX=3.6V
  - 依据原文:
    > Vdd Supply voltage 1.71 1.8 3.6 V

## [p.45] §7.1 Electrical connections in Mode 1

原文摘录：The device core is supplied through the Vdd line. Power supply decoupling capacitors (C1, C2 = 100 nF ceramic) should be placed as near as possible to the supply pin of the device (common design practice).

- **card `lsm-decouple`** — 分类 decouple · 标签 decoupling, capacitor
  - 事实: 手册应用提示要求电源去耦电容（100nF 陶瓷）尽量靠近器件电源引脚放置。
  - 规则: U5.VDD/VDDIO 所接电源网络与 GND 之间必须有 100nF 级去耦电容。
  - 引脚: VDD, VDDIO
  - 参数: C=100nF
  - 依据原文:
    > The device core is supplied through the Vdd line. Power supply decoupling capacitors (C1, C2 = 100 nF ceramic) should be placed as near as possible to the supply pin of the device (common design practice).
"""

MANUALS = {
    "ch32v203.md": CH32_MD,
    "me6211.md": ME6211_MD,
    "lsm6ds3tr-c.md": LSM_MD,
}

PDF_TXT = {
    "ch32v203-datasheet": "ch32v203.txt",
    "me6211-datasheet": "me6211.txt",
    "lsm6ds3tr-c-datasheet": "lsm6ds3tr-c.txt",
}

DEFECT_CODES = {
    "LDO_ENABLE_FLOATING",
    "LDO_OUTPUT_CAP_MISSING",
    "MCU_DECOUPLING_MISSING",
    "I2C_PULLUP_MISSING",
    "MCU_IO_OVER_VOLTAGE",
}


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


def _pdf_pages(path: str) -> dict[int, str]:
    raw = open(path, "r", encoding="utf-8", errors="replace").read()
    parts = re.split(r"===== PAGE (\d+) =====", raw)
    return {int(parts[i]): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def verify_quotes_against_pdf(cards_doc: dict, ds_dir: str) -> dict:
    if not ds_dir or not os.path.isdir(ds_dir):
        return {"available": False, "checked": 0, "verified": 0, "mismatches": []}
    pages_cache: dict[str, dict[int, str]] = {}
    checked = 0
    verified = 0
    mismatches: list[dict] = []
    for card in cards_doc.get("cards") or []:
        fn = PDF_TXT.get(card.get("doc"))
        if not fn:
            continue
        p = os.path.join(ds_dir, fn)
        if not os.path.exists(p):
            continue
        if fn not in pages_cache:
            pages_cache[fn] = _pdf_pages(p)
        page_text = pages_cache[fn].get(card.get("page"), "")
        checked += 1
        if _norm(card.get("quote")) and _norm(card.get("quote")) in _norm(page_text):
            verified += 1
        else:
            mismatches.append({"card": card.get("id"), "doc": card.get("doc"), "page": card.get("page")})
    return {"available": True, "checked": checked, "verified": verified, "mismatches": mismatches}


def _remove_pin_from_net(nl: dict, pin_key: str, new_net: str) -> None:
    old = (nl.get("pins") or {}).get(pin_key, {}).get("net")
    if old and old in nl.get("nets", {}):
        nl["nets"][old] = [m for m in nl["nets"][old] if m != pin_key]
        if not nl["nets"][old]:
            del nl["nets"][old]
    nl["pins"][pin_key]["net"] = new_net
    nl.setdefault("nets", {}).setdefault(new_net, []).append(pin_key)


def _move_pin_to_net(nl: dict, pin_key: str, target_net: str) -> None:
    old = (nl.get("pins") or {}).get(pin_key, {}).get("net")
    if old and old in nl.get("nets", {}):
        nl["nets"][old] = [m for m in nl["nets"][old] if m != pin_key]
        if not nl["nets"][old]:
            del nl["nets"][old]
    nl["pins"][pin_key]["net"] = target_net
    nl.setdefault("nets", {}).setdefault(target_net, []).append(pin_key)


def inject_defects(netlist: dict, bom: dict, cards_doc: dict) -> dict:
    """Create a 5-defect variant of the board using the card definitions (ref-agnostic)."""
    nl = copy.deepcopy(netlist)
    cards = cards_doc.get("cards") or []
    rail_map = handbook.rail_voltage_map(nl, cards)
    deficit = 0

    def unnamed() -> str:
        nonlocal deficit
        deficit += 1
        return f"~unnamed~ref4_defect_{deficit}"

    # 1) LDO enable floating
    for card in handbook._cards_for(cards, category="enable"):
        ref = card.get("component")
        for pname in card.get("pins") or ["EN", "CE"]:
            for p in handbook.find_pins(nl, ref, pname):
                _remove_pin_from_net(nl, p["key"], unnamed())

    # 2) LDO output capacitor missing (remove >= C_MIN uF caps between VOUT and GND)
    for card in handbook._cards_for(cards, category="cap-output"):
        ref = card.get("component")
        pname = (card.get("pins") or ["VOUT"])[0]
        c_min = handbook._parse_cap((card.get("params") or {}).get("C_MIN", "1uF")) or 1.0
        precs = handbook.find_pins(nl, ref, pname)
        if not precs:
            continue
        vout = precs[0]["net"]
        gnd_nets = {n for n, v in rail_map.items() if v == 0.0}
        for cap in handbook._caps_between(nl, bom, vout, gnd_nets):
            if cap.get("uf") is not None and cap["uf"] >= c_min - 1e-9:
                for key in cap["pins"]:
                    if (nl["pins"].get(key) or {}).get("net") == vout:
                        _remove_pin_from_net(nl, key, unnamed())
                        break

    # 3) decoupling capacitor missing (remove 100nF caps on the supply net of decouple cards)
    for card in handbook._cards_for(cards, category="decouple"):
        ref = card.get("component")
        target = handbook._parse_cap((card.get("params") or {}).get("C", "100nF")) or 0.1
        pins = []
        for pname in card.get("pins") or ["VDD"]:
            pins.extend(handbook._find_pins_loose(nl, ref, pname))
        nets = sorted({p["net"] for p in pins if p["net"] and not p["net"].startswith("~unnamed~")})
        gnd_nets = {n for n, v in rail_map.items() if v == 0.0}
        for net in nets:
            for cap in handbook._caps_between(nl, bom, net, gnd_nets):
                if cap.get("uf") is not None and target * 0.5 <= cap["uf"] <= target * 2.0:
                    for key in cap["pins"]:
                        if (nl["pins"].get(key) or {}).get("net") == net:
                            _remove_pin_from_net(nl, key, unnamed())
                            break

    # 4) I2C pull-up resistors missing
    for card in handbook._cards_for(cards, category="i2c"):
        ref = card.get("component")
        for pname in card.get("pins") or ["SDA", "SCL"]:
            for p in handbook.find_pins(nl, ref, pname):
                net = p["net"]
                if not net or net.startswith("~unnamed~"):
                    continue
                for m in list(nl.get("nets", {}).get(net) or []):
                    rref = m.split(".", 1)[0]
                    if not handbook._is_resistor(rref):
                        continue
                    recs = handbook._pin_records(nl, rref)
                    others = [r for r in recs if r["key"] != m]
                    if any((rail_map.get(r["net"]) or 0.0) > 1.0 for r in others):
                        _remove_pin_from_net(nl, m, unnamed())

    # 5) non-FT IO tied to the highest rail (5V) -> MCU_IO_OVER_VOLTAGE
    high_net = max(rail_map.items(), key=lambda kv: kv[1])[0]
    for card in handbook._cards_for(cards, category="io-voltage"):
        ref = card.get("component")
        ft = {str(p).upper() for p in (card.get("ft_pins") or [])}
        power = handbook._power_pins_for(cards, ref)
        candidates = []
        for p in handbook._pin_records(nl, ref):
            pname = (p["pin_name"] or "").upper()
            first = pname.split("/")[0]
            if first in ft or pname in power or pname.startswith(("VSS", "VDD")) or pname in ("GND", "VBAT", "VDDA"):
                continue
            if not p["net"] or p["net"].startswith("~unnamed~") or p["net"] in rail_map:
                continue
            candidates.append(p)
        if not candidates:
            continue
        pick = next((p for p in candidates if "KEY" in (p["pin_name"] or "").upper()), candidates[0])
        _move_pin_to_net(nl, pick["key"], high_net)
        break

    nl.setdefault("stats", {})
    nl["stats"]["nets"] = len(nl.get("nets") or {})
    return nl


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AgentLens real-board (ref4) handbook validation")
    ap.add_argument("--project", default=REF4_PROJECT)
    ap.add_argument("--netlist", default=REF4_NETLIST)
    ap.add_argument("--out", default=os.path.join(ROOT, "runs", "ref4"))
    ap.add_argument("--ds-dir", default=os.path.join(os.environ.get("TEMP", ""), "opencode", "ds"))
    args = ap.parse_args(argv)
    out = os.path.abspath(args.out)
    project = os.path.abspath(args.project)
    netlist_path = os.path.abspath(args.netlist)
    if not os.path.isdir(project) or not os.path.exists(netlist_path):
        print(json.dumps({"ok": False, "error": "ref4 local reference board not found (fixtures/_work/ref4); it is not distributed with the repo"}, ensure_ascii=False))
        return 2
    os.makedirs(out, exist_ok=True)
    manuals_dir = os.path.join(out, "manuals")
    os.makedirs(manuals_dir, exist_ok=True)
    for name, text in MANUALS.items():
        with open(os.path.join(manuals_dir, name), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    cards_doc = docs.compile_manuals(manuals_dir, root=ROOT)
    cards_path = os.path.join(out, "cards.json")
    with open(cards_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(cards_doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    pdf_quotes = verify_quotes_against_pdf(cards_doc, args.ds_dir)

    nl = handbook.load_netlist(netlist_path)
    bom = handbook.bom_from_project(project)

    def build(netlist_obj: dict, name: str, title: str, netlist_file: str):
        hb = handbook.build_handbook(
            netlist_obj, cards_doc, bom, name, title=title,
            sources_extra={"project": name, "netlist_file": netlist_file},
        )
        d = os.path.join(out, name)
        man = handbook.write_handbook(hb, d, command="python tools/build_ref4_handbook.py")
        ver = handbook.verify_handbook_dir(d)
        return hb, man, ver, d

    clean_hb, clean_man, clean_ver, clean_dir = build(nl, "clean", "ref4 真实参考板 · 用户/维修手册（原始板）", "fixtures/_work/ref4_netlist.json")
    flawed_nl = inject_defects(nl, bom, cards_doc)
    flawed_netlist_path = os.path.join(out, "ref4_flawed_netlist.json")
    with open(flawed_netlist_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(flawed_nl, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    flawed_hb, flawed_man, flawed_ver, flawed_dir = build(flawed_nl, "flawed", "ref4 真实参考板 · 用户/维修手册（注入 5 处缺陷）", "runs/ref4/ref4_flawed_netlist.json")

    clean_failed = sorted(c["code"] for c in clean_hb["checks"] if c["status"] == "FAIL")
    flawed_failed = sorted(c["code"] for c in flawed_hb["checks"] if c["status"] == "FAIL")
    status = {
        "clean_status": clean_hb["status"],
        "clean_summary": clean_hb["summary"],
        "clean_failed": clean_failed,
        "flawed_status": flawed_hb["status"],
        "flawed_summary": flawed_hb["summary"],
        "flawed_failed": flawed_failed,
        "recall_ok": set(flawed_failed) == DEFECT_CODES,
        "false_positives_clean": len(clean_failed),
        "clean_checks": [{"id": c["id"], "code": c["code"], "status": c["status"], "message": c["message"], "evidence_sha256": c["evidence_sha256"]} for c in clean_hb["checks"]],
        "flawed_checks": [{"id": c["id"], "code": c["code"], "status": c["status"], "message": c["message"], "evidence_sha256": c["evidence_sha256"]} for c in flawed_hb["checks"]],
    }
    summary = {
        "format": "agentlens-ref4-validation-v1",
        "project": os.path.relpath(project, ROOT).replace(os.sep, "/"),
        "cards": {"status": cards_doc["status"], "stats": cards_doc["stats"], "cards_sha256": docs.cards_sha256(cards_doc)},
        "pdf_quotes": pdf_quotes,
        "clean": {"status": clean_hb["status"], "summary": clean_hb["summary"], "evidence_hash": clean_hb["evidence_hash"], "manifest_status": clean_ver["status"], "failed_codes": clean_failed, "dir": os.path.relpath(clean_dir, ROOT).replace(os.sep, "/")},
        "flawed": {"status": flawed_hb["status"], "summary": flawed_hb["summary"], "evidence_hash": flawed_hb["evidence_hash"], "manifest_status": flawed_ver["status"], "failed_codes": flawed_failed, "dir": os.path.relpath(flawed_dir, ROOT).replace(os.sep, "/")},
        "validation": status,
        "bom_sample": {k: bom[k] for k in ("U1", "U4", "U5") if k in bom},
        "ok": bool(cards_doc["status"] == "PASS" and not clean_failed and set(flawed_failed) == DEFECT_CODES and clean_ver["status"] == "PASS" and flawed_ver["status"] == "PASS" and (not pdf_quotes["available"] or not pdf_quotes["mismatches"])),
    }
    sp = os.path.join(out, "summary.json")
    with open(sp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n")

    print(f"ref4 handbook: cards={cards_doc['stats']['cards']} quotes={cards_doc['stats']['quotes_verified']}/{cards_doc['stats']['quotes_total']}")
    if pdf_quotes["available"]:
        print(f"pdf quotes: {pdf_quotes['verified']}/{pdf_quotes['checked']} verbatim (whitespace-insensitive) mismatches={pdf_quotes['mismatches']}")
    print(f"clean : {clean_hb['status']}  PASS={clean_hb['summary']['pass']} FAIL={clean_hb['summary']['fail']} INCONCLUSIVE={clean_hb['summary']['inconclusive']}  evidence_hash={clean_hb['evidence_hash']}")
    for c in clean_hb["checks"]:
        print(f"  [{c['status']}] {c['code']}: {c['message']}")
    print(f"flawed: {flawed_hb['status']}  PASS={flawed_hb['summary']['pass']} FAIL={flawed_hb['summary']['fail']} INCONCLUSIVE={flawed_hb['summary']['inconclusive']}  evidence_hash={flawed_hb['evidence_hash']}")
    for c in flawed_hb["checks"]:
        if c["status"] == "FAIL":
            print(f"  [FAIL] {c['code']}: {c['message']}")
    print(f"recall 5/5={set(flawed_failed) == DEFECT_CODES}  clean false positives={len(clean_failed)}")
    print(f"summary -> {sp}")
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
