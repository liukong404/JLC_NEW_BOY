# AgentLens 3+5：手册驱动的 Agent 进化 + 板子自述/交接手册

> 方向来源：`docs/SESSION_HANDOFF_2026-12-26.md`（458 个参赛仓库重复性复核后的差异化选择）。
> 已落地的可运行代码：`agentlens/docs.py`、`agentlens/handbook.py`、`agentlens/evolve.py`、`agentlens/db.py`、`agentlens/search.py`、CLI 子命令 `docs/handbook/handbook-verify/skill/db/search`、fixture、测试与演示脚本。
> 后续两轮新增（独立文档）：SQLite 索引层 + 语义检索（FTS5 + 确定性向量，召回/提议必须过引用+回归门禁）见 [`DATA_AND_RETRIEVAL.md`](./DATA_AND_RETRIEVAL.md)；真实参考板 ref4 + 真实厂商手册实战（card-driven/FT/CE/MPN，原始板 0 FAIL、注入 5 缺陷 5/5）见 [`REF4_REAL_BOARD.md`](./REF4_REAL_BOARD.md)。

## 0. 一句话

- **5 = Board Handbook**：读数据手册/用户手册（自编摘要）→ 带出处知识卡 → 对照真实工程网表生成离线交互的 **用户/维修手册**（功能框图、电源树、上电顺序、测量点、故障树、**与手册不一致的疑点**）。每条结论挂 **手册出处（文档+页/节+逐字原文+哈希）+ 工程证据（引脚/网络/值）+ 结论哈希**；手册没写到的输出 `INCONCLUSIVE`（手册未覆盖），不猜。
- **3 = Skill 自进化**：失败证据 → 从知识卡/既有条款生成候选规则 → **引用门禁**（逐字引用校验）→ 在「错题集」回归集上 A/B → 只采纳 **覆盖提升且 0 回归** 的补丁 → 写 `rules.json`、`rules/<ID>.md`、`SKILL.md` 生成块、`CHANGELOG.md`、`evidence/*.json`、哈希链 `ledger.jsonl`；无引用就拒绝，不编造。
- **明确不做**：通用 DRC/DFM/安规/上电安全规则库、跨板错插、版本回放/最小失效、固定题库 benchmark、多模型榜单、手册全文抽取库（手册只作输入）。差异化与复核对标见 `docs/SESSION_HANDOFF_2026-12-26.md` §1–§2。

## 1. 架构

```text
自编手册摘要（数据手册 + 用户手册/需求，Markdown）
   │  agentlens docs compile
   ▼
知识卡 cards.json（14 张卡；每条挂 doc + sha256 + 页/节 + 逐字引用 + quote_sha256）
   │
工程 .eprj3 ──(EDA 探针/或已存 netlist.json)──▶ 网表  +  .esch2 解析 BOM 值
   │  agentlens handbook
   ├─▶ 手册接地核对（少量、只做能引用手册条款的判定）→ PASS / FAIL / INCONCLUSIVE / ERROR
   ├─▶ handbook.json + handbook.html（离线单文件交互）+ manifest.json
   │     含：证据链、功能框图、电源树、上电顺序、测量点（弹窗看证据）、故障树、疑点、手册未覆盖、知识卡附录
   ▼
evidence snapshot（skill snapshot：run 或 handbook → 标准证据 JSON，含源文件 sha256）
   │  agentlens skill evolve --apply
   ├─ 候选生成：知识卡（manual）或 SKILL.md 既有条款（skill clause）→ 候选规则
   ├─ 引用门禁：quote 逐字出现在“正文”里（非卡片自身引用块）+ doc_sha256/quote_sha256 校验
   ├─ 回归门禁：错题集（4 个 case、7 个期望代码）A/B：不能丢覆盖、不能新增误报
   ├─ 采纳：rules.json + rules/<ID>.md + SKILL.md 块 + CHANGELOG + evidence/evolution-XXXX.json
   ├─ 拒绝：不改技能文件，仍记 evidence + ledger（原因 NO_CITATION / REGRESSION / NO_LEGAL_CANDIDATE ...）
   └─ ledger.jsonl：prev_hash → hash 哈希链（agentlens skill verify 可复核）
```

