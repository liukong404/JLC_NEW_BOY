# 演示材料（PPT + 口播稿 + 前端截图）

| 文件 | 说明 |
|---|---|
| `AgentLens-演示文稿.pptx` | 14 页 16:9 深色主题 PPT（已写入每页备注口播要点） |
| `talk-track.md` | 逐页口播稿 + 时间线 + 控制台录屏路线 + 剪辑建议（**录视频看这个**） |
| `preview/slide01.png … slide14.png` | PPT 预览图（PowerPoint 导出，1600×900） |
| `assets/ui-*.png` | 控制台真实截图（由本机 `python -m agentlens ui --runs runs` 生成，Edge headless 截图） |

## 怎么用
1. 先复现数据：`python examples\run_tc.py --with-ref4`（约 2–3 分钟）。
2. 打开控制台：`python -m agentlens ui --runs runs` → <http://127.0.0.1:8765/>。
3. 按 `talk-track.md` 的“控制台演示路线”录屏；用 `AgentLens-演示文稿.pptx` 串讲。
4. 发布时标题/简介带 `#嘉立创EDA AI生态热身赛`，简介附复现命令。

## 重新生成 PPT
`tools/build_slides.py` 是可选构建脚本（仓库运行时**不依赖** `python-pptx`）：

```powershell
uv venv $env:TEMP\pptxvenv --python python
uv pip install --python $env:TEMP\pptxvenv\Scripts\python.exe python-pptx pillow
& $env:TEMP\pptxvenv\Scripts\python.exe tools\build_slides.py
```

重新截控制台图（需要 Edge + 已启动 UI）：

```powershell
$edge = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
& $edge "--headless=new" "--disable-gpu" "--hide-scrollbars" "--window-size=1600,1150" `
  "--virtual-time-budget=9000" "--screenshot=docs\slides\assets\ui-tc2-overview.png" `
  "http://127.0.0.1:8765/?run=tc2%2Frun&tab=overview"
```

> 截图里的 run 来自 `examples/run_tc.py`（TC1–TC5）；`fixtures/_work/ref4` 上游参考板不随仓分发，界面仅展示其统计与证据哈希。
