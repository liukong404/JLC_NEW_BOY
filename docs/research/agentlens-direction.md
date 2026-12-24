# 综合定题建议：AgentLens —— AI 硬件设计的可观测性与迭代闭环

> 2026-12-25 · 综合此前全部方向评估（`docs/research/topic-evaluation-2026-12-25.md`）后的收敛结论
> 触发：用户指出“**模型可以观测非常重要，只有观测才知道怎么继续优化、不断迭代**”，并认可：
> **GPT-Astra/Gemini 越强，“生成”越不稀缺，稀缺的是验证、风格化、过程可信和教学闭环。**

## 1. 一句话

**AgentLens = AI 画板的“黑匣子 + 裁判 + 归因 + 迭代教练”**：观测任意 Agent 用 `lceda-pro` 画板的全过程 → 用确定性验证器判 PASS/FAIL → 把失败/漂移归因到具体步骤与决策 → 输出“下一次怎么改”的迭代建议，并支持 A/B 对比与回归。

不是 Agent Harness（不生成、不编排模型），而是它的**可观测性 / 验证层**；可独立作为工具生态 CLI 参赛，后续自然长成 Harness 的 observability 模块。

- 赛道：**工具生态（CLI / 插件）**；确定性内核，不依赖 LLM/API key；可加 Agent Skill（LLM 做诊断解释/优化建议）
- 仓库：<https://github.com/liukong404/JLC_NEW_BOY>
- 暂名：AgentLens（备选：BoardTrace / DesignTrace / LoopSmith）

## 2. 为什么是它（把前面所有线索收进一个闭环）

| 稀缺的东西 | AgentLens 里对应的模块 | 之前看过的方向如何被吸收 |
|---|---|---|
| **验证** | 确定性 verifier 套件：`format validate`、网表重建、netlist diff/drift、DRC/ERC、BOM/风格检查 | **NetDrift** 成为其中一个 verifier（网表漂移） |
| **过程可信** | `trace.jsonl` 全程记录 + 证据哈希 + 过程反模式检测（跳过验证、静默改网表、无回滚、无检查点、声称 DRC 0 但没跑…） | **AgentLint / SessionDVR** 成为 diagnose 模块 |
| **迭代优化** | 失败归因（first-bad-step）+ 指标（first-pass yield、漂移、迭代次数、耗时/成本、失败分类）+ A/B 对比 + 下一步建议 + 回归 | **EDA-Bench** 是固定题集“考试”；AgentLens 是你自己工程的“飞行记录仪 + 错题本 + 提分教练” |
| **风格化** | 可选 verifier：个人风格包（板形/配色/丝印/logo/灯效/命名）一致性检查 | **StyleBoard / DesignDNA** 成为 style check 插件 |
| **教学闭环** | 用同一条 trace 回放、讲解“这一步为什么错、下次怎么写”——学生/新人/自己复盘 | **CircuitTutor / 教学方向** 成为 trace 的下游消费者 |

## 3. 工作流（MVP）

```text
Agent（GPT-Astra / Gemini / Claude / DeepSeek / …）
   │  lceda-pro CLI / invoke / 文件改动
   ▼
[1 Observe 观测]  agentlens record
   - trace.jsonl：时间、模型/技能版本（用户填）、每条命令、invoke 代码哈希、产物哈希
   - .eprj3 快照（文件哈希 + 可选 diff），每次验证的前后状态
   ▼
[2 Verify 验证]   agentlens verify
   - format validate（lenient/strict）
   - 网表重建（open+invoke，M0 已验证 758 引脚/98 网）
   - netlist diff / drift（vs 基线 / golden / 上一版）
   - DRC/ERC（via lceda-pro invoke；可选）
   - 可选：BOM / 风格一致性
   → 每项 PASS / FAIL / INCONCLUSIVE / ERROR + 证据
   ▼
[3 Diagnose 归因] agentlens diagnose
   - 找“第一次从 PASS 变 FAIL”的步骤（first-bad-step）
   - 过程反模式：静默改网表、跳过 diff、只修 DRC 不看网表、同错重试、切模型不设基线、声称完成但没验证…
   - 失败分类（failure taxonomy）+ 步骤归因表
   ▼
[4 Iterate 迭代]  agentlens compare / report
   - 指标：first-pass yield、漂移分数、验证通过率、迭代到通过次数、耗时、失败分类
   - A/B：同 prompt 不同 skill / 模型 / 策略 → 哪一步改进了多少
   - 下一步建议（基于证据）：加网表 diff、钉基线、换某步工具、补 checkpoint…
   - 回归：新版本重跑，确认变好/未回退
```

