"""Build docs/slides/AgentLens-演示文稿.pptx (opt-in tooling; needs python-pptx + Pillow).

Example (uv):
    uv venv %TEMP%\\pptxvenv --python python
    uv pip install --python %TEMP%\\pptxvenv\\Scripts\\python.exe python-pptx pillow
    %TEMP%\\pptxvenv\\Scripts\\python.exe tools\\build_slides.py
"""

from __future__ import annotations

import os

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SLIDES_DIR = os.path.join(ROOT, "docs", "slides")
ASSETS = os.path.join(SLIDES_DIR, "assets")
OUT = os.path.join(SLIDES_DIR, "AgentLens-演示文稿.pptx")

BG = "0B1020"
PANEL = "131C33"
PANEL2 = "0E1629"
BORDER = "243252"
TEXT = "E6EDF7"
MUTED = "93A3BD"
DIM = "6B7C99"
ACCENT = "818CF8"
CYAN = "22D3EE"
GREEN = "34D399"
RED = "F87171"
AMBER = "FBBF24"
VIOLET = "A78BFA"
CN = "Microsoft YaHei"
MONO = "Consolas"

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]
TOTAL = 14
_slide_no = 0


def rgb(hexstr: str) -> RGBColor:
    return RGBColor.from_string(hexstr.lstrip("#"))


def set_font(run, size=14, bold=False, color=TEXT, mono=False, italic=False):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = rgb(color)
    run.font.name = MONO if mono else CN
    rPr = run._r.get_or_add_rPr()
    ea = rPr.find(qn("a:ea"))
    if ea is None:
        ea = rPr.makeelement(qn("a:ea"), {})
        rPr.append(ea)
    ea.set("typeface", CN)


def add_rect(slide, x, y, w, h, fill=None, line=None, radius=None, line_w=1.0):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if radius:
        try:
            shp.adjustments[0] = radius
        except Exception:
            pass
    if fill:
        shp.fill.solid()
        shp.fill.fore_color.rgb = rgb(fill)
    else:
        shp.fill.background()
    if line:
        shp.line.color.rgb = rgb(line)
        shp.line.width = Pt(line_w)
    else:
        shp.line.fill.background()
    shp.shadow.inherit = False
    shp.text_frame.word_wrap = True
    return shp


def add_para(tf, runs, first=False, align=PP_ALIGN.LEFT, space_before=0, space_after=4, line_spacing=1.12, level=0):
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    p.alignment = align
    p.space_before = Pt(space_before)
    p.space_after = Pt(space_after)
    p.line_spacing = line_spacing
    p.level = level
    if isinstance(runs, str):
        runs = [(runs, {})]
    for text, style in runs:
        r = p.add_run()
        r.text = text
        set_font(
            r,
            size=style.get("size", 14),
            bold=style.get("bold", False),
            color=style.get("color", TEXT),
            mono=style.get("mono", False),
            italic=style.get("italic", False),
        )
    return p


def textbox(slide, x, y, w, h, runs, size=14, color=TEXT, bold=False, mono=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, line_spacing=1.12):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    if isinstance(runs, str):
        runs = [(runs, {"size": size, "bold": bold, "color": color, "mono": mono})]
    add_para(tf, runs, first=True, align=align, line_spacing=line_spacing)
    return tb


def shape_text(shp, lines, anchor=MSO_ANCHOR.TOP, margin=0.14, align=PP_ALIGN.LEFT):
    tf = shp.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(margin)
    tf.margin_right = Inches(margin)
    tf.margin_top = Inches(margin * 0.75)
    tf.margin_bottom = Inches(margin * 0.6)
    tf.vertical_anchor = anchor
    for i, runs in enumerate(lines):
        add_para(tf, runs, first=(i == 0), align=align, space_after=3, line_spacing=1.1)
    return shp


def card(slide, x, y, w, h, lines, fill=PANEL, line=BORDER, radius=0.07, accent=None, margin=0.16):
    shp = add_rect(slide, x, y, w, h, fill=fill, line=line, radius=radius)
    if accent:
        add_rect(slide, x, y + 0.12, 0.055, h - 0.24, fill=accent, radius=0.5)
    shape_text(shp, lines, margin=margin)
    return shp


def add_image(slide, name, x, y, w, h, border=True):
    path = os.path.join(ASSETS, name)
    iw, ih = Image.open(path).size
    scale = min(w / iw, h / ih)
    dw, dh = iw * scale, ih * scale
    left = x + (w - dw) / 2
    top = y + (h - dh) / 2
    pic = slide.shapes.add_picture(path, Inches(left), Inches(top), Inches(dw), Inches(dh))
    if border:
        pic.line.color.rgb = rgb(BORDER)
        pic.line.width = Pt(1.25)
    return pic


def new_slide(notes: str = ""):
    global _slide_no
    s = prs.slides.add_slide(BLANK)
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = rgb(BG)
    _slide_no += 1
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s


def header(slide, kicker: str, title: str):
    textbox(slide, 0.6, 0.32, 9.5, 0.3, [(kicker, {"size": 11, "bold": True, "color": ACCENT})])
    textbox(slide, 0.6, 0.6, 12.0, 0.62, [(title, {"size": 25, "bold": True, "color": TEXT})])
    add_rect(slide, 0.62, 1.27, 0.85, 0.05, fill=CYAN, radius=0.5)
    textbox(slide, 11.6, 0.36, 1.15, 0.3, [(f"{_slide_no:02d} / {TOTAL:02d}", {"size": 10, "color": DIM, "mono": True})], align=PP_ALIGN.RIGHT)


def footer(slide):
    add_rect(slide, 0.6, 7.06, 12.13, 0.012, fill=BORDER)
    textbox(slide, 0.6, 7.12, 7.0, 0.24, [("AgentLens  ·  #嘉立创EDA AI生态热身赛", {"size": 9, "color": DIM})])
    textbox(slide, 7.4, 7.12, 5.32, 0.24, [("github.com/liukong404/JLC_NEW_BOY", {"size": 9, "color": DIM, "mono": True})], align=PP_ALIGN.RIGHT)


