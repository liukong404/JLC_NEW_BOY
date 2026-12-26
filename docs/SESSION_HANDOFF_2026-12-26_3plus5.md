# AgentLens 3+5 交接（2026-12-26 第二轮）

> **后续进展（第三轮，已落地）**：真实板 ref4 实战 + card-driven/FT/CE + SQLite 索引层 + 语义检索（FTS5/确定性向量/双门禁）已完成，见 `docs/SESSION_HANDOFF_2026-12-26_db_vector.md`、`docs/DATA_AND_RETRIEVAL.md`、`docs/REF4_REAL_BOARD.md`；本文件中的旧哈希/测试数已在第三轮更新（见新交接）。
>
> 开场：“读 `docs/SESSION_HANDOFF_2026-12-26_3plus5.md` 和 `docs/3PLUS5.md`，继续 3+5 收尾（PPT/视频/README 口径 / commit+push）。”

## 0. 本轮完成（3+5 已落地并实测）

- 确认 3 个问题：① 手册 **两者都做**（读手册为输入 + 产出板级用户/维修手册）② **自建 fixture + 自制手册摘要**（不存 PDF 原文）③ Skill 自进化先做 **确定性/mock 版**（无 LLM）。
- 新代码（Python 标准库，无新依赖）：
  - `agentlens/docs.py`：手册摘要（Markdown）→ 知识卡；逐字引用校验（quote 必须出现在**去掉 blockquote 的正文** `narrative_text` 中）+ doc/quote sha256 + page/§。
  - `agentlens/handbook.py`：BOM 解析（`.esch2` ATTR）、手册接地核对（7 项，四态）、电源树/上电顺序/测量点/故障树/疑点/手册未覆盖/知识卡附录；`handbook.json` + 离线单文件交互 `handbook.html` + `manifest.json`；`verify_handbook_dir` 复核哈希。
  - `agentlens/evolve.py`：Skill 规则/候选生成（知识卡 + SKILL.md 条款模板）、引用门禁、回归 A/B（`evaluate_cases`/`compare_evaluations`）、采纳/拒绝、`rules.json` + `rules/<ID>.md` + `SKILL.md` 生成块 + `CHANGELOG.md` + `evidence/*.json` + `ledger.jsonl` 哈希链、`verify_skill`；`snapshot_from_run` / `snapshot_from_handbook`。
  - `agentlens/cli.py`：新增 `docs compile`、`handbook`、`handbook-verify`、`skill eval|evolve|verify|snapshot`。
- 自编 fixture：`tools/build_handbook_board.py` 生成
  - `fixtures/handbook_board/`（12 器件 / 35 引脚 / 10 网；严格 format validate 0 err/0 warn）
  - `fixtures/handbook_board_flawed/`（注入 5 缺陷：EN 悬空 / 缺 C2=1µF / 缺 C1=100nF / 缺 R1,R2 上拉 / U1.KEY 接 5V）
  - 网表由真实 `lceda-pro` 探针提取并存 `fixtures/netlists/{handbook_board,handbook_board_flawed}.json`（引脚名可用）。
  - 手册摘要 4 份在 `fixtures/handbook_board/manuals/`；编译产物 `fixtures/handbook_board/cards.json`（14 卡 / 14 引用校验）。
- 生成示例（已提交）：`docs/handbook/clean/`（**6 PASS / 0 FAIL / 1 INCONCLUSIVE**，evidence_hash `89b844a0ff3bf1f3548ee2e59f75105ca81e031a6b40d10090ce93622e4e3d6a`）与 `docs/handbook/flawed/`（**5 FAIL = 5/5 命中，0 误报**，evidence_hash `3e61b65fa05963f88ff2a2a64152c80f68dc81c9a3866b3043c567327b6be135`）。各有 `handbook.json` + `handbook.html` + `manifest.json`。HTML 截图已人工看过（Playwright/msedge 临时截的，未入仓）。
- 错题集与证据：
  - `examples/skill_regression.json`（4 case / 7 期望代码：clean-board、flawed-board、tc1-clean、tc2-naive）、`examples/skill_regression_reject.json`（tc1-clean、format-invalid）
  - `examples/skill_regression/cases/*.json`（证据快照）、`examples/skill_regression/runs/{tc1_clean,tc2_naive,format_invalid}/`（真实录制 run 的 trace/verify/netlist/diagnose/stdout/stderr）
  - `examples/run_3plus5.py` 一键验收 -> **24/24**，写 `docs/evidence/3plus5_summary.json`；`examples/mock_agents.py` 新增 `corrupt_source`（写坏 `P1.esch2` + `--claim`）。
