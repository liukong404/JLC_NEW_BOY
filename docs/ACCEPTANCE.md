# AgentLens · 目标验收表

> 状态：`待实现` / `进行中` / `通过` / `阻塞`。实测结果落地后回填「实际」列。
> 对应 ADR：[docs/adr/0002-agentlens.md](./adr/0002-agentlens.md) · 方案：[docs/research/agentlens-direction.md](./research/agentlens-direction.md)

## A. 赛事合规（硬要求）

| # | 要求 | 目标 | 实际 | 状态 |
|---:|---|---|---|---|
| A1 | 新立项 / 公开仓 / 连续提交 | 本仓新建；真实连续 commit | git log | 进行中 |
| A2 | 中文 README + 目标验收表 + 话题标签 | README 含 `#嘉立创EDA AI生态热身赛`；本表 | 已建立 | 通过 |
| A3 | ≥3 个可运行测试案例 | TC1~TC5 可运行（命令/预期/实际） | 见 §C | 待实现 |
| A4 | 实质接入 `.eprj3` + `lceda-pro` CLI | `open`/`invoke`/`format validate` 真实调用 | M0 实测通过 | 进行中 |
| A5 | 演示视频 | 场景/操作/结果/异常/限界/复现 | 待录制 | 待实现 |
| A6 | 不预设假结果 | 所有结论可由 trace/工程复算；附证据哈希 | 设计约束 | 进行中 |
| A7 | 与已有作品差异 | 边界表（README §3 / ADR §3） | 已写 | 通过 |

## B. 功能与质量目标

| # | 目标 | 指标 | 实际 | 状态 |
|---:|---|---|---|---|
| B1 | 观测 record | 包裹任意命令；写 `trace.jsonl` + `stdout/stderr` + 工程快照哈希 | — | 待实现 |
| B2 | 快照 snapshot | `.eprj3` 文件 sha256；支持前后 diff | — | 待实现 |
| B3 | 验证 verify | `format validate`（lenient/strict）+ 网表重建（open+invoke） | — | 待实现 |
| B4 | 基线对比 | netlist diff，重命名不变；`changed/missing/extra/renamed` | — | 待实现 |
| B5 | 归因 diagnose | first-bad-step；过程反模式；失败分类；下一步建议 | — | 待实现 |
| B6 | 迭代 compare | 指标 + A/B + 回归 | — | 待实现 |
| B7 | 退出码 | `0` 干净 / `1` 检出问题 / `2` 输入或运行错误；不静默通过 | — | 待实现 |
| B8 | 真实规模 | 官方参考板 `rev3-4layer`（294 器件）网表提取 ≤ 15s（本地，不分发上游文件） | M0 探针约 3–6s | 进行中 |
| B9 | 依赖 | Python 3.10+ 标准库；不强制 LLM | — | 进行中 |
| B10 | 测试 | `python -m unittest discover -s tests` 全绿 | — | 待实现 |

## C. 测试案例（可运行；命令/预期/实际）

| 编号 | 场景 | 命令 | 预期 | 实际结果 |
|---|---|---|---|---|
| TC1 | 好 run | `python -m agentlens record --run runs/tc1 --project fixtures/board_a -- <cmd>` | verify 全 PASS，0 反模式，exit 0 | 待实现 |
| TC2 | 坏 run（静默改网表/未验证） | `python -m agentlens diagnose --run runs/tc2` | 报 `NETLIST_DRIFT` / `UNVERIFIED_CHANGE` / `NO_VERIFY`，exit 1 | 待实现 |
| TC3 | A/B 迭代 | `python -m agentlens verify --project A --baseline-netlist base.json` 对比 B | 指标/归因区分，给下一步建议 | 待实现 |
| TC4 | 异常输入 | `python -m agentlens verify --project fixtures/broken/` | exit 2 + 明确原因 | 待实现 |
| TC5 | 真实大板（本地基准） | 官方参考板 `open+invoke` 记录 | 网表/证据可复核，≤15s | 待实现 |

## D. 边界与非目标（v1）

- 不生成板、不编排模型、不做固定题集榜单；
- 不判断电路电气正确性（只跑确定性 verifier）；
- 不做完整 DRC 修复（先验证/归因/建议）；
- 核心不依赖 LLM（LLM 诊断解释为可选 Skill）。

## E. 红线自查

| 红线 | 自查 | 状态 |
|---|---|---|
| 换皮 / 只加按钮 | 否（新闭环：观测→验证→归因→迭代） | 通过 |
| 没真实场景 | 用强模型画板需“看得见、定位得到、知道怎么改”的工程师/团队；官方 AI 信任 | 通过 |
| 简单复刻 | 否；与 EDA-Bench/boardpilot/SessionDVR/NetDrift 边界见 ADR §3 | 通过 |
| 未实质接 EDA / 假结果 | `lceda-pro open/invoke/format validate` + 真实 `.eprj3` + 证据哈希 | 进行中 |
| 赛前成品改名 | 否（本仓本次新立项） | 通过 |
| 与已有作品高度雷同 | 否（458 中 `可观测` 仅 9 条且无专做） | 通过 |
