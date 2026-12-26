# AgentLens 视频口播稿 & 剪辑脚本

> 配套演示文稿：`docs/slides/AgentLens-演示文稿.pptx`（14 页，16:9，深色主题；PPT 备注栏已写每页口播要点）
> 预览图：`docs/slides/preview/slide01.png … slide14.png`
> 目标成片：**5–6 分钟**；发布话题/简介必须保留：`#嘉立创EDA AI生态热身赛`
> 录制前先跑 `python examples\run_tc.py --with-ref4`，再开 `python -m agentlens ui --runs runs`（默认 <http://127.0.0.1:8765/>）。

---

## 一、时间线（建议成片结构）

| 段落 | 页 | 时长 | 画面 | 目的 |
|---|---|---|---|---|
| 开场 | 01 | 0:00–0:25 | PPT 封面 | 一句话定位 + 话题标签 |
| 问题 | 02 | 0:25–0:55 | PPT | 官方教程原话 + 三个风险，立住“为什么需要” |
| 定位/边界 | 03–04 | 0:55–1:45 | PPT | 不是生成器/harness；闭环 + 证据链 |
| 真实验证 | 05 | 1:45–2:25 | PPT（可叠 2s 终端 `format validate`） | 实质接入 `.eprj3` + `lceda-pro`；网表算法 + 数字 |
| 前端总览 | 06 | 2:25–3:00 | **切控制台实录**：`tc2/run` 概览 | 让评审“看见”产品形态 |
| Demo 1 | 07 | 3:00–3:45 | PPT + 控制台实录：tc1、tc2 网表 Diff/归因 | 定位到 pin + 抓虚假声明 |
| Demo 2 | 08 | 3:45–4:35 | PPT + 控制台实录：A/B 对比、tc3_iter Trace | 闭环：A/B + first-bad-step 恢复 |
| Demo 3 | 09 | 4:35–5:10 | PPT + 控制台实录：tc4/tampered_run 证据页 | 证据完整性 / 异常处理 |
| 真实规模 | 10 | 5:10–5:40 | PPT + 控制台：tc5 网表页 | 294/717/98、4.3s、30/30、31/31、83 tests |
| 生态/对标 | 11–12 | 5:40–6:15 | PPT | CLI/MCP/Skill/Node/CI；外部对标与差异 |
| 限界/收尾 | 13–14 | 6:15–6:45 | PPT | 诚实边界 + 下一步 + 仓库地址 + 话题标签 |

> 如果成片要压到 5 分钟：保留 01、02、03、05、06、07、08、09、14；把 04/10/11/12/13 压成一句话或剪掉（口播稿里已标“可剪”）。

---

## 二、逐页口播稿（可直接念）

### 01 · 封面（约 25s）
强模型已经会画板了，“生成”不再稀缺；真正稀缺的是验证、过程可信和迭代能力。
AgentLens 就是 AI 硬件设计的可观测性与迭代闭环：像黑匣子一样记录任意 Agent 用 lceda-pro 画板的全过程，用确定性验证器判 PASS/FAIL，把失败归因到具体步骤，再用 A/B 对比证明改动有效。
我们参加的是工具生态赛道，交付的是 CLI、MCP、Agent Skill、CI，以及一个本地可观测性控制台。

### 02 · 问题（约 30s）
官方教程自己就提醒过：“AI 生成的原理图需要人工检查……每次生成的网表和 BOM 也可能不一样。”
这说明三个具体风险：第一，它说 DRC 0、接对了，谁证明？第二，静默改网表、失败后继续叠改、没跑过的验证写进汇报；第三，改完怎么证明真的变好？
AgentLens 把这三个问题收敛成一条可复算的 trace：它改了什么、验证是否通过、哪一步坏了、下一次怎么改、改完是否更好。

### 03 · 定位（约 25s）
AgentLens 不是又一个生成器，也不替代 harness，而是任意 Agent 的可观测性与验证层。
我们做四件事：观测、验证、归因、迭代；交付形态是 CLI、MCP、Skill、CI 和本地控制台。
不做的也很明确：不生成板、不编排模型、不做固定题集榜单、不判断电气正确性，核心不依赖 LLM。
和 EDA-Bench 的考试榜单不同，和绑定自家生成器的 boardpilot 不同，和评回答与 token 的通用 LLM 观测也不同——我们评的是工程产物对不对。

### 04 · 闭环（约 30s / 可剪）
一条 trace 贯穿四步：观测记录每一步命令、快照哈希和输出；验证用真实 lceda-pro 跑 format validate、网表重建、基线 diff；归因定位 first-bad-step、过程反模式、失败分类和证据完整性；迭代用 compare 做 A/B、drift 看稳定性、report 导出确定性报告。
底部是证据链：从 run_start 到 run_end，verify 事件记录产物 sha256；篡改产物或 run 后改工程，直接 INTEGRITY_ERROR、exit 2。

