# 真实参考板实战（ref4）：用真实数据手册跑 Board Handbook

> 目的：回应“没有实战怎么相信你”。本轮在本地真实参考板 `fixtures/_work/ref4`（294 器件 / 717 引脚 / 98 网，LCSC 真料；**本地基准、不入仓、不分发**）上，用**真实厂商数据手册**整理的知识卡跑通了完整链路，并做了 5 处真实注入缺陷的召回/误报验证。
> 可复现脚本：`tools/build_ref4_handbook.py`（只含公开数据手册的摘要引用与通用注入逻辑，不含 ref4 工程/网表文件）；产物写入 `runs/ref4/`（git-ignored）。

## 1. 真实器件与真实手册来源

| 位号 | 型号（BOM `Manufacturer Part`） | 厂商 / 手册 | 摘要引用校验 |
|---|---|---|---|
| U1 | **CH32V203C8T6** | WCH《CH32V203 数据手册 V3.0》（56 页） | 6 张卡，p.9/18/24/32/43 |
| U4 | **ME6211C33M5G-N** | MICRONE《ME6211》V22 中文手册（23 页） | 3 张卡，p.3/9 |
| U5 | **LSM6DS3TR-C** | ST《LSM6DS3TR-C》DocID030071 Rev 3（115 页） | 3 张卡，p.20/24/45 |

- 手册摘要（`runs/ref4/manuals/*.md`）仅存“摘要 + 逐字原文 + 页/节 + sha256”，不存厂商 PDF 全文；PDF 原文抽取文本在 `%TEMP%\opencode\ds\*.txt`（临时）。
- `docs compile`：**3 文档 / 12 知识卡 / 12/12 逐字引用校验 PASS**，`cards_sha256 = 525ac3ded8689e07e8d52abac2aa0947fa3fb3d461b5106d53f9983d10e0bcae`。
- 额外核对：脚本把 12 条 quote 逐条与 PDF 抽取文本（去空白）比对，**12/12 命中**（`pdf_quotes.verified=12, mismatches=[]`）。
- BOM 解析已扩展：除 `Value` 外补 `Manufacturer Part / Manufacturer / Supplier Part / LCSC Part Name / Footprint`（ref4 的 U1–U5 `Value` 为空、型号在 `Manufacturer Part`）。

## 2. ref4 真实设计要点与“不能误报”的地方

- **I2C 上拉到 5V 是合法的**：U1 的 PB6/PB7（I2C1）与 PB10/PB11（I2C2）接 SDA1/SCL1/SDA2/SCL2，经 R3–R6（4.7kΩ）上拉到 **5V**；同总线上的 U2/U3（HT16K33）由 5V 供电。CH32V203 手册 p.32 绝对最大值：**FT 引脚输入上限 5.5V**，引脚表标注 PB6/PB7/PB10/PB11 为 **FT（耐受 5V）**。因此：
  - `MCU_IO_OVER_VOLTAGE` 必须支持 `耐受引脚`（`ft_pins`）+ `FT_MAX=5.5V`，把 4 个 5V 网络识别为 **tolerated（按手册放行）**，而不是误报；
  - `I2C_PULLUP_MISSING` 必须逐脚判断耐压：若总线连到的每根 I2C 引脚都来自 ≥5V 供电域或手册标注 FT 且 ≤5.5V，则 5V 上拉通过；否则 FAIL。
- **ME6211 的使能脚叫 CE 且高电平有效**：U4.3(CE) 直接接 5V（常开），不能误判悬空；若 CE 悬空或拉到 GND（关断）才 FAIL。
- **U4 输出电容**：3V3–GND 有 C6=1µF、C14=4.7µF，满足 ME6211C33 测试条件 `CIN=CL=1uF`（p.9）与典型应用 CIN/CL 1uF（p.2）。
- **去耦**：CH32V203 图 4-1 每个电源脚 0.1µF；LSM6DS3TR-C p.45 要求 VDD/VDDIO 就近 100nF；3V3–GND 有 C10–C13/C16/C17=100nF，多卡检查（U1+U5）同时 PASS。
- **U5 耐压**：LSM6DS3TR-C p.24 推荐 Vdd 1.71–3.6V；U5.VDD 接 3V3（3.3V）→ PASS；接 5V 才 FAIL。
- **诚实分支**：CH32V203 p.43 给出 NRST 典型电路（0.1µF Filter + 内部弱上拉），但未规定板级 RC 时间常数/走线约束 → `MCU_RESET_FILTER_UNVERIFIED` 输出 **INCONCLUSIVE**，不猜。

