"""Render Figure 1 (系统功能模块划分) as a crisp high-DPI PNG matching the reference copyright manual style."""
from __future__ import annotations

from pathlib import Path
import sys

PYDEPS = Path(r"D:\第三个工作\.pydeps")
if PYDEPS.exists():
    sys.path.insert(0, str(PYDEPS))

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT_PNG = ROOT / "docs" / "功能模块截图_2026-12" / "fig0_module_tree.png"
CHROME_EXE = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

MODULES = [
    ("大模型中心", [
        "模型分组概览统计",
        "API 模型接入配置",
        "本地部署模型管理",
        "模型关键词筛选",
        "模型编辑与删除",
    ]),
    ("数据管理与知识图谱", [
        "知识图谱概览管理",
        "上传格式自动校验",
        "四元组数据集维护",
        "多条件查询与统计",
        "营养数据管理检索",
        "图谱可视化关联分析",
    ]),
    ("营养食材关联分析", [
        "食材搭配预测任务",
        "相似食材依据溯源",
        "饮食需求自动识别",
        "食谱匹配与关系图",
        "差距分析与克重调整",
        "大模型定制食谱生成",
    ]),
    ("营养食谱 DIY", [
        "自拟食谱食材录入",
        "营养目标参数配置",
        "搭配证据评分计算",
        "六项营养达标核算",
        "食谱效果对比分析",
    ]),
    ("营养食谱问答", [
        "问答模型同步切换",
        "多轮营养食谱对话",
        "候选食谱依据溯源",
        "新建与管理会话",
        "历史对话关键词检索",
    ]),
]


