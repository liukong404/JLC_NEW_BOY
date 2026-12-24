# NetDrift

> **AI 出图网表漂移回归 —— 让 AI 画的板可复核**

`#嘉立创EDA AI生态热身赛` · 工具生态赛道（CLI / CI，确定性工具）· 中文

---

## 1. 解决什么问题

官方教程《用 AI 调用嘉立创EDA专业版 CLI 设计 PCB》在「已知问题」第一条写明：

> **AI 生成的原理图需要人工检查。请人工核对网表是否正确；每次生成的网表和 BOM 可能不一样。**

同一提示词多次生成、换模型、换 Agent、多人改版，**网表会漂**；人只能逐脚核对，成本高、易漏。

**NetDrift 给任意 N 份 `.eprj3` 工程做「网表级漂移审计」**：

- 哪些（器件，引脚）的网络在多次生成间**不稳定**？
- 与 golden / 基线工程相比，**缺了、多了、改了什么**？
- 证据是什么（源文件哈希、图元 id、行号）？
- CI 退出码直接卡门禁（`0` 稳定 / `1` 有漂移 / `2` 输入错误）。

它不依赖某个生成 Agent、不需要 API key、不判断电路功能对错——只回答「稳不稳、漂没漂、和基线差在哪」。

## 2. 与相邻工具的区别

| 工具 | 做什么 | NetDrift 的不同 |
|---|---|---|
| `eda-diff-mcp` / `eprj3-lens` / `boarddiff` / `HardwareCI` | 两版工程的结构化 diff / 审查 | NetDrift 是 **N 份工程** 的漂移矩阵 + 稳定性统计 + 基线分类，并做重命名/位号重排归一化 |
| `boardpilot` 重复运行审计 | 自家 spec 生成 Agent 的重复运行通过率/DRC 波动 | NetDrift 独立、生成器无关、深入 pin/net 级，可审计任意工程（含 boardpilot 的输出） |
| `assertboard` / `boardproof` | 意图/断言验收「对不对」 | NetDrift 不判断电气正确性；与断言工具互补 |
| `pincontract` / `first-light` | 原理图 ↔ 固件引脚宏漂移 | NetDrift 对比的是 `.eprj3` ↔ `.eprj3` 的网表 |
| `EDA-Pilot` 快照对比 | 自家 Agent 写入后快照复盘 | NetDrift 是独立 CLI，可接任意来源 |

## 3. 目标验收表

完整目标验收表与测试案例见 **[docs/ACCEPTANCE.md](./docs/ACCEPTANCE.md)**。摘要：

| 类别 | 目标 |
|---|---|
| 赛事合规 | 新立项、公开仓、连续真实 commit；中文 README + 验收表 + 话题标签；≥3 个可运行案例；演示视频；实质接入 `.eprj3` + `lceda-pro` CLI |
| 网表重建 | 从 `.eprj3`（`.esch2`/`.epcb2`）重建 (refdes, pin) → net，带源图元证据与哈希；不依赖官方 `sch_Net.*` |
| 归一化 | 网络重命名 / 位号重排等价变换 → 0 漂移（防误报） |
| 漂移审计 | N 份工程：每个 pin 的 net 支持率、不稳定项排序、drift matrix |
| 基线回归 | 对照 golden：`missing / extra / changed / renamed` 分类并定位 |
| 报告 | JSON + Markdown + 自包含 HTML；确定性排序、字节级可复现 |
| 退出码 | `0` 无漂移 / `1` 有漂移或偏离 / `2` 输入错误；绝不静默通过 |
| 真实规模 | 官方教程参考板 `rev3-4layer`（294 器件、4 层）本地基准可复核（不随仓分发上游文件） |

## 4. 计划测试案例（≥3；实测结果落地后回填）

| 编号 | 场景 | 命令（计划） | 预期 |
|---|---|---|---|
| TC1 | 恒等：同一工程复制 | `python -m netdrift drift --runs runs/copy_a runs/copy_b --json` | drift=0，exit 0，0 不稳定项 |
| TC2 | 等价重命名：网络重命名 + 位号重排 | `python -m netdrift drift --runs runs/rename_a runs/rename_b --json` | drift=0，exit 0（归一化生效） |
| TC3 | 注入漂移：换 LED 行网络 / 删上拉 / 改脚 | `python -m netdrift drift --runs runs/base runs/broken --json` | 检出并定位 (refdes, pin, net)，exit 1 |
| TC4 | 基线回归：golden vs candidate | `python -m netdrift compare --golden runs/golden runs/candidate --json` | `missing/extra/changed` 分类正确 |
| TC5 | 异常输入：缺 `.esch2` / 损坏源 / 空工程 | `python -m netdrift extract --project broken/` | exit 2 + 明确原因 |

> 命令与 fixture 在 M1 落地；当前处于 M0（格式/CLI 实测）。

## 5. 状态

- **2026-12-25**：完成选题（ADR 0001）；仓库启动；M0 环境/格式/真实板验证进行中。
- 下一步：M1 网表重建与归一化（见 [docs/adr/0001-topic.md](./docs/adr/0001-topic.md) §9）。

## 6. 仓库结构（规划）

```text
README.md                     # 本文件（含话题标签）
docs/
  ACCEPTANCE.md               # 目标验收表 + 测试案例
  adr/0001-topic.md           # 选题 ADR（重复性/边界/深度/红线自查）
  references/                 # 官方教程、Agent Harness 参考归档
  research/                   # 竞品画像、选题评估、CLI 实测笔记
tools/contest-radar/          # 竞品雷达（调研工具）
netdrift/                     # 工具源码（M1 落地）
tests/                        # 单元/集成测试（M1 起）
fixtures/                     # 自建小工程夹具（不含上游参考板）
```

## 7. 参考

- 官方教程（已归档）：[docs/references/2026-12-25-lceda-cli-ai-pcb-tutorial.md](./docs/references/2026-12-25-lceda-cli-ai-pcb-tutorial.md)
- 官方参考仓库：<https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai>（`board/rev3-4layer/` 仅作本地基准，不随本仓分发）
- CLI 文档：<https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md>
- 格式文档：<https://prodocs.lceda.cn/cn/format/index/>
- 灵感库：<https://oshwhub.com/article/article_lmecuseu>

`#嘉立创EDA AI生态热身赛`
