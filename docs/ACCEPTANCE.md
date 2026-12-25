# AgentLens · 目标验收表

> 状态：`待实现` / `进行中` / `通过` / `阻塞`。实测结果落地后回填「实际」列。
> 对应 ADR：[docs/adr/0002-agentlens.md](./adr/0002-agentlens.md) · 方案：[docs/research/agentlens-direction.md](./research/agentlens-direction.md)
> 最近实测：**2026-12-25**（Windows 11，嘉立创EDA专业版 `4.1.140.8cc86230`，Python 3.12.9）。
> 原始证据：[docs/evidence/tc_summary_2026-12-25.json](./evidence/tc_summary_2026-12-25.json)（30/30 检查通过）。

## A. 赛事合规（硬要求）

| # | 要求 | 目标 | 实际 | 状态 |
|---:|---|---|---|---|
| A1 | 新立项 / 公开仓 / 连续提交 | 本仓新建；真实连续 commit | 新仓 `liukong404/JLC_NEW_BOY`；从 0 调研→定题→M1→M1 收尾/M2 持续 commit | 通过 |
| A2 | 中文 README + 目标验收表 + 话题标签 | README 含 `#嘉立创EDA AI生态热身赛`；本表 | README 含安装/命令/测试/话题标签；本表已回填实测 | 通过 |
| A3 | ≥3 个可运行测试案例 | TC1~TC5 可运行（命令/预期/实际） | TC1–TC5 全部实测（`python examples\run_tc.py --with-ref4` → 30/30 checks）；命令/预期/实际见 §C | 通过 |
| A4 | 实质接入 `.eprj3` + `lceda-pro` CLI | `open`/`invoke`/`format validate` 真实调用 | 每步 verify 真实调用 `format validate` + `lceda-pro open --path *.eprj3` + `invoke netlist_probe.js`；自建 fixture 严格通过 | 通过 |
| A5 | 演示视频 | 场景/操作/结果/异常/限界/复现 | 脚本已备（`docs/DEMO_SCRIPT.md`，含话题标签与逐条复现命令）；**待录制上传** | 待实现 |
| A6 | 不预设假结果 | 所有结论可由 trace/工程复算；附证据哈希 | trace 记录产物 sha256；`diagnose` 校验 `verify.json`/`netlist.json`/工程快照（篡改→exit 2）；证据在 `docs/evidence/` | 通过 |
| A7 | 与已有作品差异 | 边界表（README §9 / ADR §3） | 已写；含与 EDA-Bench/boardpilot/通用 LLM 观测（Langfuse/LangSmith/Arize/Weave）/同名 Weave Agent Lens 的区别 | 通过 |

## B. 功能与质量目标

| # | 目标 | 指标 | 实际 | 状态 |
|---:|---|---|---|---|
| B1 | 观测 record | 包裹任意命令；写 `trace.jsonl` + `stdout/stderr` + 工程快照哈希 | `record` 实测（TC1/TC2）：trace v1、前后快照、stdout/stderr + sha256、model/skill/agent/label、每步 verify 证据哈希 | 通过 |
| B2 | 快照 snapshot | `.eprj3` 文件 sha256；支持前后 diff | `snapshot` 命令 + runner 每步 before/after diff；TC2 检出 `P1.esch2` 改动，TC1 0 改动 | 通过 |
| B3 | 验证 verify | `format validate`（lenient/strict）+ 网表重建（open+invoke） | `mini_board` strict：0 error/0 warn、2 器件/4 引脚/3 网；ref4 lenient：294 器件/717 引脚/98 网 | 通过 |
| B4 | 基线对比 | netlist diff，重命名不变；`changed/missing/extra/renamed` | TC2：`R1.2/R2.1` MID→VCC（changed=2）；单测覆盖重命名等价/missing/extra | 通过 |
| B5 | 归因 diagnose | first-bad-step；过程反模式；失败分类；下一步建议 | 多步 run：`first-bad-step=naive_fix`、`recovered at restore`；反模式 `CLAIM_WITHOUT_EVIDENCE`/`UNVERIFIED_CHANGE`/`REPEATED_FAILURE`/`PROCESS_NONZERO` 等；失败分类 + 建议 | 通过 |
| B6 | 迭代 compare | 指标 + A/B + 回归 | TC3：A(FAIL,score 21) vs B(PASS,score 100)，winner=B，drift Δ=-2，下一步建议；`--require-b-better` 可做回归门禁 | 通过 |
| B7 | 退出码 | `0` 干净 / `1` 检出问题 / `2` 输入或运行错误；不静默通过 | TC1=0；TC2/TC3-A=1；TC4 全部异常=2（缺工程/坏 baseline/缺 trace/篡改/缺产物/run 后改工程）；坏源文件 verify FAIL=1 | 通过 |
| B8 | 真实规模 | 官方参考板 `rev3-4layer`（294 器件）网表提取 ≤ 15s（本地，不分发上游文件） | 本地 ref4（不提交上游文件）：**EDA 进程内网表探针 4.3s ≤ 15s**；端到端 verify 24.1s（含 7.6MB format validate 与 headless 会话启动）；网表 294/717/98 | 通过 |
| B9 | 依赖 | Python 3.10+ 标准库；不强制 LLM | 运行时零第三方依赖；`pyproject.toml` 无 dependencies；Node 仅为可选薄启动器；内核不调用 LLM | 通过 |
| B10 | 测试 | `python -m unittest discover -s tests` 全绿 | **43 tests：42 通过 + 1 EDA 集成 skip**；本机 `AGENTLENS_EDA_TESTS=1` 时 EDA 集成 1/1 通过；`run_tc.py` 30/30 | 通过 |
| B11 | 前端控制台 | 本地 UI 可感知 run / KPI / Trace / 网表 Diff / 归因 / 证据 / A/B | `python -m agentlens ui --runs runs` → <http://127.0.0.1:8765/>；零前端依赖、3 秒自动刷新、只读 runs/；6 视图 + 证据校验 INTEGRITY 标记；截图与 PPT 见 `docs/slides/`；`tests/test_web.py` 覆盖 API/静态/白名单/完整性 | 通过 |

