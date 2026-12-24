# ADR 0002：选题调整 —— AgentLens（AI 硬件设计可观测性与迭代闭环）

- 状态：**已接受**（2026-12-25）
- 取代：ADR 0001（NetDrift → 降为 verifier 模块）
- 赛道：**工具生态（CLI / 插件）**；确定性内核，不依赖 LLM/API key；可加 Agent Skill（LLM 诊断解释/优化建议）
- 项目：**AgentLens** —— AI 画板的“黑匣子 + 裁判 + 归因 + 迭代教练”
- 仓库：<https://github.com/liukong404/JLC_NEW_BOY>
- 完整方案：[docs/research/agentlens-direction.md](../research/agentlens-direction.md)

---

## 1. 背景：为什么改题

用户指出并确认：

> **模型可以观测非常重要 —— 只有观测才知道怎么继续优化、不断迭代。**
> **GPT-Astra/Gemini 越强，“生成”越不稀缺，稀缺的是验证、风格化、过程可信和教学闭环。**

综合前四批方向评估（`docs/research/topic-evaluation-2026-12-25.md`）：
- “生成/许愿式/一句话出板”已是红海（81 个），强模型本身越来越强，生成不再稀缺；
- 评测基准已被 `lceda-eda-bench`（固定题集 × 13 厂商 × 最终产物五层裁判 + 榜单）占据；
- `boardpilot`(12★) 的重复运行审计只绑定自家生成器；`circuit-tutor`/`breadmap`/`code2board` 已占小白讲图/面包板/固件→板；
- **可观测性**：458 个已验证作品中 `可观测/observability/遥测` 仅 9 条且无专做；**步骤级“观测→验证→归因→迭代”无人做**。

## 2. 决策

**将题目切换为 AgentLens：** 观测任意 Agent 用 `lceda-pro` 画板的全过程 → 确定性验证器判 PASS/FAIL → 失败/漂移归因到具体步骤与决策 → 输出“下一次怎么改”的迭代建议 + A/B 对比 + 回归。

**不是 Agent Harness**（不生成、不编排模型），而是它的**可观测性 / 验证层**；可独立作为工具生态 CLI 参赛，后续自然长成 Harness 模块。

**ORE→VERIFY→DIAGNOSE→ITERATE 闭环：**

| 环节 | 做什么 | 吸收此前方向 |
|---|---|---|
| **Observe 观测** | `trace.jsonl`：命令、`invoke` 代码哈希、模型/技能版本（用户填）、耗时、产物哈希；`.eprj3` 快照（文件哈希 + diff） | SessionDVR |
| **Verify 验证** | `format validate`（lenient/strict）、网表重建（`open+invoke`）、netlist diff/drift vs 基线/golden、DRC/ERC（后续）、可选 BOM/风格一致性 → PASS/FAIL/INCONCLUSIVE/ERROR + 证据 | **NetDrift** 成为 verifier；EDA-Bench 的五层裁判思路借鉴但不做榜单 |
| **Diagnose 归因** | first-bad-step；过程反模式（未验证、变更无基线、跳过网表检查、同错重试、验证错误…）；失败分类 + 步骤归因 | AgentLint / SessionDVR |
| **Iterate 迭代** | 指标（first-pass yield、漂移、迭代次数、耗时、失败分类）+ A/B + 下一步建议 + 回归 | EDA-Bench 的“回归平台”思路；但对象是用户自己的 Agent/工程 |
| **可选** | 风格一致性 verifier（个人风格包）；教学视图（用同一条 trace 回放讲解） | StyleBoard / DesignDNA / CircuitTutor 类 |

## 3. 与相邻作品的边界

| 作品 | 它做什么 | AgentLens 的不同 |
|---|---|---|
| `LeoLin990405/lceda-eda-bench` | 固定题集 × 多厂商 × 最终产物五层裁判 + SHA-256 账本 + 榜单 | 是“考试+榜单”；AgentLens 是**你自己的 Agent/工程**的全程记录、步骤级归因、迭代建议与 A/B |
| `ztztzt6666/boardpilot`(12★) | 自家 spec 生成 Agent + 重复运行审计 + 证据 | 绑定自家生成器；AgentLens 生成器无关，可审计任意 Agent（含 boardpilot） |
| `NetDrift`（原 ADR 0001） | 多 run 网表漂移回归 | 成为 AgentLens 的一个 verifier |
| `Wangueli/circuit-tutor`、`chiyan712/breadmap`、`cfzwt1116/code2board` | 讲图/面包板/固件→板 | 教学/小白是 trace 的下游消费者，不是核心 |
| `shiro-yume-hoshi/pcb-artboard`、`cneuropa/art-pcb-eda-toolkit` | 图案→艺术板/制造层 | StyleBoard 类风格化只作为可选 verifier/模板 |

## 4. 范围（MVP）

