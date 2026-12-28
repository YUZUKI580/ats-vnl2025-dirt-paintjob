#!/usr/bin/env python3
"""
为 2025 Volvo VNL (volvo.vnl2025) 生成「原版 Standard」与「冬季版 Frosty Winter」两套
照片级写实 5 态玻璃污渍透明贴图 (BC3/DXT5 DDS + Mipmaps)：

两套版本均包含 5 种状态：
  - clean       (0% 洁净初态)
  - light_30    (30% 轻度浮灰/盐雾 + 极淡同心雨刮划痕，~150 km)
  - medium_60   (60% 中度颗粒 + 锯齿刮边堆积 + 真实同心雨刮弧纹，~450 km)
  - heavy_100   (100% 重度砂砾水渍壳 + 清晰刮边脊 + 少量有机泥点/残雪，~900 km)
  - rain_washed (原版：雨后冲刷淡淡水痕态；冬季版：风雪刮水后半融冰水痕与角落薄残雪态)

本次精细化与冬季版要点：
  1. 侧车窗严格贴合 VNL 2025 真实梯形玻璃多边形：
     - 精确还原「后视镜上方斜向车门房檐 (y_top = max(0, 0.65 - 2.32*x))」窝风积灰带与悬垂滴水痕；
     - 精确还原「前低后高斜向底部刮水胶条 (y_bot = 1.00 - 0.23*x)」积灰与车窗升降纵向微刮丝。
  2. 冬季版（适配 Grimes Frosty Winter v6.2）：
     - 在原版写实颗粒与同心刮痕基础上改动，克制不夸张；
     - 左 A 柱雨刮折返边（尤其左下角三角窝）、底部雨刮停靠槽保留少量半融颗粒残雪，
       顶部双弧盲区边缘点缀零星半融冰碴斑，底色转为北美冬季公路灰白融雪盐膜。
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
WIPER_MASK_PATH = ROOT / "assets" / "vnl2025_wiper_mask.png"
TEXCONV_EXE = ROOT / "tools" / "texconv.exe"
TEMP_DIR = ROOT / "build" / "_temp" / "glass_png"
STATES_OUT_DIR = ROOT / "build" / "glass_states"

PREVIEW_STD_OUT = ROOT / "assets" / "vnl2025_glass_states_preview.png"
PREVIEW_WIN_OUT = ROOT / "assets" / "vnl2025_glass_winter_preview.png"
ZOOM_PREVIEW_OUT = ROOT / "assets" / "vnl2025_glass_detail_zoom.png"
COMPARE_OUT = ROOT / "assets" / "vnl2025_glass_edition_comparison.png"

WS_W, WS_H = 2048, 1024
SW_W, SW_H = 1024, 1024

STATES = ["clean", "light_30", "medium_60", "heavy_100", "rain_washed"]
EDITIONS = ["standard", "winter"]

PIVOT_L_UV = (0.0824, 1.0626)
PIVOT_R_UV = (0.5601, 1.0830)


def fbm_noise(h: int, w: int, seed: int, octaves: Tuple[Tuple[int, float], ...]) -> np.ndarray:
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    w_sum = 0.0
    for grid, weight in octaves:
        gh = max(2, grid)
        gw = max(2, int(round(grid * (w / h))))
        base = rng.random((gh, gw), dtype=np.float32)
        im = Image.fromarray((base * 255.0).astype(np.uint8), mode="L").resize(
            (w, h), resample=Image.Resampling.BICUBIC
        )
        acc += (np.asarray(im, dtype=np.float32) / 255.0) * weight
        w_sum += weight
    out = acc / max(1e-6, w_sum)
    lo, hi = float(out.min()), float(out.max())
    return (out - lo) / max(1e-6, hi - lo)


def dried_droplet_granulation(h: int, w: int, seed: int, num_spots: int = 16000) -> Tuple[np.ndarray, np.ndarray]:
    """照片级高密度干涸泥点 / 矿物质微砂砾斑驳层（无几何大圆圈）。"""
    rng = np.random.default_rng(seed)

    grit_hi = rng.random((h, w), dtype=np.float32)
    grit_mid = rng.random((h // 2, w // 2), dtype=np.float32)
    grit_mid = np.asarray(
        Image.fromarray((grit_mid * 255).astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    grit_coarse = rng.random((h // 4, w // 4), dtype=np.float32)
    grit_coarse = np.asarray(
        Image.fromarray((grit_coarse * 255).astype(np.uint8), "L").resize((w, h), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0

    mottle_a = fbm_noise(h, w, seed + 19, ((64, 0.35), (160, 0.35), (360, 0.30)))
    mottle_b = fbm_noise(h, w, seed + 37, ((90, 0.40), (220, 0.35), (480, 0.25)))
    spot_cells = np.clip((mottle_a - 0.36) / 0.48, 0.0, 1.0) ** 1.25
    cell_rim = np.clip(4.0 * spot_cells * (1.0 - spot_cells), 0.0, 1.0) * (0.45 + 0.55 * grit_mid)

    speck_img = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(speck_img)
    xs = rng.uniform(0, w, num_spots)
    ys = rng.uniform(0, h, num_spots)
    rs = np.where(rng.random(num_spots) < 0.80, rng.uniform(0.8, 1.8, num_spots), rng.uniform(1.8, 3.3, num_spots))
    vs = rng.integers(120, 255, num_spots)
    for i in range(num_spots):
        x, y, r, v = float(xs[i]), float(ys[i]), float(rs[i]), int(vs[i])
        rx = r * float(rng.uniform(0.75, 1.30))
        ry = r * float(rng.uniform(0.75, 1.30))
        dr.ellipse((x - rx, y - ry, x + rx, y + ry), fill=v)
    speck_arr = np.asarray(speck_img.filter(ImageFilter.GaussianBlur(radius=0.45)), dtype=np.float32) / 255.0

    clump = fbm_noise(h, w, seed + 77, ((10, 0.35), (28, 0.35), (80, 0.30)))
    raw_crust = (
        0.28 * (grit_hi ** 1.45)
        + 0.32 * (grit_mid ** 1.35)
        + 0.22 * (grit_coarse ** 1.2)
        + 0.42 * spot_cells
        + 0.35 * speck_arr
    )
    crust = np.clip(raw_crust * (0.42 + 0.88 * clump), 0.0, 1.0)
    bright_rim = np.clip(
        0.55 * cell_rim
        + 0.45 * speck_arr
        + 0.38 * np.clip((grit_hi * mottle_b - 0.32) / 0.38, 0.0, 1.0),
        0.0,
        1.0,
    )
    return crust, bright_rim


def wiper_concentric_arcs(h: int, w: int, unwiped: np.ndarray, seed: int) -> np.ndarray:
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    aspect = w / float(h)

    def make_radial_profile(s: int) -> np.ndarray:
        r_rng = np.random.default_rng(s)
        n = 2048
        prof = np.zeros(n, dtype=np.float32)
        for _ in range(160):
            pos = int(r_rng.integers(180, n - 80))
            width = int(r_rng.integers(1, 7))
            amp = float(r_rng.uniform(0.15, 0.85)) ** 1.4
            lo = max(0, pos - width)
            hi = min(n, pos + width + 1)
            xs = np.linspace(-1.0, 1.0, hi - lo, dtype=np.float32)
            prof[lo:hi] = np.maximum(prof[lo:hi], amp * np.exp(-3.5 * xs * xs))
        prof += (r_rng.random(n, dtype=np.float32) ** 3.0) * 0.20
        return np.clip(prof, 0.0, 1.0)

    prof_l = make_radial_profile(seed + 1)
    prof_r = make_radial_profile(seed + 2)

    dx_l = (xx - PIVOT_L_UV[0]) * aspect
    dy_l = yy - PIVOT_L_UV[1]
    idx_l = np.clip((np.sqrt(dx_l * dx_l + dy_l * dy_l) / 1.35 * 2047.0).astype(np.int32), 0, 2047)
    ang_mod_l = 0.45 + 0.55 * fbm_noise(h, w, seed + 10, ((6, 0.5), (18, 0.5)))
    arcs_l = prof_l[idx_l] * ang_mod_l * (xx < 0.52).astype(np.float32)

    dx_r = (xx - PIVOT_R_UV[0]) * aspect
    dy_r = yy - PIVOT_R_UV[1]
    idx_r = np.clip((np.sqrt(dx_r * dx_r + dy_r * dy_r) / 1.35 * 2047.0).astype(np.int32), 0, 2047)
    ang_mod_r = 0.45 + 0.55 * fbm_noise(h, w, seed + 20, ((6, 0.5), (18, 0.5)))
    arcs_r = prof_r[idx_r] * ang_mod_r * (xx > 0.38).astype(np.float32)

    arcs = np.maximum(arcs_l, arcs_r)
    wiped = np.clip(1.0 - unwiped, 0.0, 1.0)
    near_edge_boost = 0.55 + 0.95 * np.clip(4.0 * unwiped * (1.0 - unwiped), 0.0, 1.0)
    return np.clip(arcs * wiped * near_edge_boost, 0.0, 1.0)


def organic_splatters(h: int, w: int, unwiped: np.ndarray, count: int, seed: int) -> Tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    a_img = Image.new("L", (w, h), 0)
    d_img = Image.new("L", (w, h), 0)
    da = ImageDraw.Draw(a_img)
    dd = ImageDraw.Draw(d_img)

    for _ in range(count):
        for _try in range(8):
            bx = int(rng.uniform(0.03 * w, 0.97 * w))
            by = int(rng.uniform(0.05 * h, 0.92 * h))
            if 0.14 * w < bx < 0.38 * w and 0.30 * h < by < 0.68 * h and rng.random() < 0.88:
                continue
            if unwiped[by, bx] > 0.30 or rng.random() < 0.25:
                break

        base_r = float(rng.uniform(2.2, 6.8))
        for _blob in range(int(rng.integers(3, 6))):
            ox = rng.normal(0, base_r * 0.55)
            oy = rng.normal(0, base_r * 0.75)
            rx = base_r * rng.uniform(0.4, 1.1)
            ry = base_r * rng.uniform(0.4, 1.3)
            da.ellipse((bx + ox - rx, by + oy - ry, bx + ox + rx, by + oy + ry), fill=int(rng.integers(140, 240)))
            dd.ellipse((bx + ox - rx * 0.6, by + oy - ry * 0.6, bx + ox + rx * 0.6, by + oy + ry * 0.6), fill=int(rng.integers(160, 255)))
        for _sp in range(int(rng.integers(2, 6))):
            sx = bx + rng.normal(0, base_r * 2.2)
            sy = by + rng.normal(0, base_r * 2.5)
            sr = rng.uniform(0.8, 1.8)
            da.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=int(rng.integers(100, 200)))

    a_arr = np.asarray(a_img.filter(ImageFilter.GaussianBlur(radius=0.8)), dtype=np.float32) / 255.0
    d_arr = np.asarray(d_img.filter(ImageFilter.GaussianBlur(radius=0.6)), dtype=np.float32) / 255.0
    return a_arr, d_arr


def vertical_streaks(h: int, w: int, seed: int, density: float = 1.0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    col_noise = fbm_noise(h, w, seed + 11, ((4, 0.35), (12, 0.35), (28, 0.30)))
    n_cols = max(128, int(w // 3))
    strip = rng.random((max(4, h // 96), n_cols), dtype=np.float32)
    strip = np.power(strip, 2.5 / max(0.3, density))
    strip_img = Image.fromarray((strip * 255.0).astype(np.uint8), mode="L").resize(
        (w, h), resample=Image.Resampling.BILINEAR
    )
    s = np.asarray(strip_img, dtype=np.float32) / 255.0
    return np.clip(s * (0.40 + 0.60 * col_noise), 0.0, 1.0)


def build_winter_snow_overlay(
    h: int,
    w: int,
    unwiped: np.ndarray,
    crust: np.ndarray,
    bright_rim: np.ndarray,
    seed: int = 7721,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    严格参照两张冬季驾驶实拍图生成「少量、位置精准、冰晶质感分明」的风挡残雪叠层：
      1. 左 A 柱雨刮折返边 + 左下角三角死角 (图 1 左下 & 图 2 左 A 柱)：雨刮推积的一小溜碎雪脊与半融冰碴；
      2. 风挡最底沿雨刮停靠槽 (图 1 / 图 2 底根)：贴着胶条窝藏的断续薄残雪；
      3. 顶部双弧 V 型交界弧线边缘点缀少量零星半融雪斑（图 2 右上零星冰水斑）。
    返回:
      - snow_mask: [0, 1] 残雪晶簇主体遮罩
      - snow_core: [0, 1] 洁白松雪核心权重
      - slush_rim: [0, 1] 积雪贴近刮水区一侧的深色湿冰水浸润暗边（增强阴天雪景下的立体体积感！）
    """
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]

    clump_macro = fbm_noise(h, w, seed, ((12, 0.40), (34, 0.35), (88, 0.25)))
    clump_micro = fbm_noise(h, w, seed + 5, ((96, 0.45), (260, 0.35), (540, 0.20)))
    # 高反差碎冰碴簇（让边缘像图 1/2 那样碎裂成一颗颗小冰粒，而不是均匀渐变雾）
    crystal_break = np.clip((0.52 * clump_micro + 0.48 * crust - 0.18) / 0.72, 0.0, 1.0) ** 1.15

    # 1) 左 A 柱雨刮停止线推雪脊 + 左下角三角窝（中下部 yy > 0.32 才有明显推雪，顶部很薄）
    left_w = 0.032 + 0.068 * (np.clip((yy - 0.22) / 0.78, 0.0, 1.0) ** 1.35)
    # 叠加不规则凹凸边缘
    left_w_jagged = left_w * (0.68 + 0.58 * clump_macro)
    left_env = np.clip((left_w_jagged - xx) / np.maximum(1e-4, left_w_jagged), 0.0, 1.0) ** 1.10
    lower_left_pocket = (
        np.clip((0.15 * (0.72 + 0.45 * clump_macro) - xx) / 0.14, 0.0, 1.0)
        * (np.clip((yy - 0.56) / 0.44, 0.0, 1.0) ** 1.35)
        * 0.95
    )
    left_pillar_snow = np.maximum(left_env * 0.85, lower_left_pocket) * np.clip((unwiped - 0.12) / 0.55, 0.0, 1.0)

    # 2) 底部雨刮停靠槽薄残雪带 (yy: 0.89..1.00，断续起伏)
    bot_h = 0.095 * (0.55 + 0.70 * clump_macro)
    bot_snow = (
        np.clip((yy - (1.0 - bot_h)) / np.maximum(1e-4, bot_h), 0.0, 1.0) ** 1.25
    ) * np.clip((unwiped - 0.08) / 0.50, 0.0, 1.0) * 0.88

    # 3) 顶部双弧 V 型交界与右上弧线外侧：极少量零星半融雪点/冰碴（如图 2 右上）
    ridge_band = np.clip(4.0 * unwiped * (1.0 - unwiped), 0.0, 1.0)
    upper_arc_zone = (unwiped * 0.45 + ridge_band * 0.75) * np.clip((0.46 - yy) / 0.46, 0.0, 1.0)
    sparse_ice = np.clip((clump_macro * 0.58 + clump_micro * 0.42 - 0.64) / 0.24, 0.0, 1.0) ** 1.25
    upper_flecks = upper_arc_zone * sparse_ice * 0.78

    combined_env = np.maximum(left_pillar_snow, np.maximum(bot_snow, upper_flecks))
    snow_mask = np.clip(combined_env * (0.32 + 0.95 * crystal_break), 0.0, 0.88)
    snow_core = np.clip((snow_mask - 0.16) / 0.42, 0.0, 1.0) * (0.50 + 0.50 * bright_rim)
    # 积雪边缘的半融冰水暗圈（模拟图 1/2 中白雪边缘被水浸湿的深灰冰碴过渡带）
    slush_rim = np.clip(4.0 * snow_mask * (1.0 - snow_mask), 0.0, 1.0) * (0.5 + 0.5 * clump_micro)
    return snow_mask, snow_core, slush_rim