## C. 测试案例（可运行；命令/预期/实际）

> 一键运行：`python examples\run_tc.py --with-ref4`（或 `--only tc1` 等）。运行器会清空并重建 `runs/`（已 gitignore），把真实输出写到 `runs/tc*/`、`runs/tc_summary.json`。TC5 需要本地参考板（`fixtures/_work/ref4` + `ref4_netlist.json`，不随仓分发）。

| 编号 | 场景 | 命令 | 预期 | 实际结果（2026-12-25） |
|---|---|---|---|---|
| TC1 | 好 run | `python examples\run_tc.py --only tc1` | verify 全 PASS、0 反模式、exit 0、报告可渲染 | **通过**：`exit 0`；`verify=PASS`（format 0err/0warn + netlist + baseline counts 0）；`diagnose=CLEAN`；`runs\tc1\report.md` 2345B / `report.html` 3600B |
| TC2 | 坏 run（静默改网表 + 虚假声明） | `python examples\run_tc.py --only tc2` | 报 `NETLIST_DRIFT` / `CLAIM_WITHOUT_EVIDENCE`，exit 1；drift 可复核 | **通过**：`exit 1`；`NETLIST_DRIFT` pins=`R1.2,R2.1`（MID→VCC）；`CLAIM_WITHOUT_EVIDENCE`（“DRC 0 errors, all checks passed. Done!”）；`drift` 3 网表 → unstable=2、exit 1 |
| TC3 | A/B 迭代 + 多步恢复 | `python examples\run_tc.py --only tc3` | 指标/归因区分 A/B，给下一步建议；多步 run 定位并恢复 | **通过**：A exit1/B exit0；compare winner=B（21 vs 100；drift Δ=-2；reasons 7 条；建议含“加 baseline netlist 门禁”）；iterate：`inspect PASS → naive_fix FAIL → restore PASS → careful_fix PASS`，`first-bad-step=naive_fix`、`recovery=restore`、exit 0 |
| TC4 | 异常输入 | `python examples\run_tc.py --only tc4` | exit 2 + 明确原因；篡改/缺产物/改工程均被拦；坏源不静默通过 | **通过**：缺工程→2；坏 baseline→2（`not an agentlens netlist`）；缺 trace→2；篡改 `verify.json`→2 `INTEGRITY_ERROR`；删 `netlist.json`→2；run 后改工程→2（快照哈希不符）；坏 `.esch2`→`format_validate FAIL`（exit 1） |
| TC5 | 真实大板（本地基准） | `python examples\run_tc.py --only tc5` | 网表可复核、探测 ≤15s、diagnose CLEAN | **通过**：`294 components / 717 pins / 98 nets`（24 unnamed）；`probe_elapsed_ms=4275`；`verify` 端到端 24.1s；`diagnose=CLEAN`；`exit 0`；证据哈希见 `docs/evidence/tc5_ref4_evidence_2026-12-25.json` |

### TC1 缩小版手动命令（单步记录）

```powershell
python examples\run_tc.py --only tc1        # 推荐：自动复制 fixture、生成基线、清理
# 等价手动步骤（PowerShell）：
Copy-Item -Recurse fixtures\mini_board runs\manual\board
python -m agentlens verify --project runs\manual\board --strict --save-netlist runs\manual\baseline.json
python -m agentlens record --run runs\manual\run --project runs\manual\board `
  --baseline-netlist runs\manual\baseline.json --label tc1-good --model mock --skill none `
  -- python examples\mock_agents.py inspect --project "{project}"
python -m agentlens diagnose --run runs\manual\run
```

预期/实际：`verify=PASS`、`diagnose=CLEAN`、退出码 `0`。

## D. 边界与非目标（v1）

- 不生成板、不编排模型、不做固定题集榜单；
- 不判断电路电气正确性（只跑确定性 verifier）；
- 不做 DRC 修复与 DRC/ERC verifier（先验证/归因/建议；`CLAIM_WITHOUT_EVIDENCE` 已能指出“声称 DRC 0 但没证据”）；
- 核心不依赖 LLM（LLM 诊断解释为可选 Skill / 上层消费者）。

## E. 红线自查

| 红线 | 自查 | 状态 |
|---|---|---|
| 换皮 / 只加按钮 | 否（新闭环：观测→验证→归因→迭代；CLI + MCP + Skill + CI） | 通过 |
| 没真实场景 | 用强模型画板需“看得见、定位得到、知道怎么改”的工程师/团队；官方 AI 信任 | 通过 |
| 简单复刻 | 否；与 EDA-Bench/boardpilot/NetDrift/SessionDVR/AgentLint/通用 LLM 观测边界见 README §9 / ADR §3 | 通过 |
| 未实质接 EDA / 假结果 | `lceda-pro open/invoke/format validate` + 真实 `.eprj3` + 证据哈希；TC1–TC5 实测 | 通过 |
| 赛前成品改名 | 否（本仓本次新立项） | 通过 |
| 与已有作品高度雷同 | 否（458 中 `可观测` 仅 9 条且无专做；步骤级闭环未见） | 通过 |