**做**
1. `doctor`：lceda-pro 可用性自检。
2. `snapshot`：`.eprj3` 工程文件哈希快照 + diff。
3. `record --run <dir> --project <path> [--baseline-netlist f] -- <cmd...>`：包裹任意 Agent/命令，记录 trace（run_start/snapshot/process_exit/snapshot/verify）、stdout/stderr、`.eprj3` 快照、验证结果。
4. `verify`：format validate（默认 lenient；可 `--strict`）+ 网表重建（`lceda-pro open + invoke`）+ 基线网表 diff（重命名不变）+ 退出码。
5. `diagnose`：读 run 目录 → 反模式 + 失败归因 + 迭代建议；退出码 `0` 干净 / `1` 有问题 / `2` 输入或运行错误。
6. 测试：≥4 个可运行案例（见 §5）+ 单元测试；真实板 M0 记录（本地，不随仓分发上游参考板）。

**非目标（v1）**
- 不生成板、不编排模型、不做固定题集榜单；
- 不判断电路电气正确性（只跑确定性 verifier）；
- 不做完整 DRC 修复建议（先验证/归因；修复建议后续）；
- 核心不依赖 LLM（LLM 诊断解释为可选 Skill）。

## 5. 目标测试案例

- **TC1 好 run**：record 一个无改动/正常命令 → verify 全 PASS，0 反模式，exit 0。
- **TC2 坏 run / 静默改网表**：注入基线差异/跳过检查 → diagnose 报 `NETLIST_DRIFT` / `UNVERIFIED_CHANGE` 等，定位到 pin，exit 1。
- **TC3 A/B 迭代**：同 prompt 两策略（A：只修 DRC 引发网表漂移；B：先过网表 diff 再修）→ verify/diagnose 区分；给出“下一步”建议；重跑回归。
- **TC4 异常输入**：缺项目/坏 trace/坏 baseline netlist → exit 2 + 明确原因（不静默通过）。
- **TC5 真实记录（本地基准）**：官方 294 器件参考板 `open+invoke` 提取网表（M0 已实测 758 引脚/98 网络含 netflag；正式版排除 netflag 后重新计数）并生成 `trace.jsonl` + `verify.json`。

## 6. 风险与 M0

| 风险 | 应对 |
|---|---|
| trace 怎么拿到（如何包裹任意 Agent） | MVP 用 `record -- <cmd>` 包裹命令行 + 文件快照；对只改文件的 Agent 也有效（快照 diff）；后续可加 CLI 代理 hook |
| 变成“又一个日志工具” | 核心卖点 = **归因 + 迭代建议**；测试/演示必须展示“哪一步错、怎么改、改完有没有变好” |
| 真实板 `format validate` 严格失败（上游旧字段） | 默认 `--lenient`；`--strict` 可选；真实上游板记 warning，不阻断 |
| 多页原理图/多页网表合并 | MVP 支持多页命名网络按名合并；未命名网络按页隔离 |
| 无 LLM API key | 核心确定性诊断；LLM 仅可选 Skill；多模型实测留待用户提供 key |

**M0 已实测**：`lceda-pro 4.1.140` doctor 连接正常；`open + invoke` 可从官方 294 器件参考板取到 758 引脚/98 网络；`format validate --lenient` 对上游板 `ok:true`（7 条旧字段降为 warning）。见 `docs/research/lceda-cli-notes.md`。

## 7. 里程碑（7 周，2026-12-25 起）

- **M0（已完成大半）**：CLI 实测、trace schema、M1 骨架（本 commit）。
- **M1（W1–W2）**：netlist 提取 + canonical + diff/drift；`snapshot`/`verify` CLI；单元测试。
- **M2（W3）**：`record` + `diagnose`（反模式/归因）+ 报告。
- **M3（W4）**：`compare`（指标/A-B/回归）+ TC1–TC4 + CI。
- **M4（W5–W6）**：真实/半真实 run 演示 + 可选风格/教学视图 + 视频 + 验收表实测。
- **M5（W7）**：缓冲、边界声明、最终提交。

## 8. 红线自查

| 红线 | 自查 |
|---|---|
| 换皮/只加按钮 | 否：新的“观测→验证→归因→迭代”闭环，不是已有工具改 UI |
| 没真实场景 | 用户=用强模型画板需要“看得见、定位得到、知道怎么改”的工程师/团队；官方=AI 信任/可迭代 |
| 简单复刻 | 否：与 EDA-Bench（考试/榜单）、boardpilot（自家生成器）、SessionDVR（只录像）、NetDrift（单个 verifier）边界见 §3 |
| 未实质接 EDA/假结果 | 实质：`lceda-pro open/invoke/format validate` + 真实 `.eprj3`；证据哈希；不预设结果 |
| 赛前成品改名 | 否：本仓本次新立项 |
| 与已有作品高度雷同 | 否：458 中 `可观测` 仅 9 条且无专做；过程级归因/迭代未见 |

## 9. 综合分

官方 9 / 重复性 8 / 完成度 7.5 / 可验证 8.5 / 工程师 8 / 深度 7.5 = **81.25**（当前所有方向最高，见 `docs/research/agentlens-direction.md`）。