def build_svg() -> str:
    # Exact orthogonal engineering diagram matching the reference manual's Figure 1
    leaf_w = 34
    leaf_gap = 7
    mod_gap = 18
    margin_x = 24
    root_y = 20
    root_h = 38
    mod_y = 92
    mod_h = 152
    leaf_y = 278
    leaf_h = 178

    # Compute x coordinates for each module group
    mod_layouts = []
    cur_x = margin_x
    for mod_name, leaves in MODULES:
        group_w = len(leaves) * leaf_w + (len(leaves) - 1) * leaf_gap
        center_x = cur_x + group_w / 2
        leaf_xs = [cur_x + i * (leaf_w + leaf_gap) + leaf_w / 2 for i in range(len(leaves))]
        mod_layouts.append((mod_name, leaves, cur_x, group_w, center_x, leaf_xs))
        cur_x += group_w + mod_gap

    total_w = int(cur_x - mod_gap + margin_x)
    total_h = leaf_y + leaf_h + 24

    root_w = 460
    root_x = (total_w - root_w) / 2
    root_cx = total_w / 2

    bus1_y = root_y + root_h + 18
    bus2_y = mod_y + mod_h + 17

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="{total_h}" viewBox="0 0 {total_w} {total_h}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<style>'
        'text { font-family: "Microsoft YaHei", "SimSun", "Noto Sans SC", sans-serif; fill: #1a1a1a; }'
        '.root-text { font-size: 16px; font-weight: 700; }'
        '.mod-text { font-size: 14px; font-weight: 700; }'
        '.leaf-text { font-size: 12.5px; font-weight: 400; }'
        '.box { fill: #ffffff; stroke: #2c2c2c; stroke-width: 1.25; }'
        '.root-box { fill: #f5f9fc; stroke: #1d4e6b; stroke-width: 1.5; }'
        '.mod-box { fill: #fafdff; stroke: #2c4a5c; stroke-width: 1.3; }'
        '.line { stroke: #3a3a3a; stroke-width: 1.2; fill: none; }'
        '</style>',
    ]

    # Root box
    parts.append(f'<rect class="root-box" x="{root_x}" y="{root_y}" width="{root_w}" height="{root_h}" rx="3"/>')
    parts.append(f'<text class="root-text" x="{root_cx}" y="{root_y + 24}" text-anchor="middle">长尾知识补偿驱动的个性化营养食谱系统</text>')

    # Root down to bus1
    parts.append(f'<line class="line" x1="{root_cx}" y1="{root_y + root_h}" x2="{root_cx}" y2="{bus1_y}"/>')
    first_mcx = mod_layouts[0][4]
    last_mcx = mod_layouts[-1][4]
    parts.append(f'<line class="line" x1="{first_mcx}" y1="{bus1_y}" x2="{last_mcx}" y2="{bus1_y}"/>')

    def vertical_text(cx: float, top_y: float, h: float, text: str, cls: str) -> str:
        # Render vertical Chinese/ASCII stacked cleanly inside box
        # Group ASCII words like "API" / "DIY" on one compact horizontal run
        tokens = []
        buf = ""
        for ch in text:
            if ch == " ":
                if buf:
                    tokens.append(buf)
                    buf = ""
                continue
            if ch.isascii() and ch.isalnum():
                buf += ch
            else:
                if buf:
                    tokens.append(buf)
                    buf = ""
                tokens.append(ch)
        if buf:
            tokens.append(buf)

        step = min(17.2, (h - 14) / max(len(tokens), 1))
        total_th = step * (len(tokens) - 1)
        start_y = top_y + h / 2 - total_th / 2 + 4.5
        out = []
        for idx, tok in enumerate(tokens):
            ty = start_y + idx * step
            extra = ' style="font-size:10.5px;font-weight:700;"' if tok.isascii() and len(tok) > 1 else ""
            out.append(f'<text class="{cls}"{extra} x="{cx}" y="{ty:.1f}" text-anchor="middle">{tok}</text>')
        return "".join(out)

    mod_box_w = 42
    for mod_name, leaves, gx, gw, mcx, leaf_xs in mod_layouts:
        # Connector bus1 -> mod box
        parts.append(f'<line class="line" x1="{mcx}" y1="{bus1_y}" x2="{mcx}" y2="{mod_y}"/>')
        parts.append(f'<rect class="mod-box" x="{mcx - mod_box_w/2}" y="{mod_y}" width="{mod_box_w}" height="{mod_h}" rx="2"/>')
        parts.append(vertical_text(mcx, mod_y, mod_h, mod_name, "mod-text"))

        # Connector mod box -> bus2 -> leaves
        parts.append(f'<line class="line" x1="{mcx}" y1="{mod_y + mod_h}" x2="{mcx}" y2="{bus2_y}"/>')
        parts.append(f'<line class="line" x1="{leaf_xs[0]}" y1="{bus2_y}" x2="{leaf_xs[-1]}" y2="{bus2_y}"/>')

        for lx, lname in zip(leaf_xs, leaves):
            parts.append(f'<line class="line" x1="{lx}" y1="{bus2_y}" x2="{lx}" y2="{leaf_y}"/>')
            parts.append(f'<rect class="box" x="{lx - leaf_w/2}" y="{leaf_y}" width="{leaf_w}" height="{leaf_h}" rx="2"/>')
            parts.append(vertical_text(lx, leaf_y, leaf_h, lname, "leaf-text"))

    parts.append("</svg>")
    return "\n".join(parts)


def main():
    svg = build_svg()
    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    html = f"""<!doctype html><html><head><meta charset="utf-8"><style>
    html,body{{margin:0;padding:0;background:#fff;display:inline-block;}}
    </style></head><body>{svg}</body></html>"""
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME_EXE if Path(CHROME_EXE).exists() else None,
            headless=True,
            args=["--no-sandbox", "--disable-gpu"],
        )
        page = browser.new_page(viewport={"width": 1600, "height": 800}, device_scale_factor=2.5)
        page.set_content(html, wait_until="load")
        page.locator("svg").screenshot(path=str(OUT_PNG))
        browser.close()
    print(f"[OK] Saved module tree diagram: {OUT_PNG}")


if __name__ == "__main__":
    main()