## 3. 实测结果（确定性、可复算）

| 板子 | 状态 | PASS | FAIL | INCONCLUSIVE | 命中/误报 | evidence_hash |
|---|---|---|---|---|---|---|
| ref4 原始板（294 器件 / 717 引脚 / 98 网） | **PASS** | 6 | 0 | 1 | 0 误报 | `84f58874da2a0a339a1f5d4e62c04d8bebda558d486c1cd860251e9fee2e8fdc` |
| ref4 注入 5 缺陷（111 网） | **FAIL** | 1 | 5 | 1 | **5/5 召回** | `2a278467eac89097de835bee56044849e9c2c4920df9f07e1ecdc11e946c24d6` |

原始板 6 项 PASS：
1. `LDO_ENABLE_FLOATING`：U4.3(CE) → 5V（成员 15，非悬空、非低电平）
2. `LDO_OUTPUT_CAP_MISSING`：3V3–GND 输出电容 C6=1µF、C14=4.7µF ≥1µF
3. `MCU_DECOUPLING_MISSING`：U1（3V3–GND）与 U5（3V3–GND）均满足 0.1µF（C10–C13/C16/C17）
4. `I2C_PULLUP_MISSING`：SCL1/SDA1/SCL2/SDA2 经 R3–R6 上拉 5V；U1.21/22/42/43 为 FT 引脚耐受 5.5V → 放行
5. `MCU_IO_OVER_VOLTAGE`：3 个可判定 IO ≤3.6V；4 个 5V 网络接在 FT 引脚上按手册放行（`tolerated`）；32 个信号网络电压未知，不据此判定
6. `SENSOR_VDD_OVER_VOLTAGE`：U5.8(VDD) 接 3V3（3.3V）≤3.6V
+ `MCU_RESET_FILTER_UNVERIFIED`：INCONCLUSIVE（如上）

注入的 5 处缺陷（脚本基于卡片通用定位，不硬编码位号）→ 5/5 命中、原始板 0 误报：
1. U4.CE 断开到悬空网络 → `LDO_ENABLE_FLOATING`
2. 移除 3V3–GND 的 ≥1µF 输出电容（C6/C14）→ `LDO_OUTPUT_CAP_MISSING`
3. 移除 3V3–GND 的 100nF 去耦（C10–C13/C16/C17）→ `MCU_DECOUPLING_MISSING`
4. 移除 I2C 线上拉电阻（R3–R6 与总线断开）→ `I2C_PULLUP_MISSING`
5. 把非 FT 引脚 U1.10（PA0/WKUP）接到 5V → `MCU_IO_OVER_VOLTAGE`（上限 3.6V）

两版手册产物均通过 `handbook-verify`（manifest/HTML/每项 evidence_sha256 复核 PASS）。

## 4. 本轮对 handbook 引擎的泛化（已合入并回归）

- 所有核对改为 **card-driven**：不再硬编码 U1/U2/U3；支持同一类别多张卡（如 U1+U5 去耦、I2C1+I2C2）、多电源域、按卡生成测量点/故障树。
- 卡片新增可选字段 `耐受引脚`（`ft_pins`）+ 参数 `FT_MAX`；`docs.py` 解析该字段（未写该字段时卡片字节不变，保护历史哈希链）。
- `I2C_PULLUP` 支持“逐脚耐压判定”：pins 的供电域或 FT 耐压决定允许的上拉轨电压；高电平/低电平使能（EN/CE）同时判定悬空与拉低。
- BOM 解析补 `Manufacturer Part` 等（仅在非空时写入字段，fixture BOM 形状/哈希不变）。

## 5. 复现

```powershell
# 需要本地参考板 fixtures/_work/ref4 与 fixtures/_work/ref4_netlist.json（不入仓）
python tools\build_ref4_handbook.py          # 写 runs/ref4/{manuals,cards.json,clean,flawed,summary.json}
python tools\build_ref4_handbook.py --out runs\ref4
# 若 %TEMP%\opencode\ds\{ch32v203,me6211,lsm6ds3tr-c}.txt 存在，会额外做 12/12 PDF 原文比对
```

边界：以上统计只针对这批公开数据手册与本地参考板；核对引擎仍只覆盖能引用手册条款的少量判定（不宣称通用 DRC/安规）。HT16K33 未做手册接地（无本地手册 PDF，不编造引用）。
