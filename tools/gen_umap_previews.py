#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
为「细胞类型分类」板块的每组配色生成一张聚类 UMAP 示意图。

用法：
    python tools/gen_bar_previews.py

- 从 ../index.html 的 palettes 数组读取所有 cell 类型配色
- 簇数 = 颜色数；每个簇是一团独立的高斯云，簇间留白不混杂
- 簇中心用「层级聚类」生成：先分几个大群(彼此较远)，群内再放小簇(彼此较近)，
  从而呈现"几个 cluster 邻居近、几个远"的真实 UMAP 布局
- 以配色名称为随机种子保证结果可复现
- 输出到 ../assets/umap_01.png ...（序号与 cell 板块展示顺序一致）
"""
import os, re, json, hashlib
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


def seed_from(s):
    return int(hashlib.md5(s.encode("utf-8")).hexdigest(), 16) % (2**31)


def make_centers(n, rng):
    """分层生成 n 个互不重叠的簇中心：大群彼此远离，群内簇彼此靠近但不重叠。

    - 每群约 4~6 个簇，簇间留白 1.9σ，群间距离远大于群内间距
    - 群中心沿圆环排布（必要时加内圈），保证不同群不会撞到一起
    """
    sigma = 0.5            # 簇内点云标准差
    inner_gap = 1.95 * sigma * 2   # 同群簇中心最小间距（相邻但不混杂）
    group_gap = 4.6                # 群与群之间额外留白

    n_groups = int(np.ceil(n / 4.5))
    n_groups = max(2, min(n, n_groups))

    # 每群分几个簇：尽量均匀
    base, rem = divmod(n, n_groups)
    sizes = [base + (1 if g < rem else 0) for g in range(n_groups)]
    # 群半径 = 刚好放下 k 个簇
    g_radius = []
    for k in sizes:
        if k == 1:
            g_radius.append(0.0)
        else:
            g_radius.append(max(inner_gap / 2, inner_gap * k / (2 * np.pi)))
    max_r = max(g_radius)

    # 群中心：沿圆环排布，弦长 >= 2*max_r + group_gap
    D = 2 * max_r + group_gap
    R = max(3.0, D / (2 * np.sin(np.pi / n_groups))) if n_groups > 1 else 0.0
    # 群数多时圆环会太大，改为两圈（内圈缩小，外圈放大）
    if R > 12 and n_groups >= 6:
        outer = int(np.ceil(n_groups * 0.55))
        inner = n_groups - outer
        g_centers = []
        R_in = max(2.0, D / (2 * np.sin(np.pi / inner))) if inner > 1 else 0.0
        R_in = min(R_in, R * 0.45)
        a_in = np.linspace(0, 2 * np.pi, inner, endpoint=False) + rng.uniform(0, 0.5)
        for a in a_in:
            g_centers.append([R_in * np.cos(a), R_in * np.sin(a)])
        R_out = max(R * 0.75, (D * outer) / (2 * np.pi))
        a_out = np.linspace(0, 2 * np.pi, outer, endpoint=False) + rng.uniform(0, 0.3)
        for a in a_out:
            g_centers.append([R_out * np.cos(a), R_out * np.sin(a)])
        group_c = np.array(g_centers)
    else:
        a = np.linspace(0, 2 * np.pi, n_groups, endpoint=False) + rng.uniform(0, 0.6)
        group_c = np.column_stack([R * np.cos(a), R * np.sin(a)])

    # 群内簇中心：在群中心周围的小圆环上均匀散开
    centers = np.zeros((n, 2))
    cursor = 0
    for g in range(n_groups):
        k = sizes[g]
        idx = np.arange(cursor, cursor + k)
        cursor += k
        if k == 1:
            centers[idx] = group_c[g]
            continue
        ang = np.linspace(0, 2 * np.pi, k, endpoint=False) + rng.uniform(0, 2 * np.pi)
        centers[idx] = group_c[g] + g_radius[g] * np.column_stack([np.cos(ang), np.sin(ang)])
    # 整体轻微旋转，避免每次都水平对称
    rot = rng.uniform(0, 2 * np.pi)
    Rm = np.array([[np.cos(rot), -np.sin(rot)], [np.sin(rot), np.cos(rot)]])
    centers = centers @ Rm.T
    return centers


def gen_umap(colors, seed):
    """生成一张聚类 UMAP 示意图：每色一个独立簇，簇间清晰不混杂。"""
    rng = np.random.default_rng(seed)
    n = len(colors)
    centers = make_centers(n, rng)

    pts, cols = [], []
    for i in range(n):
        size = int(rng.integers(60, 150))
        # 簇自身的小椭圆云：不同簇旋转角/扁率不同，更接近真实 UMAP 观感
        theta = rng.uniform(0, np.pi)
        R = np.array([[np.cos(theta), -np.sin(theta)], [np.sin(theta), np.cos(theta)]])
        sx = rng.uniform(0.36, 0.52)
        sy = rng.uniform(0.28, 0.42)
        cov = R @ np.diag([sx * sx, sy * sy]) @ R.T
        X = rng.multivariate_normal(centers[i], cov, size=size)
        pts.append(X)
        cols.extend([colors[i]] * size)

    pts = np.vstack(pts)
    cols = np.array(cols)

    fig, ax = plt.subplots(figsize=(3.6, 2.6), dpi=120)
    ax.set_axis_off()
    ax.scatter(pts[:, 0], pts[:, 1], s=10, c=cols, alpha=0.92,
               edgecolors="none", linewidths=0)
    pad = 1.2
    ax.set_xlim(pts[:, 0].min() - pad, pts[:, 0].max() + pad)
    ax.set_ylim(pts[:, 1].min() - pad, pts[:, 1].max() + pad)
    ax.set_aspect("equal", adjustable="box")
    fig.subplots_adjust(left=0, right=1, top=1, bottom=0)
    return fig


def main():
    cell = extract_cell_palettes(HTML)
    os.makedirs(OUT, exist_ok=True)
    for i, p in enumerate(cell, 1):
        fig = gen_umap(p["colors"], seed_from(p["name"]))
        fn = os.path.join(OUT, f"umap_{i:02d}.png")
        fig.savefig(fn, dpi=120, facecolor="white")
        plt.close(fig)
        print(f"  assets/umap_{i:02d}.png  ({len(p['colors'])} 色 · {p['name']})")
    print(f"\n完成：共生成 {len(cell)} 张聚类 UMAP 示意图 -> {OUT}")


if __name__ == "__main__":
    main()
