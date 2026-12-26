# SQLite 索引层 + 语义检索层（零新增依赖、离线确定性）

> 对应需求：“接入 SQLite 作为数据库” + “接入向量数据库（手册条款/知识卡/失败 trace 语义检索）”。
> 实现：`agentlens/db.py`（stdlib `sqlite3`）、`agentlens/search.py`（FTS5 + 确定性向量 + 门禁）、CLI `db ...` / `search ...`、Web `/api/db/*`、MCP 3 个工具；测试 `tests/test_db.py`、`tests/test_handbook_general.py`；验收 `examples/run_3plus5.py`（含 DB/SEARCH 7 项，总计 **31/31**）。

## 1. 拍板的设计选择（未等确认，按“可逆、零依赖、fail-closed”先做）

| 问题 | 选择 | 理由 |
|---|---|---|
| SQLite 是索引层还是主存？ | **索引/查询层**（可随时从文件重建）；JSON / trace / ledger 仍是**证据源**并保留 sha256 链 | 不破坏现有可复现链路；DB 可丢可重建；`db verify` 校验文件与 DB 一致 |
| 向量库后端？ | **与 SQLite 同文件**：`embeddings` 表存 float32 BLOB，Python 精确余弦；`search_fts` 用 FTS5 `trigram` 做 BM25 式词法召回。**不引入 sqlite-vec/LanceDB/Chroma/FAISS** | 零新增依赖、离线、CI 可跑、无需服务；数据量小（当前 ~60 条，万级以内 Python 余弦足够）；未来可无痛替换为 sqlite-vec（表结构已把 `model/dim/chunk_hash/vector` 分开） |
| 嵌入来源？ | 默认 **确定性 hashed n-gram 向量**（`agentlens-hash-ngram-v1`, 256 维：英文词/词片 + CJK 单字/二元/三元 signed hashing + L2 归一化）+ **FTS5**；`--embedder none` 退化为纯 FTS5；嵌入函数可插拔（未来接本机模型或 API 只换 `embed_text`/`model`） | 无模型、无 API key、无网络也能用，且逐字节确定性；诚实声明：它不是神经网络语义，跨语言真正语义检索需要换真实嵌入模型（接口已留） |

**红线（fail-closed）**：
- 向量/FTS 只做**召回/提议**；每条命中仍回传 `doc_path / page / section / quote / quote_sha256 / doc_sha256`，`verify_hit` 现场重跑**逐字引用门禁**（quote 必须在去 blockquote 的 `narrative_text` 中逐字出现且哈希一致）；文档变更会自动失败（`doc_sha256` / `quote_sha256`）。
- `search propose` 必须同时通过**引用门禁**（`evolve.validate_citation`）与**回归门禁**（错题集 A/B：不丢覆盖、0 新误报、目标代码被覆盖）；否则 `REJECT_CITATION_GATE` / `REJECT_REGRESSION_GATE` / `NEEDS_REGRESSION_GATE`（缺技能或回归集一律 fail-closed）。
- 没有映射手册条款类别的失败代码（如 `FORMAT_INVALID`）直接 `NO_CANDIDATE`，**不拿语义相近但无关的卡片编造引用**。
- 真正落盘采纳仍走 `agentlens skill evolve --apply`（ledger 哈希链 + 产物 sha256），`search propose` 只给结论。

## 2. SQLite 表结构（`schema_version=1`, `format=agentlens-db-v1`）

