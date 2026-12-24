# AgentLens

> **AI 硬件设计的可观测性与迭代闭环 —— 像黑匣子一样记录 AI 画板全过程：观测 → 验证 → 归因 → 迭代**

`#嘉立创EDA AI生态热身赛` · 工具生态赛道（CLI / 插件；确定性内核，不依赖 LLM/API key）· 中文

---

## 1. 为什么是 AgentLens

GPT-Astra / Gemini / Claude 等强模型已经能画板，**“生成”不再稀缺**；真正稀缺的是：

- **验证**：它说的“DRC 0 / 接对了”真的对吗？
- **过程可信**：它有没有跳过检查、静默改网表、同错重试、切模型不设基线？
- **迭代优化**：上一版为什么失败？改了什么有效？怎么证明改完变好了？
- **风格化 / 教学闭环**：个人风格如何稳定复现？如何用同一条轨迹讲清“为什么错、下次怎么改”？

**AgentLens = AI 画板的“黑匣子 + 裁判 + 归因 + 迭代教练”**：观测任意 Agent 用 `lceda-pro` 画板的全过程 → 确定性验证器判 PASS/FAIL → 把失败/漂移归因到具体步骤与决策 → 输出“下一次怎么改”的迭代建议，支持 A/B 与回归。

它不是 Agent Harness（不生成、不编排模型），而是它的**可观测性 / 验证层**；可独立作为工具生态 CLI 参赛，后续自然长成 Harness 模块。

## 2. 工作流

```text
Agent（GPT-Astra / Gemini / Claude / DeepSeek / …）
   │  lceda-pro CLI / invoke / 文件改动
   ▼
[1 Observe 观测]   agentlens record
   trace.jsonl：命令 / invoke 代码哈希 / 模型与技能版本（用户填）/ 耗时 / 产物哈希
   .eprj3 快照（文件哈希 + 前后 diff）
   ▼
[2 Verify 验证]    agentlens verify
   format validate（lenient/strict）
   网表重建（lceda-pro open + invoke）
   netlist diff / drift（vs 基线 / golden / 上一版，重命名不变）
   （后续：DRC/ERC、BOM、风格一致性）
   → PASS / FAIL / INCONCLUSIVE / ERROR + 证据
   ▼
[3 Diagnose 归因]  agentlens diagnose
   first-bad-step；过程反模式：未验证、变更无基线、跳过网表检查、同错重试…
   失败分类 + 步骤归因 + 下一步建议
   ▼
[4 Iterate 迭代]   agentlens compare / 回归
   first-pass yield / 漂移 / 迭代次数 / 耗时 / 失败分类
   A/B：同 prompt 不同 skill / 模型 / 策略 → 改进了多少 → 重跑回归
```

## 3. 与相邻工具的边界

| 工具 | 做什么 | AgentLens 的不同 |
|---|---|---|
| `lceda-eda-bench` | 固定题集 × 多厂商 × 最终产物五层裁判 + 榜单 | 是“考试/榜单”；AgentLens 是**你自己的 Agent/工程**的全程记录、步骤级归因、迭代建议与 A/B |
| `boardpilot`(12★) | 自家 spec 生成 Agent + 重复运行审计 | 绑定自家生成器；AgentLens 生成器无关，可审计任意 Agent |
| `NetDrift`（原选题） | 多 run 网表漂移回归 | 现为 AgentLens 的一个 verifier |
| SessionDVR（想法） | 会话录像/回放/回滚 | 只录像；AgentLens 加验证、归因、迭代指标 |
| `circuit-tutor` / 艺术板工具 | 讲图/教学；图案→艺术板 | 教学与风格化是 trace 的下游消费者/可选 verifier，不与它们正面撞 |

## 4. 目标验收表

完整目标验收表与测试案例见 **[docs/ACCEPTANCE.md](./docs/ACCEPTANCE.md)**。摘要：

| 类别 | 目标 |
|---|---|
| 赛事合规 | 新立项、公开仓、连续真实 commit；中文 README + 验收表 + 话题标签；≥3 个可运行案例；演示视频；实质接入 `.eprj3` + `lceda-pro` CLI |
| 观测 | `trace.jsonl`（命令/哈希/耗时/进程输出）+ `.eprj3` 快照（文件哈希 + diff） |
| 验证 | `format validate` + 网表重建（open+invoke）+ baseline netlist diff（重命名不变）+ 退出码 |
| 归因 | first-bad-step；过程反模式；失败分类；下一步建议 |
| 迭代 | 指标 + A/B + 回归；JSON/MD 报告；确定性可复现 |
| 真实规模 | 官方参考板 `rev3-4layer`（294 器件、4 层）本地基准（不随仓分发上游文件） |

## 5. 测试案例（计划；实测后回填）

| 编号 | 场景 | 命令（计划） | 预期 |
|---|---|---|---|
| TC1 | 好 run（无改动/正常命令） | `python -m agentlens record --run runs/tc1 --project <fixture> -- <cmd>` | verify 全 PASS，0 反模式，exit 0 |
| TC2 | 坏 run（静默改网表 / 未验证） | `python -m agentlens diagnose --run runs/tc2` | 检出 `NETLIST_DRIFT` / `UNVERIFIED_CHANGE` / `NO_VERIFY`，exit 1 |
| TC3 | A/B 迭代 | `python -m agentlens verify --project A --baseline-netlist base.json` vs B | 指标/归因区分 A/B，给下一步建议 |
| TC4 | 异常输入 | `python -m agentlens verify --project broken/` | exit 2 + 明确原因 |
| TC5 | 真实板（本地） | 294 器件参考板 `open+invoke` 记录 | 网表与证据可复核 |

## 6. 状态

- **2026-12-25**：由 NetDrift（ADR 0001）切换到 AgentLens（ADR 0002）；NetDrift 保留为 verifier 模块；M0 已验证 `lceda-pro open+invoke` 对官方 294 器件板提取网表可行。
- 下一步：M1 `extract/canonical/diff` + `snapshot`/`verify` CLI + 单元测试。

## 7. 仓库结构（规划）

```text
README.md                     # 本文件（含话题标签）
docs/
  ACCEPTANCE.md               # 目标验收表 + 测试案例
  adr/0001-topic.md           # 原选题 NetDrift（superseded）
  adr/0002-agentlens.md       # 现选题 AgentLens
  research/                   # 竞品画像、选题评估、CLI 实测、AgentLens 方案
  references/                 # 官方教程、Agent Harness 参考归档
tools/contest-radar/          # 竞品雷达（调研工具）
agentlens/                    # 工具源码（M1 落地）
tests/                        # 单元/集成测试
fixtures/                     # 自建小工程夹具（不含上游参考板）
```

## 8. 参考

- 方案详解：[docs/research/agentlens-direction.md](./docs/research/agentlens-direction.md)
- CLI 实测笔记：[docs/research/lceda-cli-notes.md](./docs/research/lceda-cli-notes.md)
- 官方教程（已归档）：[docs/references/2026-12-25-lceda-cli-ai-pcb-tutorial.md](./docs/references/2026-12-25-lceda-cli-ai-pcb-tutorial.md)
- 官方参考仓库：<https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai>（`board/rev3-4layer/` 仅作本地基准，不随本仓分发）
- CLI 文档：<https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md>
- 灵感库：<https://oshwhub.com/article/article_lmecuseu>

`#嘉立创EDA AI生态热身赛`