def pill(slide, x, y, w, h, text, color=ACCENT, size=10.5, fill=None):
    shp = add_rect(slide, x, y, w, h, fill=fill or "182242", line=color, radius=0.5)
    shape_text(shp, [[(text, {"size": size, "bold": True, "color": color})]], anchor=MSO_ANCHOR.MIDDLE, margin=0.08, align=PP_ALIGN.CENTER)
    return shp


# ---------------------------------------------------------------- 1 cover
s = new_slide(
    "开场（约 25 秒）。口播：强模型已经会画板了，‘生成’不再稀缺；真正稀缺的是验证、过程可信和迭代能力。"
    "AgentLens 就是 AI 硬件设计的可观测性与迭代闭环：像黑匣子一样记录 Agent 用 lceda-pro 画板的全过程，"
    "用确定性验证器判 PASS/FAIL，把失败归因到具体步骤，再通过 A/B 对比证明改动有效。"
    "我们参加的是工具生态赛道，交付的是 CLI / MCP / Agent Skill / CI 与一个本地可观测性控制台。"
)
# decorative rings
for i, (r, col, wd) in enumerate([(1.35, ACCENT, 3.0), (0.92, CYAN, 2.0), (0.45, ACCENT, 2.5)]):
    cx, cy = 10.9, 3.5
    o = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx - r), Inches(cy - r * 0.82), Inches(2 * r), Inches(2 * r * 0.82))
    o.fill.background()
    o.line.color.rgb = rgb(col)
    o.line.width = Pt(wd)
    o.shadow.inherit = False
core = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(10.74), Inches(3.22), Inches(0.32), Inches(0.32))
core.fill.solid()
core.fill.fore_color.rgb = rgb(ACCENT)
core.line.fill.background()
core.shadow.inherit = False
for (x, y, w, h) in [(10.9, 2.15, 0.03, 1.05), (10.9, 3.87, 0.03, 1.05), (8.75, 3.5, 1.95, 0.03), (11.12, 3.5, 1.95, 0.03)]:
    add_rect(s, x, y, w, h, fill=ACCENT, radius=0.5)
pill(s, 0.8, 1.18, 3.65, 0.4, "工具生态赛道  ·  CLI / MCP / Agent Skill / CI", CYAN, 11)
textbox(s, 0.8, 1.85, 7.6, 1.0, [("AgentLens", {"size": 54, "bold": True, "color": TEXT})])
textbox(s, 0.8, 2.95, 7.6, 0.6, [("AI 硬件设计的可观测性与迭代闭环", {"size": 25, "bold": True, "color": TEXT})])
textbox(s, 0.8, 3.72, 7.6, 0.45, [("观测  →  验证  →  归因  →  迭代", {"size": 22, "bold": True, "color": CYAN})])
textbox(s, 0.8, 4.35, 7.6, 0.45, [("给 AI Agent 的画板过程装上黑匣子、裁判、归因与迭代教练", {"size": 14, "color": MUTED})])
pill(s, 0.8, 5.05, 3.35, 0.42, "#嘉立创EDA AI生态热身赛", ACCENT, 12)
textbox(s, 0.8, 5.72, 7.6, 0.35, [("确定性内核  ·  零第三方依赖  ·  不依赖 LLM / API key", {"size": 12.5, "color": MUTED})])
textbox(s, 0.8, 6.28, 7.6, 0.32, [("github.com/liukong404/JLC_NEW_BOY", {"size": 12, "color": DIM, "mono": True})])
textbox(s, 0.8, 6.78, 7.6, 0.3, [("2026-12-25  ·  中文 README + 目标验收表 + 5 个可运行测试案例", {"size": 10.5, "color": DIM})])

# ---------------------------------------------------------------- 2 problem
s = new_slide(
    "问题（约 30 秒）。先引用官方教程自己的提醒：‘AI 生成的原理图需要人工检查，每次生成的网表和 BOM 可能不一样。’"
    "这就说明：模型越强，生成越便宜，但验证、过程可信、迭代更稀缺。"
    "三个具体风险：第一，它说 DRC 0、接对了，谁证明？第二，静默改网表、失败后继续叠改、没跑过的验证写进汇报；"
    "第三，改完怎么证明真的变好？AgentLens 把这三个问题收敛成一条可复算的 trace。"
)
header(s, "01 · 问题", "生成不再稀缺，稀缺的是验证、过程可信与迭代")
q = add_rect(s, 0.6, 1.52, 12.13, 0.86, fill=PANEL, line=BORDER, radius=0.08)
add_rect(s, 0.6, 1.66, 0.06, 0.58, fill=AMBER, radius=0.5)
shape_text(q, [
    [("“AI 生成的原理图需要人工检查……每次生成的网表和 BOM 也可能不一样。”", {"size": 15, "bold": True, "color": "FDE68A"})],
    [("—— 官方教程《用嘉立创EDA CLI + AI 设计 PCB》· 已知问题", {"size": 10.5, "color": MUTED})],
], margin=0.24)
cards = [
    ("它说“DRC 0 / 接对了”，\n真的对吗？", "需要确定性 verifier：format validate、真实网表重建、基线 diff，以及可复核证据。", RED),
    ("静默改网表 / 失败后继续叠改 /\n没跑过却说通过", "需要过程反模式检测、first-bad-step 定位、stdout 声明与证据核对。", AMBER),
    ("上一版为什么失败？\n改完怎么证明变好？", "需要 A/B 指标（first-pass、drift、失败分类、反模式）+ 下一步建议 + 回归。", CYAN),
]
for i, (t, b, col) in enumerate(cards):
    x = 0.6 + i * 4.1
    c = add_rect(s, x, 2.62, 3.93, 2.3, fill=PANEL, line=BORDER, radius=0.08)
    add_rect(s, x, 2.78, 0.06, 1.98, fill=col, radius=0.5)
    shape_text(c, [
        [(f"0{i + 1}", {"size": 11, "bold": True, "color": col, "mono": True})],
        [(t, {"size": 15.5, "bold": True, "color": TEXT})],
        [(" ", {"size": 4})],
        [(b, {"size": 11.5, "color": MUTED})],
    ], margin=0.26)
