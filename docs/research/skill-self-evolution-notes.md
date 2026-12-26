# 调研笔记：Agent Skill 自进化（2026-12-26）

> 目的：弄清“Skill 自进化”到底是什么、别人怎么做、哪些能拿来主义地借鉴到 AgentLens 的 3+5 方向（手册驱动 + 板级手册），而不照抄。
> 说明：以下“网上”条目来自当天可访问的页面/API（Anthropic 工程博客、arXiv API 列表）；本地竞品来自参赛仓库 README（`%TEMP%\opencode\readmes\`）。

## 1. 先厘清概念：创建 Skill ≠ 自进化

- **Skill（技能）**：`SKILL.md` + 附带文件/脚本，给 Agent 注入可复用的流程性知识。Anthropic 的 Agent Skills 规范：目录 + `SKILL.md`（YAML frontmatter `name`/`description`，作为第一层元数据常驻上下文），正文第二层按需加载，附带文件/脚本第三层按需读取（progressive disclosure）；建议“从评测缺口出发、观察实际使用来迭代”，并明确把“让 Agent 自己创建/编辑/评估 Skills”列为未来方向。（Anthropic Engineering, *Equipping agents for the real world with Agent Skills*, 2025-10-16；开放标准 agentskills.io）
- **自进化（self-evolution）**：不是手写一次技能，而是**基于执行证据自动改进技能/规则**的闭环：
  1. 执行 → 证据/trace；
  2. 归因（失败/成功、反模式、行为条款）；
  3. 生成候选修改（新增/改写/退役规则）；
  4. 用评测/回归验证收益与副作用；
  5. 准入或拒绝，保留版本、出处、证据与回滚能力。
  - 经典脉络：Voyager 的“技能库 + 迭代提示 + 自验证”、Reflexion 的“语言化反馈写入记忆”，都是“把经验沉淀为可复用知识”的早期形态；近期研究更强调**评测门禁、技能生命周期（准入/退役）、防退化、来源追溯**。

## 2. 近期论文/工程里值得注意的点

（来自 arXiv API `cs.AI` 检索结果，2026-12-23~24 批次）

1. **Skill Lock-In: Silent Retirement Failures in Self-Evolving LLM Skill Libraries**（arXiv:2612.38463）
   - 问题：技能库会保留“有害建议”；只按成功计数/乐观反馈决定准入与移除会锁死坏技能。密集技能使用、乐观反馈、路由变化会互相放大。
   - 做法：对“技能被使用的任务”做任务匹配的无技能对照（随机扣留技能），用重复观察下仍有效的置信界控制准入/退役（PAWL）。实验显示能更准地退役植入的有害技能、更保守地准入。
   - **对我们的启发**：不准入没有对照的提升；必须有“错题集 A/B”与“净回归为 0”的硬门禁；允许并记录 REJECT/退役；证据要能复核。

2. **From Failures to Evolution: Behavioral Rubrics for Self-Evolving Agent Harnesses**（arXiv:2612.33053）
   - 把“行为 rubric（应该做什么/适用条件/边界）”作为执行证据 → harness 修改之间的**实现无关中间层**，prompt/memory/tools 可以各自实现同一 rubric；分层经验记忆保留“证据→rubric→历史实现”的 provenance，支持跨环境迁移。
   - **启发**：规则 = 触发条件 + 动作 + 边界 + 出处，而不是一段散文；保留 provenance（哪条证据/哪本手册/哪页 → 哪条规则 → 哪个版本）。

3. **Learning to Evolve: Skill-Policy Co-Evolution for Self-Evolving Agents**（arXiv:2612.32082，SCALE）
   - 技能抽取可能出现“进化停滞”：技能质量退化、与策略优化失配；应按技能对长期策略分布的影响来评估候选技能。
   - **启发**：候选规则不是“看起来对”就收；必须在回归集上看总体覆盖/误报与已有规则是否冲突（我们的 `compare_evaluations`：丢覆盖/新增误报即回归）。

4. **VibeArena: Self-Evolving Executable Worlds for Embodied Agents**（arXiv:2612.32424）
   - 验证过的构建沉淀为模板、被接受的修复沉淀为条件规则，并随跨场景证据积累**精炼或退役**；历史驱动检查与修复调度。
   - **启发**：规则带条件（`when`），可禁用、可退役；REJECT 也入账本，形成可审计历史。

5. 其他同批条目（如 TriLoupe 的 harness evolution、OneCritic 的 first-failing-step attribution、ProcEvo 的过程归因、EvoSynth 的失败驱动合成）共同指向：**从真实失败与归因出发、用可验证评测闭环、保留轨迹/版本/证据**。

## 3. 本地参赛仓库里的可借鉴工程做法（读 README 摘录）

| 仓库 | 借鉴点 | AgentLens 3+5 的落地 |
|---|---|---|
| `minrbook/boardproof-agent` | 八层证据、证据包 SHA-256、变异/注入自证 | `manifest.json` + 每项 `evidence_sha256`；5 处注入缺陷召回 5/5、干净板 0 误报；`handbook-verify` |
| `LeoLin990405/lceda-eda-bench` | L1–L5 分层、PASS/FAIL/INCONCLUSIVE/ERROR 四态、SHA-256 哈希链账本、Failure Taxonomy | 核对四态统一；`ledger.jsonl` prev_hash→hash 链 + 证据/产物哈希；`skill verify` 复核 |
| `Wyy3119/lceda-bringup` | 上电点测工单、故障反查、2D 交互看板、离线零依赖 | `handbook.html` 单文件离线：测量点弹窗（探测点/期望/手册引用/哈希）、故障树按命中展开 |
| `Benben-111X/easyeda-healthcheck` | 规则带阈值/公式/证据；修复→复检；clean vs injected-fixture | 核对参数来自知识卡；干净/缺陷双 fixture；证据可复算 |
| `Dong-naihua/lceda-safety-audit` | 手册数据库（型号/版本/章节/页号）、注入隐患召回/误报统计、诚实“无法判定” | 知识卡带 doc sha256 + 页/节 + 逐字原文；INCONCLUSIVE 分支（NRST、LED 限流电阻） |
| `liyufuxin/dfm-guard`、`xiaohaili357-png/gai-bi-you-zheng` | “AI 有没有说实话”、证据哈希 | 候选规则必须逐字引用才准入；无引用 `NO_CITATION` 拒绝；证据快照挂源 artifact 哈希 |
| `shangww1/schematic-revision-skill` | 每步留证、确定性 eval（参考解 + 负例） | 错题集 4 case/7 期望代码（2 个 0 代码负例）；`expected_codes == snapshot.codes` 防标签漂移；每步 evidence |
| `YZYY95K/PinTrace` | 最小失败改动、保守不确定性 | 回归 case 以单个失败代码为单位；不确定就 INCONCLUSIVE |
| `pyl312/pcb-knowledge-agent` | 知识条目 citation 逐字出现在原文；同模型 A/B | `docs compile` 要求 quote 逐字出现在**正文**（去掉 blockquote 自身）；演化前后回归 A/B |
| 见微 `jianwei-eda` / PCB 解剖台 | 点读、画布定位、测量步骤 | 测量点行点击弹窗；故障树“怎么测”直接给探测点、期望值、手册卡 |
| `Z9630/misplug` | 注入统计严谨、多入口 | 注入缺陷口径公开（5 处）、召回/误报写进 evidence；CLI 多子命令 |
| `ztztzt6666/boardpilot` | 重复运行审计、写入事务回滚、SHA-256 清单 | evolve 先写临时报告再落入 evidence/ledger；拒绝不改文件；`skill verify` 查清单 |

## 4. 我们的取舍（为什么这样做）

- **只创建 SKILL.md 不够**：我们要的是“失败证据 → 规则补丁 → 门禁 → 采纳/拒绝 → 账本”的闭环；`SKILL.md` 只是人/Agent 可读的产物界面（生成块 + `rules/<ID>.md` 三级披露）。
- **不卖手册抽取**：手册是输入（自编摘要 + 逐字引用校验）；产物是板级用户/维修手册与可进化技能。
- **确定性优先**：本期不调用 LLM；候选由知识卡/既有条款模板生成；好处是可复现（从基线重跑 9/9 文件逐字节一致）、可审计、零 API key；真实 LLM 泛化留待后续。
- **fail-closed**：没有出处 → 拒绝；过宽导致误报 → 拒绝；目标未覆盖 → 拒绝；任何拒绝都留 ledger/evidence，不改技能文件。
- **不撞车**：不做通用检查器/规则库、不做版本回放、不做题库 benchmark、不做手册全文库。

## 5. 参考链接

- Anthropic Engineering: <https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills>（2025-10-16；Agent Skills 开放标准：<https://agentskills.io/>）
- arXiv:2612.38463 — *Skill Lock-In: Silent Retirement Failures in Self-Evolving LLM Skill Libraries*
- arXiv:2612.33053 — *From Failures to Evolution: Behavioral Rubrics for Self-Evolving Agent Harnesses*
- arXiv:2612.32082 — *Learning to Evolve: Skill-Policy Co-Evolution for Self-Evolving Agents*
- arXiv:2612.32424 — *VibeArena: Self-Evolving Executable Worlds for Embodied Agents*
- arXiv API 检索（2026-12-25 访问）：`http://export.arxiv.org/api/query?search_query=ti:"self-evolving"+AND+abs:agent`
- 本地参赛仓库雷达：`docs/research/contest-radar/contest-repos.json`（458 个已验证仓库）与 `%TEMP%\opencode\readmes\*.md`（约 20 个最接近仓库 README 摘录）
