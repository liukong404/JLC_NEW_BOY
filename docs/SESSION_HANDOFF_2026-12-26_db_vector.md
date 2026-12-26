# AgentLens 交接（2026-12-26 第三轮：真实板实战 + SQLite + 语义检索）

> 承接 `docs/SESSION_HANDOFF_2026-12-26_3plus5.md`。本轮已完成并实测：**ref4 真实板手册实战 + handbook card-driven 泛化**、**SQLite 索引层**、**语义检索（FTS5 + 确定性向量 + 双门禁提案）**、文档/PPT 口径更新；所有改动已在本轮验证后 commit+push（若你看到工作区干净即已推送）。

## 0. 本轮完成

### A. 真实参考板 ref4 实战（真实厂商手册）
- 文档：`docs/REF4_REAL_BOARD.md`；脚本：`tools/build_ref4_handbook.py`（只含公开手册摘要引用 + 通用注入逻辑，不含 ref4 工程/网表；产物写 `runs/ref4/`，git-ignored）。
- 真实手册：WCH CH32V203 V3.0（U1）、MICRONE ME6211 V22（U4）、ST LSM6DS3TR-C Rev3（U5）→ 3 文档 / 12 卡；12/12 逐字引用校验；12/12 与 PDF 抽取文本（去空白）一致；`cards_sha256=525ac3ded8689e07e8d52abac2aa0947fa3fb3d461b5106d53f9983d10e0bcae`。
- 泛化（已合入 `agentlens/docs.py` + `handbook.py`，保护历史哈希链：fixture 卡片/BOM 字节不变）：
  - `docs.py` 新增可选字段 `耐受引脚` → `ft_pins`（未写字段时卡片不变）。
  - `handbook.py` 核对全部 card-driven（不硬编码 U1/U2/U3）：多卡/多电源域（U1+U5 去耦、I2C1+I2C2）、`FT_MAX`、逐脚耐压、CE 高有效低电平/悬空判定、BOM 额外字段 `Manufacturer Part/Manufacturer/Supplier Part/LCSC Part Name/Footprint`（仅非空入表）。
  - `CODE_TO_CARD_FILTER` 改为仅按 category（evolve 兼容）。
- 实测：原始板 **PASS：6 PASS / 0 FAIL / 1 INCONCLUSIVE（0 误报）**，`evidence_hash=84f58874da2a0a339a1f5d4e62c04d8bebda558d486c1cd860251e9fee2e8fdc`；注入 5 缺陷 **FAIL：5/5 命中**，`evidence_hash=2a278467eac89097de835bee56044849e9c2c4920df9f07e1ecdc11e946c24d6`。
  - 关键真实点：CH32V203 PB6/PB7/PB10/PB11 为 **FT（耐受 5V，上限 5.5V）**，I2C 上拉到 5V 合法 → 不得误报；ME6211 CE 高电平有效接 5V 合法；U5 VDD 3V3 ≤3.6V；NRST 外部 RC 未完全规定 → INCONCLUSIVE。
- 因为 card-driven 重写改变了 handbook 输出结构/证据字段，已按维护顺序重生成：`docs/handbook/{clean,flawed}` → `examples/skill_regression/cases/{clean_board,flawed_board}.json` → 重置技能到 v0.1.0 重跑 evolve 1/2/3 → `skills/agentlens`（v0.3.0 / 9 规则 / 3 ledger / 9/9 文件可逐字节复现）；`cards.json` 未变。
  - 新 handbook evidence_hash：clean `f5e5b076e646ae14cc6a80998de86e66e3ff30b71c81d7e5ff4f906ef715a013`，flawed `ba08b3c3a4ecaf182eac479943f77388897d6a35b1f414a69c39f133ac5013d7`。

### B. SQLite 索引层（`agentlens/db.py`，stdlib `sqlite3`）
- 文档：`docs/DATA_AND_RETRIEVAL.md`。定位：**可重建索引/查询层**；JSON/trace/ledger 仍是证据源（sha256 链不变）；不存时间戳、不存密钥、不写回证据文件。
- 表：`meta, artifacts, documents, knowledge_cards, handbooks, handbook_checks, skill_rules, skill_ledger, runs, run_steps, verifies, failures, anti_patterns, search_docs, search_fts(FTS5 trigram), embeddings`。
- CLI：`db sync`（默认仓库源或显式 `--runs/--handbooks/--cards/--skills`；`--embedder hashed|none`）、`db query`（白名单表/列过滤）、`db verify`（artifacts 文件 sha256 / 卡片 quote / 核对 evidence / ledger 链 / FTS 行集 / 向量内容哈希）、`db stats`、`db search`。
- Web：`ui --db`（或默认 `runs/agentlens.db`）新增 `/api/db/{summary,search,cards,checks,handbooks,rules,runs}`；无 DB 时 404 提示、文件模式不变。
- MCP：新增 `agentlens_db_query`、`agentlens_search`、`agentlens_propose_rule`（共 10 工具）。

