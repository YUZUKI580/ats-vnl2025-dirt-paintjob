#!/usr/bin/env python3
"""
生成 ATS 2025 Volvo VNL 860 静态分级污渍涂装贴图（30% / 60% / 100%）。

功能：
1. 读取 assets/base_color.png（缺失时自动生成 4096x4096 纯白底图）。
2. 读取 assets/dirt_master.png（RGBA 透明底污渍主图；缺失时自动生成 4096x4096 程序化测试占位污渍图，
   模拟：前轮眉切线方向向后上方发散的泥点飞溅、前保险杠下缘灰雾、车门缝隙纵向水痕）。
3. 按 30%、60%、100% 合成最终贴图：
   - RGB 通道：叠加对应透明度的灰尘/泥浆颜色。
   - Alpha 通道（控制 ATS 清漆高光/哑光质感）：干净车漆保持高 Alpha（255）以保留高光，
     有干灰尘/泥浆覆盖的区域同步压低 Alpha 值，使其呈哑光磨砂感。
4. 导出 4096x4096 的 BC3/DXT5 DDS（开启 Generate Mipmaps）与 256x64 修理厂 UI 预览图标 DDS。
5. 自动检测本地 DDS 工具（texconv.exe、nvcompress、magick/ImageMagick、Wand），
   若缺少工具，则保留合成 PNG 并在终端打印清晰的安装/下载指引。
"""

from __future__ import annotations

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
DIRT_MASTER_PATH = ASSETS_DIR / "dirt_master.png"
SIDESKIRT_DIRT_MASTER_PATH = ASSETS_DIR / "sideskirt_dirt_master.png"

TEXTURE_SIZE = (4096, 4096)
SIDESKIRT_SIZE = (2048, 2048)
ICON_SIZE = (256, 64)

# 三个污渍档位：名称后缀 -> (合成强度系数, 最大 Alpha 压低幅度, UI 说明标签)
DIRT_TIERS: Dict[str, Tuple[float, float, str]] = {
    "30": (0.30, 0.45, "30% Light Rain & Dust"),
    "60": (0.60, 0.72, "60% Medium Dry Dust & Mud"),
    "100": (1.00, 0.86, "100% Heavy Mud Road"),
}

# DDS 工具缺失时输出的安装指引
DDS_INSTALL_GUIDE = """
[提示] 未检测到可用的 BC3/DXT5 DDS 转换工具！
已生成中间 PNG 文件至 build/_temp/，如需导出游戏可直接读取的 BC3/DXT5 DDS（含 Mipmaps），请安装以下任一工具并加入 PATH：

  方案 A（推荐，Windows 原生最快最稳）: DirectXTex texconv.exe
    1. 下载地址: https://github.com/microsoft/DirectXTex/releases
    2. 将 texconv.exe 放入系统 PATH 目录（如 C:\\Tools\\）或放到本项目 tools\\ 目录。

  方案 B: NVIDIA Texture Tools (nvcompress)
    1. 下载地址: https://developer.nvidia.com/texture-tools-exporter
    2. 安装后将 nvcompress.exe 所在目录加入 PATH。

  方案 C: ImageMagick (magick 命令)
    1. Winget 安装: winget install ImageMagick.ImageMagick
    2. 或下载: https://imagemagick.org/script/download.php

  方案 D: Python Wand (依赖 ImageMagick 动态库)
    pip install Wand
""".strip()


def _require_imaging_deps():
    try:
        import numpy as np
        from PIL import Image, ImageDraw, ImageFilter
        return np, Image, ImageDraw, ImageFilter
    except ImportError as exc:
        print(
            f"[错误] 缺少必要的 Python 图像处理库: {exc}\n"
            "请运行以下命令安装:\n"
            "    pip install Pillow numpy",
            file=sys.stderr,
        )
        sys.exit(1)