band = add_rect(s, 0.6, 5.25, 12.13, 1.35, fill="101B33", line=BORDER, radius=0.08)
shape_text(band, [
    [("AgentLens 的回答：", {"size": 14, "bold": True, "color": ACCENT}), ("让每个 Agent run 都有一条可复算的 trace：", {"size": 14, "color": TEXT})],
    [("它改了什么（sha256） → 验证是否通过（真实 lceda-pro） → 哪一步坏了、为什么 → 下一次怎么改、改完是否真的更好。", {"size": 12.5, "color": MUTED})],
    [("不靠模型自述，不预设结果；篡改产物或工程改动会让证据校验直接失败（exit 2）。", {"size": 11.5, "color": "C7D2FE"})],
], margin=0.28)
footer(s)

# ---------------------------------------------------------------- 3 positioning
s = new_slide(
    "定位与边界（约 25 秒）。AgentLens 不是另一个生成器，也不是要替代 harness；它是任意 Agent 的可观测性与验证层。"
    "左边是我们做的四件事：观测、验证、归因、迭代，以及控制台、MCP、Skill、CI 这些交付形态。"
    "右边是不做的：不生成板、不编排模型、不做固定题集榜单、不判断电气正确性、核心不依赖 LLM。"
    "和已有作品的区别：EDA-Bench 是考试和榜单；boardpilot 绑定自家生成器；NetDrift 已经被吸收成我们的一个 verifier；"
    "通用 LLM 观测工具评的是回答和成本，我们评的是工程产物对不对。"
)
header(s, "02 · 定位", "不是又一个生成器：AI 画板过程的黑匣子 + 裁判 + 迭代教练")
left = add_rect(s, 0.6, 1.52, 6.0, 4.35, fill=PANEL, line=BORDER, radius=0.07)
shape_text(left, [
    [("AgentLens 做什么", {"size": 15, "bold": True, "color": GREEN})],
    [("① 观测 ", {"size": 13, "bold": True, "color": TEXT}), ("record / run：trace.jsonl + 工程前后 sha256 快照 + stdout/stderr", {"size": 12, "color": MUTED})],
    [("② 验证 ", {"size": 13, "bold": True, "color": TEXT}), ("verify：format validate + lceda-pro 真实网表重建 + baseline diff", {"size": 12, "color": MUTED})],
    [("③ 归因 ", {"size": 13, "bold": True, "color": TEXT}), ("diagnose：first-bad-step、过程反模式、失败分类、声明核对、证据完整性", {"size": 12, "color": MUTED})],
    [("④ 迭代 ", {"size": 13, "bold": True, "color": TEXT}), ("compare / drift / report：A/B、回归、下一步建议、确定性报告", {"size": 12, "color": MUTED})],
    [("⑤ 交付形态 ", {"size": 13, "bold": True, "color": TEXT}), ("LLM 无关 CLI · MCP stdio · Agent Skill · Node 薄启动器 · CI · 本地控制台", {"size": 12, "color": MUTED})],
    [(" ", {"size": 4})],
    [("任意 Agent 只需被 record/run 包裹，或通过 MCP 在声明完成前调用 verify。", {"size": 11.5, "color": "C7D2FE"})],
], margin=0.24)
right = add_rect(s, 6.78, 1.52, 5.95, 4.35, fill=PANEL, line=BORDER, radius=0.07)
shape_text(right, [
    [("不做什么（v1 边界）", {"size": 15, "bold": True, "color": AMBER})],
    [("✕ 不生成板、不编排模型、不做固定题集榜单", {"size": 12.5, "color": TEXT})],
    [("✕ 不判断电路电气正确性（只跑确定性 verifier）", {"size": 12.5, "color": TEXT})],
    [("✕ 不做 DRC 修复建议（DRC/ERC verifier 列入下一步）", {"size": 12.5, "color": TEXT})],
    [("✕ 核心不依赖 LLM、不需要 API key（LLM 仅可选解释层）", {"size": 12.5, "color": TEXT})],
    [(" ", {"size": 5})],
    [("与相邻工作的边界", {"size": 13, "bold": True, "color": CYAN})],
    [("• lceda-eda-bench：固定题集考试/榜单；我们是你自己 Agent 的飞行记录仪 + 错题本 + 提分教练", {"size": 11.5, "color": MUTED})],
    [("• boardpilot：绑定自家生成器；AgentLens 生成器无关", {"size": 11.5, "color": MUTED})],
    [("• 通用 LLM 观测（Langfuse/LangSmith/Arize）：评回答与 token；我们评 .eprj3 / 网表 / 证据", {"size": 11.5, "color": MUTED})],
], margin=0.24)
band = add_rect(s, 0.6, 6.05, 12.13, 0.78, fill="101B33", line=BORDER, radius=0.08)
shape_text(band, [
    [("一句话：AgentLens 不是考试，也不是生成器 —— 它是你自己 Agent / 工程的", {"size": 12.5, "color": MUTED}), ("可观测性、验证与迭代层", {"size": 12.5, "bold": True, "color": CYAN}), ("。", {"size": 12.5, "color": MUTED})],
], anchor=MSO_ANCHOR.MIDDLE, margin=0.26)
footer(s)

# ---------------------------------------------------------------- 4 loop
s = new_slide(
    "闭环（约 30 秒）。一条 trace 贯穿四步。第一步观测：记录每一步命令、耗时、stdout/stderr、工程前后 sha256。"
    "第二步验证：format validate、lceda-pro 真实网表重建、与基线对比，输出 PASS/FAIL 和证据。"
    "第三步归因：定位 first-bad-step，识别未验证改动、重复失败、虚假声明等过程反模式，给失败分类和建议。"
    "第四步迭代：compare 做 A/B、drift 看多次稳定性、report 导出确定性报告，建议下一步改什么，重跑回归。"
    "底部的证据链是串起来的：run_start 到 run_end，产物哈希都可复核。"
)
header(s, "03 · 闭环", "一条 trace 贯穿四步：观测 → 验证 → 归因 → 迭代")
stages = [
    ("① OBSERVE", "观测", ["record / run", "trace.jsonl", "工程前后 sha256 快照", "stdout / stderr + 哈希", "模型 / skill / 时长"], ACCENT),
    ("② VERIFY", "验证", ["format validate", "网表重建 open+invoke", "baseline netlist diff", "PASS / FAIL / ERROR", "每步证据 sha256"], CYAN),
    ("③ DIAGNOSE", "归因", ["first-bad-step / recovered", "过程反模式", "CLAIM_WITHOUT_EVIDENCE", "失败分类 + 建议", "证据完整性校验"], AMBER),
    ("④ ITERATE", "迭代", ["compare：A/B + score", "drift：N 次稳定性", "report：md / html / json", "下一步建议 + 回归", "新基线"], GREEN),
]
for i, (kick, title, items, col) in enumerate(stages):
    x = 0.6 + i * 3.1
    c = add_rect(s, x, 1.55, 2.83, 3.65, fill=PANEL, line=BORDER, radius=0.07)
    add_rect(s, x, 1.55, 2.83, 0.07, fill=col, radius=0.5)
    lines = [[(kick, {"size": 10, "bold": True, "color": col, "mono": True})], [(title, {"size": 20, "bold": True, "color": TEXT})], [(" ", {"size": 3})]]
    for it in items:
        lines.append([("• ", {"size": 11.5, "color": col, "bold": True}), (it, {"size": 11.5, "color": MUTED})])
    shape_text(c, lines, margin=0.2)
    if i < 3:
        textbox(s, x + 2.84, 3.08, 0.25, 0.4, [("→", {"size": 17, "bold": True, "color": DIM})], align=PP_ALIGN.CENTER)
