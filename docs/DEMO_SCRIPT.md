# 演示视频脚本（待录制，约 4–6 分钟）

> **首选演示材料**：`docs/slides/AgentLens-演示文稿.pptx`（14 页）+ `docs/slides/talk-track.md`（逐页口播稿、控制台录屏路线、剪辑建议）。本文件保留为精简版分镜/命令行清单。
> 官方要求：使用场景、真实操作、可核验结果、条件变化/异常处理、完成情况/限界/复现。
> 话题标签：`#嘉立创EDA AI生态热身赛`（发布时务必带）。
> 录制前：打开嘉立创EDA专业版 → 运行 `python -m agentlens doctor` 确认 `connected:true`。

## 0. 开场（30s）

- 口播：强模型已经会画板，“生成”不再稀缺；稀缺的是 **验证、过程可信、迭代**。
- 一句话：AgentLens 是 AI 硬件设计的可观测性与迭代闭环 —— 观测 → 验证 → 归因 → 迭代。
- 赛道：工具生态（CLI / MCP / Skill / CI）；确定性内核，不依赖 LLM。

## 1. 场景与观测（60s）

- 先打开控制台让评审“看见”：`python -m agentlens ui --runs runs` → <http://127.0.0.1:8765/>（自动刷新；侧栏 9 个 run）。
- 展示 `fixtures/mini_board`（自建 2 电阻 3 网络小工程，严格通过 format validate）。
- 跑一次好 run：
  ```powershell
  python examples\run_tc.py --only tc1
  python -m agentlens report --run runs\tc1\run --format md
  ```
- 指出 `trace.jsonl`：命令、stdout/stderr、工程前后快照 sha256、verify 证据哈希。
- 显示 `verify PASS`、`diagnose CLEAN`、`exit 0`。

## 2. 真实验证与归因（90s）

- 坏 run（静默改网表 + 虚假声明）：
  ```powershell
  python examples\run_tc.py --only tc2
  python -m agentlens diagnose --run runs\tc2\run
  ```
- 展示输出：`NETLIST_DRIFT` 定位到 `R1.2 / R2.1`（MID → VCC）；`CLAIM_WITHOUT_EVIDENCE`
  抓到 stdout 的 “DRC 0 errors, all checks passed”；`exit 1`。
- 强调不是“又一个日志工具”：直接给到 **哪个 pin、从什么网变成什么网、下一步怎么改**。

## 3. A/B 迭代与恢复（90s）

- `python examples\run_tc.py --only tc3` → A（naive，失败）vs B（careful，通过）：
  `compare` 给出 winner=B、drift Δ=-2、下一步建议。
- 展示多步 harness `runs\tc3_iter`：`inspect → naive_fix → restore → careful_fix`，
  `first-bad-step=naive_fix`，`recovered at restore`，最终 `exit 0`。
- 对应真实工作流：Agent 改坏 → verify 拦住 → 回滚 → 再修 → 回归通过。

## 4. 异常处理与可信边界（60s）

- `python examples\run_tc.py --only tc4`：缺工程 / 坏 baseline / 缺 trace → exit 2；
  篡改 `verify.json` / 删除 `netlist.json` / run 后改工程 → `INTEGRITY_ERROR` exit 2；
  坏源文件 → verify FAIL（不静默通过）。
- 口播：退出码 `0/1/2` 分离；证据哈希可复核；不假装通过。

## 5. 真实规模与生态接入（60s）

- 本地 294 器件官方参考板（不随仓分发）：
  `python examples\run_tc.py --only tc5` → 294 器件 / 717 引脚 / 98 网；
  EDA 进程内探针约 6–13s（≤15s），端到端 verify 约 25–33s；`diagnose CLEAN`。
- Node/AI 宿主接入：
  - `node bin\agentlens.js --version`（Node 薄启动器）
  - `python -m agentlens mcp`（MCP stdio：verify/diagnose/compare/report/drift）
  - `skills/agentlens/SKILL.md`（Agent Skill：先验证再声明完成）
- CI：`.github/workflows/ci.yml` 跑单测（EDA 用例本地开启 `AGENTLENS_EDA_TESTS=1`）。

## 6. 限界与复现（30s）

- 不做：不生成板、不编排模型、不判电气正确性、不做固定题集榜单；核心不依赖 LLM。
- 已知限制：网表重建基于几何并查集（多页同名网络 v1 已按名合并，未命名网络按页隔离）；
  `format validate` 对上游旧板默认 lenient；DRC 尚未纳入确定性 verifier（claim 核对会指出缺证据）。
- 复现：`python examples\run_tc.py`（TC1–TC4）、`python examples\run_tc.py --only tc5`（本地参考板）、
  `python -m unittest discover -s tests -v`。

## 录制检查清单

- [ ] README 与视频均带 `#嘉立创EDA AI生态热身赛`
- [ ] 真实终端操作，不剪掉关键失败/恢复片段
- [ ] 结果与 `docs/ACCEPTANCE.md` 一致
- [ ] 结尾口播仓库地址：https://github.com/liukong404/JLC_NEW_BOY