def make_windshield_rgba(
    state: str,
    edition: str,
    unwiped: np.ndarray,
    crust: np.ndarray,
    bright_rim: np.ndarray,
    arcs: np.ndarray,
    dust_n: np.ndarray,
    streaks: np.ndarray,
    snow_mask: np.ndarray,
    snow_core: np.ndarray,
    slush_rim: np.ndarray,
) -> np.ndarray:
    h, w = WS_H, WS_W
    is_winter = edition == "winter"
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]

    jagged = fbm_noise(h, w, 202611, ((32, 0.45), (96, 0.35), (240, 0.20)))
    unwiped_jagged = np.clip(unwiped + (jagged - 0.5) * 0.22 * (4.0 * unwiped * (1.0 - unwiped)), 0.0, 1.0)
    raw_ridge = np.clip(4.0 * unwiped_jagged * (1.0 - unwiped_jagged), 0.0, 1.0) ** 1.15
    ridge_crust = raw_ridge * (0.40 + 0.85 * crust + 0.40 * jagged)

    edge_x = np.maximum(np.clip((0.045 - xx) / 0.045, 0.0, 1.0), np.clip((xx - 0.955) / 0.045, 0.0, 1.0))
    edge_top = np.clip((0.06 - yy) / 0.06, 0.0, 1.0)
    edge_bot = np.clip((yy - 0.85) / 0.15, 0.0, 1.0)
    frame_edge = np.clip(np.maximum(edge_x, np.maximum(edge_top, edge_bot)), 0.0, 1.0)
    trough_band = np.clip((yy - 0.80) / 0.20, 0.0, 1.0) * (0.40 + 0.75 * crust)

    dx_drv = (xx - 0.27) / 0.19
    dy_drv = (yy - 0.50) / 0.22
    drv_core = np.exp(-((dx_drv * dx_drv + dy_drv * dy_drv) ** 1.8))

    splat_a = np.zeros((h, w), dtype=np.float32)
    splat_d = np.zeros((h, w), dtype=np.float32)
    if not is_winter:
        if state == "medium_60":
            splat_a, splat_d = organic_splatters(h, w, unwiped, count=28, seed=4041)
        elif state == "heavy_100":
            splat_a, splat_d = organic_splatters(h, w, unwiped, count=68, seed=4042)
        elif state == "rain_washed":
            splat_a, splat_d = organic_splatters(h, w, unwiped, count=14, seed=4043)
    else:
        # 冬季没有夏季飞虫，仅有少量前车轮胎扬起的半融雪泥点（数量减半、偏冷灰）
        if state == "medium_60":
            splat_a, splat_d = organic_splatters(h, w, unwiped, count=14, seed=4141)
        elif state == "heavy_100":
            splat_a, splat_d = organic_splatters(h, w, unwiped, count=30, seed=4142)

    if not is_winter:
        col_mineral = np.array([196.0, 190.0, 178.0], dtype=np.float32)
        col_dust = np.array([148.0, 140.0, 126.0], dtype=np.float32)
        col_mud = np.array([78.0, 70.0, 58.0], dtype=np.float32)
        col_wet = np.array([96.0, 93.0, 86.0], dtype=np.float32)
        col_smear = np.array([182.0, 180.0, 174.0], dtype=np.float32)
    else:
        # 冬季色板：在原版基础上转为冷调公路融雪盐膜 (Road-Salt Brine) + 冷湿沥青灰
        col_mineral = np.array([204.0, 208.0, 214.0], dtype=np.float32)
        col_dust = np.array([154.0, 158.0, 164.0], dtype=np.float32)
        col_mud = np.array([86.0, 88.0, 92.0], dtype=np.float32)
        col_wet = np.array([112.0, 118.0, 126.0], dtype=np.float32)
        col_smear = np.array([192.0, 196.0, 202.0], dtype=np.float32)

    if state == "clean":
        alpha = frame_edge * 0.04 * (0.4 + 0.6 * crust)
        col = np.broadcast_to(col_dust, (h, w, 3)).copy()
    elif state == "light_30":
        blind_a = unwiped_jagged * (0.06 + 0.24 * crust + 0.06 * dust_n)
        ridge_a = ridge_crust * 0.14
        trough_a = trough_band * 0.16
        arc_a = arcs * (0.075 * (1.0 - 0.50 * drv_core))
        wiped_speck = (1.0 - unwiped) * crust * 0.025 * (1.0 - 0.5 * drv_core)
        alpha = np.clip(blind_a + ridge_a + trough_a + arc_a + wiped_speck, 0.0, 0.42)
        col = col_dust * (1.0 - bright_rim[..., None] * 0.45) + col_mineral * (bright_rim[..., None] * 0.45)
        col = col * (1.0 - np.clip(arc_a[..., None] * 5.0, 0.0, 0.8)) + col_smear * np.clip(arc_a[..., None] * 5.0, 0.0, 0.8)
    elif state == "medium_60":
        blind_a = unwiped_jagged * (0.16 + 0.44 * crust + 0.08 * dust_n)
        ridge_a = ridge_crust * 0.34
        trough_a = trough_band * 0.32
        arc_a = arcs * (0.140 * (1.0 - 0.52 * drv_core))
        wiped_speck = (1.0 - unwiped) * crust * 0.042 * (1.0 - 0.55 * drv_core)
        alpha = np.clip(blind_a + ridge_a + trough_a + arc_a + wiped_speck + splat_a * 0.40, 0.0, 0.70)
        col = col_dust * (1.0 - dust_n[..., None] * 0.38) + col_mud * (dust_n[..., None] * 0.38)
        col = col * (1.0 - bright_rim[..., None] * 0.58) + col_mineral * (bright_rim[..., None] * 0.58)
        arc_w = np.clip(arc_a * 4.8, 0.0, 0.80)[..., None]
        col = col * (1.0 - arc_w) + col_smear * arc_w
        col = col * (1.0 - splat_d[..., None] * 0.70) + col_mud * (splat_d[..., None] * 0.70)
    elif state == "heavy_100":
        blind_a = unwiped_jagged * (0.26 + 0.58 * crust + 0.12 * dust_n)
        ridge_a = ridge_crust * 0.50
        trough_a = trough_band * 0.46
        arc_a = arcs * (0.195 * (1.0 - 0.50 * drv_core))
        wiped_speck = (1.0 - unwiped) * crust * 0.060 * (1.0 - 0.55 * drv_core)
        alpha = np.clip(blind_a + ridge_a + trough_a + arc_a + wiped_speck + splat_a * 0.54, 0.0, 0.86)
        col = col_dust * (1.0 - dust_n[..., None] * 0.48) + col_mud * (dust_n[..., None] * 0.48)
        col = col * (1.0 - bright_rim[..., None] * 0.65) + col_mineral * (bright_rim[..., None] * 0.65)
        arc_w = np.clip(arc_a * 4.5, 0.0, 0.80)[..., None]
        col = col * (1.0 - arc_w) + col_smear * arc_w
        col = col * (1.0 - splat_d[..., None] * 0.75) + col_mud * (splat_d[..., None] * 0.75)
    elif state == "rain_washed":
        damp_blind = unwiped_jagged * (0.06 + 0.22 * crust + 0.05 * dust_n)
        damp_ridge = ridge_crust * 0.24
        arc_a = arcs * (0.095 * (1.0 - 0.50 * drv_core))
        runoff_env = np.clip(1.0 - yy * 1.10, 0.0, 1.0) * (0.30 + 0.70 * unwiped) + (1.0 - unwiped) * np.clip(0.35 - yy, 0.0, 0.35) * 1.5
        runoff_streaks = streaks * runoff_env * 0.18
        trough_mud = np.clip((yy - 0.84) / 0.16, 0.0, 1.0) * (0.14 + 0.20 * crust)
        alpha = np.clip(damp_blind + damp_ridge + arc_a + runoff_streaks + trough_mud + splat_a * 0.20, 0.0, 0.44)
        col = col_wet * (1.0 - bright_rim[..., None] * 0.32) + col_mineral * (bright_rim[..., None] * 0.32)
        arc_w = np.clip(arc_a * 5.0, 0.0, 0.65)[..., None]
        col = col * (1.0 - arc_w) + col_smear * arc_w
        col = col * (1.0 - splat_d[..., None] * 0.65) + col_mud * (splat_d[..., None] * 0.65)
    else:
        raise ValueError(f"Unknown state: {state}")

    # 冬季版叠层：压低大面积干泥灰背景（冬季空气湿冷，未刮区更通透），凸显左 A 柱推雪边、左下角与槽底的立体冰碴残雪！
    if is_winter and state != "clean":
        # 冬季未刮盲区的干灰减淡至 58%，避免整块右上角像沙漠黄土一样糊满
        alpha = alpha * (0.58 + 0.42 * (1.0 - unwiped))
        snow_scale = {
            "light_30": 0.52,
            "medium_60": 0.82,
            "heavy_100": 1.00,
            "rain_washed": 0.74,
        }[state]
        sm = snow_mask * snow_scale
        sr = slush_rim * snow_scale
        # 先铺半融湿冰水暗边 (RGB ~ 98,105,115)，再叠洁白碎冰晶核心 (RGB ~ 236,241,247)
        col_slush_dark = np.array([98.0, 105.0, 115.0], dtype=np.float32)
        col_slush_mid = np.array([178.0, 188.0, 200.0], dtype=np.float32)
        col_snow_bright = np.array([238.0, 243.0, 248.0], dtype=np.float32)
        rim_w = np.clip(sr * 0.85, 0.0, 0.75)[..., None]
        col = col * (1.0 - rim_w) + col_slush_dark * rim_w
        s_rgb = col_slush_mid * (1.0 - snow_core[..., None]) + col_snow_bright * snow_core[..., None]
        core_w = np.clip(sm * 1.30, 0.0, 0.96)[..., None]
        col = col * (1.0 - core_w) + s_rgb * core_w
        alpha = np.clip(np.maximum(alpha, sm * 0.92 + sr * 0.25) + sm * 0.14, 0.0, 0.90)

    # 驾驶员正前方核心视线安全保护
    max_drv = {"clean": 0.02, "light_30": 0.045, "medium_60": 0.075, "heavy_100": 0.105, "rain_washed": 0.065}[state]
    core_mask = np.clip((0.12 - unwiped) / 0.12, 0.0, 1.0) * drv_core
    alpha = alpha * (1.0 - core_mask) + np.minimum(alpha, max_drv) * core_mask

    rgba = np.empty((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(col, 0, 255).astype(np.uint8)
    rgba[..., 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    return rgba


def make_sidewindow_rgba(
    state: str,
    edition: str,
    crust: np.ndarray,
    bright_rim: np.ndarray,
    dust_n: np.ndarray,
    streaks: np.ndarray,
) -> np.ndarray:
    """
    严格贴合 2025 VNL 真实梯形侧窗几何边界（经 win_open.pim 与 anim.pim 顶点实测）：
      - 顶部与后视镜上方斜房檐边界: y_top_eave(x) = max(0.0, 0.65 - 2.32 * x)
        (x: 0.00..0.28 为 A 柱及后视镜上方的斜向门框挡雨檐；x: 0.28..1.00 为水平上窗框房檐)
      - 底部前低后高斜向密封刮水条: y_bot_sill(x) = 1.00 - 0.23 * x
        (x=0 前下角在 y=1.00，向车尾 B 柱抬升至 y=0.77)
    精细化层次：
      1) 后视镜上方的斜向门框房檐 + 顶部水平房檐紧贴窝风积灰带（雨水冲刷死角）；
      2) 从斜向房檐与上框悬垂流下的细密重力脏水滴痕 (eave_drips)；
      3) 沿真实斜向底部密封胶条全长分布的积灰带 + 摇窗胶条刮擦纵向微细划丝 (roller_lines)；
      4) 后视镜支架尾流涡旋灰雾 + B 柱竖槽积垢；
      5) 冬季版在底部斜密封条根部与斜房檐下缘窝藏极细微的一线冷白霜雪粒。
    """
    h, w = SW_H, SW_W
    is_winter = edition == "winter"
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]

    # 真实梯形玻璃上下边界距离场
    y_top_eave = np.maximum(0.0, 0.65 - 2.32 * xx)
    y_bot_sill = 1.00 - 0.23 * xx
    dist_top = np.maximum(0.0, yy - y_top_eave)
    dist_bot = np.maximum(0.0, y_bot_sill - yy)
    in_glass = np.clip((yy - (y_top_eave - 0.015)) / 0.02, 0.0, 1.0) * np.clip(((y_bot_sill + 0.015) - yy) / 0.02, 0.0, 1.0)

    # 1. 后视镜上方的斜房檐 & 顶部窗框房檐窝风积灰带（前段斜房檐 xx < 0.36 窝风更明显！）
    brow_boost = 1.0 + 0.42 * np.clip((0.36 - xx) / 0.36, 0.0, 1.0)
    top_eave_dust = (np.clip((0.14 - dist_top) / 0.14, 0.0, 1.0) ** 1.45) * brow_boost
    # 从房檐向下垂落的细脏水滴痕（紧贴房檐下 0..0.26 范围渐隐）
    eave_drips = streaks * (np.clip((0.26 - dist_top) / 0.26, 0.0, 1.0) ** 1.3) * brow_boost

    # 2. 前低后高斜向底部密封条积灰 + 车窗升降纵向微刮丝
    lower_seal = np.clip((0.24 - dist_bot) / 0.24, 0.0, 1.0) ** 1.35
    roller_lines = vertical_streaks(h, w, 6619, density=1.35) * (np.clip((0.38 - dist_bot) / 0.38, 0.0, 1.0) ** 1.2)

    # 3. B 柱后竖槽与前角胶条边缘
    rear_channel = np.clip((xx - 0.78) / 0.22, 0.0, 1.0) ** 1.40
    front_corner = np.clip((0.08 - xx) / 0.08, 0.0, 1.0) ** 1.30

    # 4. 后视镜支架后方斜向气流涡旋灰雾（沿斜底边上方展开）
    wake_center = (0.76 - 0.24 * xx)
    wake_dist = np.abs(yy - wake_center)
    wake_mask = (
        np.exp(-((wake_dist / 0.18) ** 2))
        * np.clip((xx - 0.05) / 0.25, 0.0, 1.0)
        * np.clip((0.95 - xx) / 0.22, 0.0, 1.0)
    )

    # 5. True Mirror FOV 后视镜观察通道保护区（位于斜房檐下方、底胶条上方的观察椭圆）
    mx = (xx - 0.24) / 0.19
    my = (yy - 0.58) / 0.19
    mirror_clear = np.exp(-((mx * mx + my * my) ** 1.65))
    # 注意不要把紧贴斜房檐根部 (dist_top < 0.05) 的自然胶条边灰完全抹空
    eave_rim_keep = np.clip((0.055 - dist_top) / 0.055, 0.0, 1.0)
    mirror_clear_eff = mirror_clear * (1.0 - 0.75 * eave_rim_keep)

    if not is_winter:
        col_mineral = np.array([192.0, 186.0, 174.0], dtype=np.float32)
        col_dust = np.array([144.0, 136.0, 122.0], dtype=np.float32)
        col_mud = np.array([76.0, 68.0, 56.0], dtype=np.float32)
        col_wet = np.array([96.0, 93.0, 86.0], dtype=np.float32)
    else:
        col_mineral = np.array([202.0, 206.0, 212.0], dtype=np.float32)
        col_dust = np.array([150.0, 155.0, 162.0], dtype=np.float32)
        col_mud = np.array([84.0, 86.0, 90.0], dtype=np.float32)
        col_wet = np.array([110.0, 116.0, 124.0], dtype=np.float32)

    gran = 0.36 + 0.84 * crust
    if state == "clean":
        alpha = (lower_seal * 0.030 + top_eave_dust * 0.025) * gran
        col = np.broadcast_to(col_dust, (h, w, 3)).copy()
    elif state == "light_30":
        a = (
            lower_seal * 0.22
            + top_eave_dust * 0.14
            + eave_drips * 0.06
            + roller_lines * 0.04
            + rear_channel * 0.12
            + wake_mask * 0.13
            + front_corner * 0.09
        ) * gran
        alpha = np.clip(a, 0.0, 0.32)
        col = col_dust * (1.0 - bright_rim[..., None] * 0.45) + col_mineral * (bright_rim[..., None] * 0.45)
    elif state == "medium_60":
        a = (
            lower_seal * 0.40
            + top_eave_dust * 0.25
            + eave_drips * 0.12
            + roller_lines * 0.075
            + rear_channel * 0.24
            + wake_mask * 0.25
            + front_corner * 0.16
        ) * gran
        alpha = np.clip(a + streaks * 0.04, 0.0, 0.55)
        col = col_dust * (1.0 - dust_n[..., None] * 0.35) + col_mud * (dust_n[..., None] * 0.35)
        col = col * (1.0 - bright_rim[..., None] * 0.55) + col_mineral * (bright_rim[..., None] * 0.55)
    elif state == "heavy_100":
        a = (
            lower_seal * 0.58
            + top_eave_dust * 0.36
            + eave_drips * 0.18
            + roller_lines * 0.11
            + rear_channel * 0.38
            + wake_mask * 0.38
            + front_corner * 0.24
        ) * gran
        alpha = np.clip(a + streaks * 0.065, 0.0, 0.74)
        col = col_dust * (1.0 - dust_n[..., None] * 0.45) + col_mud * (dust_n[..., None] * 0.45)
        col = col * (1.0 - bright_rim[..., None] * 0.60) + col_mineral * (bright_rim[..., None] * 0.60)
    elif state == "rain_washed":
        rain_trails = streaks * (0.07 + 0.15 * np.clip(1.0 - dist_top * 0.8, 0.25, 1.0))
        eave_runoff = eave_drips * 0.16 + top_eave_dust * 0.15 * gran
        water_spots = bright_rim * (0.04 + 0.10 * (wake_mask + lower_seal + rear_channel))
        damp_seal = lower_seal * (0.22 + 0.22 * crust) + roller_lines * 0.05
        damp_rear = rear_channel * 0.15 * gran
        alpha = np.clip(rain_trails + eave_runoff + water_spots + damp_seal + damp_rear, 0.0, 0.42)
        col = col_wet * (1.0 - bright_rim[..., None] * 0.40) + col_mineral * (bright_rim[..., None] * 0.40)
    else:
        raise ValueError(f"Unknown state: {state}")

    # 冬季侧窗：在斜向底密封胶条根部与后视镜上方斜房檐下缘窝藏极薄一线霜雪颗粒（克制细腻）
    if is_winter and state != "clean":
        sw_clump = fbm_noise(h, w, 7791, ((16, 0.45), (48, 0.35), (128, 0.20)))
        sill_frost = (np.clip((0.055 - dist_bot) / 0.055, 0.0, 1.0) ** 1.4) * np.clip((sw_clump - 0.25) / 0.65, 0.0, 1.0)
        eave_frost = (np.clip((0.042 - dist_top) / 0.042, 0.0, 1.0) ** 1.5) * np.clip((sw_clump - 0.35) / 0.60, 0.0, 1.0) * 0.75
        sc = {"light_30": 0.42, "medium_60": 0.68, "heavy_100": 0.88, "rain_washed": 0.60}[state]
        sf = np.clip((sill_frost + eave_frost) * (0.4 + 0.8 * crust) * sc, 0.0, 0.58)
        col_snow = np.array([216.0, 222.0, 230.0], dtype=np.float32)
        bw = np.clip(sf * 1.2, 0.0, 0.85)[..., None]
        col = col * (1.0 - bw) + col_snow * bw
        alpha = np.clip(np.maximum(alpha, sf * 0.85) + sf * 0.12, 0.0, 0.78)

    alpha = alpha * in_glass
    alpha = alpha * (1.0 - 0.88 * mirror_clear_eff)
    alpha = np.where(mirror_clear_eff > 0.55, np.minimum(alpha, 0.03), alpha)

    rgba = np.empty((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(col, 0, 255).astype(np.uint8)
    rgba[..., 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    return rgba


def png_to_bc3_dds(png_path: Path, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [str(TEXCONV_EXE), "-f", "BC3_UNORM", "-m", "0", "-y", "-o", str(out_dir), str(png_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    dds_path = out_dir / (png_path.stem + ".dds")
    if proc.returncode != 0 or not dds_path.exists():
        raise RuntimeError(f"texconv failed for {png_path}:\n{proc.stdout}\n{proc.stderr}")
    return dds_path


def _make_bg(w: int, h: int, winter: bool = False) -> np.ndarray:
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    if not winter:
        sky = np.array([78.0, 126.0, 178.0], dtype=np.float32)
        road = np.array([34.0, 38.0, 44.0], dtype=np.float32)
    else:
        # 阴天雪景公路背景（模拟 Frosty Winter 灰白天空与暗湿雪道，便于真实检视浅色残雪对比度）
        sky = np.array([148.0, 156.0, 166.0], dtype=np.float32)
        road = np.array([56.0, 60.0, 66.0], dtype=np.float32)
    t = np.clip((yy - 0.52) / 0.10, 0.0, 1.0)
    return sky * (1.0 - t[..., None]) + road * t[..., None]


def save_edition_preview(
    edition: str,
    previews: Dict[str, Tuple[np.ndarray, np.ndarray]],
    out_path: Path,
) -> None:
    is_win = edition == "winter"
    row_h, ws_w_p, sw_w_p, pad = 220, 440, 220, 16
    total_w = pad * 3 + ws_w_p + sw_w_p
    total_h = pad + len(STATES) * (row_h + pad) + 30
    canvas = Image.new("RGB", (total_w, total_h), (24, 28, 34))
    draw = ImageDraw.Draw(canvas)
    title = (
        "2025 Volvo VNL - FROSTY WINTER EDITION (Subtle Residual Snow + Road Salt + Refined Side Eaves)"
        if is_win
        else "2025 Volvo VNL - STANDARD EDITION (Photorealistic Dust/Mud + Refined Side Window Eaves)"
    )
    draw.text((pad, 8), title, fill=(230, 238, 245))
    bg_ws = _make_bg(ws_w_p, row_h, winter=is_win)
    bg_sw = _make_bg(sw_w_p, row_h, winter=is_win)
    for idx, st in enumerate(STATES):
        y0 = 32 + idx * (row_h + pad)
        ws_rgba, sw_rgba = previews[st]
        ws_s = np.asarray(Image.fromarray(ws_rgba, "RGBA").resize((ws_w_p, row_h), Image.Resampling.LANCZOS), dtype=np.float32)
        sw_s = np.asarray(Image.fromarray(sw_rgba, "RGBA").resize((sw_w_p, row_h), Image.Resampling.LANCZOS), dtype=np.float32)
        ws_a = ws_s[..., 3:4] / 255.0
        sw_a = sw_s[..., 3:4] / 255.0
        canvas.paste(Image.fromarray(np.clip(bg_ws * (1.0 - ws_a) + ws_s[..., :3] * ws_a, 0, 255).astype(np.uint8)), (pad, y0))
        canvas.paste(Image.fromarray(np.clip(bg_sw * (1.0 - sw_a) + sw_s[..., :3] * sw_a, 0, 255).astype(np.uint8)), (pad * 2 + ws_w_p, y0))
        draw.rectangle((pad, y0, pad + 185, y0 + 22), fill=(15, 18, 22))
        draw.text((pad + 6, y0 + 4), f"{edition.upper()}: {st}", fill=(180, 228, 255) if is_win else (245, 220, 150))
    canvas.save(out_path)
    print(f"[OK] Saved {edition} 5-state preview: {out_path}")


def save_comparison_preview(all_previews: Dict[str, Dict[str, Tuple[np.ndarray, np.ndarray]]]) -> None:
    """生成「原版 vs 冬季版」medium_60 & rain_washed 风挡+精细侧窗直出对比大图。"""
    ws_w_p, sw_w_p, row_h, pad = 640, 320, 320, 16
    rows = [
        ("standard", "medium_60", "STANDARD - medium_60 (Dry Granular Dust + Refined Mirror-Brow Side Eave)"),
        ("winter", "medium_60", "WINTER - medium_60 (Subtle A-Pillar & Cowl Residual Snow + Road-Salt Film)"),
        ("winter", "rain_washed", "WINTER - rain_washed / snow_wiped (Active Snowfall Slush Wedge + Salt Wiper Arcs)"),
    ]
    total_w = pad * 3 + ws_w_p + sw_w_p
    total_h = 36 + len(rows) * (row_h + pad)
    canvas = Image.new("RGB", (total_w, total_h), (20, 24, 30))
    draw = ImageDraw.Draw(canvas)
    draw.text((pad, 10), "Standard vs Frosty Winter Edition - High-Res Comparison (Windshield & Refined Trapezoid Side Window)", fill=(235, 240, 245))

    for idx, (ed, st, label) in enumerate(rows):
        y0 = 36 + idx * (row_h + pad)
        is_win = ed == "winter"
        bg_ws = _make_bg(ws_w_p, row_h, winter=is_win)
        bg_sw = _make_bg(sw_w_p, row_h, winter=is_win)
        ws_rgba, sw_rgba = all_previews[ed][st]
        ws_s = np.asarray(Image.fromarray(ws_rgba, "RGBA").resize((ws_w_p, row_h), Image.Resampling.LANCZOS), dtype=np.float32)
        sw_s = np.asarray(Image.fromarray(sw_rgba, "RGBA").resize((sw_w_p, row_h), Image.Resampling.LANCZOS), dtype=np.float32)
        ws_a = ws_s[..., 3:4] / 255.0
        sw_a = sw_s[..., 3:4] / 255.0
        canvas.paste(Image.fromarray(np.clip(bg_ws * (1.0 - ws_a) + ws_s[..., :3] * ws_a, 0, 255).astype(np.uint8)), (pad, y0))
        canvas.paste(Image.fromarray(np.clip(bg_sw * (1.0 - sw_a) + sw_s[..., :3] * sw_a, 0, 255).astype(np.uint8)), (pad * 2 + ws_w_p, y0))
        draw.rectangle((pad, y0, pad + 540, y0 + 22), fill=(14, 18, 24))
        draw.text((pad + 8, y0 + 4), label, fill=(185, 230, 255) if is_win else (245, 220, 150))

    canvas.save(COMPARE_OUT)
    print(f"[OK] Saved Standard vs Winter comparison: {COMPARE_OUT}")


def generate_all_glass_textures(editions_to_run: Tuple[str, ...] = ("standard", "winter")) -> None:
    if not WIPER_MASK_PATH.exists():
        raise FileNotFoundError(f"Missing wiper mask: {WIPER_MASK_PATH}. Run src/bake_wiper_mask.py first.")

    unwiped = np.asarray(
        Image.open(WIPER_MASK_PATH).convert("L").resize((WS_W, WS_H), Image.Resampling.BILINEAR),
        dtype=np.float32,
    ) / 255.0

    print("[GEN] Computing shared photorealistic granulation, wiper arcs & winter snow fields ...")
    ws_crust, ws_rim = dried_droplet_granulation(WS_H, WS_W, seed=5501, num_spots=22000)
    ws_arcs = wiper_concentric_arcs(WS_H, WS_W, unwiped, seed=5502)
    ws_dust = fbm_noise(WS_H, WS_W, 5503, ((8, 0.35), (24, 0.35), (72, 0.30)))
    ws_streaks = vertical_streaks(WS_H, WS_W, 5504, density=1.05)
    snow_mask, snow_core, slush_rim = build_winter_snow_overlay(WS_H, WS_W, unwiped, ws_crust, ws_rim, seed=7721)

    sw_crust, sw_rim = dried_droplet_granulation(SW_H, SW_W, seed=6601, num_spots=11000)
    sw_dust = fbm_noise(SW_H, SW_W, 6602, ((6, 0.35), (20, 0.35), (60, 0.30)))
    sw_streaks = vertical_streaks(SW_H, SW_W, 6603, density=1.20)

    all_previews: Dict[str, Dict[str, Tuple[np.ndarray, np.ndarray]]] = {}

    for edition in editions_to_run:
        ed_previews: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}
        for st in STATES:
            ws_rgba = make_windshield_rgba(
                st, edition, unwiped, ws_crust, ws_rim, ws_arcs, ws_dust, ws_streaks, snow_mask, snow_core, slush_rim
            )
            sw_rgba = make_sidewindow_rgba(st, edition, sw_crust, sw_rim, sw_dust, sw_streaks)
            ed_previews[st] = (ws_rgba, sw_rgba)

            st_png_dir = TEMP_DIR / edition / st
            st_png_dir.mkdir(parents=True, exist_ok=True)
            ws_png = st_png_dir / "windshield_dirt.png"
            sw_png = st_png_dir / "sidewindow_dirt.png"
            Image.fromarray(ws_rgba, "RGBA").save(ws_png)
            Image.fromarray(sw_rgba, "RGBA").save(sw_png)

            out_dir = STATES_OUT_DIR / edition / st
            ws_dds = png_to_bc3_dds(ws_png, out_dir)
            sw_dds = png_to_bc3_dds(sw_png, out_dir)

            # 向后兼容：standard 同时同步一份到 build/glass_states/<state>/
            if edition == "standard":
                compat_dir = STATES_OUT_DIR / st
                compat_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ws_dds, compat_dir / "windshield_dirt.dds")
                shutil.copy2(sw_dds, compat_dir / "sidewindow_dirt.dds")

            print(
                f"[PASS] edition={edition:8s} state={st:11s} | "
                f"ws_alpha_max={ws_rgba[...,3].max()/255:.2f} | sw_alpha_max={sw_rgba[...,3].max()/255:.2f}"
            )

        all_previews[edition] = ed_previews
        save_edition_preview(
            edition,
            ed_previews,
            PREVIEW_WIN_OUT if edition == "winter" else PREVIEW_STD_OUT,
        )

    if "standard" in all_previews and "winter" in all_previews:
        save_comparison_preview(all_previews)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--edition", choices=["standard", "winter", "both"], default="both")
    args = ap.parse_args()
    eds = ("standard", "winter") if args.edition == "both" else (args.edition,)
    generate_all_glass_textures(eds)
