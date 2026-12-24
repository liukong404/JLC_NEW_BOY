# ADR 0001：选题 —— NetDrift（AI 出图网表漂移回归）

- 状态：**已被 ADR 0002 取代（superseded）**（2026-12-25）；NetDrift 保留为 AgentLens 的 verifier 模块（netlist drift）。见 [0002-agentlens.md](./0002-agentlens.md)
- 赛道：**工具生态**（CLI / CI 工具；确定性，不强制接 LLM；后续可加 Skill/LLM 解释）
- 项目：**NetDrift** —— AI 出图网表漂移回归：让 AI 画的板可复核
- 仓库：<https://github.com/liukong404/JLC_NEW_BOY>
- 相关：[选题评估与打分](../research/topic-evaluation-2026-12-25.md) · [官方教程归档](../references/2026-12-25-lceda-cli-ai-pcb-tutorial.md)

---

## 1. 背景与问题

官方教程《用 AI 调用嘉立创EDA专业版 CLI 设计 PCB》在「已知问题」第一条写明：

> **AI 生成的原理图需要人工检查。** 请人工核对网表是否正确；**每次生成的网表和 BOM 可能不一样**。

这是「AI 驱动硬件开发」从 demo 走向可交付的头号瓶颈：同一提示词多次生成、换模型、换 Agent、多人改版，**网表会漂**；人只能逐脚核对，成本高且容易漏。现有工具里：

- 版本 diff（`eda-diff-mcp`、`eprj3-lens`、`boarddiff`、`HardwareCI`）做的是**同一工程改版前后**的成对对比；
- 生成型 Agent（`boardpilot`、`EDA-Pilot`、`WishProof`）内部有快照/重复运行审计，但**绑定自己的生成器**，且停在 DRC/通过率层面；
- 断言/验收工具（`assertboard`、`boardproof`）需要人写意图/断言，是「对不对」的问题；
- `pincontract`、`first-light` 做的是**图↔固件引脚宏**的漂移。

**缺一个独立的、生成器无关的、网表级的「多 run 漂移审计」工具。** NetDrift 就做这一件事。

## 2. 候选对比：重复性 / 胜算（2026-12-25 复核）

> 458 个已验证作品 + 881 份 README 缓存；官方分见 `docs/research/topic-evaluation-2026-12-25.md` §7。

| 候选 | 赛道 | 官方分 | 直接相邻作品 | 重复性 | 我们能否做得更好 | 结论 |
|---|---|---:|---|---|---|---|
| **NetDrift** | CLI/插件 | **82** | `boardpilot`(12★ 重复运行审计，绑定自家 spec)、`eda-diff-mcp`(30★ 版本 diff)、`eprj3-lens`(6★)、`boarddiff`、`HardwareCI`、`pincontract`(图↔固件)、`first-light`(改版引脚 DRIFT) | **中** | **能**：独立工具、任意 `.eprj3` 集合、N-way 网表级、重命名/位号重排归一化、稳定性统计、golden 基线分类、证据哈希、CI 退出码；可审计 `boardpilot`/官方教程的输出，与 diff 工具互补而非重叠 | **选中** |
| IntentAlign（需求↔网表对齐） | Agent | 83 | `assertboard`(140+ 断言/1639 tests)、`boardproof`(17★)、`beyond-drc`、`SchGuard-AI` 等 223 审查类 | **高** | 难：assertboard 已把「意图→断言→证据」做透；LLM 抽取意图不稳定，且无 API key 多云实测难 | 放弃 |
| LcedaBench（多模型/多 Agent 评测） | CLI/插件 | 79 | `boardpilot` 模型矩阵(GLM-4-Flash)、`EasyEDA-SimDiff`(65 题多模型)、`wcywhat` 多模型 | 中 | 中：需要多厂商 API key/预算；偏 meta，不是硬核工具 | 备选 |
| JLCGate（AI 出图→可下单交付门） | CLI/插件 | 77 | 95 个 DFM + `FabGate`/`FabLoop`/`FabGuard`/`jlc-fab-verify` 等 | **高** | 难：同质化最重，必须做明显增量才有机会 | 放弃 |
| FlexGuard（FPC 弯折/补强/覆盖膜） | CLI/插件 | 63 | 17 条顺带提及，**无专做**；`qiao-1f/easyeda-pcb-layout`、`rtd-Ds/mecheda-sync` 明确不支持 FPC | **低** | 能（先发），但需求偏窄；FPC 弯折/覆盖膜在格式里无原生语义，要自造配置；官方「AI 含量」弱 | 备选（垂直） |
| MotorGuard（FOC/BLDC 功率级） | CLI/插件 | 60 | 21 条顺带提及，**无专做**；通用电源审查部分覆盖 | 低 | 能（垂直深）；需器件参数卡与真实 `.eprj3` 电机板；官方「AI 含量」弱 | 备选（垂直） |
| PanelSmith（拼板方案 + PANELIZE） | CLI/插件 | 61 | 34 条顺带提及，**无专做** | 低 | 能；完成度高，但偏「计算器」，深度有限 | 备选 |
| BringupPlan（上电测试计划） | Agent | 75 | `ProbePilot`(3★)、`lceda-bringup`、`BoardBringup`、`first-light`、`board-debug-agent`(8★) | 中 | 中：预期值依赖手册/器件值，主观性较强 | 备选 |
| FmeaAgent（DFMEA/风险清单） | Agent | 68 | FMEA/失效模式仅 2 条且非核心 | 很低 | 难证明「做得对」：FMEA 主观，验证弱 | 放弃 |
| ReproAgent（确定性出图） | Agent | 71 | 81 个许愿式 + 157 个 DSL/语义图 + `EDA-Pilot`(10★) | 高 | 难：正面红海 | 放弃 |

