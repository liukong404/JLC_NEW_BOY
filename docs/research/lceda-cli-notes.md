# lceda-pro CLI 实测笔记（v4.1.140，2026-12-25）

> 环境：Windows 11，`E:\AI\lceda-pro\lceda-pro.exe`（`4.1.140.8cc86230`，不在 PATH）。
> 本文件记录 M0 实测到的可用命令、返回结构、真实数据与坑；后续命令以本机 `--help` / `doc` 为准。

## 1. 端点与会话

- `lceda-pro doctor` → `ok:true`，`connected:true`，`versionMatch:true`，`bridgeVersion:4.1.140.8cc86230`。
- `lceda-pro session list` 会同时列出**用户 GUI 打开的窗口**（`origin:user`, `headless:false`, `mode:ONLINE`）与 CLI 打开的窗口。
  - **规则**：不要干扰用户 GUI 会话；自建 session 用 `open --path`，用完 `session close --session <id>`。
- `lceda-pro open --path <project.eprj3>`（默认 headless）→ 返回 `sessionId`、`renderId`、`path`、`headless:true`、`mode:HALF_OFFLINE`。
  - 官方 294 器件参考板：`open` 返回约 1.7s；**项目异步加载**：立刻 `invoke` 时 `getCurrentProjectInfo()` 仍是 `null`，等待约 8s 后可用。
  - 工程路径用**短纯英文**：本机用 `E:\AI\check_board\fixtures\_work\ref4\prompt-badge-4layer.eprj3`（原路径含中文用户名，不冒险）。
- `session close --session <id>` → `status: closed`（列表里可能仍显示一条 closed 记录）。

## 2. `invoke`：在会话里跑 eda API（M0 关键）

```powershell
$exe = 'E:\AI\lceda-pro\lceda-pro.exe'
$r = & $exe open --path 'E:\AI\check_board\fixtures\_work\ref4\prompt-badge-4layer.eprj3' | Out-String
$sid = ($r | ConvertFrom-Json).value.sessionId
Start-Sleep -Seconds 8
& $exe invoke --session $sid --code-file .\probe.js --timeout 90000
```

- `invoke` 的代码是 **async 函数体**（`return` 返回结果），全局 `eda` 可用；`ok:true` 只代表代码跑了，业务结果自己校验。
- 长代码用 `--code-file`（Windows 命令行约 32KB 上限）；`--args` 通过 `__CLI__.args` 读取。
- 实测可用 API（headless、294 器件参考板）：
  - `eda.dmt_Project.getCurrentProjectInfo()` → `{name, uuid}`（加载完成后）
  - `eda.dmt_Schematic.getAllSchematicsInfo()` → `[{uuid,name}]`
  - `eda.dmt_Schematic.getAllSchematicPagesInfo()` → `[{uuid:'4eb6b3069cd84399', name:'P1', parent:'36a5769dfc1a7208'}]`
  - `eda.dmt_EditorControl.openDocument(page.uuid)` + 轮询 `eda.dmt_SelectControl.getCurrentDocumentInfo()`（`uuid` 匹配即就绪）
  - `eda.sch_PrimitiveComponent.getAll()` → **336**：`sheet:1, part:294, netflag:41`（294 个 part 全部带 `designator`）
  - `eda.sch_PrimitiveWire.getAll()` → **229** 条 polyline（`line` 扁平数组，4 个数一段；总段数 **1216**；`net` 为 EDA 缓存的网络名）
  - `eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(primitiveId)` → 引脚绝对坐标/编号/名字；总计 **758** 引脚

## 3. 网表重建（官方 `sch_Net.*` 恒空 → 几何重建）

算法（已在本机参考板跑通，见 M0 探针结果）：

1. 每条 wire 的相邻线段端点做并查集（`key(x,y)=round(2x)+'_'+round(2y)`）。
2. 每个 pin 若到任一 wire 线段距离 ≤ EPS（0.51）→ 与**该线段端点** union（**注意**：很多 pin 落在 wire 中段而非端点，只 union 端点会漏 164 个引脚）。
3. 重合 pin union（netport/netflag 直接落在 pin 上）。
4. 名字合并：`netflag` 组件的 `net/name` → 该坐标所在组；`wire.net` → 该 wire 所在组；**同名组合并**（EDA 里同名网络即同一网络）。
5. 结果（官方 294 器件参考板）：**758 引脚 / 98 个网络**（74 个有名字，24 个未命名）；最大网络 `GND:62`、`3V3:29`、`5V:25`、`LROW0..7:17`、`RROW0..7:17`、`COL0..31:9`；24 个引脚未触线（单引脚网络，待人工确认是否 NC/装饰）。
6. 全程 `open` + `invoke` 约 3~6s（含 3 次 API 取数 + JS 并查集）。

> 结论：**不必依赖 `sch_Net.*`**；CLI `open + invoke` 可以得到真实、可复核的 (refdes,pin)→net 网表，作为 NetDrift 的网表来源之一（另一路：离线解析 `.esch2` 源，作为无 EDA 时的备选/对照）。

## 4. `format validate` 与真实上游数据的坑

```powershell
& $exe format validate --file .\ref4\sch\Schematic1\P1.esch2 --max-problems 3
```

- 官方参考板 `P1.esch2`：7.6MB、51412 行、58 个 DOCHEAD、SCH_PAGE 49063 条记录、13585 atoms。
- **严格模式返回 `ok:false`：7 个 `SCHEMA_REQUIRED`（TEXT 缺 `strikeout`）+ 1 warning `CRLF_DETECTED`**。
  - 这是上游参考板用较旧版本/工具生成导致的“必填字段缺失”，EDA 仍能打开（`open` 成功）。
  - **我们的工具不能因为 `format validate` 严格失败就拒绝真实工程**；对外部真实工程用 `--lenient`/自建解析；**我们自建的夹具**必须严格通过 `format validate --fail-on-problem`。
- `format validate --help`：`--fail-on-problem` 可作 CI 退出码门禁；`--lenient` 把缺必填降为 warning（给旧工程用）。

## 5. 其他实测 / 环境

- `lceda-pro doc format --search <kw>` 可查格式，例如 `TPcbFpcFill`（补强板：`material`、`thickness`(mm)、`path`）、`TPcbFill`（`layerId=12` 表示槽孔）、`TPanelize`（拼板：row/col/邮票孔/工艺边/阴阳板）。
- 环境里**没有任何 LLM API key**（`*_API_KEY/*_TOKEN/OPENAI/...` 均为空）→ 本次参赛选确定性工具路线是现实选择。
- 全局 git 配置了 `http.proxy=http://127.0.0.1:7890`，但该代理当前不可达；GitHub 直连可用：`git -c http.proxy= -c https.proxy= ...`。
- 官方参考仓库 `easyeda/using-easyeda-cli-to-design-pcb-with-ai` 无 LICENSE 文件 → **不把 `board/rev3-4layer/` 打进本仓**，仅本地 M0/基准；测试夹具用自建小工程。
- 上游参考板：`board/rev3-4layer/`（`.eprj3` 2.6KB、`P1.esch2` 7.6MB、`PCB1.epcb2` 5.0MB、`Panel1.epan2` 257B）。

## 6. M0 结论

- `lceda-pro open + invoke` 提取真实 294 器件板网表**可行**（98 网 / 758 引脚，3~6s）。
- 严格 `format validate` 对上游真实板不通过（旧版字段缺失）；夹具需自建并严格通过。
- 下一步 M1：把探针代码收进 `netdrift/`（`extract` / `compare` / `drift`），加自建 fixtures 与 TC1~TC5。