## 4. 与相邻作品的边界（重复性自查）

| 作品 | 它做什么 | AgentLens 的不同 |
|---|---|---|
| `lceda-eda-bench` | 固定题集 × 多厂商模型 × 最终产物五层裁判 + 榜单 | 是“考试/榜单”；AgentLens 是**你自己的 Agent/工程**的全程记录、步骤级归因、迭代建议与 A/B |
| `boardpilot`(12★) | 自家 spec 生成 Agent + 重复运行审计 + 证据 | 绑定自家生成器；AgentLens 生成器无关，可审计任意 Agent（含 boardpilot） |
| `NetDrift`（本仓原选题） | 多 run 网表漂移回归 | 是 AgentLens 的一个 verifier |
| `SessionDVR`（想法） | 会话录像/回放/回滚 | 只录像；AgentLens 加验证、归因、迭代指标 |
| `AgentLint`（想法） | 过程反模式 lint | AgentLens 的诊断模块 |
| `StyleBoard` / 艺术板工具 | 风格化生成/制造层 | 作为可选 style verifier/模板，不与艺术板工具正面撞 |
| `circuit-tutor` 等 | 讲图/教学 | 教学是 trace 的下游应用，不是本项目核心 |

- 458 个已验证作品里 `可观测/observability/遥测/telemetry` 仅 **9** 条且无专做；过程级“观测→归因→迭代”未见专做。
- 官方价值：AI 信任、Agent 可靠性、模型/技能迭代的数据来源；工程师价值：用强模型画板时“看得见、定位得到、知道怎么改”。

## 5. 测试案例（目标）

- **TC1 好 run**：record → verify 全 PASS，0 反模式，exit 0。
- **TC2 坏 run**：Agent 静默改网表 + 跳过 diff / 声称 DRC 0 但未跑 → diagnose 定位 first-bad-step + 反模式，exit 1。
- **TC3 A/B 迭代**：同 prompt 两策略（A：只修 DRC 引发网表漂移；B：加网表验证后清洁修复）→ 指标/归因区分 A/B，给“下一步加 diff”建议；重跑后指标改善。
- **TC4 异常输入**：trace 缺产物/快照哈希不符/工程损坏 → exit 2 + 明确原因（不静默通过）。
- **TC5 真实记录（本地基准）**：官方 294 器件参考板 `open+invoke` 记录一次真实会话（M0 已跑通 758 引脚/98 网），验证器与证据可复核。

## 6. 7 周里程碑

- **M0（已完成大半）**：CLI open/invoke/netlist 实测；trace schema；一个真实 session 录制样例。
- **M1（W1–2）**：`record`（包裹 agent 命令/记录 CLI + 快照哈希）+ `verify`（format validate + 网表重建 + netlist diff/drift）。
- **M2（W3）**：`diagnose`（first-bad-step + 反模式）+ JSON/MD/HTML 报告。
- **M3（W4）**：`compare` 指标/A-B/回归 + TC1–TC4 + CI。
- **M4（W5–6）**：真实/半真实 agent run 演示（可录制 2–3 次对照）+ 可选 style check/教学视图 + 视频 + README/验收表实测回填。
- **M5（W7）**：缓冲、边界声明、最终提交。

## 7. 风险 / 非目标

- 非目标：不生成板、不做固定题集榜单、不判断电气正确性（只跑确定性 verifier）、核心不依赖 LLM。
- 风险：trace 如何拿到（需包裹 agent 或让用户用 `agentlens run -- <cmd>`；MVP 先支持 CLI/文件快照级记录）；verifier 深度（先网表/格式/DRC，后续扩）；避免变成“又一个日志工具”——核心卖点是**归因 + 迭代建议**。
- 当前环境无 LLM API key：LLM 诊断只作为可选 Skill；核心用确定性诊断，不影响验收。

## 8. 综合分（§9.1 rubric）

官方 9 / 重复性 8 / 完成度 7.5 / 可验证 8.5 / 工程师 8 / 深度 7.5 → **81.25**（当前所有方向中最高）。