## 2. 自编 fixture 与手册摘要

两个工程由 `tools/build_handbook_board.py` 确定性生成，全部自有、无第三方文件：

| 工程 | 器件/引脚/网络 | 严格 `format validate` | 说明 |
|---|---|---|---|
| `fixtures/handbook_board/` | 12 / 35 / 10 | 0 error / 0 warning | U1 MCU + U2 3.3V LDO + U3 I2C 传感器 + I2C 上拉 + 去耦/输出电容 + 按键 + LED |
| `fixtures/handbook_board_flawed/` | 8 / 27 / 11 | 0 error / 0 warning | 注入 5 处缺陷（见 §4） |

网表由真实 `lceda-pro open + invoke` 探针提取并保存：`fixtures/netlists/handbook_board.json`、`fixtures/netlists/handbook_board_flawed.json`（引脚名 `VDD/EN/SDA/SCL/...` 已进 `pin_name`）。

手册摘要（自编，不是厂商原文；仅存“摘要 + 引用 + 出处”，无版权 PDF）：`fixtures/handbook_board/manuals/`：
- `mcu_datasheet.md`（U1，5 卡：pinout / decouple / io-voltage / i2c / reset-gap）
- `ldo_datasheet.md`（U2，3 卡：pinout / enable / cap-output）
- `sensor_datasheet.md`（U3，3 卡：pinout / abs-max / i2c）
- `board_user_manual.md`（BOARD，3 卡：function / power-up 5 步 / led gap）

**手册格式约定**（`docs.py` 解析）：文档头 `> 文档 ID / 类型 / 适用器件 / 型号`；节标题 `## [p.N] §x 标题`；节正文 `原文摘录：...`；卡片 `- **card \`id\`** — 分类 … · 标签 …` + 字段 `事实 / 规则 / 引脚 / 参数 / 电源引脚 / 步骤 / 依据原文`（blockquote）。
**引用校验不是自证**：`quote` 必须逐字出现在 **去掉 blockquote 行后的正文**（`narrative_text`）里，否则 `docs compile` 为 FAIL 并报错。已编译产物提交在 `fixtures/handbook_board/cards.json`（可 `docs compile` 复算，`cards_sha256 = 63c5cf9ced34639e…`）。

## 3. 手册接地核对（只做“能引用手册条款”的）

| 检查 id | FAIL 代码 | 手册依据（卡 / 文档页节） | 判据（工程证据） |
|---|---|---|---|
| `ldo_enable` | `LDO_ENABLE_FLOATING` | `ldo-enable` · ldo-datasheet p.2 §4 | U2.EN 网络非未命名且成员 ≥2（不得悬空；常开接 VIN） |
| `ldo_output_cap` | `LDO_OUTPUT_CAP_MISSING` | `ldo-output-cap` · ldo-datasheet p.2 §5 | U2.VOUT（3V3）–GND 之间有 ≥1µF 电容（BOM 值解析） |
| `mcu_decoupling` | `MCU_DECOUPLING_MISSING` | `mcu-decouple` · mcu-datasheet p.2 §4.1 | U1.VDD（3V3）–GND 之间有 100nF 级（0.5–2×）去耦电容 |
| `i2c_pullup` | `I2C_PULLUP_MISSING` | `mcu-i2c-pullup` · mcu-datasheet p.3 §7.2；`sensor-i2c` · p.2 §4 | I2C_SDA/SCL 上有电阻把另一脚拉到 3.3V（不能拉到 5V） |
| `mcu_io_voltage` | `MCU_IO_OVER_VOLTAGE` | `mcu-io-voltage` · mcu-datasheet p.2 §5.1 | U1 非电源 IO 的已知/可推断网络电压 ≤3.6V（上拉推断 3.3V） |
| `sensor_vdd_limit` | `SENSOR_VDD_OVER_VOLTAGE` | `sensor-vdd-limit` · sensor-datasheet p.2 §3 | U3.VDD 网络电压 ≤3.6V；无法判定 → INCONCLUSIVE |
| `mcu_reset_filter` | `MCU_RESET_FILTER_UNVERIFIED` | `mcu-reset-gap` · mcu-datasheet p.3 §8 | 手册未覆盖外部 RC → 永远 INCONCLUSIVE（诚实分支） |