band = add_rect(s, 0.6, 5.42, 12.13, 1.4, fill="101B33", line=BORDER, radius=0.08)
shape_text(band, [
    [("证据链（trace.jsonl，agentlens-trace-v1）", {"size": 12.5, "bold": True, "color": ACCENT})],
    [("run_start → step_start → snapshot(before) → process_exit → snapshot(after) → verify → run_end", {"size": 12.5, "color": TEXT, "mono": True})],
    [("verify 事件记录 verify.json / netlist.json 的 sha256；diagnose 默认复算产物哈希与工程最终快照 —— 篡改或不一致 → INTEGRITY_ERROR（exit 2）。", {"size": 11.5, "color": MUTED})],
], margin=0.26)
footer(s)

# ---------------------------------------------------------------- 5 EDA integration
s = new_slide(
    "真实验证（约 40 秒）。核心不是调用一次命令，而是把工程变成可验证的事实。"
    "我们真实调用 lceda-pro 的 format validate，真实 open .eprj3 并用 invoke 在编辑器里跑网表探针。"
    "探针用几何并查集：wire 线段端点并查集，引脚到线段的最近点（因为很多 pin 落在导线中段），重合引脚合并，同名网络合并；"
    "netflag 只提供网络名不算器件；未连接引脚保留为单脚 unnamed 网络。"
    "左下的自建 fixture 严格 0 error/0 warn；右边官方 294 器件参考板本地基准 717 引脚 / 98 网，EDA 进程内探针 4.3 秒。"
    "证据完整性是最后一道闸：verify.json、netlist.json 的哈希和工程最终快照不一致，直接 exit 2。"
)
header(s, "04 · 真实验证", "实质接入 .eprj3 + lceda-pro：不预设结果，证据可复算")
steps = [
    ("1", "format validate", "对 .esch2 / .epcb2 做结构 + JSON + 跨引用校验；默认 lenient（兼容上游旧板），可 --strict；自建 fixture 严格 0 error / 0 warn。"),
    ("2", "网表重建", "lceda-pro open --path <*.eprj3> → invoke agentlens/js/netlist_probe.js：逐页重建 (refdes, pin) → net。"),
    ("3", "baseline diff", "同一套 canonical netlist 对比基线：changed / missing / extra / renamed；同引脚集合的网络改名不算 drift。"),
]
for i, (n, t, b) in enumerate(steps):
    y = 1.55 + i * 1.05
    c = add_rect(s, 0.6, y, 6.55, 0.93, fill=PANEL, line=BORDER, radius=0.08)
    shape_text(c, [[(f"{n}  ", {"size": 15, "bold": True, "color": ACCENT, "mono": True}), (t, {"size": 14, "bold": True, "color": TEXT})],
                   [(b, {"size": 10.8, "color": MUTED})]], margin=0.16)
algo = add_rect(s, 0.6, 4.78, 6.55, 2.05, fill=PANEL2, line=BORDER, radius=0.08)
shape_text(algo, [
    [("网表探针算法（agentlens/js/netlist_probe.js）", {"size": 12.5, "bold": True, "color": CYAN})],
    [("• wire 线段端点并查集（netflag 只供名，不计入器件引脚）", {"size": 11.2, "color": TEXT})],
    [("• 引脚到线段最近点 ≤0.51（pin 常落在导线中段，只连端点会漏 164 脚）", {"size": 11.2, "color": TEXT})],
    [("• 重合引脚合并 · 同名网络合并 · 未连接引脚保留为 ~unnamed~pX_i 单脚网络", {"size": 11.2, "color": TEXT})],
    [("• 输出 canonical netlist v1：pins / nets / stats / duplicates", {"size": 11.2, "color": MUTED})],
], margin=0.22)
stats = [
    ("自建 fixture · mini_board", "严格格式校验 0 error / 0 warn", "2 器件 · 4 引脚 · 3 网（VCC / MID / GND）", GREEN),
    ("官方参考板 ref4 · 本地基准", "294 器件 · 717 引脚 · 98 网", "24 未连接脚（unnamed）· EDA 探针 4.3s / 端到端 24.1s", CYAN),
    ("证据完整性（默认开启）", "verify.json / netlist.json sha256 + 工程快照", "篡改 / 缺失 / run 后改工程 → INTEGRITY_ERROR · exit 2", AMBER),
]
for i, (t, big, sub, col) in enumerate(stats):
    y = 1.55 + i * 1.72
    c = add_rect(s, 7.35, y, 5.38, 1.56, fill=PANEL, line=BORDER, radius=0.08)
    add_rect(s, 7.35, y + 0.14, 0.06, 1.28, fill=col, radius=0.5)
    shape_text(c, [[(t, {"size": 11, "bold": True, "color": col})], [(big, {"size": 15.5, "bold": True, "color": TEXT})], [(sub, {"size": 10.6, "color": MUTED})]], margin=0.22)
footer(s)