**选 NetDrift 的核心理由**：
1. 官方教程白纸黑字承认的痛点，叙事直接、立项审核友好；
2. 相邻工具都存在，但**没有一个是「独立/生成器无关/多 run/网表级」**；我们的切口足够窄、足够深；
3. 不需要 API key、不依赖 LLM 输出稳定性，**真实数据 + 确定性算法**，红线风险最低；
4. 可复用已有资产：`hw-easyeda-lab` 的源解析/解剖经验（官方 `sch_Net.*` 恒空、`activateDocument` 竞态等踩坑记录）、`easyeda-api` skill、`lceda-pro 4.1.140` 实测环境；
5. 真实物料现成：官方参考工程 `easyeda/using-easyeda-cli-to-design-pcb-with-ai` 的 `board/rev3-4layer/`（294 器件、4 层、7.6MB `.esch2`、5MB `.epcb2`）可做压力/真实用例（**不随本仓分发**，见 §8）。

## 3. 决策

**采用 NetDrift：AI 出图网表漂移回归（工具生态 / CLI/插件方向）。**

一句话：输入任意 N 份 `.eprj3`（同提示词多 run、多模型、多人改版、改版前后），输出**网表级漂移审计**——哪些 (器件, 引脚) 的网络不稳定、与 golden 基线差在哪、证据是什么；CI 退出码可直接卡门禁。

## 4. 与相邻工具的边界（写进 README，避免「雷同」质疑）

| 工具 | 它做什么 | 与 NetDrift 的边界 |
|---|---|---|
| `eda-diff-mcp`(30★) / `eprj3-lens`(6★) / `boarddiff` / `HardwareCI` | 两版工程的结构化 diff / 高风险审查 / CI | 成对对比；NetDrift 做 **N 份** 的漂移矩阵 + 稳定性统计 + 基线分类，并做重命名/位号重排归一化 |
| `boardpilot`(12★) 重复运行审计 | 自家 spec 驱动 Agent 的重复运行通过率/DRC 波动 | 绑定自家生成器；NetDrift 独立、可审计任意工程（包括 boardpilot 的输出），深入到 pin/net 级 |
| `assertboard` / `boardproof` / `beyond-drc` | 意图/断言/证据验收「对不对」 | NetDrift 不判断电气正确性；它回答「稳不稳、漂没漂、与基线差在哪」，与断言工具互补 |
| `pincontract` / `first-light` | 原理图 ↔ 固件引脚宏漂移 / 改版引脚 DRIFT | 对象是固件宏；NetDrift 对象是 `.eprj3` ↔ `.eprj3` 的网表 |
| `EDA-Pilot`(10★) 快照对比 | 自家 Agent 写入后快照复盘 | 绑定自家流程；NetDrift 是独立 CLI，可接任意来源 |