四态与 verify 一致：`PASS / FAIL / INCONCLUSIVE / ERROR`。Handbook 退出码：`0`（无 FAIL/ERROR）、`1`（有 FAIL = 发现疑点）、`2`（错误）。

**card-driven 泛化（真实板 ref4 实战后合入）**：核对函数不再硬编码 U1/U2/U3，改为按卡片类别/器件取卡；支持同一类别多张卡（如 U1+U5 去耦、I2C1+I2C2 多条总线）、多电源域、逐脚耐压；卡片新增可选 `耐受引脚`（`ft_pins`）与 `FT_MAX` 参数——FT 引脚（如 CH32V203 PB6/PB7/PB10/PB11，耐受 5.5V）接 5V 上拉 I2C 时按手册 `tolerated` 放行，非 FT 引脚接 5V 才 FAIL；使能脚同时判定悬空与低电平（EN/CE 高有效/低有效由卡片规则给出）；BOM 解析补 `Manufacturer Part / Manufacturer / Supplier Part / LCSC Part Name`（仅在非空时入表，fixture 字节/哈希不变）。真实板验证与哈希见 [`REF4_REAL_BOARD.md`](./REF4_REAL_BOARD.md)。

## 4. Board Handbook 结果（可复算）

`agentlens handbook --project … --netlist … --cards fixtures/handbook_board/cards.json --out …`：

| 板子 | 状态 | PASS | FAIL | INCONCLUSIVE | 疑点 (`discrepancies`) | evidence_hash |
|---|---|---|---|---|---|---|
| 干净板 | `PASS` | 6 | 0 | 1 | 0 | `f5e5b076e646ae14cc6a80998de86e66e3ff30b71c81d7e5ff4f906ef715a013` |
| 缺陷板 | `FAIL` | 1 | 5 | 1 | 5 | `ba08b3c3a4ecaf182eac479943f77388897d6a35b1f414a69c39f133ac5013d7` |

**注入 5 处缺陷 → 命中 5/5、干净板误报 0**：
1. U2.EN 悬空（`~unnamed~p0_0` 单脚网络）→ `LDO_ENABLE_FLOATING`
2. 去掉 C2（1µF LDO 输出电容）→ `LDO_OUTPUT_CAP_MISSING`
3. 去掉 C1（100nF MCU 去耦）→ `MCU_DECOUPLING_MISSING`
4. 去掉 R1/R2（I2C 上拉）→ `I2C_PULLUP_MISSING`
5. U1.KEY 直接接到 5V 轨 → `MCU_IO_OVER_VOLTAGE`

产出物（已提交示例）：`docs/handbook/clean/` 与 `docs/handbook/flawed/`，各含：
- `handbook.json`（`agentlens-handbook-v1`，确定性、无时间戳、可重建）
- `handbook.html`（**离线单文件**：无外链/无 CDN；侧栏导航、证据链、功能框图、电源树、上电顺序、测量点（点击弹窗看网表证据+手册引用+结论哈希）、故障树（当前板命中的嫌疑标 SUSPECT 并展开）、核对/疑点筛选与搜索、手册未覆盖、知识卡附录）
- `manifest.json`（输入 netlist/cards/docs sha256 + 输出 sha256 + 每项核对 `evidence_sha256` + `evidence_hash`）