| 表 | 内容 | 关键 sha/证据 |
|---|---|---|
| `meta` | schema_version / format / embedder / embed_model / embed_dim | — |
| `artifacts` | 所有被 ingest 的文件：path / kind / sha256 / bytes | `db verify` 逐个比对当前文件 sha256 |
| `documents` | 手册文档（id/type/component/model/path/sha256/cards_count） | 文档 sha256 |
| `knowledge_cards` | 知识卡（doc/page/section/heading/quote/quote_sha256/quote_verified/fact/rule/params/tags/pins/ft_pins/cards_sha256） | 卡片全部字段（含 100% 逐字校验标记） |
| `handbooks` | 每块板的 handbook 元数据：status/evidence_hash/summary/handbook_sha256/manifest_sha256/cards_sha256/netlist_sha256/bom_sha256 | — |
| `handbook_checks` | 每次核对：project/check_id/code/status/message/evidence_sha256/citations/evidence | `db verify` 复算 evidence_sha256 |
| `skill_rules` | 规则（code/when/citation/provenance/enabled/version） | 引用哈希 |
| `skill_ledger` | 演化账本（seq/decision/evidence_sha256/prev_hash/hash/entry_json） | `db verify` 复算哈希链 |
| `runs` | 录制 run 汇总（label/model/skill/verify/diagnose/first_bad_step/integrity/failures/anti_patterns/summary） | trace/diagnose/verify sha256 |
| `run_steps` | 每步 verify/exit/duration/failure_ids/claims | — |
| `verifies` | run 的 verify 结果（status/results_json/sha256） | — |
| `failures` | 失败项（NETLIST_DRIFT 等）+ changed_pins | — |
| `anti_patterns` | 过程反模式（CLAIM_WITHOUT_EVIDENCE 等）+ claims + missing_evidence | — |
| `search_docs` | 统一检索文档（card / handbook_check / skill_rule / run / failure / anti_pattern）：title/text + 引用元数据 | doc_sha256/quote_sha256 |
| `search_fts` | FTS5 虚拟表（`tokenize='trigram'`） | 与 `search_docs` 行集一致（verify 检查） |
| `embeddings` | item_id/model/dim/doc_sha256/quote_sha256/chunk_hash/content_sha256/vector | `db verify` 复算 content_sha256 + 向量可解包 |

**确定性**：不存墙钟时间戳；`db sync` 是“清空内容表→从源文件重建→重建 FTS/向量”的全量索引，同一组输入得到相同行内容（SQLite 文件二进制不承诺逐字节一致，但内容与哈希确定）。

## 3. 命令

```powershell
# 构建索引（不传来源参数时用仓库默认：runs/ docs/handbook/ cards.json skills/agentlens）
python -m agentlens db sync --db runs\agentlens.db `
  --runs runs --runs examples\skill_regression\runs `
  --handbooks docs\handbook --cards fixtures\handbook_board\cards.json --skills skills\agentlens
# 需要额外真实板验证产物时：--handbooks runs\ref4 --cards runs\ref4\cards.json（runs/ 不入仓）

python -m agentlens db query --db runs\agentlens.db --table handbook_checks --where status=FAIL
python -m agentlens db query --db runs\agentlens.db --table knowledge_cards --where component=U1 --json
python -m agentlens db verify --db runs\agentlens.db      # 文件/哈希/账本/FTS/向量 一致性
python -m agentlens db stats  --db runs\agentlens.db

# 检索（hybrid = FTS5 trigram + 向量 RRF；每条 manual 命中带 citation_gate 现场复核）
python -m agentlens db search --db runs\agentlens.db --q "I2C 上拉电阻 5V" --kind card --top-k 5
python -m agentlens search query --db runs\agentlens.db --q "网表漂移" --kind failure
python -m agentlens db search --db runs\agentlens.db --q "I2C 上拉电阻" --mode fts      # 仅 FTS5
python -m agentlens db search --db runs\agentlens.db --q "I2C 上拉电阻" --mode vector   # 仅向量

# 召回 → 提议 → 双门禁（引用 + 回归），只给结论不落盘
python -m agentlens search propose --db runs\agentlens.db --code MCU_IO_OVER_VOLTAGE `
  --q "IO 电压 过压 5V" --cards fixtures\handbook_board\cards.json `
  --skill skills\agentlens --regression examples\skill_regression.json
python -m agentlens search propose --db runs\agentlens.db --code FORMAT_INVALID --cards fixtures\handbook_board\cards.json   # NO_CANDIDATE
```

- Web UI：`python -m agentlens ui --runs runs --db runs\agentlens.db`，新增只读端点
  `/api/db/summary`、`/api/db/search?q=&kind=&mode=&top_k=`、`/api/db/cards`、`/api/db/checks`、`/api/db/handbooks`、`/api/db/rules`、`/api/db/runs`（无 DB 时返回 404 提示，文件模式不变）。
- MCP：`agentlens_db_query`（白名单表/列过滤）、`agentlens_search`（hybrid/fts/vector，带 citation_gate）、`agentlens_propose_rule`（引用+回归双门禁提案）；默认库 `runs/agentlens.db` 或 `--db`/参数/`AGENTLENS_DB`。