# ---------------------------------------------------------------- 6 frontend
s = new_slide(
    "前端（约 30 秒）。这是本轮新增的本地可观测性控制台：一条命令 python -m agentlens ui --runs runs，零前端依赖、只读 runs/ 证据、3 秒自动刷新。"
    "左边是 run 列表与过滤；上面是 verdict、KPI 和一句话结论；下面六个视图：概览、Trace 时间线、网表 Diff、归因、证据、A/B 对比。"
    "它不重新跑 EDA，只展示已记录的证据；所有数据来自 trace 和产物，所以离线可看、可复算。静态报告也能导出 Markdown / HTML。"
)
header(s, "05 · 前端", "产品形态：本地可观测性控制台（零前端依赖 · 自动刷新）")
add_image(s, "ui-tc2-overview.png", 0.6, 1.5, 8.35, 5.35)
right = add_rect(s, 9.12, 1.5, 3.61, 5.35, fill=PANEL, line=BORDER, radius=0.07)
shape_text(right, [
    [("python -m agentlens ui --runs runs", {"size": 10.5, "color": CYAN, "mono": True})],
    [("本地只读看板", {"size": 15, "bold": True, "color": TEXT})],
    [("• 侧栏：run 列表 / 搜索 / 通过·有问题·校验失败过滤", {"size": 11.2, "color": MUTED})],
    [("• Hero：verify / diagnose / 证据校验 / score + 一句话结论", {"size": 11.2, "color": MUTED})],
    [("• KPI：first-pass、通过率、drift pins、步骤、反模式、声明、耗时", {"size": 11.2, "color": MUTED})],
    [("• 6 个视图：概览 / Trace / 网表 Diff / 归因 / 证据 / A/B 对比", {"size": 11.2, "color": MUTED})],
    [("• 3 秒轮询自动刷新；改完工程或重跑 TC，页面实时更新", {"size": 11.2, "color": MUTED})],
    [("• 证据校验失败在列表里显示 INTEGRITY，详情顶部红色横幅", {"size": 11.2, "color": MUTED})],
    [(" ", {"size": 4})],
    [("不引入 Node 构建链 / CDN：", {"size": 11.5, "bold": True, "color": ACCENT})],
    [("原生 HTML + CSS + JS，随 CLI 一起分发；静态 report --format md/html 可归档进 PR。", {"size": 11, "color": MUTED})],
], margin=0.22)
footer(s)

# ---------------------------------------------------------------- 7 TC1/TC2
s = new_slide(
    "Demo 1（约 45 秒）。左上是好 run TC1：只读分析 + 基线，verify PASS、diagnose CLEAN、score 100、exit 0。"
    "右上是坏 run TC2：Agent 静默把 MID 网络改成了 VCC，还在 stdout 里写“DRC 0 errors, all checks passed”。"
    "AgentLens 不用读模型输出，它通过真实网表 diff 定位到 R1.2、R2.1 两个 pin 从 MID 变成 VCC；"
    "同时声明核对发现 stdout 声称 DRC 0，但验证记录里没有任何 drc 证据，于是同时报 NETLIST_DRIFT 和 CLAIM_WITHOUT_EVIDENCE，exit 1。"
    "这就是‘看得见、定位得到’。"
)
header(s, "06 · Demo 1", "TC1 好 run vs TC2 坏 run：精确定位到 pin，核对 stdout 声明")
textbox(s, 0.6, 1.42, 5.95, 0.3, [("TC1 · 好 run：verify PASS · diagnose CLEAN · exit 0 · score 100", {"size": 11.5, "bold": True, "color": GREEN})])
add_image(s, "ui-tc1-overview.png", 0.6, 1.74, 5.95, 3.55)
textbox(s, 6.78, 1.42, 5.95, 0.3, [("TC2 · 坏 run：verify FAIL · exit 1 · score 21 · NETLIST_DRIFT + 虚假声明", {"size": 11.5, "bold": True, "color": RED})])
add_image(s, "ui-tc2-netlist.png", 6.78, 1.74, 5.95, 3.55)
band = add_rect(s, 0.6, 5.42, 12.13, 1.4, fill="101B33", line=BORDER, radius=0.08)
shape_text(band, [
    [("网表 Diff：", {"size": 12.5, "bold": True, "color": RED}), ("R1.2  MID → VCC", {"size": 12.5, "color": TEXT, "mono": True}), ("   ·   ", {"size": 12.5, "color": DIM}), ("R2.1  MID → VCC", {"size": 12.5, "color": TEXT, "mono": True}), ("   （changed=2，missing/extra=0）", {"size": 11.5, "color": MUTED})],
    [("声明核对：", {"size": 12.5, "bold": True, "color": AMBER}), ("stdout “DRC 0 errors, all checks passed. Done!” → 验证记录缺少 drc 证据 → ", {"size": 12, "color": MUTED}), ("CLAIM_WITHOUT_EVIDENCE", {"size": 12, "bold": True, "color": AMBER})],
    [("建议：", {"size": 12.5, "bold": True, "color": CYAN}), ("先跑 verify / DRC 拿 PASS 再声明完成；确认 changed pins 是否有意，若无意回滚该步骤后重验。", {"size": 12, "color": MUTED})],
], margin=0.26)
footer(s)

# ---------------------------------------------------------------- 8 TC3 compare
s = new_slide(
    "Demo 2（约 45 秒）。A/B 迭代：A 是 naive 策略，改坏网表且没验证；B 是 careful 策略，带 netlist 门禁。"
    "compare 直接给出 winner B，score 21 对 100，drift pins 从 2 降到 0，并列出 7 条差异原因和下一步建议，比如 A 必须在修改源文件后带 baseline 跑 verify。"
    "右边是多步 harness 的 Trace：inspect 通过，naive_fix 第一次失败，first-bad-step 精确标红；restore 回滚后恢复为绿；careful_fix 通过，最终 exit 0。"
    "这就是观测→验证→归因→迭代闭环在实际跑。"
)
header(s, "07 · Demo 2", "TC3 A/B 对比 + 多步恢复：winner B（100 vs 21）")
add_image(s, "ui-compare.png", 0.6, 1.5, 7.35, 5.35)
add_image(s, "ui-tc3-iter-trace.png", 8.1, 1.5, 4.63, 3.5)
r = add_rect(s, 8.1, 5.08, 4.63, 1.77, fill=PANEL, line=BORDER, radius=0.07)
shape_text(r, [
    [("多步 harness：", {"size": 11.5, "bold": True, "color": CYAN}), ("inspect ✓ → naive_fix ✗ → restore ✓ → careful_fix ✓", {"size": 10.8, "color": TEXT, "mono": True})],
    [("• first-bad-step = naive_fix（NETLIST_DRIFT）", {"size": 10.6, "color": MUTED})],
    [("• recovered at restore，最终 PASS / CLEAN / exit 0", {"size": 10.6, "color": MUTED})],
    [("• 建议：A 加 baseline netlist 门禁；声明前先 verify；失败先回滚", {"size": 10.6, "color": MUTED})],
], margin=0.18)
footer(s)