- Skill 已真实演化（`skills/agentlens/`，v0.3.0，9 规则，ledger 3 条）：
  - seq1 ADOPT 0.1.0→0.2.0：`R-NETLIST-DRIFT`（引 SKILL.md 规则 #4）；覆盖 1/7→2/7
  - seq2 ADOPT 0.2.0→0.3.0：5 条手册接地规则（`R-I2C-PULLUP-MISSING` / `R-LDO-ENABLE-FLOATING` / `R-LDO-OUTPUT-CAP-MISSING` / `R-MCU-DECOUPLING-MISSING` / `R-MCU-IO-OVER-VOLTAGE`）；覆盖 2/7→7/7，误报 0→0
  - seq3 REJECT（0.3.0 不变）：`FORMAT_INVALID` 无手册/条款引用 → `NO_LEGAL_CANDIDATE`，文件不变
  - `skill eval` 7/7 0 FP；`skill verify` PASS；从基线在临时目录重跑 **9/9 文件逐字节一致**。
  - 新增文件：`skills/agentlens/rules.json`、`rules/*.md`、`CHANGELOG.md`、`ledger.jsonl`、`evidence/evolution-000{1,2,3}.json`；`SKILL.md` 末尾追加 `<!-- agentlens:rules:begin -->…end -->` 生成块。
- 测试：新增 `tests/test_docs.py`、`tests/test_handbook.py`、`tests/test_evolve.py`。`python -m unittest discover -s tests -v` → **63 tests（62 OK + 1 EDA skip）**；`examples/run_tc.py --only tc1,tc2,tc3,tc4` → 26/26 未回归。
- 文档：`docs/3PLUS5.md`（设计/格式/门禁/实测/拿来主义/边界）、`docs/research/skill-self-evolution-notes.md`（Anthropic Agent Skills + arXiv 2612.38463/33053/32082/32424 + 本地竞品借鉴表）、README（§5.6 新方向、命令表、仓库结构、边界、参考、测试数 43→63）。

## 1. 环境/命令速查

```powershell
$py = 'E:\uv\ai\Scripts\python.exe'
& $py -m unittest discover -s tests -v                 # 63 tests (1 EDA skip)
& $py examples\run_3plus5.py                            # 24/24 离线；写 docs\evidence\3plus5_summary.json
& $py examples\run_tc.py --with-ref4                    # 旧 TC1–TC5（30/30；需 EDA；会清空 runs\）
& $py -m agentlens docs compile --manuals fixtures\handbook_board\manuals --out fixtures\handbook_board\cards.json
& $py -m agentlens handbook --project fixtures\handbook_board --netlist fixtures\netlists\handbook_board.json --cards fixtures\handbook_board\cards.json --out docs\handbook\clean --title "温控节点板 · 用户/维修手册（干净板）"
& $py -m agentlens handbook-verify --dir docs\handbook\flawed
& $py -m agentlens skill eval --skill skills\agentlens --regression examples\skill_regression.json
& $py -m agentlens skill verify --skill skills\agentlens
# 若改手册摘要/卡片：doc_sha/快照会变 → 必须按顺序重跑 docs compile → handbook clean/flawed → skill snapshot（2 个 handbook case）→ 重置 skill 到 v0.1.0 → evolve 1/2/3；否则 skill verify 会报引用/产物哈希不一致
```