### 05 · 真实验证（约 40s）
这里全部是真实调用：format validate 做结构与跨引用校验；open .eprj3 后在编辑器里 invoke 网表探针。
探针用几何并查集：wire 端点并查集、引脚到线段最近点（因为 pin 常落在导线中段）、重合引脚和同名网络合并；netflag 只供名不计器件，未连接引脚保留为单脚 unnamed 网络。
左下是自建 fixture：严格 0 error / 0 warn，2 器件 4 引脚 3 网。
右边是本地 294 器件参考板：717 引脚、98 网，EDA 进程内探针 4.3 秒。
最后一道闸是证据完整性：产物哈希或工程快照不一致，直接 exit 2。

### 06 · 前端（约 35s）
这是本轮新增的本地可观测性控制台：一条命令 `python -m agentlens ui --runs runs` 启动，零前端依赖、只读 runs 证据、3 秒自动刷新。
左边是 run 列表和过滤；顶部是 verify、diagnose、证据校验和 score，以及一句话结论；六个视图覆盖概览、Trace 时间线、网表 Diff、归因、证据和 A/B 对比。
它不重新跑 EDA，只展示已记录的证据，所以离线可看、可复算；静态报告也能导出 Markdown / HTML。

**（建议在此后插入 5–8 秒控制台实录：点击 `tc2-naive` → 概览 → 网表 Diff → 归因，鼠标略过 R1.2 / R2.1 与 CLAIM_WITHOUT_EVIDENCE。）**

### 07 · Demo 1：TC1 vs TC2（约 45s）
左上是好 run TC1：只读分析 + 基线，verify PASS、diagnose CLEAN、score 100、exit 0。
右上是坏 run TC2：Agent 静默把 MID 改成了 VCC，还在 stdout 里写“DRC 0 errors, all checks passed”。
AgentLens 通过真实网表 diff 定位到 R1.2、R2.1 两个 pin 从 MID 变成 VCC；同时声明核对发现没有任何 drc 证据，于是同时报 NETLIST_DRIFT 和 CLAIM_WITHOUT_EVIDENCE，exit 1。
这就是“看得见、定位得到”。

### 08 · Demo 2：A/B + 恢复（约 50s）
A 是 naive 策略，改坏网表；B 是带 netlist 门禁的 careful 策略。
compare 直接给出 winner B：score 21 对 100，drift pins 从 2 降到 0，列了 7 条差异原因和下一步建议，比如 A 必须在修改源文件后带 baseline 跑 verify。
右边是多步 harness：inspect 通过，naive_fix 第一次失败、first-bad-step 精确标红；restore 回滚后恢复为绿；careful_fix 通过，最终 exit 0。
观测、验证、归因、迭代，在一个真实多步 run 里闭环。

### 09 · Demo 3：证据篡改与异常（约 35s）
左图是篡改 verify.json 之后的界面：文件里还写着 PASS，但 sha256 与 trace 记录不一致，证据校验失败，diagnose 返回 INTEGRITY_ERROR、退出码 2，分数也不再显示 100。
右侧是 TC4 的全部检查：缺工程、坏 baseline、缺 trace、缺 netlist.json、run 后改工程、坏源文件。
退出码严格区分：0 干净、1 检出问题、2 输入/运行/证据完整性错误——绝不静默通过。

### 10 · 真实规模与证据（约 30s / 可剪）
TC5 用本地 294 器件官方参考板做基准，不随仓库分发：294 器件、717 引脚、98 网；EDA 进程内探针 4.3 秒，端到端 verify 24.1 秒。
TC1–TC5 共 30 项检查全部通过；3+5 与 SQLite/检索一键验收 31/31（手册→知识卡→Board Handbook、Skill 自进化、DB 校验、语义检索双门禁提案）；单测 83 个，82 通过加 1 个 EDA 集成默认跳过，本机开启后 1/1 通过。真实参考板 ref4 上用真实厂商手册验证：原始板 0 FAIL、注入 5 缺陷 5/5、FT 引脚 5V 上拉不误报。
所有证据和报告样例都在 docs/evidence，三条命令即可复现。

### 11 · 生态接入（约 35s）
交付形态是：一个零依赖 Python CLI（含 docs/handbook/skill/db/search 等子命令）；一个 MCP stdio server，10 个工具（含 SQLite 查询、语义检索、门禁提案），Agent 在声明完成前调用 verify 和 diagnose；一个可自进化 Agent Skill（v0.3.0，9 规则/3 条哈希链账本），明确“先验证再声明、失败回滚”；一个 Node 薄启动器；以及 Ubuntu/Windows 双平台 CI。
为什么用 Python：核心是确定性验证与归因，标准库零依赖、离线可复现；JS 只用于 lceda-pro invoke 内部探针。Node/TS 宿主可以通过启动器或 MCP 直接接入。

