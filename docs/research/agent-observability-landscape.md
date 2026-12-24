# 外部对标：Agent 可观测性与评测迭代（2026-12-25 调研）

> 目的：AI 应用可观测性/评测/迭代已经是成熟工程领域。本文记录公开资料里**可直接借用**的工程实践，
> 以及 **AgentLens 刻意不照搬**的部分（我们是 AI **硬件设计** 的确定性验证/归因层，不是通用 LLM tracing SaaS）。
> 所有链接均为 2026-12-25 实际访问。

## 1. 结论先行（对 AgentLens 的 8 条设计输入）

1. **Trace = 一次自包含工作单元**（Langfuse 最佳实践）：一个 agent run 一条 trace；每个工具调用/生成是嵌套 observation；名字像 API 一样稳定、低基数、动词开头。
   → AgentLens：`run` 目录 = 一条 trace（`trace.jsonl`），`step` = 一次命令/一次 verify，`step_id` 稳定（`edit-p1`、`verify-after-edit`），动态值放 metadata。
2. **离线评测三件事：benchmark / regression / unit test**（LangSmith Evaluation concepts）：用固定样例+可比较实验做 A/B 与回归。
   → AgentLens `compare`：同基线、同样例（同一 fixture）下比 A/B 的 first-pass yield、drift 数、反模式、迭代次数。
3. **Code evaluator（确定性）优先于 LLM-as-judge**（LangSmith / Arize Phoenix 都把 evaluator 分 Code / LLM / Decision）：
   结构、编译、断言这类“对/错”必须用确定性代码判，LLM 只做解释。
   → AgentLens 内核全部确定性：`format validate` + 网表重建 + netlist diff + 规则诊断；LLM 只作为可选 Skill。
4. **AgentOps 需要跨生命周期记录 artifacts**（Dong, Lu, Zhu，arXiv:2411.05285）：agent 的自主/非确定性使“可观测”成为安全前提。
   → AgentLens：每个 run 留存命令、耗时、stdout/stderr、工程前后快照哈希、验证结果、诊断，均可复算。
5. **Trace 要能定位到“哪一步坏了”**：Langfuse 强调每个 generation/tool 调用分开记录，不要折叠成一个大 span。
   → AgentLens：多步 `run` 每步都做快照+verify，`diagnose` 定位 `first-bad-step`。
6. **离线发现的问题要回流为回归样例**（LangSmith online→offline 闭环）：
   → AgentLens：失败的 run 可作为 `--baseline-netlist` / 回归基线，重跑对照。
7. **通用可观测性站在 OpenTelemetry 语义约定上**：GenAI 语义约定已迁至独立仓库 `open-telemetry/semantic-conventions-genai`；MCP 也有独立约定。
   → AgentLens 暂不引入 OTel 依赖（工具生态赛道、确定性、零依赖优先），但 trace 事件命名向 OTel 的 span/event 语义靠拢（run/step/tool/verify/snapshot），后续可加 `--otlp` 导出适配器。
8. **同名提示**：W&B Weave 现在也有 “Agent Lens” 产品（LLM 应用观测，docs.coreweave.com/products/agent-lens）。
   领域不同、不冲突；README 需明确 AgentLens 面向 **AI 硬件设计 / 嘉立创 EDA CLI**，避免路人混淆。

## 2. 对标表

| 来源 | 核心概念 | AgentLens 的取舍 |
|---|---|---|
| [Langfuse · Observability overview](https://langfuse.com/docs/observability/overview) | Trace/observation/score；traces 是评测的真实数据来源 | 采用 trace→step 两级；不建 Web UI/SaaS，输出 JSON/MD/HTML 报告 |
| [Langfuse · What does a good trace look like?](https://langfuse.com/docs/observability/best-practices.md) | 一次 agent run 一条 trace；generation/tool 分开嵌套；名称稳定低基数；metadata 放上下文；model/cost 在 generation 上 | `trace.jsonl` 事件：`run_start` / `step_start` / `process_exit` / `snapshot` / `verify`；step 名为 `a-z0-9_-` 稳定 ID；`model`/`skill` 为 run metadata |
| [LangSmith · Evaluation concepts](https://docs.langchain.com/langsmith/evaluation-concepts) | offline(benchmark/regression/unit) vs online；datasets/examples/experiments；evaluators: human/code/LLM/pairwise；reference-free vs reference-based | `compare` = 轻量 experiment 对比（A/B）；`verify --baseline-netlist` = reference-based code evaluator；反模式/声明核对 = reference-free code evaluator |
| [Arize Phoenix · Evaluation](https://docs.arize.com/phoenix/evaluation/evals) | evaluator 输出 label/score；可分 code / LLM / decision | 输出结构化 `status` + `failures[].id` + `anti_patterns[].code` + `suggestions` |
| [Weave (W&B/CoreWeave) · Ops, Calls, Traces](https://weave-docs.wandb.ai/guides/tracking/tracing) | Op/Call/Trace/Thread；Call≈span，带父子、耗时 | `step` 记录 `duration_ms`、命令、退出码、改写文件 |
| [AgentOps: Enabling Observability of LLM Agents (arXiv:2411.05285)](https://arxiv.org/abs/2411.05285) | AgentOps 生命周期 artifacts 分类；安全与异常检测前提 | 把“证据留存 + 可复算”作为 A6 硬约束；证据哈希写进报告 |
| [OpenTelemetry GenAI semconv](https://github.com/open-telemetry/semantic-conventions-genai)（原页已迁移） | span 语义（agent/tool/model）、events、metrics、MCP 约定 | 不引入依赖；事件命名向 span/event 语义靠拢，预留导出适配器 |

## 3. 我们与通用 LLM 可观测性产品的区别（写进 README/答辩）

- 通用工具评“回答好不好/成本/延迟”；AgentLens 评 **工程产物对不对**（`.eprj3` 能否被 `lceda-pro` 打开、`format validate` 是否过、重建网表是否与基线一致）。
- 通用工具的数据是 prompt/response token；AgentLens 的数据是 **工程文件哈希 + 网表 diff + 工具退出码 + 验证证据**。
- 通用工具的 evaluator 多数可以 LLM-as-judge；硬件设计里“接对没有”是确定性的，必须 code evaluator，LLM 只能解释。
- 通用工具是 SaaS/平台；AgentLens 是零依赖 CLI，可离线、可进 CI、可被任意 Agent 以命令行/MCP/Skill 调用。

## 4. 可借鉴但暂不做的（ backlog）

- OTLP 导出（`--otlp`）：把 `trace.jsonl` 转 span/event。
- dataset/experiment 概念：`agentlens compare` 目前只比两个 run；后续可支持 baseline 集合 + 多次聚合。
- pairwise judge：可选 Skill，做“两份失败解释哪个更好”，不进入确定性内核。
- trace 版本化 schema 与迁移器。