def detect_dds_tool() -> Optional[str]:
    """检测本地可用的 BC3/DXT5 DDS 转换工具。"""
    local_texconv = PROJECT_ROOT / "tools" / "texconv.exe"
    if local_texconv.is_file():
        return str(local_texconv)

    for candidate in ("texconv.exe", "texconv", "nvcompress.exe", "nvcompress", "magick.exe", "magick"):
        found = shutil.which(candidate)
        if found:
            return found

    try:
        import wand.image  # noqa: F401
        return "wand"
    except ImportError:
        pass

    return None


def generate_default_base_color(path: Path) -> None:
    """生成 4096x4096 纯白底色图。"""
    _, Image, _, _ = _require_imaging_deps()
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGBA", TEXTURE_SIZE, (245, 245, 245, 255))
    img.save(path, "PNG")
    print(f"[初始化] 未找到 base_color.png，已生成默认纯白底图: {path}")


def generate_placeholder_dirt_master(path: Path) -> None:
    """
    生成按真实 2025 Volvo VNL 860 UV（Cabin A (860).png）精准对齐的 4096x4096 RGBA 透明底污渍主图：
    - 上半侧车身 (y: 0.00~0.36，UV 倒置：车底在 y=0.01，车顶在 y=0.36)
    - 下半侧车身 (y: 0.64~1.00，UV 正置：车顶在 y=0.64，车底在 y=0.99)
    - 车头引擎盖与鼻锥下缘 (x: 0.00~0.21, y: 0.36~0.64)
    - 车顶 (x: 0.25~0.61, y: 0.37~0.63，仅轻度浮灰)
    - 后部导流板/尾墙 (x: 0.63~0.94)
    包含：前轮眉切线发散泥点飞溅、前保险杠/鼻锥与下裙灰雾、车门缝隙纵向水痕、后墙涡流扬尘。
    """
    np, Image, ImageDraw, ImageFilter = _require_imaging_deps()
    path.parent.mkdir(parents=True, exist_ok=True)

    w, h = TEXTURE_SIZE
    rng = np.random.default_rng(20250860)

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    yn = yy / float(h)
    xn = xx / float(w)

    # 低频自然扰动
    wave = (
        0.50
        + 0.22 * np.sin(xn * 22.0 + 0.6)
        + 0.16 * np.sin(xn * 49.0 - 1.1)
        + 0.12 * np.cos(yn * 37.0 + xn * 29.0)
    )

    # 细腻浮灰颗粒噪声
    grain = rng.uniform(0.0, 1.0, (h // 4, w // 4)).astype(np.float32)
    grain_img = Image.fromarray((grain * 255).astype(np.uint8)).resize((w, h), Image.Resampling.BILINEAR)
    grain_arr = np.asarray(grain_img, dtype=np.float32) / 255.0

    # 1) 驾驶室/卧铺两侧下部扬尘渐变（严格区分 UV 上下翻转）
    # 上半侧（y: 0.00~0.36，车底在 y=0.00）
    top_side_mask = ((xn >= 0.23) & (xn <= 0.62) & (yn <= 0.36)).astype(np.float32)
    top_bottom_grad = np.clip((0.23 - yn) / 0.23, 0.0, 1.0) ** 1.45
    top_side_dust = top_side_mask * top_bottom_grad * 0.84

    # 下半侧（y: 0.64~1.00，车底在 y=1.00）
    bot_side_mask = ((xn >= 0.23) & (xn <= 0.62) & (yn >= 0.64)).astype(np.float32)
    bot_bottom_grad = np.clip((yn - 0.77) / 0.23, 0.0, 1.0) ** 1.45
    bot_side_dust = bot_side_mask * bot_bottom_grad * 0.84

    # 2) 前翼子板与下裙灰雾（近轮眉最厚）
    fender_top = np.exp(-(((xn - 0.16) / 0.17) ** 2 + ((yn - 0.045) / 0.115) ** 2)) * 0.88
    fender_bot = np.exp(-(((xn - 0.16) / 0.17) ** 2 + ((yn - 0.955) / 0.115) ** 2)) * 0.88
    # 下缘细长裙边条
    skirt_strip_top = ((xn <= 0.32) & (yn >= 0.28) & (yn <= 0.36)).astype(np.float32) * 0.64
    skirt_strip_bot = ((xn <= 0.32) & (yn >= 0.64) & (yn <= 0.72)).astype(np.float32) * 0.64

    # 3) 车头鼻锥/前格栅/引擎盖前端灰雾 + 顺气流纵向细拖尾
    nose_mask = ((xn <= 0.22) & (yn >= 0.36) & (yn <= 0.64)).astype(np.float32)
    nose_grad = np.clip((0.19 - xn) / 0.19, 0.0, 1.0) ** 1.38
    hood_streak_mod = 0.72 + 0.28 * np.sin(yn * 185.0 + 0.4) * np.cos(yn * 77.0)
    nose_dust = nose_mask * nose_grad * hood_streak_mod * 0.78

    # 4) 车顶极轻度浮灰（高速气流冲刷，保留清漆高光）
    roof_mask = ((xn >= 0.25) & (xn <= 0.61) & (yn >= 0.37) & (yn <= 0.63)).astype(np.float32)
    roof_dust = roof_mask * (0.06 + 0.05 * wave)

    # 5) 右下卧铺后墙负压涡流污渍（底部 y=0.88~0.98 最重）
    rear_mask = ((xn >= 0.63) & (xn <= 0.93) & (yn >= 0.61) & (yn <= 0.98)).astype(np.float32)
    rear_grad = np.clip((yn - 0.68) / 0.30, 0.0, 1.0) ** 1.35
    rear_dust = rear_mask * rear_grad * 0.88

    # 6) 右上垂直导流延伸板（底部 y=0.25~0.39 较重）
    ext_mask = ((xn >= 0.63) & (xn <= 0.94) & (yn >= 0.01) & (yn <= 0.39)).astype(np.float32)
    ext_grad = np.clip((yn - 0.18) / 0.21, 0.0, 1.0) ** 1.40
    ext_dust = ext_mask * ext_grad * 0.82

    combined = np.maximum.reduce([
        top_side_dust,
        bot_side_dust,
        fender_top,
        fender_bot,
        skirt_strip_top,
        skirt_strip_bot,
        nose_dust,
        roof_dust,
        rear_dust,
        ext_dust,
    ])
    dust_alpha = np.clip(combined * (0.52 + 0.48 * wave) * (0.68 + 0.52 * grain_arr), 0.0, 0.94)

    # 基础干灰泥色 (北美高速干土与雨泥暖灰褐)
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[..., 0] = 114.0 + 26.0 * grain_arr  # R
    rgb[..., 1] = 101.0 + 22.0 * grain_arr  # G
    rgb[..., 2] = 84.0 + 18.0 * grain_arr   # B

    base_rgba = np.zeros((h, w, 4), dtype=np.uint8)
    base_rgba[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    base_rgba[..., 3] = np.clip(dust_alpha * 255.0, 0, 255).astype(np.uint8)
    canvas = Image.fromarray(base_rgba)

    # 图层 2：前轮眉切线方向向后上方发散的泥点飞溅（双层：近轮湿深泥 + 远端细干点）
    splatter_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(splatter_layer)

    wheel_configs = [
        # (起始x, 起始y, 车后方dx符号, 车上方dy符号)
        (int(w * 0.24), int(h * 0.045), 1, 1),   # 上半侧前轮后甩
        (int(w * 0.16), int(h * 0.145), 1, -1),  # 上半侧翼子板轮眉
        (int(w * 0.24), int(h * 0.955), 1, -1),  # 下半侧前轮后甩
        (int(w * 0.16), int(h * 0.855), 1, 1),   # 下半侧翼子板轮眉
    ]
    for ox, oy, dir_x, dir_y in wheel_configs:
        for _ in range(780):
            dist = float(rng.exponential(scale=w * 0.082))
            angle_deg = float(rng.normal(loc=18.5, scale=10.5))
            angle = np.deg2rad(angle_deg)
            px = int(ox + dir_x * np.cos(angle) * dist)
            py = int(oy + dir_y * np.sin(angle) * dist)
            if 0 <= px < w and 0 <= py < h:
                near_factor = max(0.28, 1.0 - dist / (w * 0.28))
                radius = max(1, int(rng.exponential(scale=5.4) * near_factor))
                # 近轮眉更偏深湿泥色，远端更偏浅干灰泥色
                mud_r = int(rng.integers(54, 96) + (1.0 - near_factor) * 28)
                mud_g = int(rng.integers(45, 82) + (1.0 - near_factor) * 25)
                mud_b = int(rng.integers(34, 64) + (1.0 - near_factor) * 22)
                alpha = int(np.clip(rng.integers(140, 244) * near_factor, 32, 245))
                elong = float(rng.uniform(1.0, 2.7))
                rx = max(1, int(radius * elong))
                ry = max(1, radius)
                draw.ellipse((px - rx, py - ry, px + rx, py + ry), fill=(mud_r, mud_g, mud_b, alpha))

    # 图层 2b：车头鼻锥与前格栅细碎虫渍（仅迎风面 x < 0.095, y: 0.38~0.62）
    for _ in range(360):
        px = int(rng.uniform(w * 0.008, w * 0.095))
        py = int(rng.uniform(h * 0.39, h * 0.61))
        radius = int(rng.integers(1, 3))
        col = (int(rng.integers(42, 68)), int(rng.integers(38, 60)), int(rng.integers(28, 46)), int(rng.integers(90, 175)))
        draw.ellipse((px - radius, py - radius, px + radius, py + radius), fill=col)

    splatter_layer = splatter_layer.filter(ImageFilter.GaussianBlur(radius=1.0))
    canvas = Image.alpha_composite(canvas, splatter_layer)

    # 图层 3：后视镜底座、门把手、车门缝隙与卧铺行李舱门纵向雨痕（严格顺应真实重力方向）
    streak_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(streak_layer)
    seam_x_positions = [int(w * 0.265), int(w * 0.328), int(w * 0.378), int(w * 0.495), int(w * 0.585)]
    for sx in seam_x_positions:
        # 上半侧（重力方向：从 y 较大 往下流到 y 较小）
        for _ in range(18):
            x = sx + int(rng.normal(0, 9))
            y_start = int(rng.uniform(h * 0.12, h * 0.24))
            y_end = int(max(h * 0.008, y_start - rng.uniform(h * 0.08, h * 0.21)))
            sdraw.line((x, y_start, x + int(rng.normal(0, 2)), y_end),
                       fill=(86, 78, 68, int(rng.integers(68, 152))),
                       width=int(rng.integers(2, 6)))
        # 下半侧（重力方向：从 y 较小 往下流到 y 较大）
        for _ in range(18):
            x = sx + int(rng.normal(0, 9))
            y_start = int(rng.uniform(h * 0.76, h * 0.88))
            y_end = int(min(h * 0.992, y_start + rng.uniform(h * 0.08, h * 0.21)))
            sdraw.line((x, y_start, x + int(rng.normal(0, 2)), y_end),
                       fill=(86, 78, 68, int(rng.integers(68, 152))),
                       width=int(rng.integers(2, 6)))

    # 图层 3b：卧铺后墙顶部向下冲刷的冷凝水/雨痕
    for _ in range(42):
        x = int(rng.uniform(w * 0.65, w * 0.91))
        y_start = int(rng.uniform(h * 0.64, h * 0.78))
        y_end = int(min(h * 0.97, y_start + rng.uniform(h * 0.10, h * 0.24)))
        sdraw.line((x, y_start, x + int(rng.normal(0, 2)), y_end),
                   fill=(88, 80, 70, int(rng.integers(55, 130))),
                   width=int(rng.integers(2, 5)))

    streak_layer = streak_layer.filter(ImageFilter.GaussianBlur(radius=2.2))
    canvas = Image.alpha_composite(canvas, streak_layer)

    canvas.save(path, "PNG")
    print(f"[初始化] 已生成按 2025 VNL 860 真实 UV 对齐的高精污渍主图: {path}")


def generate_placeholder_sideskirt_dirt_master(path: Path) -> None:
    """
    生成适配 2025 VNL 860/840 侧裙 UV（Sideskirts (Cabin A & B).png）的 2048x2048 RGBA 污渍主图。
    四条主侧裙板沿 y=0.50 镜像对称分布，两端均临近车轮，底部贴近地面，受全段道路扬尘与两端泥点飞溅影响。
    """
    np, Image, ImageDraw, ImageFilter = _require_imaging_deps()
    path.parent.mkdir(parents=True, exist_ok=True)

    w, h = SIDESKIRT_SIZE
    rng = np.random.default_rng(20250861)

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    yn = yy / float(h)
    xn = xx / float(w)

    wave = (
        0.52
        + 0.24 * np.sin(xn * 19.0 + 0.3)
        + 0.14 * np.sin(xn * 43.0 - 0.8)
        + 0.10 * np.cos(yn * 29.0)
    )
    grain = rng.uniform(0.0, 1.0, (h // 4, w // 4)).astype(np.float32)
    grain_img = Image.fromarray((grain * 255).astype(np.uint8)).resize((w, h), Image.Resampling.BILINEAR)
    grain_arr = np.asarray(grain_img, dtype=np.float32) / 255.0

    # 覆盖四条主侧裙区域（x: 0.04~0.88, y: 0.16~0.84），下缘（贴地边）更重
    panel_x = ((xn >= 0.03) & (xn <= 0.89)).astype(np.float32)
    # 沿各板下缘平滑加重（y≈0.33, y≈0.49, y≈0.51, y≈0.67 均为侧裙贴地直线边）
    edge_dist = np.minimum.reduce([
        np.abs(yn - 0.33),
        np.abs(yn - 0.495),
        np.abs(yn - 0.505),
        np.abs(yn - 0.67),
    ])
    spray = np.clip(1.0 - edge_dist / 0.14, 0.0, 1.0) ** 1.25
    # 侧裙两端（前轮后甩与后轮前扬）额外加重
    end_boost = np.maximum(
        np.exp(-((xn - 0.12) / 0.14) ** 2),
        np.exp(-((xn - 0.72) / 0.16) ** 2),
    ) * 0.38
    panel_y = ((yn >= 0.16) & (yn <= 0.84)).astype(np.float32)

    dust_alpha = np.clip(panel_x * panel_y * (spray * 0.78 + end_boost) * (0.58 + 0.42 * wave) * (0.68 + 0.52 * grain_arr), 0.0, 0.94)

    # 端盖/内侧小件（x: 0.77~0.96, y: 0.27~0.73）轻度扬尘
    cap_mask = ((xn >= 0.76) & (xn <= 0.96) & (yn >= 0.27) & (yn <= 0.73)).astype(np.float32)
    dust_alpha = np.maximum(dust_alpha, cap_mask * 0.48 * grain_arr)

    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., 0] = np.clip(108.0 + 26.0 * grain_arr, 0, 255).astype(np.uint8)
    rgba[..., 1] = np.clip(95.0 + 22.0 * grain_arr, 0, 255).astype(np.uint8)
    rgba[..., 2] = np.clip(78.0 + 18.0 * grain_arr, 0, 255).astype(np.uint8)
    rgba[..., 3] = np.clip(dust_alpha * 255.0, 0, 255).astype(np.uint8)
    canvas = Image.fromarray(rgba)

    # 两端泥点飞溅 + 中心接缝纵向水痕
    splatter = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(splatter)
    for _ in range(1100):
        side = rng.choice([0, 1])
        px = int(rng.uniform(w * 0.05, w * 0.30)) if side == 0 else int(rng.uniform(w * 0.55, w * 0.85))
        py = int(rng.uniform(h * 0.18, h * 0.82))
        radius = int(rng.integers(1, 5))
        col = (int(rng.integers(58, 96)), int(rng.integers(48, 82)), int(rng.integers(38, 66)), int(rng.integers(110, 220)))
        draw.ellipse((px - radius * 2, py - radius, px + radius * 2, py + radius), fill=col)

    # 中部竖向拼接缝（x ≈ 0.47）雨痕
    for _ in range(36):
        x = int(w * 0.47 + rng.normal(0, 6))
        y0 = int(rng.uniform(h * 0.18, h * 0.78))
        y1 = int(min(h * 0.83, y0 + rng.uniform(h * 0.04, h * 0.11)))
        draw.line((x, y0, x, y1), fill=(86, 76, 66, int(rng.integers(75, 145))), width=int(rng.integers(1, 4)))

    splatter = splatter.filter(ImageFilter.GaussianBlur(radius=1.1))
    canvas = Image.alpha_composite(canvas, splatter)
    canvas.save(path, "PNG")
    print(f"[初始化] 已生成按 2025 VNL 侧裙 UV 对齐的污渍主图: {path}")


def composite_tier_texture(base_img, dirt_img, intensity: float, alpha_drop_strength: float, target_size: Tuple[int, int] = TEXTURE_SIZE):
    """
    合成指定档位的车身/侧裙涂装 RGBA 贴图：
    - RGB：将污渍层按 intensity 叠加到底漆之上。
    - Alpha：ATS 涂装 Alpha 控制清漆高光/哑光；
      干净处保持 255（高光），污渍覆盖处压低 Alpha（呈现干灰哑光磨砂感）。
    """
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

    # RGB 标准 Alpha 混合
    out_rgb = dirt_rgb * dirt_a[..., None] + base_rgb * (1.0 - dirt_a[..., None])

    # Alpha 通道：干灰覆盖处降低反光（最低保留约 0.16 避免完全无光照发死黑）
    out_a = base_a * (1.0 - dirt_a * alpha_drop_strength)
    out_a = np.clip(out_a, 0.16, 1.0)

    out_rgba = np.empty((target_size[1], target_size[0], 4), dtype=np.uint8)
    out_rgba[..., :3] = np.clip(out_rgb, 0, 255).astype(np.uint8)
    out_rgba[..., 3] = np.clip(out_a * 255.0, 0, 255).astype(np.uint8)

    return Image.fromarray(out_rgba, mode="RGBA")


def create_ui_icon(tier_key: str, tier_label: str, intensity: float):
    """生成 256x64 的修理厂 UI 预览小图（直观展示干净漆面到污渍程度的过渡）。"""
    np, Image, ImageDraw, _ = _require_imaging_deps()

    w, h = ICON_SIZE
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]

    # 左上干净车漆 -> 右下污渍渐变
    grad = np.clip((xx * 0.55 + yy * 0.85 - 0.15) * intensity * 1.15, 0.0, 1.0)

    clean = np.array([240.0, 242.0, 245.0], dtype=np.float32)
    dirt = np.array([106.0, 92.0, 74.0], dtype=np.float32)
    rgb = clean * (1.0 - grad[..., None]) + dirt * grad[..., None]

    rgba = np.empty((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    rgba[..., 3] = 255

    img = Image.fromarray(rgba, mode="RGBA")
    draw = ImageDraw.Draw(img)

    # 添加少量泥点装饰
    rng = np.random.default_rng(int(tier_key) + 100)
    dot_count = int(20 + 95 * intensity)
    for _ in range(dot_count):
        px = int(rng.uniform(0, w))
        py = int(rng.uniform(h * 0.25, h))
        r = int(rng.integers(1, 3))
        draw.ellipse((px - r, py - r, px + r, py + r), fill=(78, 65, 50, int(120 + 100 * intensity)))

    # 边框与角标文字
    draw.rectangle((0, 0, w - 1, h - 1), outline=(45, 45, 48, 255), width=2)
    draw.rectangle((6, 6, 178, 26), fill=(24, 24, 28, 200))
    draw.text((12, 11), f"VNL DIRT {tier_key}%", fill=(245, 245, 245, 255))
    draw.text((12, 42), tier_label.split(" ", 1)[-1], fill=(25, 25, 28, 235))
    return img


def convert_png_to_dds(png_path: Path, dds_path: Path, tool: str, generate_mipmaps: bool = True) -> bool:
    """
    将 PNG 转换为 BC3/DXT5 压缩的 DDS 文件。
    支持 texconv.exe、nvcompress、magick (ImageMagick)、Wand。
    """
    dds_path.parent.mkdir(parents=True, exist_ok=True)
    tool_name = Path(tool).name.lower()

    if "texconv" in tool_name:
        mip_flag = "0" if generate_mipmaps else "1"
        cmd = [
            tool,
            "-f", "BC3_UNORM",
            "-m", mip_flag,
            "-y",
            "-o", str(dds_path.parent),
            str(png_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        produced = dds_path.parent / f"{png_path.stem}.dds"
        if res.returncode == 0 and produced.is_file():
            if produced.resolve() != dds_path.resolve():
                shutil.move(str(produced), str(dds_path))
            return True
        print(f"[警告] texconv 转换失败: {res.stderr.strip() or res.stdout.strip()}")
        return False

    if "nvcompress" in tool_name:
        cmd = [tool, "-bc3"]
        if not generate_mipmaps:
            cmd.append("-nomips")
        cmd.extend([str(png_path), str(dds_path)])
        res = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        if res.returncode == 0 and dds_path.is_file():
            return True
        print(f"[警告] nvcompress 转换失败: {res.stderr.strip() or res.stdout.strip()}")
        return False

    if "magick" in tool_name:
        mip_setting = "dds:mipmaps=0" if not generate_mipmaps else "dds:mipmaps=fromlist"
        cmd = [
            tool,
            str(png_path),
            "-define", "dds:compression=dxt5",
        ]
        if generate_mipmaps:
            cmd.extend(["-define", "dds:mipmaps=12"])
        else:
            cmd.extend(["-define", mip_setting])
        cmd.append(str(dds_path))
        res = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        if res.returncode == 0 and dds_path.is_file():
            return True
        print(f"[警告] ImageMagick 转换失败: {res.stderr.strip() or res.stdout.strip()}")
        return False

    if tool == "wand":
        try:
            from wand.image import Image as WandImage
            with WandImage(filename=str(png_path)) as wimg:
                wimg.format = "dds"
                wimg.compression = "dxt5"
                wimg.options["dds:mipmaps"] = "12" if generate_mipmaps else "0"
                wimg.save(filename=str(dds_path))
            return dds_path.is_file()
        except Exception as exc:
            print(f"[警告] Wand 转换失败: {exc}")
            return False

    return False


def generate_all_textures() -> Dict[str, object]:
    """执行完整的贴图合成与 DDS 导出流程，返回结果摘要。"""
    _, Image, _, _ = _require_imaging_deps()

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    TEMP_DIR.mkdir(parents=True, exist_ok=True)

    paintjob_dir = BUILD_DIR / "vehicle" / "truck" / "upgrade" / "paintjob" / "vnl_dirt"
    ui_dir = BUILD_DIR / "material" / "ui" / "accessory"
    paintjob_dir.mkdir(parents=True, exist_ok=True)
    ui_dir.mkdir(parents=True, exist_ok=True)

    if not BASE_COLOR_PATH.is_file():
        generate_default_base_color(BASE_COLOR_PATH)
    if not DIRT_MASTER_PATH.is_file():
        generate_placeholder_dirt_master(DIRT_MASTER_PATH)
    if not SIDESKIRT_DIRT_MASTER_PATH.is_file():
        generate_placeholder_sideskirt_dirt_master(SIDESKIRT_DIRT_MASTER_PATH)

    dds_tool = detect_dds_tool()
    if dds_tool:
        print(f"[检测] 使用 DDS 转换工具: {dds_tool}")
    else:
        print(DDS_INSTALL_GUIDE)

    base_img = Image.open(BASE_COLOR_PATH)
    dirt_img = Image.open(DIRT_MASTER_PATH)
    skirt_dirt_img = Image.open(SIDESKIRT_DIRT_MASTER_PATH)

    exported_dds = []
    skipped_dds = []

    for tier_key, (intensity, alpha_drop, label) in DIRT_TIERS.items():
        # 1) 车身 4096x4096 贴图
        print(f"[合成] 正在合成档位 {tier_key}% ({label}) ...")
        body_img = composite_tier_texture(base_img, dirt_img, intensity, alpha_drop, TEXTURE_SIZE)
        body_png = TEMP_DIR / f"vnl_dirt_{tier_key}.png"
        body_dds = paintjob_dir / f"vnl_dirt_{tier_key}.dds"
        body_img.save(body_png, "PNG")

        if dds_tool and convert_png_to_dds(body_png, body_dds, dds_tool, generate_mipmaps=True):
            exported_dds.append(body_dds)
            print(f"  -> 已导出 DDS (BC3/DXT5 + Mipmaps): {body_dds}")
        else:
            skipped_dds.append(body_dds)
            print(f"  -> 已保存中间 PNG: {body_png}（缺少 DDS 工具，未生成 {body_dds.name}）")

        # 2) 侧裙 2048x2048 配套贴图
        skirt_img = composite_tier_texture(base_img, skirt_dirt_img, intensity, alpha_drop, SIDESKIRT_SIZE)
        skirt_png = TEMP_DIR / f"vnl_dirt_{tier_key}_sideskirt.png"
        skirt_dds = paintjob_dir / f"vnl_dirt_{tier_key}_sideskirt.dds"
        skirt_img.save(skirt_png, "PNG")

        if dds_tool and convert_png_to_dds(skirt_png, skirt_dds, dds_tool, generate_mipmaps=True):
            exported_dds.append(skirt_dds)
            print(f"  -> 已导出侧裙 DDS (BC3/DXT5 + Mipmaps): {skirt_dds}")
        else:
            skipped_dds.append(skirt_dds)
            print(f"  -> 已保存侧裙 PNG: {skirt_png}（缺少 DDS 工具，未生成 {skirt_dds.name}）")

        # 3) 256x64 修理厂 UI 预览小图
        icon_img = create_ui_icon(tier_key, label, intensity)
        icon_png = TEMP_DIR / f"icon_vnl_dirt_{tier_key}.png"
        icon_dds = ui_dir / f"vnl_dirt_{tier_key}.dds"
        icon_img.save(icon_png, "PNG")

        if dds_tool and convert_png_to_dds(icon_png, icon_dds, dds_tool, generate_mipmaps=False):
            exported_dds.append(icon_dds)
            print(f"  -> 已导出 UI 图标 DDS: {icon_dds}")
        else:
            skipped_dds.append(icon_dds)
            print(f"  -> 已保存 UI 图标 PNG: {icon_png}（缺少 DDS 工具，未生成 {icon_dds.name}）")

    return {
        "dds_tool": dds_tool,
        "exported_dds": exported_dds,
        "skipped_dds": skipped_dds,
    }


if __name__ == "__main__":
    result = generate_all_textures()
    print(
        f"\n[完成] 导出 DDS 数量: {len(result['exported_dds'])}，"
        f"因缺少工具跳过: {len(result['skipped_dds'])}"
    )