### 12 · 外部对标（约 30s / 可剪）
我们借了成熟实践：Langfuse 的 trace/observation 层级与稳定命名，LangSmith 的离线评测与 A/B，Arize Phoenix 的 code evaluator 优先，AgentOps 论文的生命周期证据留存，事件命名对齐 OTel GenAI 约定。
区别在于：通用工具评“回答好坏、成本、延迟”；AgentLens 评“工程产物对不对、哪一步坏了、改完是否更好、证据能否复算”，且离线零依赖。Weave 也有同名 Agent Lens 产品，领域不同，README 已声明。

### 13 · 限界与下一步（约 30s）
边界我们如实写：不判电气正确性；DRC/ERC 还没进确定性 verifier；多页未命名网络按页隔离；端到端耗时主要在 EDA 会话启动；默认向量是离线 hashed n-gram（非神经网络语义），只负责召回/提议，结论必须过逐字引用门禁与回归门禁；ref4 产物不入仓。
下一步：接 `sch_Drc.check` 做可选 DRC verifier；做真实 LLM 的 A/B 多厂商对照；接真实本机/API 嵌入（接口已留）；会话复用让 verify 更快；更多真实板手册验证。

### 14 · 收尾（约 20s）
AgentLens 让每个 AI 画板的 run 都看得见、验得了、改得对。
我们不是和模型比生成，而是把验证、过程可信和迭代变成确定性事实，让强模型真正可被信任、可被持续优化。
仓库、README、验收表、测试证据和复现命令都已公开。谢谢评审。

---

## 三、录屏与剪辑建议

### 素材准备（录前 1 分钟）
1. 终端：`cd E:\AI\check_board`；`python examples\run_tc.py --with-ref4`（约 2–3 分钟；产出 9 个 run 与 `runs/tc_summary.json`）。
2. 启动控制台：`python -m agentlens ui --runs runs`，浏览器打开 <http://127.0.0.1:8765/>（建议全屏 1920×1080，浏览器缩放 100%）。
3. 备用终端窗口：演示 `python -m agentlens doctor`、`python -m agentlens compare runs\tc3_a\run runs\tc3_b\run`、`python -m agentlens diagnose --run runs\tc2\run`。

### 控制台演示路线（每段 5–10 秒，录屏一次后剪辑）
- 总览：`?run=tc2%2Frun&tab=overview` → 鼠标略过 KPI 与“一句话结论”。
- 网表 Diff：点 **网表 Diff** → 停 3 秒在 `R1.2 / R2.1  MID → VCC`。
- 归因：点 **归因** → 停 3 秒在 `CLAIM_WITHOUT_EVIDENCE` 与 stdout 引用。
- A/B：点 **A/B 对比** → 选择 A=`tc3_a/run`、B=`tc3_b/run` → 点“运行对比” → 停 4 秒在 `Winner: B 100 vs 21` 与建议。
- 恢复：左侧点 `tc3-iterate` → **Trace 时间线** → 停 4 秒在红框 `naive_fix first-bad-step` 与绿框 `restore recovered here`。
- 证据：左侧点 `tc4/tampered_run` → **证据** → 停 4 秒在红色 `INTEGRITY_ERROR`。
- 规模：左侧点 `tc5-ref4-294parts` → **网表 Diff** → 停 2 秒在 `294 / 717 / 98`。

### 剪辑节奏
- 形式 A（推荐）：PPT 讲观点 → 切真实控制台操作 → 回 PPT 给结论；屏幕右下角可常驻 PPT 页码。
- 形式 B：全程 PPT + 画中画（左上角小窗放控制台/终端），Demo 段放大操作窗口。
- 高光镜头（务必保留）：① TC2 stdout 虚假声明被抓；② A/B `Winner: B`；③ `first-bad-step` 红框 + `recovered` 绿框；④ `INTEGRITY_ERROR` 红条。
- 音频：口播 + 轻量键盘/点击音（可选）；语速平稳，重点数字放慢：`294 / 717 / 98`、`4.3 秒`、`30/30`、`31/31`、`83 tests`、`0 dependencies`。
- 片头/片尾字幕都带：`#嘉立创EDA AI生态热身赛`；片尾加仓库地址 `github.com/liukong404/JLC_NEW_BOY`。
- 成片分辨率 1920×1080（16:9）；发布标题/简介保留话题标签；简介附三条复现命令。

### 复现命令（可放在视频简介）
```powershell
python examples\run_tc.py --with-ref4
python -m unittest discover -s tests -v
python -m agentlens ui --runs runs
```

### 注意
- 不要展示 `fixtures/_work/ref4` 的源文件内容（上游无 LICENSE，仅本地基准）；只展示统计、耗时与证据哈希。
- 录屏前关掉无关窗口/通知；不要露 API key（本项目也不需要）。
- 若重跑 TC：`runs/` 会重建；控制台 3 秒内自动刷新，无需重启。
- 修改文案/数据后重新生成 PPT：`python tools\build_slides.py`（需要 `python-pptx` 与 `Pillow`，见脚本头部说明；本仓库运行时不依赖它们）。