`agentlens handbook-verify --dir …` 复核 manifest/HTML 哈希与每项结论哈希；篡改任一文件/结论 → FAIL。

## 5. Skill 自进化（确定性、无 LLM）

### 5.1 技能目录（`skills/agentlens/`）

```text
skills/agentlens/
  SKILL.md              # 原说明 + 生成块（<!-- agentlens:rules:begin --> … end；frontmatter 保留）
  rules.json            # 唯一事实源：format/agentlens-skill-rules-v1, skill, version, rules[]
  rules/<RULE_ID>.md    # 每条规则一页（触发条件、动作、引用原文+哈希、provenance、ledger seq）
  CHANGELOG.md          # 每次演化：ADOPT/REJECT + 回归前后指标
  ledger.jsonl          # 哈希链：prev_hash → hash；每条挂 evidence 文件 sha256 + 产物 sha256
  evidence/evolution-000{1,2,3}.json  # 完整证据：目标、候选、门禁、逐 case 回归、产物哈希
```

规则结构：`id / code / title / advice / when{codes_any|codes_all|codes_not|facts_all} / citation{kind: manual|skill, doc, doc_path?, page?, section?, heading?, quote, quote_sha256, doc_sha256?} / provenance{origin, from_case, evidence_sha256, cards_sha256?, generator}`。

### 5.2 三道门禁（fail-closed）

1. **引用门禁**：每条新规则必须逐字引用手册正文（`narrative_text`）或 SKILL.md 既有条款；`quote_sha256`/`doc_sha256` 一致；否则 `NO_CITATION` 拒绝（例：`FORMAT_INVALID` 无手册/条款出处 → 拒绝，不编造）。
2. **回归门禁**：错题集 `examples/skill_regression.json`（4 个 case、7 个期望代码）：
   - `clean-board`（干净板手册快照，期望 0 代码）
   - `flawed-board`（缺陷板手册快照，期望 5 个缺陷代码）
   - `tc1-clean`（真实录制的 `inspect` run：verify PASS / diagnose CLEAN / 0 代码）
   - `tc2-naive`（真实录制的 `naive_fix --claim` run：`NETLIST_DRIFT` + `CLAIM_WITHOUT_EVIDENCE`）
   快照在 `examples/skill_regression/cases/`，真实 run 原始文件在 `examples/skill_regression/runs/`；`load_regression` 校验 `expected_codes == snapshot.codes`（防标签漂移）。
   采纳条件：**目标失败代码被新规则覆盖 + 总覆盖提升 + 每 case 不丢覆盖、不新增误报（0 回归）**。
3. **可复核**：`agentlens skill verify` 校验：规则引用逐字命中且哈希一致；ledger 哈希链逐条一致；证据文件存在且 sha256 一致；最后一次 ADOPT 的 `rules.json` / `SKILL.md` / `rules/*.md` 哈希与当前一致；`SKILL.md` 生成块与 `rules.json` 同步；SKILL.md 有 frontmatter。

### 5.3 真实演化记录（已提交在 `skills/agentlens/`）

| seq | 目标证据 | 决策 | 版本 | 新规则 | 覆盖（前→后） | 误报（前→后） | 备注 |
|---|---|---|---|---|---|---|---|
| 1 | `tc2-naive`（真实录制 run） | **ADOPT** | 0.1.0 → 0.2.0 | `R-NETLIST-DRIFT`（引 SKILL.md 规则 #4） | 1/7 → 2/7 | 0 → 0 | 过程规则 |
| 2 | `flawed-board`（手册核对） | **ADOPT** | 0.2.0 → 0.3.0 | `R-LDO-ENABLE-FLOATING`、`R-LDO-OUTPUT-CAP-MISSING`、`R-MCU-DECOUPLING-MISSING`、`R-I2C-PULLUP-MISSING`、`R-MCU-IO-OVER-VOLTAGE` | 2/7 → 7/7 | 0 → 0 | 每条引手册原文 + 页/节 |
| 3 | `format-invalid`（真实录制坏源文件 run） | **REJECT** | 0.3.0 不变 | —（`FORMAT_INVALID` 无引用） | 2/3 → 2/3 | 0 → 0 | `NO_LEGAL_CANDIDATE`，文件不变 |

