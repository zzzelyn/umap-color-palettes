#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
为「细胞类型分类」板块的每组配色生成一张竖条示意图（每色一根竖条，等高并列）。

用法：
    python tools/gen_bar_previews.py

- 从 ../index.html 的 palettes 数组读取所有 cell 类型配色
- 输出到 ../assets/bar_01.png ...（序号与 cell 板块展示顺序一致）
重新跑即可随配色更新而重生成，纯本地、无外部依赖图片。
"""
import os, re, json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, "index.html")
OUT  = os.path.join(ROOT, "assets")


def extract_cell_palettes(path):
    """读取 index.html，解析 palettes 数组，返回所有 type=='cell' 的配色列表。"""
    txt = open(path, encoding="utf-8").read()
    m = re.search(r"const palettes = \[([\s\S]*?)\n\];", txt)
    if not m:
        raise RuntimeError("未找到 palettes 数组")
    inner = m.group(1)
    inner = re.sub(r"//[^\n]*", "", inner)       # 去掉 // 行内注释
    inner = re.sub(r"([{,]\s*)(\w+)\s*:", r'\1"\2":', inner)  # 给键加引号
    inner = inner.replace("'", '"')              # 单引号 -> 双引号
    inner = inner.strip()
    if inner.endswith(","):                      # 去掉数组尾随逗号（JS 允许、JSON 不允许）
        inner = inner[:-1]
    palettes = json.loads("[" + inner + "]")
    return [p for p in palettes if p.get("type") == "cell"]


def gen_bar(colors):
    """生成竖条示意图：每个颜色一根竖条，等高并列，从左到右保持色板顺序。"""
    n = len(colors)
    x = np.arange(n)
    fig, ax = plt.subplots(figsize=(4.2, 1.5), dpi=120)
    ax.bar(x, np.ones(n), width=0.78, color=colors, edgecolor="none")
    ax.set_xlim(-0.6, n - 0.4)
    ax.set_ylim(0, 1)
    ax.set_axis_off()
    fig.subplots_adjust(left=0.02, right=0.98, top=0.98, bottom=0.02)
    return fig


def main():
    cell = extract_cell_palettes(HTML)
    os.makedirs(OUT, exist_ok=True)
    for i, p in enumerate(cell, 1):
        fig = gen_bar(p["colors"])
        fn = os.path.join(OUT, f"bar_{i:02d}.png")
        fig.savefig(fn, dpi=120, facecolor="white")
        plt.close(fig)
        print(f"  assets/bar_{i:02d}.png  ({len(p['colors'])} 色 · {p['name']})")
    print(f"\n完成：共生成 {len(cell)} 张条形图 -> {OUT}")


if __name__ == "__main__":
    main()
