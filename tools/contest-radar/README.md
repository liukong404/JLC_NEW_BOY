# Contest Radar · 嘉立创EDA AI生态热身赛参赛作品雷达

扫描 GitHub 上带 `#嘉立创EDA AI生态热身赛` 话题的参赛仓库，统计作品分布，用于竞品调研与选方向。

## 用法

```bash
# 基础扫描（未登录时 GitHub 搜索限流 10 次/分钟，会自动等待）
python tools/contest-radar/contest_radar.py

# 强制重新拉取 README（忽略缓存）
python tools/contest-radar/contest_radar.py --no-cache

# 有 token 时更快（也可先执行 gh auth login，脚本会自动调用 gh auth token）
$env:GH_TOKEN="ghp_xxx"; python tools/contest-radar/contest_radar.py --max-pages 8

# 同时导出未命中标签的候选仓库
python tools/contest-radar/contest_radar.py --include-unverified
```

## 输出

默认写到 `docs/research/contest-radar/`：

- `index.html`：**自包含** HTML 浏览页（内嵌数据，离线可用）：搜索、分类/赛道/星标筛选、排序、分页、一键跳 GitHub / 主页
- `contest-repos.json`：已校验参赛仓库元数据（star、描述、赛道、功能分类、标签命中位置）
- `contest-repos.md`：可读报告（赛道分布、功能分类、作品表）
- `candidates-unverified.json`：候选但 README/描述中未命中标签的仓库（`--include-unverified`）
- `cache/readmes/`：README 缓存（已 gitignore），便于二次分析

### 生成 HTML 浏览页

```bash
python tools/contest-radar/contest_radar.py      # 先刷新数据
python tools/contest-radar/build_viewer.py       # 生成 index.html
```

直接双击打开 `docs/research/contest-radar/index.html` 即可，无需服务器或网络。

## 判定逻辑

- **候选**：三组 GitHub 仓库搜索（`... in:readme`、官方全称 `... in:readme`、默认搜索）合并去重
- **验证**：README / description / topics 中必须命中
  `嘉立创EDA AI生态热身赛` 或 `AI驱动硬件开发工具生态热身赛`（允许空格变化）
- **赛道**：README 中出现 `AI Agent 赛道` / `工具生态` 等显式表述
- **分类**：基于仓库名 + 描述（无描述时取 README 开头前 1500 字）关键词命中，可多选；为启发式统计，不等于官方赛道

## 局限

- 仅覆盖 GitHub 上带话题的仓库；未打标签的参赛作品不会出现
- 未登录搜索 API 限流严格（10 次/分钟），含 5 页 `in:readme` 搜索时整个扫描约 1~2 分钟
- 话题由参赛者自行填写，存在未提交/后续补标签的情况，报告时间为快照