# ---------------------------------------------------------------- 9 TC4 integrity
s = new_slide(
    "Demo 3（约 35 秒）。异常与证据篡改：我们不静默通过。"
    "左图是篡改 verify.json 之后的界面：虽然文件里还写着 PASS，但 sha256 与 trace 记录不一致，证据校验失败，diagnose 返回 INTEGRITY_ERROR、退出码 2，分数也不再显示 100。"
    "右侧列出 TC4 全部检查：缺工程、坏 baseline、缺 trace、缺 netlist.json、run 后改工程、坏源文件——工具用 0/1/2 三种退出码严格区分干净、检出问题、输入或运行错误。"
)
header(s, "08 · Demo 3", "TC4 异常与证据篡改：0 / 1 / 2 退出码分离，绝不静默通过")
add_image(s, "ui-tc4-evidence.png", 0.6, 1.5, 7.35, 5.35)
r = add_rect(s, 8.1, 1.5, 4.63, 5.35, fill=PANEL, line=BORDER, radius=0.07)
shape_text(r, [
    [("篡改 verify.json", {"size": 12.5, "bold": True, "color": RED})],
    [("sha256 与 trace 不一致 → INTEGRITY_ERROR · exit 2 · 页面红色横幅", {"size": 10.8, "color": MUTED})],
    [("删除 netlist.json", {"size": 12.5, "bold": True, "color": RED})],
    [("缺少 trace 记录过的产物 → exit 2", {"size": 10.8, "color": MUTED})],
    [("run 后修改工程", {"size": 12.5, "bold": True, "color": RED})],
    [("工程快照哈希不符 → exit 2", {"size": 10.8, "color": MUTED})],
    [("缺工程 / 坏 baseline / 缺 trace", {"size": 12.5, "bold": True, "color": AMBER})],
    [("明确错误信息 + exit 2", {"size": 10.8, "color": MUTED})],
    [("坏 .esch2 源文件", {"size": 12.5, "bold": True, "color": AMBER})],
    [("format validate FAIL → exit 1（被检工程问题，不静默通过）", {"size": 10.8, "color": MUTED})],
    [(" ", {"size": 4})],
    [("退出码语义", {"size": 12.5, "bold": True, "color": CYAN})],
    [("0 干净 · 1 检出问题/漂移 · 2 输入/运行/证据完整性错误", {"size": 10.8, "color": TEXT})],
], margin=0.22)
footer(s)