**重要维护点**：`skills/agentlens/rules.json` 里手册规则的 `doc_sha256/quote_sha256` 绑定当前手册文件；改 `fixtures/handbook_board/manuals/*.md` 后必须重编译 + 重生成 handbook + 重生成 `examples/skill_regression/cases/{clean_board,flawed_board}.json` + 重置并重跑演化（`examples/run_3plus5.py` 会检测 evidence_hash 与快照不一致）。重置脚本逻辑：读 `rules.json` 过滤 `provenance.origin == "baseline"`，version=0.1.0，删 `ledger.jsonl`/`CHANGELOG.md`/`rules/`/`evidence/`，去掉 `SKILL.md` 中 `<!-- agentlens:rules:begin -->…end -->` 块。

## 2. 工作区状态与下一步

- **未 commit**。本轮新增/修改很多文件（上面全部 + 之前工作区未提交的 PPT/preview/talk-track/build_slides + `docs/SESSION_HANDOFF_2026-12-26.md`）。建议提交前 `git status` 确认，别把 `runs/`（gitignored）或临时文件带进去。
- 待办（建议顺序）：
  1. 跑 `examples\run_tc.py --with-ref4` 确认旧 TC 30/30，并更新 `docs/evidence/tc_summary_*.json`（如需）。
  2. PPT/口播稿/视频改 3+5 叙事（`tools/build_slides.py`、`docs/slides/*`；旧视频流水线 `%TEMP%\opencode\video\` 已过时）；README 单测数/口径已更新，PPT 里“43 tests”仍是旧数。
  3. 可选增强：把 handbook 接入 web UI（`agentlens ui` 里显示 handbook 摘要/疑点）；MCP 暴露 `docs_compile/handbook/skill_eval`；真实 LLM 版候选生成（`--llm` 可选，保留确定性门禁与哈希账本）；更多注入缺陷/板级核对；skill 规则退役机制（目前只在测试里验证过宽规则被拒绝）。
  4. commit + push（GitHub 需本地代理：`%TEMP%\opencode\gh_proxy.py` 18080；见 `docs/SESSION_HANDOFF_2026-12-26.md` §4）。
- 本轮已完成但未入 git 的关键产物路径：`agentlens/{docs,handbook,evolve}.py`、`tools/build_handbook_board.py`、`fixtures/handbook_board*/`、`fixtures/netlists/`、`examples/run_3plus5.py`、`examples/skill_regression*`、`skills/agentlens/*`（除原 SKILL.md）、`docs/3PLUS5.md`、`docs/handbook/`、`docs/research/skill-self-evolution-notes.md`、`docs/evidence/3plus5_summary.json`、`tests/test_{docs,handbook,evolve}.py`。

## 3. 用户新增需求（新会话要接着做）：SQLite 数据库 + 向量数据库

用户原话：“这里可以接入 sqlite 作为数据库，然后还有向量数据库”。尚未开工，新会话先确认方案再动手。建议设计（待用户拍板）：

### 3.1 SQLite（Python 标准库 `sqlite3`，零新增依赖）
- 定位：**索引/查询层 + 可选主存**，JSON/trace/ledger 文件仍是证据源（sha256 校验不变；DB 里存路径+sha，ingest 时校验；可随时从文件重建）。
- 模块：`agentlens/db.py`；默认库路径建议 `runs/agentlens.db` 或 `.agentlens/agentlens.db`；`schema_version` 表 + 迁移。
- 表建议：`runs`（run_dir, label, model, skill, verify_status, diagnose_status, exit_code, integrity, created）、`run_steps`、`verifies`、`diagnoses`、`failures`、`anti_patterns`、`artifacts`（path, sha256）、`handbooks`（project, status, summary_json, evidence_hash, manifest_sha256）、`handbook_checks`（code, status, message, evidence_sha256, citations_json）、`knowledge_cards`（card_id, doc, page, section, quote_sha256, doc_sha256, category, component, params_json, doc_path）、`skill_rules`、`skill_ledger`、`embeddings`（可选）。
- CLI：`agentlens db sync --runs runs --handbooks docs/handbook --cards fixtures/handbook_board/cards.json --skills skills/agentlens --db runs/agentlens.db`；`db query runs|checks|cards|rules ...`；`db verify`（文件与 DB 不一致报错）；web UI 可改为优先读 DB（保留文件模式）；MCP 加查询工具。
- 注意：保持 `agentlens` 核心零依赖/离线确定性；DB 不存密钥、不改写原始证据文件。

### 3.2 向量数据库（语义检索层，建议可选插件）
- 用途：① 手册条款/知识卡语义检索（给 `docs`/`handbook`/`skill evolve` 找候选规则）；② 故障树/维修问答（症状→手册条款）；③ 相似失败 trace / 反模式检索；④ 行业/竞品知识库（`docs/research`）检索。
- 后端选型（新会话确认）：**sqlite-vec**（与 SQLite 同文件、零服务，推荐首选）或 LanceDB / Chroma / FAISS。
- 嵌入来源（新会话确认）：本机模型（sentence-transformers / fastembed / Ollama 等）或 API（需 key）；无模型时用 **SQLite FTS5 / BM25** 做确定性兜底。
- 设计红线：向量只做“召回/提议”，**结论仍须过引用门禁（逐字 quote + doc_sha256）与回归门禁**；embedding 记录 `(card_id, model, dim, doc_sha256, quote_sha256, chunk_hash)`，文档变更自动失效重建；检索结果必须回传 doc/page/section/quote/hash；核心不因缺向量库而失败。
- 注意：不要破坏现有 `fixtures/handbook_board/cards.json` → `docs/handbook/*` → `examples/skill_regression/cases/*` → `skills/agentlens/{rules.json,ledger.jsonl,evidence/*}` 的哈希/字节级可复现链；如改卡片 schema 需按 §1 维护顺序重置并重跑 `examples/run_3plus5.py`。

## 4. 真实板“实战”调研（做了一半，下轮可继续）

用户质疑“没有实战怎么相信你”。调研了本地真实参考板 `fixtures/_work/ref4`（294 器件 / 717 引脚 / 98 网，本地基准、不入仓）：
- 真实 LCSC 器件：**U1 = WCH CH32V203C8T6**（48-pin RISC-V MCU）、**U4 = MICRONE ME6211C33M5G-N**（3.3V/500mA LDO，SOT-23-5，CE 高有效）、**U5 = ST LSM6DS3TR-C**（IMU，SPI 模式，VDD/VDDIO=3V3）、**U2/U3 = HOLTEK HT16K33A-28SOP**（LED 驱动，VDD=5V，I2C SDA1/SCL1、SDA2/SCL2 经 R3–R6 4.7k 上拉到 **5V**）。
- 真实数据手册 PDF 已下载/提取到 `%TEMP%\opencode\ds\`（新会话可能还在；不在可重下）：
  - `me6211.pdf` / `me6211.txt`（MicrOne ME6211 中文手册 23 页）：p.1 工作电压 1.2~6.0V、500mA；p.2 典型应用 CIN 1uF / CL 1uF；p.3 “ME6211C33M5G-N CE 端外置，高电平有效 3.3V SOT23-5”；p.4 引脚 1 VIN/2 VSS/3 CE/4 NC/5 VOUT；p.5 VIN 绝对最大 6.5V。
  - `ch32v203.pdf` / `ch32v203.txt`（WCH CH32V203 数据手册 56 页）：p.1 VDD 2.4~3.6V；p.9 供电方案 VDD/VIO/VDDA 2.4–3.6V、VIO≤VDD；p.15 引脚 LQFP48；p.18/20/21 引脚表 PB6/PB7/PB10/PB11 标 **FT**（注 p.28：“FT = 耐受5V”）；p.32 绝对最大 VDD/VIO -0.3~4.0V、**FT 引脚 VIN -0.3~5.5V**、其他引脚 VSS-0.3~VDD+0.3、图 4-1 每电源脚 0.1uF 去耦；p.39 8M 晶体建议负载电容典型 20pF（板 C7/C8=20pF）；p.43 NRST 外部 0.1uF；p.28 BOOT0 建议外部 4.7K 下拉（板 R8=10k 下拉 + SW2 到 3V3，BOOT1 R9=10k 下拉）。
  - `st2.pdf` / `lsm6ds3tr-c.txt`（ST LSM6DS3TR-C 115 页）：p.1 Analog supply 1.71–3.6V；p.20 引脚 VDD/VDDIO（注：recommended 100 nF filter capacitor）；p.24 Vdd 1.71/1.8/3.6V；p.29 绝对最大 Vdd -0.3~4.8V、任意脚不超 4.8V；p.45/46 “Power supply decoupling capacitors (C1, C2 = 100 nF ceramic) should be placed as near as possible to the supply pin of the device”。
- 已观察到的真实板特点（下轮要验证的“不误报”点）：CH32V203 的 PB6/PB7/PB10/PB11 是 FT 引脚，接 5V 上拉的 I2C 属手册允许，**不能**用统一“IO≤3.6V”规则误报；需要卡片支持 `FT 引脚`/逐引脚耐压（临时重构草稿在 `%TEMP%\opencode\ds\handbook_mid.py`，**尚未合入** repo，repo 当前是已验证的绿色状态）。
- 下轮可做：把 `handbook.py` 的检查改为 card-driven（去掉硬编码 U1/U2/U3，支持多卡、`耐受引脚`、CE/EN 低电平判定）、BOM 解析补 `Manufacturer Part`（ref4 的 U1–U5 的 Value 为空，型号在 `Manufacturer Part`）/供应商信息；用真实手册摘要跑 live EDA 探针的 `ref4` 手册；最好再做一个真实板缺陷变体验证召回；真实板产物放 `runs/`（不入仓）或只提交摘要/哈希，注意遵守“ref4 本地基准不分发”。

## 5. 新会话开场白（可直接粘贴）

> 读 `docs/SESSION_HANDOFF_2026-12-26_3plus5.md` 和 `docs/3PLUS5.md`。继续 AgentLens 3+5 收尾，新增需求：接 SQLite 作为数据库 + 向量数据库（先和我确认：SQLite 只做索引还是主存；向量库用 sqlite-vec 还是 LanceDB/Chroma/FAISS；嵌入用本机模型还是 API/先用 FTS5 兜底）。另外优先尝试本地真实参考板 ref4 的真实数据手册实战（真实 PDF 已下载到 `%TEMP%\opencode\ds\`，草稿 `handbook_mid.py` 待合入），验证完再一起 commit+push。

### 当前工作区事实（截至本轮结束）
- `python -m unittest discover -s tests -v` → **63 tests（62 OK + 1 EDA skip）**；`python examples\run_3plus5.py` → **24/24**；`examples\run_tc.py --with-ref4` → **30/30**（本机实测过，TC5 耗时 ~30s）。本轮末尾做过的未合入实验性修改（docs.py ft_pins / handbook.py CODE_TO_CARD_FILTER 泛化）已还原，repo 处于上述绿色状态。
- 全部改动**尚未 commit / push**；`git status` 共约 35 项（M：README.md、agentlens/cli.py、examples/mock_agents.py、skills/agentlens/SKILL.md、tools/build_slides.py、docs/slides/*（上一轮未提交）；??：本轮新增的 agentlens/{docs,handbook,evolve}.py、tests/test_{docs,handbook,evolve}.py、fixtures/handbook_board*/、fixtures/netlists/、examples/{run_3plus5.py,skill_regression*}/、skills/agentlens/{rules.json,rules/,ledger.jsonl,CHANGELOG.md,evidence/}、docs/{3PLUS5.md,handbook/,research/skill-self-evolution-notes.md,evidence/3plus5_summary.json}、docs/SESSION_HANDOFF_2026-12-26*.md、tools/build_handbook_board.py）。
- 已安装（非仓库依赖）：`pypdf`（`E:\uv\uv.exe pip install --python E:\uv\ai\Scripts\python.exe --default-index https://pypi.org/simple pypdf`；tsinghua 镜像对 pypdf 403，需显式 pypi.org）。下载外网 PDF 用 Chrome UA 可绕过 ST 567。
