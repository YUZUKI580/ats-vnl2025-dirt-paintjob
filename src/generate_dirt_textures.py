#!/usr/bin/env python3
"""
生成 ATS 2025 Volvo VNL 860 车身、侧裙与后导流保险杠污渍涂装贴图：
  1. 静态三档（30% / 60% / 100%）+ 第 4 槽位「AUTO 全自动遥测同步涂装」UI 图标；
  2. 补齐原厂独立材质喷漆配件 `r_bumper.fl_pnt`（FlowBelow 后保险杠）与 `cabdefl.std_74m`
     的满幅 512x512 尾流负压污渍贴图 (`*_rear_acc.dds`)，彻底消除车尾亮白割裂感；
  3. 生成 5 态全车自动演进贴图库 (`build/body_states/<edition>/<state>/`:
     `clean`, `light_30`, `medium_60`, `heavy_100`, `rain_washed`)，供 `dirt_daemon.py` 与
     3D 玻璃污渍同步切换，实现整车内外一体变脏与雨雪冲刷；
  4. 同时支持「原版 Standard」与「冬季版 Frosty Winter」双套生成。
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
BODY_STATES_DIR = BUILD_DIR / "body_states"

BASE_COLOR_PATH = ASSETS_DIR / "base_color.png"
DIRT_MASTER_STD = ASSETS_DIR / "dirt_master.png"
SKIRT_MASTER_STD = ASSETS_DIR / "sideskirt_dirt_master.png"
REAR_MASTER_STD = ASSETS_DIR / "rear_acc_dirt_master.png"

DIRT_MASTER_WIN = ASSETS_DIR / "dirt_master_winter.png"
SKIRT_MASTER_WIN = ASSETS_DIR / "sideskirt_dirt_master_winter.png"
REAR_MASTER_WIN = ASSETS_DIR / "rear_acc_dirt_master_winter.png"

TEXTURE_SIZE = (4096, 4096)
SIDESKIRT_SIZE = (2048, 2048)
REAR_ACC_SIZE = (512, 512)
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
    mx = np.clip((xn - x0) / max(1e-5, fx), 0.0, 1.0) * np.clip((x1 - xn) / max(1e-5, fx), 0.0, 1.0)
    my = np.clip((yn - y0) / max(1e-5, fy), 0.0, 1.0) * np.clip((y1 - yn) / max(1e-5, fy), 0.0, 1.0)
    return mx * my


def generate_default_base_color(path: Path) -> None:
    _, Image, _, _ = _require_imaging_deps()
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", TEXTURE_SIZE, (245, 245, 245, 255)).save(path, "PNG")


def generate_refined_dirt_master(path: Path, edition: str = "standard") -> None:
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
        lower_spray = (np.clip((0.50 - y_local) / 0.50, 0.0, 1.0) ** 1.55) * 0.86
        y_eave = 0.615 - np.clip((0.292 - xx) * 5.8, 0.0, 0.24)
        eave_x_mask = np.clip((xx - 0.248) / 0.012, 0.0, 1.0) * np.clip((0.392 - xx) / 0.014, 0.0, 1.0)
        eave_band = np.exp(-(((y_local - y_eave) / 0.028) ** 2)) * eave_x_mask * 0.52
        mirror_mount_wake = np.exp(-(((xx - 0.276) / 0.026) ** 2 + ((y_local - 0.29) / 0.13) ** 2)) * 0.48
        crease_1 = np.exp(-(((y_local - 0.685) / 0.022) ** 2)) * np.clip((xx - 0.27) / 0.05, 0.0, 1.0) * 0.26
        crease_2 = np.exp(-(((y_local - 0.835) / 0.024) ** 2)) * np.clip((xx - 0.30) / 0.06, 0.0, 1.0) * 0.22
        roof_rim = np.exp(-(((y_local - 0.965) / 0.030) ** 2)) * 0.24
        return side_mask * _max_all(np, lower_spray, eave_band, mirror_mount_wake, crease_1, crease_2, roof_rim)

    top_mask = _soft_box(np, xx, yy, 0.244, 0.610, 0.010, 0.358, fx=0.012, fy=0.010)
    y_loc_top = np.clip((yy - 0.012) / 0.346, 0.0, 1.0)
    cab_top = build_cab_side(y_loc_top, top_mask)

    bot_mask = _soft_box(np, xx, yy, 0.244, 0.610, 0.642, 0.990, fx=0.012, fy=0.010)
    y_loc_bot = np.clip((0.988 - yy) / 0.346, 0.0, 1.0)
    cab_bot = build_cab_side(y_loc_bot, bot_mask)

    bumper_top = _soft_box(np, xx, yy, 0.006, 0.242, 0.008, 0.155, 0.012, 0.015) * (0.55 + 0.38 * np.clip((0.18 - xx) / 0.18, 0.0, 1.0))
    bumper_bot = _soft_box(np, xx, yy, 0.006, 0.242, 0.845, 0.992, 0.012, 0.015) * (0.55 + 0.38 * np.clip((0.18 - xx) / 0.18, 0.0, 1.0))
    fender_top = _soft_box(np, xx, yy, 0.005, 0.268, 0.155, 0.268, 0.015, 0.018) * np.exp(-(((xx - 0.145) / 0.13) ** 2)) * 0.86
    fender_bot = _soft_box(np, xx, yy, 0.005, 0.268, 0.732, 0.845, 0.015, 0.018) * np.exp(-(((xx - 0.145) / 0.13) ** 2)) * 0.86
    step_top = _soft_box(np, xx, yy, 0.010, 0.302, 0.292, 0.334, 0.018, 0.010) * 0.68
    step_bot = _soft_box(np, xx, yy, 0.010, 0.302, 0.666, 0.708, 0.018, 0.010) * 0.68
    mir_top = _soft_box(np, xx, yy, 0.006, 0.054, 0.338, 0.416, 0.006, 0.010) * (0.52 + 0.30 * fine_grit)
    mir_bot = _soft_box(np, xx, yy, 0.006, 0.054, 0.584, 0.662, 0.006, 0.010) * (0.52 + 0.30 * fine_grit)
    hood_mask = _soft_box(np, xx, yy, 0.008, 0.202, 0.375, 0.625, 0.012, 0.018)
    hood_grad = (np.clip((0.185 - xx) / 0.185, 0.0, 1.0) ** 1.45) * (0.72 + 0.28 * np.sin(yy * 170.0))
    hood_dust = hood_mask * hood_grad * 0.76
    visor_brow = _soft_box(np, xx, yy, 0.246, 0.286, 0.390, 0.610, 0.006, 0.014) * (0.48 + 0.32 * fine_grit)
    roof_mask = _soft_box(np, xx, yy, 0.282, 0.608, 0.375, 0.625, 0.018, 0.018)
    roof_edge_boost = np.exp(-(((np.minimum(yy - 0.375, 0.625 - yy)) / 0.035) ** 2)) * 0.18
    roof_dust = roof_mask * (0.07 + roof_edge_boost)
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
        rgb[..., 0] = 108.0 + 42.0 * fine_grit + 16.0 * (micro > 0.7)
        rgb[..., 1] = 97.0 + 38.0 * fine_grit + 14.0 * (micro > 0.7)
        rgb[..., 2] = 82.0 + 32.0 * fine_grit + 12.0 * (micro > 0.7)
    else:
        salt_factor = np.clip(0.35 + 0.65 * fine_grit, 0.0, 1.0)
        rgb[..., 0] = 112.0 + 78.0 * salt_factor + 26.0 * (micro > 0.76)
        rgb[..., 1] = 116.0 + 80.0 * salt_factor + 28.0 * (micro > 0.76)
        rgb[..., 2] = 122.0 + 82.0 * salt_factor + 30.0 * (micro > 0.76)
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

    detail_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(detail_layer)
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
                    if rng.random() < 0.45:
                        c = (int(rng.integers(190, 228)), int(rng.integers(196, 232)), int(rng.integers(204, 238)), int(rng.integers(95, 205) * nf))
                    else:
                        c = (int(rng.integers(68, 104)), int(rng.integers(70, 106)), int(rng.integers(74, 110)), int(rng.integers(95, 210) * nf))
                draw.ellipse((px - r * 1.5, py - r, px + r * 1.5, py + r), fill=c)

    drip_x_list = [0.260, 0.278, 0.378, 0.495, 0.588]
    streak_col = (78, 72, 62) if not is_winter else (92, 96, 102)
    for sx_norm in drip_x_list:
        sx = w * sx_norm
        for _ in range(14):
            x0 = sx + rng.normal(0, 6.0)
            y0 = rng.uniform(h * 0.775, h * 0.885)
            length = rng.uniform(h * 0.05, h * 0.14)
            ym = y0 + length * 0.5
            xm = x0 + rng.normal(0, 1.8)
            a = int(rng.integers(45, 115))
            lw = int(rng.integers(1, 3))
            draw.line([(x0, y0), (xm, ym), (xm + rng.normal(0, 1.5), min(h - 4, y0 + length))], fill=(*streak_col, a), width=lw)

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
    edge_dist = np.minimum(
        np.minimum(np.abs(yy - 0.33), np.abs(yy - 0.495)),
        np.minimum(np.abs(yy - 0.505), np.abs(yy - 0.67)),
    )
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
        snow_edge = np.clip(1.0 - edge_dist / 0.032, 0.0, 1.0) * (0.4 + 0.6 * fine) * panel
        rgba[..., 0] = np.clip(114.0 + 76.0 * fine + 45.0 * snow_edge, 0, 255).astype(np.uint8)
        rgba[..., 1] = np.clip(118.0 + 78.0 * fine + 46.0 * snow_edge, 0, 255).astype(np.uint8)
        rgba[..., 2] = np.clip(124.0 + 80.0 * fine + 48.0 * snow_edge, 0, 255).astype(np.uint8)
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


def generate_refined_rear_acc_master(path: Path, edition: str = "standard") -> None:
    """
    生成满幅 512x512 透明底污渍主图，专供 `r_bumper.fl_pnt`（车尾 FlowBelow 喷漆后导流保险杠）
    与 `cabdefl.std_74m`（驾驶室侧导流板）：
    - 满幅全覆盖（像原厂 shared_*.tobj 一样无任何空白死角，无论配件 UV 落在哪里都严丝合缝）；
    - 模拟驱动轮后方强烈的负压扬尘/泥雾/融雪盐霜 + 细碎泥点飞溅。
    """
    np, Image, ImageDraw, ImageFilter = _require_imaging_deps()
    path.parent.mkdir(parents=True, exist_ok=True)
    is_winter = edition == "winter"

    w, h = REAR_ACC_SIZE
    rng = np.random.default_rng(20258631 if not is_winter else 20258639)
    mottle = _fbm(np, Image, h, w, 9301, ((6, 0.40), (18, 0.35), (54, 0.25)))
    fine = _fbm(np, Image, h, w, 9302, ((48, 0.50), (140, 0.50)))

    # 满幅均匀斑驳覆盖（alpha 约 0.52..0.88，随档位 30%/60%/100% 缩放后与后墙/侧裙完美呼应）
    dust_alpha = np.clip((0.56 + 0.34 * mottle) * (0.72 + 0.42 * fine), 0.38, 0.90)

    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    if not is_winter:
        rgba[..., 0] = np.clip(104.0 + 38.0 * fine, 0, 255).astype(np.uint8)
        rgba[..., 1] = np.clip(93.0 + 34.0 * fine, 0, 255).astype(np.uint8)
        rgba[..., 2] = np.clip(78.0 + 28.0 * fine, 0, 255).astype(np.uint8)
    else:
        rgba[..., 0] = np.clip(118.0 + 82.0 * fine, 0, 255).astype(np.uint8)
        rgba[..., 1] = np.clip(122.0 + 84.0 * fine, 0, 255).astype(np.uint8)
        rgba[..., 2] = np.clip(128.0 + 86.0 * fine, 0, 255).astype(np.uint8)
    rgba[..., 3] = np.clip(dust_alpha * 255.0, 0, 255).astype(np.uint8)

    canvas = Image.fromarray(rgba)
    splat = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(splat)
    for _ in range(420):
        px = float(rng.uniform(0, w))
        py = float(rng.uniform(0, h))
        r = float(rng.uniform(0.7, 2.4))
        if not is_winter:
            c = (int(rng.integers(58, 96)), int(rng.integers(48, 82)), int(rng.integers(38, 66)), int(rng.integers(90, 190)))
        else:
            c = (int(rng.integers(190, 230)), int(rng.integers(196, 234)), int(rng.integers(204, 240)), int(rng.integers(90, 185)))
        draw.ellipse((px - r * 1.4, py - r, px + r * 1.4, py + r), fill=c)

    splat = splat.filter(ImageFilter.GaussianBlur(radius=0.7))
    canvas = Image.alpha_composite(canvas, splat)
    canvas.save(path, "PNG")
    print(f"[OK] 已生成后导流保险杠/侧导流污渍主图 ({edition}): {path}")


def composite_tier_texture(
    base_img,
    dirt_img,
    intensity: float,
    alpha_drop_strength: float,
    target_size: Tuple[int, int] = TEXTURE_SIZE,
    damp_darken: float = 1.0,
):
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
    dirt_rgb = dirt_arr[..., :3] * damp_darken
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
    dirt = np.array([106.0, 92.0, 74.0] if edition == "standard" else [124.0, 138.0, 156.0], dtype=np.float32)
    rgb = clean * (1.0 - grad[..., None]) + dirt * grad[..., None]

    rgba = np.empty((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    rgba[..., 3] = 255
    img = Image.fromarray(rgba, mode="RGBA")
    draw = ImageDraw.Draw(img)
    is_auto = tier_key.lower() == "auto"
    border_col = (56, 168, 118, 255) if (is_auto and edition == "standard") else (
        (82, 172, 242, 255) if is_auto else (45, 45, 48, 255)
    )
    draw.rectangle((0, 0, w - 1, h - 1), outline=border_col, width=2)
    draw.rectangle((6, 6, 212, 26), fill=(18, 22, 28, 215))
    tag = "VNL WINTER" if edition == "winter" else "VNL DIRT"
    badge = "AUTO SYNC" if is_auto else f"{tier_key}%"
    draw.text((12, 11), f"{tag} {badge}", fill=(165, 242, 195) if is_auto else (245, 245, 245))
    sub = tier_label if is_auto else tier_label.split(" ", 1)[-1]
    draw.text((12, 42), sub, fill=(25, 25, 28, 235))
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
        dirt_master, skirt_master, rear_master = DIRT_MASTER_STD, SKIRT_MASTER_STD, REAR_MASTER_STD
        tiers = DIRT_TIERS
    else:
        out_root = BUILD_DIR / "winter_body"
        dirt_master, skirt_master, rear_master = DIRT_MASTER_WIN, SKIRT_MASTER_WIN, REAR_MASTER_WIN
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
    if regenerate_masters or not rear_master.is_file():
        generate_refined_rear_acc_master(rear_master, edition=edition)

    dds_tool = detect_dds_tool()
    assert dds_tool, "Missing texconv.exe in tools/"

    base_img = Image.open(BASE_COLOR_PATH)
    dirt_img = Image.open(dirt_master)
    skirt_img_master = Image.open(skirt_master)
    rear_img_master = Image.open(rear_master)

    exported_dds = []
    ep_temp = TEMP_DIR / f"body_{edition}"
    ep_temp.mkdir(parents=True, exist_ok=True)

    # 1) 导出 30 / 60 / 100 三档静态 DDS（车身 + 侧裙 + 后导流保险杠 + UI 图标）
    tier_to_state = {"30": "light_30", "60": "medium_60", "100": "heavy_100"}
    for tier_key, (intensity, alpha_drop, label) in tiers.items():
        print(f"[合成车身 {edition}] {tier_key}% ({label}) ...")
        body_png = ep_temp / f"vnl_dirt_{tier_key}.png"
        body_dds = paintjob_dir / f"vnl_dirt_{tier_key}.dds"
        composite_tier_texture(base_img, dirt_img, intensity, alpha_drop, TEXTURE_SIZE).save(body_png, "PNG")
        if convert_png_to_dds(body_png, body_dds, dds_tool, True):
            exported_dds.append(body_dds)

        sk_png = ep_temp / f"vnl_dirt_{tier_key}_sideskirt.png"
        sk_dds = paintjob_dir / f"vnl_dirt_{tier_key}_sideskirt.dds"
        composite_tier_texture(base_img, skirt_img_master, intensity, alpha_drop, SIDESKIRT_SIZE).save(sk_png, "PNG")
        if convert_png_to_dds(sk_png, sk_dds, dds_tool, True):
            exported_dds.append(sk_dds)

        rr_png = ep_temp / f"vnl_dirt_{tier_key}_rear_acc.png"
        rr_dds = paintjob_dir / f"vnl_dirt_{tier_key}_rear_acc.dds"
        composite_tier_texture(base_img, rear_img_master, intensity, alpha_drop, REAR_ACC_SIZE).save(rr_png, "PNG")
        if convert_png_to_dds(rr_png, rr_dds, dds_tool, True):
            exported_dds.append(rr_dds)

        ic_png = ep_temp / f"icon_vnl_dirt_{tier_key}.png"
        ic_dds = ui_dir / f"vnl_dirt_{tier_key}.dds"
        create_ui_icon(tier_key, label, intensity, edition=edition).save(ic_png, "PNG")
        if convert_png_to_dds(ic_png, ic_dds, dds_tool, False):
            exported_dds.append(ic_dds)

        # 直接同步到 5 态自动演进库 (light_30 / medium_60 / heavy_100)，零重复编码耗时
        st_dir = BODY_STATES_DIR / edition / tier_to_state[tier_key]
        st_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(body_dds, st_dir / "vnl_dirt_auto.dds")
        shutil.copy2(sk_dds, st_dir / "vnl_dirt_auto_sideskirt.dds")
        shutil.copy2(rr_dds, st_dir / "vnl_dirt_auto_rear_acc.dds")

    # 2) 生成 AUTO 动态同步涂装的修理厂 UI 图标 DDS
    auto_ic_png = ep_temp / "icon_vnl_dirt_auto.png"
    auto_ic_dds = ui_dir / "vnl_dirt_auto.dds"
    create_ui_icon("auto", "Telemetry Auto-Sync", 0.65, edition=edition).save(auto_ic_png, "PNG")
    if convert_png_to_dds(auto_ic_png, auto_ic_dds, dds_tool, False):
        exported_dds.append(auto_ic_dds)

    # 3) 补齐 5 态自动演进库中的 `clean`（0% 洁净高光车漆）与 `rain_washed`（雨/雪冲刷后湿润浅残痕态）
    extra_states = [
        ("clean", 0.015, 0.03, 1.00),
        ("rain_washed", 0.24, 0.26, 0.86),  # 雨水冲走干浮灰，车身恢复较亮清漆光泽，底部留淡淡深色湿路膜
    ]
    for st_name, inten, a_drop, darken in extra_states:
        print(f"[合成动态车身态 {edition}] {st_name} ...")
        st_dir = BODY_STATES_DIR / edition / st_name
        st_dir.mkdir(parents=True, exist_ok=True)
        for suffix, m_img, sz in (
            ("", dirt_img, TEXTURE_SIZE),
            ("_sideskirt", skirt_img_master, SIDESKIRT_SIZE),
            ("_rear_acc", rear_img_master, REAR_ACC_SIZE),
        ):
            p_png = ep_temp / f"auto_{st_name}{suffix}.png"
            p_dds = st_dir / f"vnl_dirt_auto{suffix}.dds"
            composite_tier_texture(base_img, m_img, inten, a_drop, sz, damp_darken=darken).save(p_png, "PNG")
            if convert_png_to_dds(p_png, p_dds, dds_tool, True):
                exported_dds.append(p_dds)

    return {"edition": edition, "exported_dds": exported_dds}


def generate_all_textures() -> Dict[str, object]:
    return generate_edition_body_textures("standard", regenerate_masters=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--edition", choices=["standard", "winter", "both"], default="both")
    ap.add_argument("--regen-masters", action="store_true")
    args = ap.parse_args()
    editions = ["standard", "winter"] if args.edition == "both" else [args.edition]
    for ed in editions:
        res = generate_edition_body_textures(ed, regenerate_masters=args.regen_masters)
        print(f"[完成 {ed}] 导出 DDS 总数: {len(res['exported_dds'])}")