## 4. 检索实现细节

- 语料：`card`（14）、`handbook_check`（14，含 PASS/FAIL/INCONCLUSIVE 与引用）、`skill_rule`（9，含手动/技能条款引用）、`run`/`failure`/`anti_pattern`（失败 trace 语义召回，如“网表漂移”命中 `NETLIST_DRIFT` 多处）。
- 词法：FTS5 `trigram`（≥3 字符/词，按 bm25 排序）；对 2 字中文等 trigram 无法分词的情况回退 **LIKE + 字符 bigram 重叠**（所以“上拉”也能召回 `mcu-i2c-pullup`）。
- 向量：`agentlens-hash-ngram-v1` 256 维，特征=英文词（含 `_`/`.`/`-` 拆分）+ 英文 trigram + CJK 单字/2-gram/3-gram，signed hashing 入桶，L2 归一化；查询向量与库内 float32 向量精确点积=余弦；`chunk_hash/content_sha256 = sha256(title+"\n"+text)` 用于失效检测（文本变则 verify 报错，`db sync` 重建）。
- 融合：RRF（k=60）合并词法名次与向量名次，返回 `score/lexical_rank/vector_score/vector_rank` 便于复核；`mode=fts|vector` 可单用。
- 引用门禁（`verify_hit`）：manual → 文件存在 + `doc_sha256` 匹配 + `quote_sha256` 匹配 + quote 在 `narrative_text` 逐字出现；skill → 逐字出现在技能文档；`failure/anti_pattern/run` → `applicable=false, ok=null`（明确标注没有手册引用）。
- 开放扩展：`search.EMBED_MODEL / embed_text / EMBED_DIM` 可替换为真实本机模型或 API 嵌入（需要新 `model` 名以区分向量空间）；`sqlite-vec` 可在同一 `embeddings` 表上追加虚拟表，无需改上层检索/门禁。

## 5. 实测与验证

- `python -m unittest discover -s tests -v`：**83 tests（82 OK + 1 EDA skip）**（新增 `test_db.py` 15 项、`test_handbook_general.py` 5 项）。
- `python examples\run_3plus5.py`：**31/31**（新增 DB 3 项 + SEARCH 4 项；写 `docs/evidence/3plus5_summary.json`）。
- 实测检索：
  - `"I2C 上拉电阻 5V"`（kind=card）→ 第 1 名 `mcu-i2c-pullup`（lex=1, vec=0.4906, citation_gate=ok, 引 `fixtures/handbook_board/manuals/mcu_datasheet.md:p.3 §7.2`）；
  - `"网表漂移"`（kind=failure）→ 第 1 名 `NETLIST_DRIFT @ format_invalid`，`citation_gate.applicable=false`；
  - `search propose --code MCU_IO_OVER_VOLTAGE`（基线 v0.1.0 skill）→ 召回 `card:mcu-io-voltage` → 引用门禁 ok + 回归门禁 ok（tc2-naive 无误报、覆盖提升）→ `ADOPT_CANDIDATE`；
  - `--code FORMAT_INVALID` → `NO_CANDIDATE`（NO_CARD，拒绝编造引用）；
  - 篡改卡片 quote / 超宽 `when` → 分别被引用门禁 / 回归门禁拒绝（见单测）。
- `db verify`：覆盖 artifacts 文件 sha、卡片 quote 哈希、handbook check evidence 哈希、skill ledger 哈希链、FTS 行集、embeddings 内容哈希与向量可解包；篡改 DB/文件后返回 FAIL。

## 6. 边界（诚实声明）

- DB 是索引层：删除或损坏后可 `db sync` 重建；不保存密钥、不改写原始证据文件。
- 默认向量是**确定性词法/字符 n-gram 嵌入**（离线零依赖），不是神经网络语义模型；同义改写跨语言检索能力有限，接真实本机嵌入/API 是下一步（接口与表结构已就绪，`--embedder none` 会回退纯 FTS5）。
- `db sync` 默认全量重建内容表；增量同步/迁移（schema v2）留作后续。
- ref4 真实板验证仅作为真实数据在本机运行，产物在 `runs/ref4/`（不入仓）；详见 `docs/REF4_REAL_BOARD.md`。