### C. 语义检索（`agentlens/search.py`，离线确定性零依赖）
- 后端选择：**同 SQLite 文件**；词法 FTS5 `trigram`（短中文回退 LIKE + 字符 bigram）；向量为确定性 hashed n-gram（`agentlens-hash-ngram-v1`，256 维 float32 BLOB，Python 精确余弦），RRF 融合；`--embedder none` 纯 FTS5；嵌入可插拔（以后可换本机模型/API 或 sqlite-vec，无需改上层门禁）。
- 覆盖面：`card` / `handbook_check` / `skill_rule` / `run` / `failure` / `anti_pattern`（“网表漂移”→ NETLIST_DRIFT 多 run；“I2C 上拉电阻 5V”→ mcu-i2c-pullup）。
- 红线（fail-closed）：向量只召回/提议；命中回传 doc/page/section/quote/sha256，`verify_hit` 现场重跑逐字引用门禁；`search propose` 仅当 **引用门禁 + 回归门禁** 同时通过 → `ADOPT_CANDIDATE`；无对应卡片类别的代码（如 FORMAT_INVALID）→ `NO_CANDIDATE`（不拿语义相近无关卡片编造）；实际落盘仍走 `skill evolve --apply`。

### D. 文档/演示
- 新增：`docs/DATA_AND_RETRIEVAL.md`、`docs/REF4_REAL_BOARD.md`、本交接。
- 更新：`docs/3PLUS5.md`（泛化/ref4/DB/检索/新哈希/83 单测/31 验收）、`README.md`（5.7、命令、MCP 10 工具、测试数 83、结构、边界/参考）、`tools/build_slides.py` + 重新生成 `docs/slides/AgentLens-演示文稿.pptx`（补 3+5/SQLite/检索口径，数字 30/30、31/31、83 tests、10 MCP 工具）、`docs/slides/talk-track.md`。
  - 注：`docs/slides/preview/*.png` 里 slide10/13/14 是上一轮截的预览图，若需要与最新 PPT 完全一致可在有渲染环境时重截；不影响运行/测试。

## 1. 验证结果（本机实测）

```powershell
$py = 'E:\uv\ai\Scripts\python.exe'
& $py -m unittest discover -s tests -v      # 83 tests：82 OK + 1 EDA skip
& $py examples\run_3plus5.py                # 31/31（原 24 + DB 3 + SEARCH 4；写 docs\evidence\3plus5_summary.json）
& $py -m agentlens skill verify --skill skills\agentlens        # PASS（v0.3.0, 9 rules, 3 ledger）
& $py -m agentlens skill eval --skill skills\agentlens --regression examples\skill_regression.json  # 7/7, 0 FP
& $py tools\build_ref4_handbook.py          # 需本地 ref4；12/12 卡+PDF 12/12；clean 0 FAIL / flawed 5/5
& $py -m agentlens db sync --db runs\agentlens.db --runs runs --runs examples\skill_regression\runs --handbooks docs\handbook --cards fixtures\handbook_board\cards.json --skills skills\agentlens
& $py -m agentlens db verify --db runs\agentlens.db             # PASS
```

- 新增测试：`tests/test_db.py`（15：db sync/query/verify 篡改检测、embedder、hybrid/fts/vector 检索、短中文回退、引用门禁篡改、propose 双门禁/NO_CARD、超宽规则回归门禁拒绝、CLI、MCP 3 工具、Web /api/db/*）、`tests/test_handbook_general.py`（5：FT 5V I2C 放行/非 FT 5V 超压、5V pullup 在非 FT 引脚拒绝、CE 低电平/悬空、多卡去耦、BOM MPN 解析）。
- 旧流水线：`python examples\run_tc.py --only tc1,tc2,tc3,tc4` 未改相关核心（上一轮 26/26）；本轮未动 verify/diagnose/runner。`run_tc.py --with-ref4` 如需可再跑确认（TC5 约 30s）。
- 本机额外安装（非仓库依赖）：`python-pptx`、`xlsxwriter`、`lxml`（生成 PPT 用）；`pypdf` 上轮已装。

## 2. 维护注意点（改手册/卡片时）

1. 改 `fixtures/handbook_board/manuals/*.md` → 必须重跑：`docs compile` → `handbook` clean/flawed → `skill snapshot` 两个 handbook case → 重置 skill 到 v0.1.0 → `evolve` 1/2/3（`examples/run_3plus5.py` 会检查哈希/逐字节一致）。
2. 仅改代码不改变手册/卡片输出时，fixture cards/BOM 字节应保持不变（本轮用“仅在字段存在时写入”保护了这一点）。
3. 改 DB/检索 schema 或向量模型名时：同步 `verify_db` 校验逻辑、`--embedder` 说明和 `docs/DATA_AND_RETRIEVAL.md`；向量空间用 `model` 区分。
4. ref4 工程/网表在 `fixtures/_work/`（gitignored），真实板产物在 `runs/ref4/`（gitignored）；不要把 ref4 文件提交进仓。

## 3. 后续可选方向

- 真实嵌入：接入本机 sentence-transformers/fastembed/Ollama 或 API（换 `search.embed_text`/`EMBED_MODEL`，保留门禁不变）；或评估 `sqlite-vec` 后端（同一 `embeddings` 表）。
- `db sync` 增量同步 / schema 迁移框架；Web UI 增加卡片/检索视图（当前只加 API 端点）。
- 手册核对继续扩真实板：HT16K33（需真实手册）、SPI/晶振/BOOT0 等更多卡；ref4 缺陷变体扩展（非 FT 5V 上拉、VDD 过压等已可做）。
- 更新 `docs/slides/preview/*.png` 预览图（最新 PPT 已生成）；视频重录。
- 旧 TC1–TC5 全量 `run_tc.py --with-ref4` 回归（需 EDA）。