- 最终：v0.3.0、9 条规则（3 基线 + 1 过程 + 5 手册）、3 条 ledger（ADOPT/ADOPT/REJECT）；`skill eval` **7/7、误报 0、all_ok**；`skill verify` **PASS**。
- **可复现**：`examples/run_3plus5.py` 在临时目录从 v0.1.0 基线重跑 1→2→3 步，产出与已提交的 `rules.json / SKILL.md / CHANGELOG.md / ledger.jsonl / rules/*.md / evidence/*.json` **9/9 逐字节一致**（无时间戳、确定性）。
- 另有单元测试覆盖：过宽候选（`codes_any` 多包一个代码）在 `flawed-board` 上产生误报 → 回归门禁 REJECT（`REGRESSION`）；篡改证据/SKILL 块/规则引用/ledger → `skill verify` FAIL。

## 6. 新命令

```powershell
# 5) 手册 → 知识卡 → 板级手册（离线示例用已存 netlist；省略 --netlist 则走实时 EDA 探针）
python -m agentlens docs compile --manuals fixtures\handbook_board\manuals --out fixtures\handbook_board\cards.json
python -m agentlens handbook --project fixtures\handbook_board --netlist fixtures\netlists\handbook_board.json `
  --cards fixtures\handbook_board\cards.json --out docs\handbook\clean --title "温控节点板 · 用户/维修手册（干净板）"   # exit 0
python -m agentlens handbook --project fixtures\handbook_board_flawed --netlist fixtures\netlists\handbook_board_flawed.json `
  --cards fixtures\handbook_board\cards.json --out docs\handbook\flawed --title "温控节点板 · 用户/维修手册（注入 5 处缺陷）"  # exit 1（发现 5 处疑点）
python -m agentlens handbook-verify --dir docs\handbook\flawed

# 3) 技能自进化（错题集 + 证据快照）
python -m agentlens skill eval --skill skills\agentlens --regression examples\skill_regression.json
python -m agentlens skill verify --skill skills\agentlens
python -m agentlens skill snapshot --handbook docs\handbook\flawed --case flawed-board --out examples\skill_regression\cases\flawed_board.json
python -m agentlens skill snapshot --run runs\tc2\run --case tc2-naive --out examples\skill_regression\cases\tc2_naive.json
python -m agentlens skill evolve --skill skills\agentlens --target-snapshot examples\skill_regression\cases\flawed_board.json `
  --regression examples\skill_regression.json --cards fixtures\handbook_board\cards.json --apply
# 拒绝示例（不改技能）：
python -m agentlens skill evolve --skill skills\agentlens --target-snapshot examples\skill_regression\cases\format_invalid.json `
  --regression examples\skill_regression_reject.json --cards fixtures\handbook_board\cards.json --apply   # exit 1, REJECT

# SQLite 索引层 + 语义检索（详见 docs\DATA_AND_RETRIEVAL.md）
python -m agentlens db sync --db runs\agentlens.db
python -m agentlens db verify --db runs\agentlens.db
python -m agentlens db search --db runs\agentlens.db --q "I2C 上拉电阻 5V" --kind card
python -m agentlens search propose --db runs\agentlens.db --code MCU_IO_OVER_VOLTAGE --q "IO 电压 过压 5V" `
  --cards fixtures\handbook_board\cards.json --skill skills\agentlens --regression examples\skill_regression.json

# 真实参考板 ref4（需本地 fixtures\_work\ref4；产物写 runs\ref4\，不入仓）
python tools\build_ref4_handbook.py