## 5. 范围（MVP 与 非目标）

**MVP**
1. `extract`：从 `.eprj3` 目录重建规范网表（`component/pin → net`），输出 canonical JSON + 哈希；**不依赖**官方 `sch_Net.*` API（恒空，直接解析 `.esch2` 源并按需几何重建）。
2. `compare`：两份工程（或 `--golden` 基线 + candidate）对比：归一化网络名/位号，按 (refdes, pin) 对齐，分类 `missing / extra / changed / renamed`，定位到源图元。
3. `drift`：N 份工程 → 每个 (refdes, pin) 的 net 分布 → 不稳定项排序（支持率、net 集合）；输出 drift matrix、一致项/不稳定项、建议复核清单。
4. `report`：JSON + Markdown + 自包含 HTML；每条结论带证据（源文件哈希、图元 id/行号）；确定性排序。
5. CLI 退出码：`0` 无漂移、`1` 有漂移/偏离（可作 CI gate）、`2` 输入错误/数据不完整；绝不静默通过。
6. 测试：≥5 个可运行案例（见 §6）；`lceda-pro format validate` 校验夹具/输入，`lceda-pro open` 回读验证关键夹具。

**非目标（v1 明确不做）**
- 不判断电路功能/电气正确性（不替代 ERC/DRC/仿真/assertboard/boardproof）；
- 不生成、不修改工程（只读审计）；
- 不做物理铜皮 LVS（以原理图网表为准；`PAD_NET` 仅作交叉核对的可选增强）；
- 不处理 `.epro2` 旧工程 / 在线工程 / 加密工程；
- 核心不依赖 LLM；LLM 解释/修复建议只作为后续可选 Skill，不进入验收主链。

## 6. 目标验收与测试案例（详见 `docs/ACCEPTANCE.md`）

- **TC1 恒等**：同一工程复制成两份 → drift=0、exit 0、0 不稳定项（防误报）。
- **TC2 等价重命名**：网络重命名 + 位号重排（等价变换）→ drift=0、exit 0（归一化生效）。
- **TC3 注入漂移**：在 run B 换掉一条 LED 行网络 / 删一个上拉 / 改一个引脚网络 → drift 检出并定位到 (refdes, pin, net)，exit 1；HTML 高亮。
- **TC4 基线回归**：对照 golden 基线 → `missing / extra / changed` 分类正确。
- **TC5 异常输入**：缺 `.esch2` / 损坏源 / 空工程 → exit 2 + 明确原因（不静默通过）。
- **TC6 真实大板（本地基准，不分发上游文件）**：官方参考板 `rev3-4layer`（294 器件）解析/漂移性能与结果可复核。
- 指标目标：294 器件板解析 ≤ 10s；同输入报告字节级确定；TC1/TC2 零误报；TC3/TC4 定位准确。

## 7. 深度与壁垒（为什么能做得比现有更好）

1. **网表重建**：官方 `sch_Net.*` 恒空（`hw-easyeda-lab` 已记录），从 `.esch2` 源 + netport/导线几何重建是脏活；我们已有踩坑与解析资产。
2. **归一化对齐**：网络重命名、位号重排、多页合并、NC/电源符号、大小写等差异会造成 diff 假阳性；做「等价归一化 + 按 pin-net 签名匹配位号」是把漂移审计做准的核心。
3. **N-way 稳定性统计**：不只 pairwise diff；输出每个 pin 的 net 支持率、不稳定排行、一致/分歧划分，直接给人工复核「只看不稳定的那几条」。
4. **基线分类**：与 golden 对照，区分 missing/extra/changed；对 AI 出图的常见错型（换线、漏上拉、错脚）给出可操作定位。
5. **证据与确定性**：canonical JSON + 文件哈希 + 源图元 id/行号；确定性排序/字节级可复现；CI gate 退出码。
6. **真实规模验证**：官方 294 器件 4 层板（`board/rev3-4layer`）作为真实压力用例，性能与正确性可复核。

## 8. 风险与 M0 kill criteria

