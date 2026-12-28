#!/usr/bin/env python3
"""
生成 ATS 2025 Volvo VNL 860 静态分级车身与侧裙污渍涂装贴图（30% / 60% / 100%），
支持「原版 Standard（干灰泥浆）」与「冬季版 Winter（融雪盐灰 + 轮眉下裙残雪泥浆）」双版本输出。

精细化改进要点（严格对齐 template_vnl2025_860.png 真实 UV 岛）：
  1. 彻底消除旧版硬切矩形色块，全部按真实 UV 岛柔和羽化；
  2. 精细刻画「后视镜上方的车门框房檐 / 挡雨檐（Door & Mirror Brow Overhang）」窝风积灰与重力滴水痕；
  3. 补齐风挡上方车顶前檐（Sunvisor / Roof Brow）、高顶导流折线凹槽、左右后视镜外壳迎风面虫渍/盐雾；
  4. 高频多尺度微砂砾颗粒与切线细密甩泥点，告别大号椭圆卡通泥斑；
  5. 冬季版在同套精细 UV 结构上转为北美冬季撒盐公路的灰白盐霜膜 + 深色湿雪泥 + 下沿薄残雪边。
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = PROJECT_ROOT / "assets"
BUILD_DIR = PROJECT_ROOT / "build"
TEMP_DIR = BUILD_DIR / "_temp"

BASE_COLOR_PATH = ASSETS_DIR / "base_color.png"
DIRT_MASTER_STD = ASSETS_DIR / "dirt_master.png"
SKIRT_MASTER_STD = ASSETS_DIR / "sideskirt_dirt_master.png"
DIRT_MASTER_WIN = ASSETS_DIR / "dirt_master_winter.png"
SKIRT_MASTER_WIN = ASSETS_DIR / "sideskirt_dirt_master_winter.png"

TEXTURE_SIZE = (4096, 4096)
SIDESKIRT_SIZE = (2048, 2048)
ICON_SIZE = (256, 64)

DIRT_TIERS: Dict[str, Tuple[float, float, str]] = {
    "30": (0.32, 0.46, "30% Light Rain & Dust"),
    "60": (0.62, 0.74, "60% Medium Dry Dust & Mud"),
    "100": (1.00, 0.88, "100% Heavy Mud Road"),
}

WINTER_TIERS: Dict[str, Tuple[float, float, str]] = {
    "30": (0.34, 0.48, "30% Light Winter Salt & Frost"),
    "60": (0.64, 0.76, "60% Medium Road Salt & Slush"),
    "100": (1.00, 0.90, "100% Heavy Winter Highway Slush"),
}


def _require_imaging_deps():
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
    return np, Image, ImageDraw, ImageFilter


def detect_dds_tool() -> Optional[str]:
    local_texconv = PROJECT_ROOT / "tools" / "texconv.exe"
    if local_texconv.is_file():
        return str(local_texconv)
    for candidate in ("texconv.exe", "texconv", "nvcompress.exe", "nvcompress", "magick.exe", "magick"):
        found = shutil.which(candidate)
        if found:
            return found
    return None


def _fbm(np, Image, h: int, w: int, seed: int, grids: Tuple[Tuple[int, float], ...]):
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    tw = 0.0
    for g, wt in grids:
        arr = rng.random((max(2, g), max(2, g)), dtype=np.float32)
        im = Image.fromarray((arr * 255.0).astype(np.uint8), "L").resize((w, h), Image.Resampling.BICUBIC)
        acc += (np.asarray(im, dtype=np.float32) / 255.0) * wt
        tw += wt
    acc /= max(1e-6, tw)
    lo, hi = float(acc.min()), float(acc.max())
    return (acc - lo) / max(1e-6, hi - lo)


def _max_all(np, *arrs):
    out = arrs[0]
    for a in arrs[1:]:
        out = np.maximum(out, a)
    return out


def _soft_box(np, xn, yn, x0: float, x1: float, y0: float, y1: float, fx: float = 0.015, fy: float = 0.015):
    """四周带平滑余弦/线性羽化的 UV 岛遮罩，彻底消除硬切矩形边！"""
    mx = np.clip((xn - x0) / max(1e-5, fx), 0.0, 1.0) * np.clip((x1 - xn) / max(1e-5, fx), 0.0, 1.0)
    my = np.clip((yn - y0) / max(1e-5, fy), 0.0, 1.0) * np.clip((y1 - yn) / max(1e-5, fy), 0.0, 1.0)
    return mx * my


def generate_default_base_color(path: Path) -> None:
    _, Image, _, _ = _require_imaging_deps()
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", TEXTURE_SIZE, (245, 245, 245, 255)).save(path, "PNG")


def generate_refined_dirt_master(path: Path, edition: str = "standard") -> None:
    """
    按 template_vnl2025_860.png 精确 UV 岛生成精细化 4096x4096 车身污渍主图：
      - 重点强化：后视镜上方车门框房檐（挡雨檐斜边+横边）窝风积灰与滴水痕、
        风挡上方车顶前檐积灰、后视镜壳迎风面污渍、高顶导流折线凹槽积灰、下裙与轮眉细砂砾飞溅。
      - edition="winter"：北美冬季公路灰白盐霜 + 深色融雪泥浆 + 下裙/轮眉/前唇薄残雪结晶。
    """
    np, Image, ImageDraw, ImageFilter = _require_imaging_deps()
    path.parent.mkdir(parents=True, exist_ok=True)
    is_winter = edition == "winter"

    w, h = TEXTURE_SIZE
    rng = np.random.default_rng(20258601 if not is_winter else 20258609)

    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]

    mottle = _fbm(np, Image, h, w, 9101, ((10, 0.35), (30, 0.35), (90, 0.30)))
    fine_grit = _fbm(np, Image, h, w, 9102, ((80, 0.40), (220, 0.35), (520, 0.25)))
    micro = rng.random((h // 2, w // 2), dtype=np.float32) ** 1.5
    micro = np.asarray(
        Image.fromarray((micro * 255).astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    gran = 0.45 + 0.55 * mottle * (0.55 + 0.75 * fine_grit)

    def build_cab_side(y_local, side_mask):
        """
        y_local: 0.0 = 驾驶室侧壁最底边（门槛/侧裙上方）, 1.0 = 高顶最高脊线
        xn:      0.246 = A柱前端, 0.378 = 车门后缝(B柱), 0.609 = 卧铺尾端
        """
        # 1) 下部道路扬尘与盐雾渐变 (y_local: 0.0 -> 0.52)
        lower_spray = (np.clip((0.50 - y_local) / 0.50, 0.0, 1.0) ** 1.55) * 0.86

        # 2) 后视镜上方的车门框房檐 / 挡雨檐积灰（重点精细化区域！）
        # 车窗上檐在 xn: 0.255..0.382 之间：前段 (0.255..0.290) 随 A 柱斜向下至 y_local≈0.38，后段水平在 y_local≈0.61
        y_eave = 0.615 - np.clip((0.292 - xx) * 5.8, 0.0, 0.24)
        eave_x_mask = np.clip((xx - 0.248) / 0.012, 0.0, 1.0) * np.clip((0.392 - xx) / 0.014, 0.0, 1.0)
        # 紧贴房檐折边上下 2.5% 宽度内的窝风积灰带（雨水冲不到、车顶脏水在此挂边）
        eave_band = np.exp(-(((y_local - y_eave) / 0.028) ** 2)) * eave_x_mask * 0.52

        # 3) 后视镜支架底座后下方 (xn ≈ 0.258..0.295, y_local ≈ 0.16..0.42) 涡流灰影
        mirror_mount_wake = (
            np.exp(-(((xx - 0.276) / 0.026) ** 2 + ((y_local - 0.29) / 0.13) ** 2)) * 0.48
        )

        # 4) 860 高顶两条标志性横向空气动力学导流凹槽折线 (y_local ≈ 0.68 与 0.83) 窝灰
        crease_1 = np.exp(-(((y_local - 0.685) / 0.022) ** 2)) * np.clip((xx - 0.27) / 0.05, 0.0, 1.0) * 0.26
        crease_2 = np.exp(-(((y_local - 0.835) / 0.024) ** 2)) * np.clip((xx - 0.30) / 0.06, 0.0, 1.0) * 0.22
        roof_rim = np.exp(-(((y_local - 0.965) / 0.030) ** 2)) * 0.24

        return side_mask * _max_all(np, lower_spray, eave_band, mirror_mount_wake, crease_1, crease_2, roof_rim)

    # 上半侧车身 (UV 倒置: yn=0.012 为底, yn=0.358 为顶)
    top_mask = _soft_box(np, xx, yy, 0.244, 0.610, 0.010, 0.358, fx=0.012, fy=0.010)
    y_loc_top = np.clip((yy - 0.012) / 0.346, 0.0, 1.0)
    cab_top = build_cab_side(y_loc_top, top_mask)

    # 下半侧车身 (UV 正置: yn=0.988 为底, yn=0.642 为顶)
    bot_mask = _soft_box(np, xx, yy, 0.244, 0.610, 0.642, 0.990, fx=0.012, fy=0.010)
    y_loc_bot = np.clip((0.988 - yy) / 0.346, 0.0, 1.0)
    cab_bot = build_cab_side(y_loc_bot, bot_mask)

    # 前保险杠与翼子板轮眉（按真实 UV 岛柔和贴合，无硬边！）
    bumper_top = _soft_box(np, xx, yy, 0.006, 0.242, 0.008, 0.155, 0.012, 0.015) * (0.55 + 0.38 * np.clip((0.18 - xx) / 0.18, 0.0, 1.0))
    bumper_bot = _soft_box(np, xx, yy, 0.006, 0.242, 0.845, 0.992, 0.012, 0.015) * (0.55 + 0.38 * np.clip((0.18 - xx) / 0.18, 0.0, 1.0))

    fender_top = _soft_box(np, xx, yy, 0.005, 0.268, 0.155, 0.268, 0.015, 0.018) * np.exp(-(((xx - 0.145) / 0.13) ** 2)) * 0.86
    fender_bot = _soft_box(np, xx, yy, 0.005, 0.268, 0.732, 0.845, 0.015, 0.018) * np.exp(-(((xx - 0.145) / 0.13) ** 2)) * 0.86

    # 门槛踏板饰条（柔和羽化限制在饰条岛内，彻底消除旧版大硬块！）
    step_top = _soft_box(np, xx, yy, 0.010, 0.302, 0.292, 0.334, 0.018, 0.010) * 0.68
    step_bot = _soft_box(np, xx, yy, 0.010, 0.302, 0.666, 0.708, 0.018, 0.010) * 0.68

    # 左右主后视镜外壳（xn: 0.006..0.052, yn: 0.338..0.416 & 0.584..0.662）迎风虫渍/盐灰与下沿积垢
    mir_top = _soft_box(np, xx, yy, 0.006, 0.054, 0.338, 0.416, 0.006, 0.010) * (0.52 + 0.30 * fine_grit)
    mir_bot = _soft_box(np, xx, yy, 0.006, 0.054, 0.584, 0.662, 0.006, 0.010) * (0.52 + 0.30 * fine_grit)

    # 引擎盖鼻锥迎风面 (xn: 0.008..0.200, yn: 0.375..0.625)
    hood_mask = _soft_box(np, xx, yy, 0.008, 0.202, 0.375, 0.625, 0.012, 0.018)
    hood_grad = (np.clip((0.185 - xx) / 0.185, 0.0, 1.0) ** 1.45) * (0.72 + 0.28 * np.sin(yy * 170.0))
    hood_dust = hood_mask * hood_grad * 0.76

    # 风挡正上方车顶前檐 / 遮阳眉凹槽 ("风挡上方房檐", xn: 0.246..0.286, yn: 0.390..0.610)
    visor_brow = _soft_box(np, xx, yy, 0.246, 0.286, 0.390, 0.610, 0.006, 0.014) * (0.48 + 0.32 * fine_grit)

    # 车顶中央轻浮灰 (xn: 0.282..0.608, yn: 0.375..0.625)
    roof_mask = _soft_box(np, xx, yy, 0.282, 0.608, 0.375, 0.625, 0.018, 0.018)
    roof_edge_boost = np.exp(-(((np.minimum(yy - 0.375, 0.625 - yy)) / 0.035) ** 2)) * 0.18
    roof_dust = roof_mask * (0.07 + roof_edge_boost)

    # 卧铺后墙负压涡流积灰 (xn: 0.645..0.915, yn: 0.615..0.978) 与导流侧翼 (xn: 0.630..0.935, yn: 0.020..0.385)
    rear_mask = _soft_box(np, xx, yy, 0.645, 0.915, 0.615, 0.978, 0.018, 0.018)
    rear_dust = rear_mask * (0.20 + 0.72 * (np.clip((yy - 0.66) / 0.31, 0.0, 1.0) ** 1.30))

    ext_mask = _soft_box(np, xx, yy, 0.630, 0.935, 0.020, 0.385, 0.015, 0.015)
    ext_dust = ext_mask * (0.18 + 0.66 * (np.clip((yy - 0.14) / 0.24, 0.0, 1.0) ** 1.35))

    combined = _max_all(
        np,
        cab_top, cab_bot,
        bumper_top, bumper_bot,
        fender_top, fender_bot,
        step_top, step_bot,
        mir_top, mir_bot,
        hood_dust, visor_brow, roof_dust,
        rear_dust, ext_dust,
    )
    dust_alpha = np.clip(combined * gran * (0.72 + 0.48 * micro), 0.0, 0.93)

    rgb = np.zeros((h, w, 3), dtype=np.float32)
    if not is_winter:
        # 原版：写实干砂尘 + 深灰褐路泥颗粒混合
        rgb[..., 0] = 108.0 + 42.0 * fine_grit + 16.0 * (micro > 0.7)
        rgb[..., 1] = 97.0 + 38.0 * fine_grit + 14.0 * (micro > 0.7)
        rgb[..., 2] = 82.0 + 32.0 * fine_grit + 12.0 * (micro > 0.7)
    else:
        # 冬季版：北美冬季撒盐公路灰白盐霜 (Road-Salt Brine) + 冷湿沥青泥 + 轮眉下沿薄雪霜
        salt_factor = np.clip(0.35 + 0.65 * fine_grit, 0.0, 1.0)
        rgb[..., 0] = 112.0 + 78.0 * salt_factor + 26.0 * (micro > 0.76)
        rgb[..., 1] = 116.0 + 80.0 * salt_factor + 28.0 * (micro > 0.76)
        rgb[..., 2] = 122.0 + 82.0 * salt_factor + 30.0 * (micro > 0.76)
        # 在门槛底沿、前保险杠底沿与房檐上沿叠加微量冷白薄残雪边（克制不夸张）
        snow_rim = (
            cab_top * np.clip((0.08 - y_loc_top) / 0.08, 0.0, 1.0)
            + cab_bot * np.clip((0.08 - y_loc_bot) / 0.08, 0.0, 1.0)
            + (fender_top + fender_bot) * 0.45
            + visor_brow * 0.55
        ) * (0.4 + 0.8 * (micro > 0.58))
        snow_w = np.clip(snow_rim * 0.65, 0.0, 0.72)[..., None]
        rgb = rgb * (1.0 - snow_w) + np.array([218.0, 224.0, 232.0], dtype=np.float32) * snow_w
        dust_alpha = np.clip(dust_alpha + snow_rim * 0.22, 0.0, 0.95)

    base_rgba = np.zeros((h, w, 4), dtype=np.uint8)
    base_rgba[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    base_rgba[..., 3] = np.clip(dust_alpha * 255.0, 0, 255).astype(np.uint8)
    canvas = Image.fromarray(base_rgba)

    # 细颗粒飞溅与精细门缝/后视镜房檐重力滴水痕（告别粗硬竖线与大圆饼！）
    detail_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(detail_layer)

    # 1) 前轮眉切线高频细泥点/雪泥粒（半径严格控制在 1~4px）
    wheel_origins = [
        (w * 0.235, h * 0.042, 1, 1),
        (w * 0.165, h * 0.165, 1, -1),
        (w * 0.235, h * 0.958, 1, -1),
        (w * 0.165, h * 0.835, 1, 1),
    ]
    for ox, oy, dx, dy in wheel_origins:
        for _ in range(1400):
            dist = float(rng.exponential(scale=w * 0.072))
            ang = np.deg2rad(float(rng.normal(19.0, 11.0)))
            px = ox + dx * np.cos(ang) * dist
            py = oy + dy * np.sin(ang) * dist
            if 0 <= px < w and 0 <= py < h:
                nf = max(0.25, 1.0 - dist / (w * 0.26))
                r = float(rng.uniform(0.8, 3.2)) * nf + 0.6
                if not is_winter:
                    c = (int(rng.integers(62, 108)), int(rng.integers(54, 94)), int(rng.integers(42, 76)), int(rng.integers(90, 210) * nf))
                else:
                    # 冬季：半数深色湿雪泥点 + 半数灰白盐霜结晶点
                    if rng.random() < 0.45:
                        c = (int(rng.integers(190, 228)), int(rng.integers(196, 232)), int(rng.integers(204, 238)), int(rng.integers(95, 205) * nf))
                    else:
                        c = (int(rng.integers(68, 104)), int(rng.integers(70, 106)), int(rng.integers(74, 110)), int(rng.integers(95, 210) * nf))
                draw.ellipse((px - r * 1.5, py - r, px + r * 1.5, py + r), fill=c)

    # 2) 后视镜底座、车门上房檐前角、B柱门缝与行李舱门柔和弯曲水痕（分段微曲细线）
    drip_x_list = [0.260, 0.278, 0.378, 0.495, 0.588]
    streak_col = (78, 72, 62) if not is_winter else (92, 96, 102)
    for sx_norm in drip_x_list:
        sx = w * sx_norm
        for _ in range(14):
            # 下半侧（正置：向下即 +y）
            x0 = sx + rng.normal(0, 6.0)
            y0 = rng.uniform(h * 0.775, h * 0.885)
            length = rng.uniform(h * 0.05, h * 0.14)
            ym = y0 + length * 0.5
            xm = x0 + rng.normal(0, 1.8)
            a = int(rng.integers(45, 115))
            lw = int(rng.integers(1, 3))
            draw.line([(x0, y0), (xm, ym), (xm + rng.normal(0, 1.5), min(h - 4, y0 + length))], fill=(*streak_col, a), width=lw)

            # 上半侧（倒置：向下即 -y）
            x1 = sx + rng.normal(0, 6.0)
            y1 = rng.uniform(h * 0.115, h * 0.225)
            ym1 = y1 - length * 0.5
            xm1 = x1 + rng.normal(0, 1.8)
            draw.line([(x1, y1), (xm1, ym1), (xm1 + rng.normal(0, 1.5), max(4, y1 - length))], fill=(*streak_col, a), width=lw)

    detail_layer = detail_layer.filter(ImageFilter.GaussianBlur(radius=1.15))
    canvas = Image.alpha_composite(canvas, detail_layer)
    canvas.save(path, "PNG")
    print(f"[OK] 已生成精细化 860 车身污渍主图 ({edition}): {path}")


def generate_refined_sideskirt_master(path: Path, edition: str = "standard") -> None:
    np, Image, ImageDraw, ImageFilter = _require_imaging_deps()
    path.parent.mkdir(parents=True, exist_ok=True)
    is_winter = edition == "winter"

    w, h = SIDESKIRT_SIZE
    rng = np.random.default_rng(20258611 if not is_winter else 20258619)
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]

    mottle = _fbm(np, Image, h, w, 9201, ((8, 0.4), (28, 0.35), (84, 0.25)))
    fine = _fbm(np, Image, h, w, 9202, ((64, 0.5), (180, 0.5)))

    panel = _soft_box(np, xx, yy, 0.030, 0.890, 0.160, 0.840, 0.016, 0.016)
    edge_dist = np.minimum.reduce([
        np.abs(yy - 0.33),
        np.abs(yy - 0.495),
        np.abs(yy - 0.505),
        np.abs(yy - 0.67),
    ])
    spray = np.clip(1.0 - edge_dist / 0.14, 0.0, 1.0) ** 1.25
    end_boost = np.maximum(np.exp(-((xx - 0.12) / 0.14) ** 2), np.exp(-((xx - 0.72) / 0.16) ** 2)) * 0.40
    cap_mask = _soft_box(np, xx, yy, 0.760, 0.960, 0.270, 0.730, 0.015, 0.015)

    dust_alpha = np.clip(
        np.maximum(panel * (spray * 0.80 + end_boost), cap_mask * 0.48) * (0.48 + 0.52 * mottle) * (0.65 + 0.55 * fine),
        0.0,
        0.94,
    )

    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    if not is_winter:
        rgba[..., 0] = np.clip(106.0 + 38.0 * fine, 0, 255).astype(np.uint8)
        rgba[..., 1] = np.clip(95.0 + 34.0 * fine, 0, 255).astype(np.uint8)
        rgba[..., 2] = np.clip(80.0 + 28.0 * fine, 0, 255).astype(np.uint8)
    else:
        # 冬季侧裙：融雪盐霜 + 贴地边薄雪壳
        snow_edge = np.clip(1.0 - edge_dist / 0.032, 0.0, 1.0) * (0.4 + 0.6 * fine) * panel
        r = 114.0 + 76.0 * fine + 45.0 * snow_edge
        g = 118.0 + 78.0 * fine + 46.0 * snow_edge
        b = 124.0 + 80.0 * fine + 48.0 * snow_edge
        rgba[..., 0] = np.clip(r, 0, 255).astype(np.uint8)
        rgba[..., 1] = np.clip(g, 0, 255).astype(np.uint8)
        rgba[..., 2] = np.clip(b, 0, 255).astype(np.uint8)
        dust_alpha = np.clip(dust_alpha + snow_edge * 0.24, 0.0, 0.95)
    rgba[..., 3] = np.clip(dust_alpha * 255.0, 0, 255).astype(np.uint8)

    canvas = Image.fromarray(rgba)
    splat = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(splat)
    for _ in range(1300):
        px = float(rng.uniform(w * 0.05, w * 0.30)) if rng.random() < 0.5 else float(rng.uniform(w * 0.55, w * 0.85))
        py = float(rng.uniform(h * 0.18, h * 0.82))
        r = float(rng.uniform(0.8, 3.0))
        if not is_winter:
            c = (int(rng.integers(60, 100)), int(rng.integers(50, 86)), int(rng.integers(40, 70)), int(rng.integers(95, 200)))
        else:
            c = (int(rng.integers(188, 226)), int(rng.integers(194, 232)), int(rng.integers(202, 238)), int(rng.integers(95, 195)))
        draw.ellipse((px - r * 1.6, py - r, px + r * 1.6, py + r), fill=c)

    splat = splat.filter(ImageFilter.GaussianBlur(radius=0.9))
    canvas = Image.alpha_composite(canvas, splat)
    canvas.save(path, "PNG")
    print(f"[OK] 已生成精细化侧裙污渍主图 ({edition}): {path}")


def composite_tier_texture(base_img, dirt_img, intensity: float, alpha_drop_strength: float, target_size: Tuple[int, int] = TEXTURE_SIZE):
    np, Image, _, _ = _require_imaging_deps()
    base_rgba = base_img.convert("RGBA")
    if base_rgba.size != target_size:
        base_rgba = base_rgba.resize(target_size, Image.Resampling.LANCZOS)
    dirt_rgba = dirt_img.convert("RGBA")
    if dirt_rgba.size != target_size:
        dirt_rgba = dirt_rgba.resize(target_size, Image.Resampling.LANCZOS)

    base_arr = np.asarray(base_rgba, dtype=np.float32)
    dirt_arr = np.asarray(dirt_rgba, dtype=np.float32)
    base_rgb = base_arr[..., :3]
    base_a = base_arr[..., 3] / 255.0
    dirt_rgb = dirt_arr[..., :3]
    dirt_a = np.clip((dirt_arr[..., 3] / 255.0) * intensity, 0.0, 1.0)

    out_rgb = dirt_rgb * dirt_a[..., None] + base_rgb * (1.0 - dirt_a[..., None])
    out_a = np.clip(base_a * (1.0 - dirt_a * alpha_drop_strength), 0.16, 1.0)

    out_rgba = np.empty((target_size[1], target_size[0], 4), dtype=np.uint8)
    out_rgba[..., :3] = np.clip(out_rgb, 0, 255).astype(np.uint8)
    out_rgba[..., 3] = np.clip(out_a * 255.0, 0, 255).astype(np.uint8)
    return Image.fromarray(out_rgba, mode="RGBA")


def create_ui_icon(tier_key: str, tier_label: str, intensity: float, edition: str = "standard"):
    np, Image, ImageDraw, _ = _require_imaging_deps()
    w, h = ICON_SIZE
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    grad = np.clip((xx * 0.55 + yy * 0.85 - 0.15) * intensity * 1.15, 0.0, 1.0)

    clean = np.array([240.0, 242.0, 245.0], dtype=np.float32)
    dirt = np.array([106.0, 92.0, 74.0] if edition == "standard" else [132.0, 142.0, 156.0], dtype=np.float32)
    rgb = clean * (1.0 - grad[..., None]) + dirt * grad[..., None]

    rgba = np.empty((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    rgba[..., 3] = 255
    img = Image.fromarray(rgba, mode="RGBA")
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, w - 1, h - 1), outline=(45, 45, 48, 255), width=2)
    draw.rectangle((6, 6, 198, 26), fill=(24, 24, 28, 205))
    tag = "VNL WINTER" if edition == "winter" else "VNL DIRT"
    draw.text((12, 11), f"{tag} {tier_key}%", fill=(245, 245, 245, 255))
    draw.text((12, 42), tier_label.split(" ", 1)[-1], fill=(25, 25, 28, 235))
    return img


def convert_png_to_dds(png_path: Path, dds_path: Path, tool: str, generate_mipmaps: bool = True) -> bool:
    dds_path.parent.mkdir(parents=True, exist_ok=True)
    mip_flag = "0" if generate_mipmaps else "1"
    cmd = [tool, "-f", "BC3_UNORM", "-m", mip_flag, "-y", "-o", str(dds_path.parent), str(png_path)]
    res = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    produced = dds_path.parent / f"{png_path.stem}.dds"
    if res.returncode == 0 and produced.is_file():
        if produced.resolve() != dds_path.resolve():
            shutil.move(str(produced), str(dds_path))
        return True
    print(f"[警告] texconv 转换失败: {res.stderr.strip() or res.stdout.strip()}")
    return False


def generate_edition_body_textures(edition: str = "standard", regenerate_masters: bool = False) -> Dict[str, object]:
    _, Image, _, _ = _require_imaging_deps()
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    TEMP_DIR.mkdir(parents=True, exist_ok=True)

    if edition == "standard":
        out_root = BUILD_DIR
        dirt_master = DIRT_MASTER_STD
        skirt_master = SKIRT_MASTER_STD
        tiers = DIRT_TIERS
    else:
        out_root = BUILD_DIR / "winter_body"
        dirt_master = DIRT_MASTER_WIN
        skirt_master = SKIRT_MASTER_WIN
        tiers = WINTER_TIERS

    paintjob_dir = out_root / "vehicle" / "truck" / "upgrade" / "paintjob" / "vnl_dirt"
    ui_dir = out_root / "material" / "ui" / "accessory"
    paintjob_dir.mkdir(parents=True, exist_ok=True)
    ui_dir.mkdir(parents=True, exist_ok=True)

    if not BASE_COLOR_PATH.is_file():
        generate_default_base_color(BASE_COLOR_PATH)
    if regenerate_masters or not dirt_master.is_file():
        generate_refined_dirt_master(dirt_master, edition=edition)
    if regenerate_masters or not skirt_master.is_file():
        generate_refined_sideskirt_master(skirt_master, edition=edition)

    dds_tool = detect_dds_tool()
    assert dds_tool, "Missing texconv.exe in tools/"

    base_img = Image.open(BASE_COLOR_PATH)
    dirt_img = Image.open(dirt_master)
    skirt_img_master = Image.open(skirt_master)

    exported_dds = []
    ep_temp = TEMP_DIR / f"body_{edition}"
    ep_temp.mkdir(parents=True, exist_ok=True)

    for tier_key, (intensity, alpha_drop, label) in tiers.items():
        print(f"[合成车身 {edition}] {tier_key}% ({label}) ...")
        body_img = composite_tier_texture(base_img, dirt_img, intensity, alpha_drop, TEXTURE_SIZE)
        body_png = ep_temp / f"vnl_dirt_{tier_key}.png"
        body_dds = paintjob_dir / f"vnl_dirt_{tier_key}.dds"
        body_img.save(body_png, "PNG")
        if convert_png_to_dds(body_png, body_dds, dds_tool, True):
            exported_dds.append(body_dds)

        sk_img = composite_tier_texture(base_img, skirt_img_master, intensity, alpha_drop, SIDESKIRT_SIZE)
        sk_png = ep_temp / f"vnl_dirt_{tier_key}_sideskirt.png"
        sk_dds = paintjob_dir / f"vnl_dirt_{tier_key}_sideskirt.dds"
        sk_img.save(sk_png, "PNG")
        if convert_png_to_dds(sk_png, sk_dds, dds_tool, True):
            exported_dds.append(sk_dds)

        ic_img = create_ui_icon(tier_key, label, intensity, edition=edition)
        ic_png = ep_temp / f"icon_vnl_dirt_{tier_key}.png"
        ic_dds = ui_dir / f"vnl_dirt_{tier_key}.dds"
        ic_img.save(ic_png, "PNG")
        if convert_png_to_dds(ic_png, ic_dds, dds_tool, False):
            exported_dds.append(ic_dds)

    return {"edition": edition, "exported_dds": exported_dds}


def generate_all_textures() -> Dict[str, object]:
    return generate_edition_body_textures("standard", regenerate_masters=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--edition", choices=["standard", "winter", "both"], default="both")
    ap.add_argument("--regen-masters", action="store_true", help="强制按新精细化算法重新生成 dirt_master*.png")
    args = ap.parse_args()
    editions = ["standard", "winter"] if args.edition == "both" else [args.edition]
    for ed in editions:
        res = generate_edition_body_textures(ed, regenerate_masters=args.regen_masters)
        print(f"[完成 {ed}] 导出 DDS 数量: {len(res['exported_dds'])}")
