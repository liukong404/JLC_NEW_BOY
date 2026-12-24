# NetDrift · 目标验收表

> 状态标记：`待实现` / `进行中` / `通过` / `阻塞`。实测结果落地后回填「实际结果」列。
> 对应 ADR：[docs/adr/0001-topic.md](./adr/0001-topic.md)。

## A. 赛事合规（硬要求）

| # | 要求 | 目标 | 实际 | 状态 |
|---:|---|---|---|---|
| A1 | 新立项 / 公开仓 / 连续提交 | 本仓新建；从启动起真实连续 commit | 首发 commit 见 git log | 进行中 |
| A2 | 中文 README + 目标验收表 + 话题标签 | README 含 `#嘉立创EDA AI生态热身赛`；本表 | 已建立 | 通过 |
| A3 | ≥3 个可运行测试案例 | TC1~TC5 可运行，写明命令/预期/实际 | 见 §C | 待实现 |
| A4 | 实质接入 `.eprj3` + `lceda-pro` CLI | 解析真实 `.eprj3`；`format validate`/`open` 参与验证 | M0 实测中 | 进行中 |
| A5 | 演示视频 | 场景/操作/结果/异常/限界/复现 | 待录制 | 待实现 |
| A6 | 不预设假结果 | 所有结论可由输入工程复算；附证据哈希 | 设计约束 | 进行中 |
| A7 | 与已有作品差异 | 边界表（README §2 / ADR §4） | 已写 | 通过 |

## B. 功能与质量目标

| # | 目标 | 指标 | 实际 | 状态 |
|---:|---|---|---|---|
| B1 | 网表重建 | 从 `.eprj3` 重建 (refdes, pin) → net；不依赖 `sch_Net.*` | — | 待实现 |
| B2 | 证据 | 每条条目带源文件哈希 + 图元 id/行号 | — | 待实现 |
| B3 | 归一化 | 网络重命名 + 位号重排 → 0 漂移 | — | 待实现 |
| B4 | N-way 漂移 | 每个 pin 的 net 支持率；不稳定项排序；drift matrix | — | 待实现 |
| B5 | 基线对比 | `missing/extra/changed/renamed` 分类 + 定位 | — | 待实现 |
| B6 | 报告 | JSON + MD + 自包含 HTML；确定性排序、字节级可复现 | — | 待实现 |
| B7 | 退出码 | 0 无漂移 / 1 有漂移 / 2 输入错误；不静默通过 | — | 待实现 |
| B8 | 真实大板性能 | 官方参考板 `rev3-4layer`（294 器件、4 层）解析 ≤ 10s | — | 待实现 |
| B9 | 无第三方依赖 | Python 3.10+ 标准库 | — | 待实现 |
| B10 | 测试 | `python -m unittest discover -s tests` 全绿 | — | 待实现 |

## C. 测试案例（可运行；命令/预期/实际）

| 编号 | 场景 | 命令 | 预期 | 实际结果 |
|---|---|---|---|---|
| TC1 | 恒等（复制同一工程） | `python -m netdrift drift --runs fixtures/runs/copy_a fixtures/runs/copy_b --json` | drift=0，exit 0，0 不稳定项 | 待实现 |
| TC2 | 等价重命名（网络重命名 + 位号重排） | `python -m netdrift drift --runs fixtures/runs/rename_a fixtures/runs/rename_b --json` | drift=0，exit 0 | 待实现 |
| TC3 | 注入漂移（换 LED 行网络 / 删上拉 / 改脚） | `python -m netdrift drift --runs fixtures/runs/base fixtures/runs/broken --json` | 定位 (refdes, pin, net)，exit 1 | 待实现 |
| TC4 | 基线回归（golden vs candidate） | `python -m netdrift compare --golden fixtures/runs/golden fixtures/runs/candidate --json` | `missing/extra/changed` 分类正确 | 待实现 |
| TC5 | 异常输入（缺 `.esch2` / 损坏源 / 空工程） | `python -m netdrift extract --project fixtures/broken/` | exit 2 + 明确原因 | 待实现 |
| TC6 | 真实大板（本地基准，不分发上游文件） | 见 `docs/research/lceda-cli-notes.md` | 解析/漂移结果可复核；性能 ≤ 10s | 待实现 |

## D. 边界与非目标（v1）

- 不判断电路功能/电气正确性（不替代 ERC/DRC/仿真/assertboard/boardproof）；
- 不生成、不修改工程（只读）；
- 不做物理铜皮 LVS（以原理图网表为准，`PAD_NET` 仅作可选交叉核对）；
- 不处理 `.epro2` 旧工程 / 在线工程 / 加密工程；
- 核心不依赖 LLM（LLM 解释仅作后续可选 Skill）。

## E. 红线自查

| 红线 | 自查 | 状态 |
|---|---|---|
| 换皮 / 只加按钮 | 否（独立问题：N-run 网表漂移/稳定性） | 通过 |
| 没真实场景 | 官方教程明文痛点（AI 网表需人工核对、每次不同） | 通过 |
| 简单复刻 | 否；与 diff/boardpilot/assertboard 边界见 ADR §4 | 通过 |
| 未实质接 EDA / 假结果 | 真实 `.eprj3` 源解析 + CLI 校验 + 可复算证据 | 进行中 |
| 赛前成品改名 | 否（本仓本次新立项） | 通过 |
| 与已有作品高度雷同 | 否（458 分析见 ADR §2/§4） | 通过 |