| 风险 | 应对 | M0（1~2 天）验证 |
|---|---|---|
| `.esch2` 源格式解析复杂（多页、netport 几何、组件/引脚坐标） | 先用 `format validate` 保证合法；解析失败时给出明确错误；参考 `hw-easyeda-lab` 已有解剖脚本 | 能否从官方参考板 `.esch2` 抽出 (refdes,pin,net) 网表；数量与图形证据是否合理 |
| 等价归一化误判（rename/refdes） | 先用 TC2 做回归；对不确定项标 `unverified` 不自动下结论 | TC2 在同一真实板上做重命名/位号重排是否 0 漂移 |
| 上游参考工程许可不明（仓库无 LICENSE 文件） | **不把官方参考板打进本仓**；仅本地基准，脚本按需下载/用户自备；夹具用自建小工程 | 确认仓库内只提交自建 fixture 与下载脚本 |
| `lceda-pro` CLI 在 headless/多 session 下与用户 GUI 冲突 | 避开用户会话；只开独立 session，测试后 `session close`；只读审计不写工程 | `format validate` 对真实 `.eprj3` 通过；`open` 能回读自建夹具 |
| 被质疑与 diff/boardpilot 雷同 | README 边界表 + 演示聚焦「N run 稳定性/归一化/基线」；对照实验：diff 工具做不到的 TC2/TC3 | 用同一输入证明 pairwise diff 无法给出 N-run 稳定性结论 |

**M0 kill/降级条件**：若 `.esch2` 网表在合理时间内无法可靠重建（或等价归一化做不到可接受误报），则降级为「PCB PAD_NET 级漂移」或改用 `format validate` + CLI 导出的官方网表路径；再不行才换题（备选 FlexGuard）。

## 9. 里程碑（7 周，2026-12-25 起）

- **M0（12-25 ~ 12-27）**：环境/格式/真实板验证；ADR + README + 首发 commit + 推 GitHub；`docs/research/lceda-cli-notes.md`。
- **M1（W1~W2）**：extract + canonical JSON；compare 归一化；CLI 骨架；最小 fixtures（自建）。
- **M2（W3）**：drift 矩阵 + 稳定性统计；JSON/MD/HTML 报告；退出码。
- **M3（W4）**：golden 基线分类；TC1~TC5 + 注入脚本；CI。
- **M4（W5~W6）**：真实板基准 + 性能；可选 SVG/PCB 定位高亮；演示视频脚本与录制；README/验收表填实测。
- **M5（W7）**：缓冲、复盘、边界声明、最终提交自查。

## 10. 红线自查（6 条）

| 红线 | 自查 |
|---|---|
| 换皮 / 只加按钮 | 否：新的独立问题（N-run 网表漂移/稳定性），不是已有工具改 UI |
| 没真实场景 | 官方教程明文痛点；用户=用 AI 出图/多模型/多人改版的硬件工程师 |
| 简单复刻 | 否：与 diff/boardpilot/assertboard 的边界见 §4；核心是归一化 + N-way 统计 + 基线分类 |
| 未实质接 EDA / 假结果 | 实质：`.eprj3` 源解析 + `lceda-pro format validate`/`open` 回读 + 真实 294 器件板与可复核 fixtures；无预设输出 |
| 赛前成品改名 | 否：本仓本次新立项，历史无成品 |
| 与已有作品高度雷同 | 否：458 分析见 §2/§4；直接相邻均有明确边界与差异 |

## 11. 证据与数据来源

- 竞品：`docs/research/contest-radar/contest-repos.json`（458 verified，2026-12-24 22:05 +0800）；`docs/research/contest-radar/cache/readmes/`（881 份，gitignore）。
- 评估：`docs/research/topic-evaluation-2026-12-25.md` §7/§8；`docs/research/topic-scores-2026-12-25.json`。
- 官方教程：`docs/references/2026-12-25-lceda-cli-ai-pcb-tutorial.md`（原文 §07 已知问题）。
- 格式与实测：`lceda-pro 4.1.140` `doc format`/`format validate --help`（2026-12-25）；`hw-easyeda-lab` 踩坑记录（`sch_Net.*` 恒空、`activateDocument` 竞态等）。
- 真实工程：`easyeda/using-easyeda-cli-to-design-pcb-with-ai` → `board/rev3-4layer/`（本地 M0 基准，未随本仓分发）。