# 一键验收（离线、确定性）
python examples\run_3plus5.py        # 31/31（含 DB/SEARCH）；汇总写 docs\evidence\3plus5_summary.json；手册写到 runs\3plus5\
```

## 7. 验收与实测（2026-12-26 本机）

- `python examples\run_3plus5.py` → **31/31**（原 24 项 + DB 3 项 + SEARCH 4 项；见 `docs/evidence/3plus5_summary.json`）。
- `python -m unittest discover -s tests -v` → **83 tests（82 通过 + 1 EDA 集成 skip）**；新增 `test_docs.py` / `test_handbook.py` / `test_evolve.py`，以及本轮 `test_db.py`（15）/`test_handbook_general.py`（5，card-driven/FT/CE/BOM）。
- 旧流水线未回归：`python examples\run_tc.py --only tc1,tc2,tc3,tc4` → **26/26**。
- 真实板 ref4：`python tools\build_ref4_handbook.py` → 12/12 卡逐字校验、12/12 与 PDF 原文一致；原始板 **6 PASS / 0 FAIL / 1 INCONCLUSIVE（0 误报）**（`evidence_hash=84f58874…`）；注入 5 缺陷 **5/5 命中**（`evidence_hash=2a278467…`）。
- 手册产物：`docs/handbook/clean/`（6 PASS / 1 INCONCLUSIVE / 0 FAIL）；`docs/handbook/flawed/`（5 FAIL / 5 处疑点）。
- 技能产物：`skills/agentlens/` v0.3.0（9 规则 / 3 ledger / verify PASS）。
- 自建工程：两版均 **严格 `format validate` 0 error / 0 warning**（真实 `lceda-pro`）；网表由真实探针提取后存 `fixtures/netlists/`。

## 8. 拿来主义（借鉴 → 我们怎么做，不照抄）

| 来源 | 借鉴的工程做法 | 我们的落地（差异） |
|---|---|---|
| `minrbook/boardproof-agent` | 证据包 SHA-256、可独立校验、变异/注入自证 | 手册每项结论 `evidence_sha256` + `manifest.json`；注入 5 缺陷统计召回 5/5、干净板 0 误报；`handbook-verify` 复核 |
| `LeoLin990405/lceda-eda-bench` | 四态 PASS/FAIL/INCONCLUSIVE/ERROR、哈希链账本 | 核对四态一致；技能 `ledger.jsonl` prev_hash→hash 链 + 证据/产物 sha256，`skill verify` |
| `Wyy3119/lceda-bringup` | 上电点测工单、故障反查、2D 交互看板、离线 HTML | Board Handbook 直接出离线交互 HTML：测量点弹窗给探测点/期望/手册引用/哈希；故障树按命中项标 SUSPECT 并展开 |
| `Benben-111X/easyeda-healthcheck` | 规则带阈值/公式/证据、修复→复检、clean vs injected-flaw fixtures | 每条核对带参数阈值+BOM/网表证据；干净板 vs 缺陷板对照；输入知识卡可复算 |
| `Dong-naihua/lceda-safety-audit` | 手册出处（型号/版本/页/节）、注入隐患召回/误报统计、诚实“无法判定” | 知识卡带 doc sha256+页+节+逐字引用；注入缺陷召回/误报；NRST 与 LED 限流电阻手册未覆盖 → INCONCLUSIVE |
| `liyufuxin/dfm-guard` / `xiaohaili357-png/gai-bi-you-zheng` | 声明核对、证据哈希 | 候选规则必须逐字引用才准入；证据快照含源 artifact sha256；无引用直接拒绝 |
| `shangww1/schematic-revision-skill` | 确定性正/负例回归、每步留证 | 错题集 4 case/7 期望代码（含 2 个 0 代码负例）；期望代码与快照 codes 强校验防标签漂移；每步 evidence |
| `YZYY95K/PinTrace` | 最小失败用例、保守不确定性 | 回归 case 最小化到单个失败代码；不确定输出 INCONCLUSIVE 而不是猜 |
| `pyl312/pcb-knowledge-agent` | 知识条目 citation 必须逐字出现在资料原文、同题 A/B | 引用必须逐字出现在“正文”（去掉引用块自身），`quote_sha256`；升级前后在回归集上 A/B 量化 |
| 见微 `jianwei-eda` / PCB 解剖台 | 点读/测量体验 | 测量点点击弹窗 + 证据 JSON；故障树“怎么测”直接给探测点/期望值/手册卡 |
| Anthropic Agent Skills 工程博客（2025-10-16） | `SKILL.md` frontmatter + 渐进披露 + 脚本；从评测缺口出发、迭代 | 保留原 SKILL.md；生成块只放规则表，细节在 `rules/<ID>.md`（三级披露）；规则生成来源于真实失败/评测缺口 |
| arXiv 2612.38463 *Skill Lock-In* | 技能库会锁死有害建议；按使用处做对照、谨慎准入/退役 | 不按“成功次数”准入：A/B 对照 + 0 误报硬门禁；新规则必须带出处；证据可复核 |
| arXiv 2612.33053 *From Failures to Evolution* | 行为 rubric 作为“执行证据→技能修改”的中间层，保留 provenance | 规则 = 行为条款（trigger→action+citation），`provenance` 保留 from_case/evidence_sha/cards_sha；ledger 记录证据→规则→版本 |
| arXiv 2612.32082 *SCALE* | 技能抽取可能退化/停滞，要看对长期策略的效果 | 每次只做有证据的增量；回归集验证“不丢覆盖/不新增误报”；拒绝无效或过宽补丁 |
| arXiv 2612.32424 *VibeArena* | 验证过的模板/条件规则跨场景复用，随证据精炼或退役 | 规则条件 `when` 可组合、可禁用；ledger 保留 REJECT 记录；`skill verify` 可查历史 |

研究笔记与链接：`docs/research/skill-self-evolution-notes.md`。本地竞品 README 摘录在 `%TEMP%\opencode\readmes\`（临时）。

## 9. 边界与诚实声明

- 手册是**自编摘要**，不是厂商原文；`fixtures/handbook_board/manuals/` 里已注明；仅存摘要+引用+哈希，避免版权风险。
- 本快照的“注入缺陷召回 5/5、误报 0”只在本自编 fixture 上有统计意义；不外推为通用 DRC/安规检出率。
- 核对引擎只支持少量、能引手册条款的判定（EN/CE 使能、输出/去耦电容、I2C 上拉/耐压、IO 耐压含 FT 引脚、VDD 耐压、未覆盖诚实分支），不宣称通用检查器；真实板 ref4 上做了真实手册验证（`docs/REF4_REAL_BOARD.md`），统计仍不外推为通用 DRC/安规检出率。
- “自进化”为**确定性版本**（无 LLM）：候选由知识卡/既有条款模板生成，规则是声明式条件；真实 LLM 跑失败样例与模板外泛化留作下一步。
- SQLite 是**可重建索引层**（证据源仍是 JSON/trace/ledger）；默认向量为离线确定性 hashed n-gram（非神经网络语义），`--embedder none` 回退纯 FTS5；向量只召回/提议，必须过逐字引用门禁 + 回归门禁；细节与边界见 `docs/DATA_AND_RETRIEVAL.md`。
- ref4 参考板/网表与真实板产物在 `fixtures/_work/`、`runs/`（git-ignored，不入仓、不分发）；`tools/build_ref4_handbook.py` 只含公开数据手册的摘要引用与通用注入逻辑。
- 现有 `px` 交付物（PPT/口播稿/旧视频）尚未按 3+5 + SQLite/向量口径完整改写；代码、数据、证据与文档已更新。