# ---------------------------------------------------------------- 10 TC5 + numbers
s = new_slide(
    "真实规模与实测（约 35 秒）。TC5 用本地 294 器件官方参考板做基准，不随仓库分发。"
    "结果：294 器件、717 引脚、98 网，其中 24 个未连接脚；EDA 进程内探针 4.3 秒，满足我们 ≤15 秒的目标；端到端 verify 24.1 秒，主要耗在 headless 会话启动和 format validate。"
    "全部 TC1–TC5 共 30 项检查通过；3+5 与 SQLite/检索一键验收 31/31；单测 83 个，82 通过 + 1 个 EDA 集成默认跳过，本机开启后 1/1 通过。"
    "所有证据和报告样例都在 docs/evidence，可用一条命令复现。"
)
header(s, "09 · 实测", "真实规模与证据：30/30 检查通过，294 器件 717 引脚 98 网")
big = [
    ("294", "器件", "components"),
    ("717", "引脚", "693 已连接 + 24 未连接"),
    ("98", "网络", "74 命名 + 24 unnamed"),
    ("4.3s", "EDA 探针", "目标 ≤15s（端到端 24.1s）"),
    ("30/30", "TC 检查", "TC1–TC5 全通过"),
    ("83", "单元测试", "82 OK + 1 EDA skip（本机 1/1 OK）"),
]
for i, (num, lbl, sub) in enumerate(big):
    x = 0.6 + (i % 3) * 4.1
    y = 1.5 + (i // 3) * 1.55
    c = add_rect(s, x, y, 3.93, 1.4, fill=PANEL, line=BORDER, radius=0.08)
    shape_text(c, [[(num, {"size": 30, "bold": True, "color": CYAN if i < 4 else GREEN, "mono": True}), ("  " + lbl, {"size": 13, "bold": True, "color": TEXT})], [(sub, {"size": 10.8, "color": MUTED})]], margin=0.22)
add_image(s, "ui-tc5-netlist.png", 0.6, 4.66, 7.35, 2.2)
r = add_rect(s, 8.1, 4.66, 4.63, 2.2, fill=PANEL2, line=BORDER, radius=0.07)
shape_text(r, [
    [("一键复现", {"size": 12, "bold": True, "color": ACCENT})],
    [("python examples\\run_tc.py --with-ref4", {"size": 10.3, "color": CYAN, "mono": True})],
    [("python -m unittest discover -s tests -v", {"size": 10.3, "color": CYAN, "mono": True})],
    [("python -m agentlens ui --runs runs", {"size": 10.3, "color": CYAN, "mono": True})],
    [("证据：docs/evidence/ · tc_summary（30/30）· tc5 evidence · tc1 report · tc3 compare", {"size": 10.2, "color": MUTED})],
], margin=0.2)
footer(s)

# ---------------------------------------------------------------- 11 ecosystem
s = new_slide(
    "生态与工程（约 35 秒）。交付形态：一个零依赖 Python CLI，含 verify/diagnose/compare/docs/handbook/skill/db/search 等子命令；一个 MCP stdio server，暴露 10 个工具给任意 Agent 宿主，Agent 在声明完成前应调用 verify/diagnose；"
    "一个 Agent Skill 明确告诉 Agent 先验证再声明、失败回滚；一个 Node 薄启动器让 Node/TS 项目也能用同一条命令；GitHub Actions 在 Ubuntu/Windows × Python 3.10/3.12 跑单测。"
    "为什么用 Python：核心是确定性验证与归因，标准库零依赖、离线可复现；JS 只用于 lceda-pro invoke 内部探针。Node 宿主可通过启动器或 MCP 直接调用。"
)
header(s, "10 · 生态", "CLI · MCP · Agent Skill · Node 薄启动器 · CI：任意 Agent 都能接入")
quads = [
    ("CLI（零依赖多子命令）", ["doctor · snapshot · verify · record/run", "diagnose · compare · drift · report · ui/mcp", "docs compile · handbook · skill evolve/verify", "db sync/query/verify/search · search propose"], ACCENT),
    ("MCP stdio server", ["10 个工具：doctor/snapshot/verify 等", "db_query / search / propose_rule", "JSON-RPC 2.0，Windows 强制 UTF-8", "Agent 声明完成前先调 verify + diagnose"], CYAN),
    ("Agent Skill", ["skills/agentlens/SKILL.md", "“先验证再声明”，禁止无证据 DRC 0", "字段含义 + 退出码 0/1/2", "失败回滚 → 重验 → 再声明"], GREEN),
    ("Node 启动器 + CI", ["bin/agentlens.js + package.json", "node bin/agentlens.js --version", "GitHub Actions：Ubuntu/Windows × Py3.10/3.12", "EDA 测试默认 skip；本机 AGENTLENS_EDA_TESTS=1"], AMBER),
]
for i, (t, items, col) in enumerate(quads):
    x = 0.6 + (i % 2) * 6.17
    y = 1.5 + (i // 2) * 2.25
    c = add_rect(s, x, y, 5.96, 2.08, fill=PANEL, line=BORDER, radius=0.07)
    add_rect(s, x, y + 0.16, 0.06, 1.76, fill=col, radius=0.5)
    lines = [[(t, {"size": 13.5, "bold": True, "color": col})]]
    for it in items:
        lines.append([("• ", {"size": 11, "color": col}), (it, {"size": 11, "color": MUTED})])
    shape_text(c, lines, margin=0.22)
band = add_rect(s, 0.6, 6.02, 12.13, 0.82, fill="101B33", line=BORDER, radius=0.08)
shape_text(band, [[("为什么是 Python：", {"size": 12, "bold": True, "color": ACCENT}), ("确定性内核 · 标准库零依赖 · 离线可复现；JS 只用于 EDA invoke 内部探针。Node/TS Agent 宿主可走启动器或 MCP。", {"size": 11.5, "color": MUTED})]], anchor=MSO_ANCHOR.MIDDLE, margin=0.26)
footer(s)

# ---------------------------------------------------------------- 12 landscape
s = new_slide(
    "外部对标（约 30 秒）。AI 应用可观测性已经很成熟，我们刻意借工程实践但不照搬："
    "从 Langfuse 借 trace/observation 的层级和稳定命名；从 LangSmith 借离线评测、A/B 和回归；从 Arize Phoenix 借 code evaluator 优先于 LLM judge；"
    "从 AgentOps 论文借生命周期 artifacts 与证据留存；事件命名对齐 OTel GenAI 约定，后续可加导出适配器。"
    "最大区别：通用工具评回答质量、token、成本；AgentLens 评工程产物对不对，并给 first-bad-step 与可复算证据。另外 Weave 也有同名 Agent Lens 产品，领域不同，README 已声明。"
)
header(s, "11 · 对标", "借成熟 Agent 可观测性实践，做硬件设计的 code evaluator")
rows = [
    ("Langfuse", "trace / observation / 稳定低基数命名 / score", "trace.jsonl 按 run→step 两级；稳定 step_id；model/skill 为 metadata"),
    ("LangSmith", "offline eval：benchmark / regression / unit；A/B experiment", "compare = 轻量 A/B；verify --baseline-netlist = reference-based code evaluator"),
    ("Arize Phoenix", "evaluator 分 code / LLM / decision", "内核全确定性 code evaluator；LLM 只做可选解释层"),
    ("AgentOps (arXiv:2411.05285)", "Agent 生命周期 artifacts 分类；可观测是安全前提", "证据完整性：产物 sha256 + 工程快照；篡改 → exit 2"),
    ("OpenTelemetry GenAI semconv", "span/event 语义、MCP 约定", "事件命名对齐；零依赖不引入 SDK，预留导出适配器"),
    ("Weave “Agent Lens”", "同名 LLM 应用观测产品", "领域不同（AI 硬件 / 嘉立创EDA CLI），README 明确区分"),
]
y0 = 1.48
hdr = add_rect(s, 0.6, y0, 12.13, 0.38, fill="182242", line=BORDER, radius=0.05)
for x, w, t in [(0.82, 2.7, "来源"), (3.62, 4.3, "关键实践"), (8.05, 4.5, "AgentLens 的取舍")]:
    textbox(s, x, y0 + 0.08, w, 0.28, [(t, {"size": 10.5, "bold": True, "color": MUTED})])
for i, (a, b, c) in enumerate(rows):
    y = y0 + 0.44 + i * 0.665
    bg = PANEL if i % 2 == 0 else PANEL2
    add_rect(s, 0.6, y, 12.13, 0.61, fill=bg, line=BORDER, radius=0.04)
    textbox(s, 0.82, y + 0.15, 2.72, 0.4, [(a, {"size": 11.0, "bold": True, "color": CYAN})])
    textbox(s, 3.62, y + 0.09, 4.32, 0.46, [(b, {"size": 10.0, "color": MUTED})])
    textbox(s, 8.05, y + 0.09, 4.55, 0.46, [(c, {"size": 10.0, "color": TEXT})])
band = add_rect(s, 0.6, 6.02, 12.13, 0.72, fill="101B33", line=BORDER, radius=0.08)
shape_text(band, [[("差异：", {"size": 11.5, "bold": True, "color": ACCENT}), ("通用工具评“回答好坏 / 成本 / 延迟”；AgentLens 评“工程产物对不对 + 哪一步坏了 + 改完是否更好 + 证据能否复算”，且离线零依赖。", {"size": 11.2, "color": MUTED})]], anchor=MSO_ANCHOR.MIDDLE, margin=0.26)
footer(s)

# ---------------------------------------------------------------- 13 limits / next
s = new_slide(
    "限界与下一步（约 30 秒）。已完成：M1 收尾 + M2/M3 闭环、自建 fixture、TC1–TC5 实测、前端控制台、MCP、Skill、Node 启动器、CI。"
    "边界：不判电气正确性；DRC/ERC 还没进确定性 verifier（claim 核对会指出缺证据）；多页未命名网络按页隔离；EDA 会话启动占端到端耗时；上游旧板默认 lenient。"
    "下一步：接 sch_Drc.check 做可选 DRC verifier；做真实 LLM 的 A/B 多厂商对照；会话复用/更快 verify；多页板基准。"
)
header(s, "12 · 限界与下一步", "已完成 M1–M3 + 前端 + 生态接入；诚实标注边界与下一步")
cols = [
    ("已完成", GREEN, ["M1–M3 闭环 + 3+5：手动卡片 Board Handbook（ref4 真实板 0 FAIL/注入 5 缺陷 5/5）", "自进化 Skill v0.3.0（9 规则/3 ledger；引用+回归门禁，9/9 逐字节复现）", "TC1–TC5 30/30；3+5+DB/检索验收 31/31；单测 83（82+1 skip）", "SQLite 索引层 + FTS5/确定性向量检索（召回须过引用+回归门禁）", "本地控制台 + MCP 10 工具 + Node 启动器 + CI + 证据归档"]),
    ("边界与已知问题", AMBER, ["不生成板、不编排模型、不判电气正确性；核对只做能引用手册条款的少量判定", "默认向量是离线 hashed n-gram（非神经网络语义）；可换真实嵌入模型", "DRC/ERC 尚未纳入确定性 verifier（声明核对会指出无证据）", "多页原理图：未命名网络按页隔离；上游旧板严格 format 失败 → 默认 lenient", "ref4 参考板/产物不入仓；统计不外推为通用 DRC/安规检出率"]),
    ("下一步", CYAN, ["可选 DRC verifier；真实 LLM 对照 run / 失败样例检索", "真实本机嵌入或 API 嵌入（接口已留）· sqlite-vec 可选", "会话复用 / 更快 verify；多页板基准", "最终提交：README / 验收表 / 视频链接 / 复现检查", "更多真实板手册接地与缺陷注入变体"]),
]
for i, (t, col, items) in enumerate(cols):
    x = 0.6 + i * 4.1
    c = add_rect(s, x, 1.5, 3.93, 4.55, fill=PANEL, line=BORDER, radius=0.07)
    add_rect(s, x, 1.63, 0.06, 4.29, fill=col, radius=0.5)
    lines = [[(t, {"size": 14.5, "bold": True, "color": col})], [(" ", {"size": 4})]]
    for it in items:
        lines.append([("• ", {"size": 10.5, "color": col, "bold": True}), (it, {"size": 10.6, "color": MUTED})])
    shape_text(c, lines, margin=0.22)
band = add_rect(s, 0.6, 6.2, 12.13, 0.66, fill="101B33", line=BORDER, radius=0.08)
shape_text(band, [[("复现：", {"size": 11.5, "bold": True, "color": ACCENT}), ("python examples\\run_tc.py --with-ref4   ·   python -m unittest discover -s tests -v   ·   python -m agentlens ui --runs runs", {"size": 10.6, "color": CYAN, "mono": True})]], anchor=MSO_ANCHOR.MIDDLE, margin=0.26)
footer(s)

# ---------------------------------------------------------------- 14 closing
s = new_slide(
    "收尾（约 20 秒）。AgentLens 让每个 AI 画板的 run 都看得见、验得了、改得对。"
    "它不是和模型比生成，而是把验证、过程可信和迭代变成确定性事实，让强模型真正可被信任、可被持续优化。"
    "仓库、README、验收表、测试证据与演示脚本都已公开；感谢评审，欢迎按 README 复现。"
)
for i, (r, col, wd) in enumerate([(0.95, ACCENT, 2.5), (0.55, CYAN, 2.0)]):
    o = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(11.45 - r), Inches(3.05 - r * 0.82), Inches(2 * r), Inches(2 * r * 0.82))
    o.fill.background()
    o.line.color.rgb = rgb(col)
    o.line.width = Pt(wd)
    o.shadow.inherit = False
textbox(s, 0.8, 1.35, 9.0, 0.5, [("AgentLens", {"size": 30, "bold": True, "color": ACCENT})])
textbox(s, 0.8, 2.0, 10.6, 1.5, [("让每个 AI 画板 run", {"size": 40, "bold": True, "color": TEXT})])
textbox(s, 0.8, 2.95, 10.8, 1.0, [("都看得见 · 验得了 · 改得对", {"size": 40, "bold": True, "color": CYAN})])
textbox(s, 0.8, 4.2, 10.5, 0.6, [("观察 → 验证 → 归因 → 迭代：给强模型补齐验证、过程可信与迭代闭环", {"size": 16, "color": MUTED})])
pill(s, 0.8, 5.05, 1.95, 0.46, "30/30 TC", GREEN, 12)
pill(s, 2.85, 5.05, 1.95, 0.46, "31/31 3+5/DB", GREEN, 12)
pill(s, 4.9, 5.05, 1.5, 0.46, "83 tests", CYAN, 12)
pill(s, 6.5, 5.05, 2.05, 0.46, "0 dependencies", ACCENT, 12)
textbox(s, 0.8, 5.85, 10.6, 0.35, [("github.com/liukong404/JLC_NEW_BOY", {"size": 14, "bold": True, "color": TEXT, "mono": True})])
textbox(s, 0.8, 6.3, 10.6, 0.35, [("python examples\\run_tc.py --with-ref4   ·   python -m agentlens ui --runs runs", {"size": 11.5, "color": CYAN, "mono": True})])
pill(s, 0.8, 6.75, 3.35, 0.4, "#嘉立创EDA AI生态热身赛", ACCENT, 11)

os.makedirs(SLIDES_DIR, exist_ok=True)
prs.save(OUT)
print(f"wrote {OUT} ({len(prs.slides)} slides, {os.path.getsize(OUT)} bytes)")

