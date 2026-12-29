#!/usr/bin/env python3
"""
构建 2025 Volvo VNL (volvo.vnl2025) 双季节全功能整合版污渍 Mod（全部位于 H:\\WestPlay 内部）：

本次整合升级 (v2.2.0)：
  1. 补齐原厂独立材质喷漆件 `r_bumper.fl_pnt`（FlowBelow 后导流保险杠）与 `cabdefl.std_74m`
     的配套尾流负压污渍映射 (.ovr1 -> *_rear_acc.tobj)，彻底消除车尾白板割裂；
  2. 新增第 4 个涂装选项 `VNL 860 Dirt/Winter - AUTO (Telemetry Dynamic Sync)`：
     - 在本地全自动文件夹型 Mod 中绑定独立动态贴图 `vnl_dirt_auto*.dds`，由 `dirt_daemon.py`
       与 3D 玻璃污渍同步按 5 态演进（整车外壳 + 侧裙 + 后杠 + 玻璃一体变脏与雨雪冲刷）；
     - 在单文件 .scs 与 Steam 工坊版中零体积复用 60% 贴图，保证存档跨形态切换 100% 兼容且 0 MB 膨胀；
  3. 升级创意工坊 640x360 预览图与 Mod 管理器 276x162 封面图为真实第一人称双弧风挡实效合成图；
  4. 同步交付双击即跑的 `start_auto_dirt.bat` 与 `switch_dirt_state.bat` 到 `dist/`。
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import build_mod  # noqa: E402
import build_glass_models  # noqa: E402
import generate_dirt_textures  # noqa: E402
import generate_glass_dirt_textures  # noqa: E402
import pmd_patcher  # noqa: E402
import tobj_writer  # noqa: E402

BUILD_DIR = ROOT / "build"
WINTER_BODY_DIR = BUILD_DIR / "winter_body"
BODY_STATES_DIR = BUILD_DIR / "body_states"
GLASS_MODELS_DIR = BUILD_DIR / "glass_models"
GLASS_STATES_DIR = BUILD_DIR / "glass_states"
GLASS_PNG_TEMP = BUILD_DIR / "_temp" / "glass_png"
DIST_DIR = ROOT / "dist"
WS_ASSETS_DIR = ROOT / "workshop_assets"

MOD_VERSION = "2.3.0"
MOD_AUTHOR = "WestPlay User"

# 6 套原厂级线性空间 (Linear RGB) 预设色板（每套 4 元组: base / flip / flake / padding）
VOLVO_COLOR_PRESETS = """    color_variant[]: (0.830000, 0.840000, 0.860000)
    color_variant[]: (0.620000, 0.650000, 0.700000)
    color_variant[]: (0.950000, 0.960000, 0.980000)
    color_variant[]: (0.000000, 0.000000, 0.000000)
    color_variant[]: (0.016000, 0.017000, 0.020000)
    color_variant[]: (0.006000, 0.007000, 0.010000)
    color_variant[]: (0.140000, 0.150000, 0.175000)
    color_variant[]: (0.000000, 0.000000, 0.000000)
    color_variant[]: (0.012000, 0.095000, 0.360000)
    color_variant[]: (0.004000, 0.032000, 0.145000)
    color_variant[]: (0.180000, 0.420000, 0.820000)
    color_variant[]: (0.000000, 0.000000, 0.000000)
    color_variant[]: (0.360000, 0.014000, 0.018000)
    color_variant[]: (0.110000, 0.004000, 0.006000)
    color_variant[]: (0.720000, 0.120000, 0.100000)
    color_variant[]: (0.000000, 0.000000, 0.000000)
    color_variant[]: (0.420000, 0.445000, 0.480000)
    color_variant[]: (0.180000, 0.195000, 0.220000)
    color_variant[]: (0.780000, 0.800000, 0.840000)
    color_variant[]: (0.000000, 0.000000, 0.000000)
    color_variant[]: (0.018000, 0.145000, 0.075000)
    color_variant[]: (0.006000, 0.048000, 0.028000)
    color_variant[]: (0.180000, 0.480000, 0.260000)
    color_variant[]: (0.000000, 0.000000, 0.000000)"""

EDITION_SPECS = {
    "standard": {
        "display_name": "Volvo VNL 2025 Dirt Pack (Standard Edition)",
        "folder_mod": DIST_DIR / "volvo_vnl2025_dirt_mod",
        "scs_out": DIST_DIR / "volvo_vnl2025_dirt_standard.scs",
        "ws_dir": ROOT / "workshop_upload",
        "preview_jpg": WS_ASSETS_DIR / "workshop_preview.jpg",
        "desc_txt": WS_ASSETS_DIR / "description.txt",
        "paintjob_labels": [
            ("auto", "VNL 860 Dirt - AUTO (Telemetry Dynamic Sync)", 100),
            ("30", "VNL 860 Dirt - 30% (Light Rain & Dust)", 1500),
            ("60", "VNL 860 Dirt - 60% (Medium Dry Dust & Mud)", 2000),
            ("100", "VNL 860 Dirt - 100% (Heavy Mud Road)", 2500),
        ],
    },
    "winter": {
        "display_name": "Volvo VNL 2025 Dirt Pack (Frosty Winter Edition)",
        "folder_mod": DIST_DIR / "volvo_vnl2025_dirt_mod_winter",
        "scs_out": DIST_DIR / "volvo_vnl2025_dirt_winter.scs",
        "ws_dir": ROOT / "workshop_upload_winter",
        "preview_jpg": WS_ASSETS_DIR / "workshop_preview_winter.jpg",
        "desc_txt": WS_ASSETS_DIR / "description_winter.txt",
        "paintjob_labels": [
            ("auto", "VNL 860 Winter - AUTO (Telemetry Dynamic Sync)", 100),
            ("30", "VNL 860 Winter - 30% (Light Salt & Frost)", 1500),
            ("60", "VNL 860 Winter - 60% (Road Salt & Slush)", 2000),
            ("100", "VNL 860 Winter - 100% (Heavy Highway Slush)", 2500),
        ],
    },
}

MAT_SPECS = {
    "windshield_dirt_ext.mat": (0.85, 0.04, 12.0, "/vehicle/truck/upgrade/vnl2025_glass_dirt/windshield_dirt.tobj"),
    "windshield_dirt_int.mat": (0.68, 0.02, 10.0, "/vehicle/truck/upgrade/vnl2025_glass_dirt/windshield_dirt.tobj"),
    "sidewindow_dirt_ext.mat": (0.85, 0.04, 12.0, "/vehicle/truck/upgrade/vnl2025_glass_dirt/sidewindow_dirt.tobj"),
    "sidewindow_dirt_int.mat": (0.68, 0.02, 10.0, "/vehicle/truck/upgrade/vnl2025_glass_dirt/sidewindow_dirt.tobj"),
}


def make_mat_text(diffuse: float, spec: float, shininess: float, tobj_vpath: str) -> str:
    return (
        'effect : "eut2.dif.spec.over.rfx" {\n'
        "\tadditional_ambient : 0.000000\n"
        f"\tdiffuse : {{ {diffuse:.6f} , {diffuse:.6f} , {diffuse:.6f} }}\n"
        "\treflection : 0.000000\n"
        f"\tshininess : {shininess:.6f}\n"
        f"\tspecular : {{ {spec:.6f} , {spec:.6f} , {spec:.6f} }}\n"
        "\tqueue_bias : 0\n"
        '\ttexture : "texture_base" {\n'
        f'\t\tsource : "{tobj_vpath}"\n'
        "\t\tu_address : clamp\n"
        "\t\tv_address : clamp\n"
        "\t}\n"
        "}\n"
    )


def make_edition_cover(size: tuple[int, int], out_path: Path, edition: str) -> None:
    """
    合成照片级第一人称驾驶室双弧风挡实效封面图（640x360 工坊预览图 / 276x162 管理器图标）：
      1) 绘制带纵深透视的北美公路天空、远山/雪松林际线与车道线背景；
      2) 真实 Alpha 叠加上本项目烘焙的 2025 VNL 双雨刮风挡污渍/残雪贴图 (heavy_100)；
      3) 勾勒驾驶室 A 柱与仪表台暗角边框 + 顶部现代半透明徽标栏。
    """
    w, h = size
    is_win = edition == "winter"
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]

    horizon = 0.56
    # 1. 天空与地平线渐变
    sky_t = np.clip(yy / horizon, 0.0, 1.0)
    if not is_win:
        sky_top = np.array([44.0, 92.0, 152.0], dtype=np.float32)
        sky_hor = np.array([172.0, 194.0, 214.0], dtype=np.float32)
        ground_far = np.array([124.0, 108.0, 86.0], dtype=np.float32)
        ground_near = np.array([58.0, 52.0, 44.0], dtype=np.float32)
        asphalt = np.array([44.0, 46.0, 50.0], dtype=np.float32)
        lane_col = np.array([218.0, 190.0, 112.0], dtype=np.float32)
        mtn_col = np.array([64.0, 78.0, 96.0], dtype=np.float32)
    else:
        sky_top = np.array([112.0, 128.0, 148.0], dtype=np.float32)
        sky_hor = np.array([204.0, 212.0, 222.0], dtype=np.float32)
        ground_far = np.array([198.0, 206.0, 216.0], dtype=np.float32)
        ground_near = np.array([152.0, 162.0, 174.0], dtype=np.float32)
        asphalt = np.array([68.0, 74.0, 82.0], dtype=np.float32)
        lane_col = np.array([210.0, 218.0, 228.0], dtype=np.float32)
        mtn_col = np.array([124.0, 136.0, 150.0], dtype=np.float32)

    sky = sky_top * (1.0 - sky_t[..., None] ** 1.3) + sky_hor * (sky_t[..., None] ** 1.3)
    g_t = np.clip((yy - horizon) / (1.0 - horizon), 0.0, 1.0)
    ground = ground_far * (1.0 - g_t[..., None]) + ground_near * g_t[..., None]
    bg = np.where((yy < horizon)[..., None], sky, ground)

    # 远山/林际线轮廓
    ridge_h = horizon - (0.045 + 0.032 * np.sin(xx * 9.5 + 0.4) + 0.018 * np.cos(xx * 23.0))
    is_mtn = (yy >= ridge_h) & (yy < horizon)
    bg = np.where(is_mtn[..., None], mtn_col * 0.85 + bg * 0.15, bg)

    # 透视公路梯形 + 车辙/标线
    road_half_w = 0.03 + 0.44 * g_t
    in_road = (yy >= horizon) & (np.abs(xx - 0.50) <= road_half_w)
    bg = np.where(in_road[..., None], asphalt, bg)
    if is_win:
        # 冬季雪道上的两条黑色湿车辙与中央积雪分界
        track_d = np.minimum(np.abs(np.abs(xx - 0.50) - road_half_w * 0.48), 1.0)
        snow_cover = np.clip(track_d / np.maximum(0.01, road_half_w * 0.25), 0.0, 1.0) * in_road
        bg = bg * (1.0 - snow_cover[..., None] * 0.48) + np.array([196.0, 204.0, 214.0]) * (snow_cover[..., None] * 0.48)
    center_line = in_road & (np.abs(xx - 0.50) <= (0.002 + 0.008 * g_t)) & ((np.sin(g_t ** 0.45 * 36.0)) > -0.1)
    bg = np.where(center_line[..., None], lane_col, bg)

    # 2. 叠加本项目真实烘焙的 2025 VNL 双雨刮风挡污渍/残雪 RGBA 图层！
    ws_png = GLASS_PNG_TEMP / edition / "heavy_100" / "windshield_dirt.png"
    if not ws_png.exists():
        ws_png = GLASS_PNG_TEMP / "heavy_100" / "windshield_dirt.png"
    if ws_png.exists():
        ws_im = Image.open(ws_png).convert("RGBA").resize((w, h), Image.Resampling.LANCZOS)
        ws_arr = np.asarray(ws_im, dtype=np.float32)
        # 适度增强封面上的颗粒与同心刮痕可见度（1.25x），保证缩略图一眼看清双弧雨刮造型
        ws_a = np.clip((ws_arr[..., 3:4] / 255.0) * 1.25, 0.0, 0.94)
        bg = bg * (1.0 - ws_a) + ws_arr[..., :3] * ws_a

    # 3. 驾驶室左右 A 柱斜黑框与底部仪表台剪影（营造真实车内第一人称视角感）
    pillar_l = xx < (0.055 - 0.032 * (1.0 - yy))
    pillar_r = xx > (0.965 + 0.025 * (1.0 - yy))
    dash_bot = yy > (0.91 + 0.03 * np.sin((xx - 0.2) * 3.14))
    cab_frame = pillar_l | pillar_r | dash_bot
    bg = np.where(cab_frame[..., None], np.array([18.0, 20.0, 24.0]), bg)

    img = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

    # 4. 顶部半透明现代信息横幅 + 底部特性胶囊标签
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    accent = (232, 178, 96, 255) if not is_win else (130, 208, 255, 255)

    bar_h = max(34, int(h * 0.21))
    draw.rectangle((0, 0, w, bar_h), fill=(14, 18, 24, 208))
    draw.rectangle((0, bar_h - 2, w, bar_h), fill=accent)

    pad_x = max(8, int(w * 0.035))
    title_str = "2025 VOLVO VNL  |  3D GLASS & BODY DIRT" if w >= 400 else "VNL 2025 DIRT PACK"
    sub_str = (
        "FROSTY WINTER EDITION  -  A-PILLAR SNOW, SALT & AUTO-SYNC"
        if (is_win and w >= 400)
        else ("FROSTY WINTER SNOW & SALT" if is_win else (
            "STANDARD EDITION  -  TANDEM WIPER ARCS, OVERHANGS & AUTO-SYNC"
            if w >= 400 else "3D GLASS + BODY + AUTO"
        ))
    )
    draw.text((pad_x, int(bar_h * 0.16)), title_str, fill=(246, 248, 250, 255))
    draw.text((pad_x, int(bar_h * 0.54)), sub_str, fill=accent)

    if w >= 400:
        pills = (
            ["INSTANT 3D GLASS", "ROLLING WINDOWS", "FROSTY v6.2 READY", "AUTO TELEMETRY"]
            if is_win
            else ["INSTANT 3D GLASS", "ROLLING WINDOWS", "REALISTIC RAIN OK", "AUTO TELEMETRY"]
        )
        px = pad_x
        py = h - 30
        for pl in pills:
            pw = len(pl) * 6 + 16
            draw.rectangle((px, py, px + pw, py + 19), fill=(14, 18, 24, 210), outline=accent, width=1)
            draw.text((px + 8, py + 4), pl, fill=(240, 244, 248, 255))
            px += pw + 8

    final_rgb = Image.alpha_composite(img, overlay).convert("RGB")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    final_rgb.save(out_path, "JPEG", quality=94)


def build_description_text(edition: str) -> str:
    if edition == "winter":
        return (
            "Frosty Winter Edition Dirt & Residual Snow Pack for the 2025 Volvo VNL (volvo.vnl2025) in ATS 1.62+.\n"
            "Designed specifically to pair with Grimes Frosty Winter Weather Mod (zero file conflicts).\n\n"
            "[h1]1. Instant-Activation 3D Winter Glass (Subtle Residual Snow + Road-Salt Film)[/h1]\n"
            "[*] Enable in Mod Manager and load your save — works immediately on your truck without visiting a repair shop!\n"
            "[*] Subtle, realistic packed snow/slush pushed along the left A-pillar wiper reversal edge, lower-left corner, and bottom wiper trough.\n"
            "[*] Refined trapezoid side-window dust & frost tucked under the slanted mirror-brow overhang eave and sloping lower sill (rolls down with windows!).\n\n"
            "[h1]2. Custom-Color Recolorable Winter Salt & Slush Paintjobs + AUTO Sync (VNL 860 / 74h)[/h1]\n"
            "[*] Fully unlocked custom metallic/solid paint picker (3-color FlipFlake + 6 Volvo factory color presets: White, Onyx Black, Volvo Ocean Blue, Crimson, Silver, Pine Green)!\n"
            "[*] Includes AUTO (Telemetry Dynamic Sync) + 30% / 60% / 100% tiers covering cab, sideskirts (74/42/dc), FlowBelow painted rear bumper, and cab deflectors.\n\n"
            "[hr][/hr]\n"
            "2025 Volvo VNL 冬季雪景专版（v2.3.0 适配 Grimes Frosty Winter v6.2）：\n"
            "1. 3D 风挡与侧窗冬季效果：Mod 管理器勾选即生效！左 A 柱折返边、左下角与雨刮槽底保留少量写实半融残雪与公路盐霜膜；侧窗随摇窗同步升降。\n"
            "2. 支持自由换色的 860 冬季盐霜雪泥全车涂装：修理厂解锁自定义三色金属/纯色车漆与 6 款沃尔沃原厂配色预设（黑车/深蓝车配灰白盐霜反差极佳），含 AUTO 全车遥测同步档与 30%/60%/100% 档。\n"
        )
    return (
        "Standard Edition Photorealistic Dirt Pack for the 2025 Volvo VNL (volvo.vnl2025) in ATS 1.62+.\n\n"
        "[h1]1. Instant-Activation 3D Glass Dirt (Windshield & Rolling Side Windows)[/h1]\n"
        "[*] Enable in Mod Manager and load your save — works immediately on your current truck with ZERO repair shop visit!\n"
        "[*] Photorealistic dried mineral granulation, jagged wiper-stop ridge, and true pivot-aligned concentric wiper smear arcs.\n"
        "[*] Refined trapezoid side-window dust & drip streaks tucked under the slanted mirror-brow overhang eave and sloping lower sill (rolls down with windows!).\n"
        "[*] Zero-conflict with Realistic Rain v5.2.1, Realistic Headlighting, Weather 4.0, True Mirror FOV, and Sound Fixes Pack.\n\n"
        "[h1]2. Custom-Color Recolorable Body, Sideskirt & Rear Bumper Dirt Paintjobs + AUTO Sync (VNL 860 / 74h)[/h1]\n"
        "[*] Fully unlocked custom metallic/solid paint picker (3-color FlipFlake + 6 Volvo factory color presets: White, Onyx Black, Volvo Ocean Blue, Crimson, Silver, Pine Green)!\n"
        "[*] Equip under Paintjobs in any Service Shop: AUTO (Telemetry Dynamic Sync) or 30% / 60% / 100% static tiers.\n\n"
        "[hr][/hr]\n"
        "2025 Volvo VNL 原版写实污渍整合包（v2.3.0 适配日常晴雨 & Realistic Rain v5.2.1）：\n"
        "1. 3D 透明玻璃污渍：Mod 管理器勾选即生效！照片级微砂砾颗粒、真实双雨刮同心刮丝、精细化后视镜上方斜房檐积灰与随窗升降侧窗。\n"
        "2. 支持自由换色的精细化 860 全车污渍涂装：修理厂解锁自定义三色金属/纯色车漆与 6 款沃尔沃原厂色板预设，完整覆盖车身、侧裙与 FlowBelow 后保险杠（含 AUTO 全车遥测同步档与 30%/60%/100% 档）。\n"
    )


def write_edition_paintjob_files(
    target_dir: Path,
    edition: str,
    labels: list[tuple[str, str, int]],
    default_state: str,
    dynamic_auto_dds: bool,
) -> None:
    """
    写入车身涂装 .sii、配套附件映射 (.ovr0 侧裙 + .ovr1 后保险杠/导流板)、以及对应的 .tobj / UI .mat：
      - dynamic_auto_dds=True（本地全自动文件夹型 Mod）：
        `vnl_dirt_auto*.tobj` 指向独立的 `vnl_dirt_auto*.dds`，供 `dirt_daemon.py` 实时切换全车 5 态！
      - dynamic_auto_dds=False（单文件 .scs / 创意工坊静态包）：
        `vnl_dirt_auto*.tobj` 零开销指向 `vnl_dirt_60*.dds`（0 MB 额外体积，且与文件夹版存档 100% 互通！）。
    """
    def_dir = target_dir / "def" / "vehicle" / "truck" / "volvo.vnl2025" / "paint_job"
    acc_dir = def_dir / "accessory"
    pj_tex_dir = target_dir / "vehicle" / "truck" / "upgrade" / "paintjob" / "vnl_dirt"
    ui_dir = target_dir / "material" / "ui" / "accessory"
    def_dir.mkdir(parents=True, exist_ok=True)
    acc_dir.mkdir(parents=True, exist_ok=True)
    pj_tex_dir.mkdir(parents=True, exist_ok=True)
    ui_dir.mkdir(parents=True, exist_ok=True)

    sideskirt_tokens = [
        "sideskirt.std_pnt_74",
        "sideskirt.std_pnt_42",
        "sideskirt.std_pnt_dc",
        "sideskirt.std_pla_74",
        "sideskirt.std_pla_42",
        "sideskirt.std_pla_dc",
    ]
    acc_lines = "\n".join(f'    acc_list[]: "{tok}"' for tok in sideskirt_tokens)

    for tier_key, disp_name, price in labels:
        unit = f"vnl_dirt_{tier_key}"
        sii = (
            "SiiNunit\n{\n"
            f"accessory_paint_job_data : {unit}.volvo.vnl2025.paint_job\n{{\n"
            f'    name: "{disp_name}"\n'
            f"    price: {price}\n"
            "    unlock: 0\n"
            f'    icon: "{unit}"\n'
            '    part_type: "aftermarket"\n'
            "    airbrush: true\n"
            "    flipflake: true\n"
            "    alternate_flipflake_uvset: true\n"
            "    base_color: (0.830000, 0.840000, 0.860000)\n"
            "    base_color_locked: false\n"
            "    flip_color: (0.620000, 0.650000, 0.700000)\n"
            "    flip_color_locked: false\n"
            "    flip_strength: 0.930000\n"
            "    flake_color: (0.950000, 0.960000, 0.980000)\n"
            "    flake_color_locked: false\n"
            "    flake_uvscale: 20.000000\n"
            "    flake_density: 0.600000\n"
            "    flake_shininess: 30.000000\n"
            "    flake_clearcoat_rolloff: 5.000000\n"
            f"{VOLVO_COLOR_PRESETS}\n"
            f'    paint_job_mask: "/vehicle/truck/upgrade/paintjob/vnl_dirt/{unit}.tobj"\n'
            '    suitable_for[]: "74h.volvo.vnl2025.cabin"\n'
            "}\n}\n"
        )
        (def_dir / f"{unit}.sii").write_text(sii, encoding="utf-8")

        acc_sii = (
            "SiiNunit\n{\n"
            "simple_paint_job_data : .ovr0\n{\n"
            f'    paint_job_mask: "/vehicle/truck/upgrade/paintjob/vnl_dirt/{unit}_sideskirt.tobj"\n'
            f"{acc_lines}\n"
            "}\n\n"
            "simple_paint_job_data : .ovr1\n{\n"
            f'    paint_job_mask: "/vehicle/truck/upgrade/paintjob/vnl_dirt/{unit}_rear_acc.tobj"\n'
            '    acc_list[]: "r_bumper.fl_pnt"\n'
            '    acc_list[]: "cabdefl.std_74m"\n'
            "}\n}\n"
        )
        (acc_dir / f"{unit}.sii").write_text(acc_sii, encoding="utf-8")

        # .tobj 目标 DDS：静态包中 auto 复用 60%，文件夹包中 auto 拥有独立动态 DDS
        dds_stem = "vnl_dirt_60" if (tier_key == "auto" and not dynamic_auto_dds) else unit
        for suffix in ("", "_sideskirt", "_rear_acc"):
            tobj_writer.write_tobj(
                pj_tex_dir / f"{unit}{suffix}.tobj",
                f"/vehicle/truck/upgrade/paintjob/vnl_dirt/{dds_stem}{suffix}.dds",
                preset="paintjob",
            )

        # UI 图标 .tobj & .mat
        tobj_writer.write_tobj(
            ui_dir / f"{unit}.tobj",
            f"/material/ui/accessory/{unit}.dds",
            preset="ui",
        )
        (ui_dir / f"{unit}.mat").write_text(
            f'material : "ui"\n{{\n    texture : "{unit}.tobj"\n    texture_name : "texture"\n}}\n',
            encoding="utf-8",
        )

    # 若为本地全自动文件夹包，将初始默认状态 (default_state) 的动态车身/侧裙/后杠 DDS 考入 paintjob 目录
    if dynamic_auto_dds:
        b_state_dir = BODY_STATES_DIR / edition / default_state
        if not b_state_dir.exists():
            raise FileNotFoundError(f"Missing body state textures: {b_state_dir}")
        for suffix in ("", "_sideskirt", "_rear_acc"):
            shutil.copy2(b_state_dir / f"vnl_dirt_auto{suffix}.dds", pj_tex_dir / f"vnl_dirt_auto{suffix}.dds")
    else:
        # 确保静态包中不含多余的 vnl_dirt_auto*.dds（保持 .scs 精简不膨胀）
        for suffix in ("", "_sideskirt", "_rear_acc"):
            extra_p = pj_tex_dir / f"vnl_dirt_auto{suffix}.dds"
            if extra_p.exists():
                extra_p.unlink()


def populate_mod_root(
    target_dir: Path,
    edition: str,
    default_state: str,
    is_workshop: bool,
    dynamic_auto_dds: bool,
) -> None:
    if target_dir.exists():
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    spec = EDITION_SPECS[edition]

    # 1. 复制对应季节的静态车身/侧裙/后导流 DDS 与 UI 图标 DDS
    body_root = WINTER_BODY_DIR if edition == "winter" else BUILD_DIR
    for sub in ("material", "vehicle"):
        src = body_root / sub
        if src.exists():
            shutil.copytree(src, target_dir / sub, dirs_exist_ok=True)

    write_edition_paintjob_files(
        target_dir,
        edition,
        spec["paintjob_labels"],
        default_state=default_state,
        dynamic_auto_dds=dynamic_auto_dds,
    )

    # 2. 复制 6 组原位叠层 3D 玻璃模型 (.pmd/.pmg)
    shutil.copytree(GLASS_MODELS_DIR, target_dir, dirs_exist_ok=True)

    # 3. 写入 4 个车外/车内玻璃污渍 .mat
    mat_dir = target_dir / "material" / "westplay_vnl2025_glass"
    mat_dir.mkdir(parents=True, exist_ok=True)
    for mat_name, (diff, sp, shine, tobj_vp) in MAT_SPECS.items():
        (mat_dir / mat_name).write_text(make_mat_text(diff, sp, shine, tobj_vp), encoding="utf-8")

    # 4. 写入玻璃污渍 .tobj 与对应季节默认状态 .dds
    tex_dir = target_dir / "vehicle" / "truck" / "upgrade" / "vnl2025_glass_dirt"
    tex_dir.mkdir(parents=True, exist_ok=True)
    tobj_writer.write_tobj(
        tex_dir / "windshield_dirt.tobj",
        "/vehicle/truck/upgrade/vnl2025_glass_dirt/windshield_dirt.dds",
        preset="paintjob",
    )
    tobj_writer.write_tobj(
        tex_dir / "sidewindow_dirt.tobj",
        "/vehicle/truck/upgrade/vnl2025_glass_dirt/sidewindow_dirt.dds",
        preset="paintjob",
    )

    state_src = GLASS_STATES_DIR / edition / default_state
    if not state_src.exists():
        raise FileNotFoundError(f"State textures not found: {state_src}")
    shutil.copy2(state_src / "windshield_dirt.dds", tex_dir / "windshield_dirt.dds")
    shutil.copy2(state_src / "sidewindow_dirt.dds", tex_dir / "sidewindow_dirt.dds")

    # 5. 写实封面与简介
    make_edition_cover((276, 162), target_dir / "mod_icon.jpg", edition)
    (target_dir / "description.txt").write_text(build_description_text(edition), encoding="utf-8")

    disp_line = "" if is_workshop else f'    display_name: "{spec["display_name"]}"\n'
    manifest = (
        "SiiNunit\n{\nmod_package : .package_name\n{\n"
        f'    package_version: "{MOD_VERSION}"\n'
        f"{disp_line}"
        f'    author: "{MOD_AUTHOR}"\n\n'
        '    category[]: "truck"\n'
        '    category[]: "paint_job"\n'
        '    category[]: "tuning_parts"\n'
        '    icon: "mod_icon.jpg"\n'
        '    description_file: "description.txt"\n'
        "}\n}\n"
    )
    (target_dir / "manifest.sii").write_text(manifest, encoding="utf-8")


def validate_combined_mod(mod_dir: Path, label: str, expect_dynamic_auto_dds: bool) -> bool:
    print(f"\n=== 全链路自动化校验 [{label}]: {mod_dir} ===")
    all_ok = True

    for rel_base, _, _, _, expected_mat in build_glass_models.TARGETS:
        pmd_p = mod_dir / f"{rel_base}.pmd"
        pmg_p = mod_dir / f"{rel_base}.pmg"
        orig_pmd = ROOT / "ref_vnl2025" / f"{rel_base}.pmd"
        if not pmd_p.exists() or not pmg_p.exists():
            print(f"[FAIL] Missing model files: {rel_base}")
            all_ok = False
            continue
        info = pmd_patcher.parse_pmd(pmd_p)
        orig = pmd_patcher.parse_pmd(orig_pmd)
        ok = (
            info["look_count"] == orig["look_count"]
            and info["variant_count"] == orig["variant_count"]
            and all(info["materials"][lk][:-1] == orig["materials"][lk] for lk in range(info["look_count"]))
            and all(info["materials"][lk][-1] == expected_mat for lk in range(info["look_count"]))
            and (mod_dir / expected_mat.lstrip("/")).exists()
        )
        print(f"[{'PASS' if ok else 'FAIL'}] PMD {rel_base:50s} looks={info['look_count']}/{orig['look_count']} vars={info['variant_count']}/{orig['variant_count']}")
        if not ok:
            all_ok = False

    for mat_name in MAT_SPECS:
        mat_p = mod_dir / "material" / "westplay_vnl2025_glass" / mat_name
        m = re.search(r'source\s*:\s*"([^"]+)"', mat_p.read_text(encoding="utf-8"))
        tobj_vp = m.group(1) if m else ""
        tobj_fs = mod_dir / tobj_vp.lstrip("/")
        info = tobj_writer.read_tobj(tobj_fs)
        dds_fs = mod_dir / info["path"].lstrip("/")
        ok = tobj_fs.exists() and dds_fs.exists() and info["path"].endswith(".dds")
        print(f"[{'PASS' if ok else 'FAIL'}] MAT {mat_name:26s} -> {info['path']} ({dds_fs.stat().st_size:,}B)")
        if not ok:
            all_ok = False

    pj_dir = mod_dir / "def" / "vehicle" / "truck" / "volvo.vnl2025" / "paint_job"
    for tier in ("auto", "30", "60", "100"):
        sii = (pj_dir / f"vnl_dirt_{tier}.sii").read_text(encoding="utf-8")
        acc = (pj_dir / "accessory" / f"vnl_dirt_{tier}.sii").read_text(encoding="utf-8")
        # 校验车身、侧裙 (.ovr0)、后保险杠/导流板 (.ovr1) 三个 .tobj 指向的 .dds 全部真实存在！
        tobj_ok = True
        for suffix in ("", "_sideskirt", "_rear_acc"):
            tp = mod_dir / "vehicle" / "truck" / "upgrade" / "paintjob" / "vnl_dirt" / f"vnl_dirt_{tier}{suffix}.tobj"
            tinfo = tobj_writer.read_tobj(tp)
            dp = mod_dir / tinfo["path"].lstrip("/")
            if not dp.exists():
                tobj_ok = False
            if tier == "auto" and expect_dynamic_auto_dds and "vnl_dirt_auto" not in tinfo["path"]:
                tobj_ok = False
            if tier == "auto" and not expect_dynamic_auto_dds and "vnl_dirt_60" not in tinfo["path"]:
                tobj_ok = False

        ui_tobj = mod_dir / "material" / "ui" / "accessory" / f"vnl_dirt_{tier}.tobj"
        ui_dds = mod_dir / tobj_writer.read_tobj(ui_tobj)["path"].lstrip("/")

        ok = (
            'part_type: "aftermarket"' in sii
            and "base_color_locked: false" in sii
            and "flipflake: true" in sii
            and 'suitable_for[]: "74h.volvo.vnl2025.cabin"' in sii
            and "sideskirt.std_pnt_74" in acc
            and "r_bumper.fl_pnt" in acc
            and "cabdefl.std_74m" in acc
            and tobj_ok
            and ui_dds.exists()
        )
        print(f"[{'PASS' if ok else 'FAIL'}] PAINTJOB vnl_dirt_{tier:4s}.sii (body + sideskirt + r_bumper.fl_pnt + cabdefl + UI)")
        if not ok:
            all_ok = False

    return all_ok


def package_zip_stored(src_dir: Path, out_scs: Path) -> None:
    out_scs.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_scs, mode="w", compression=zipfile.ZIP_STORED) as zf:
        for p in sorted(src_dir.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=p.relative_to(src_dir).as_posix())


def main() -> int:
    parser = argparse.ArgumentParser(description="构建 2025 Volvo VNL 原版 + 冬季版双套整合污渍 Mod (v2.2.0)")
    parser.add_argument("--state", default="medium_60", choices=generate_glass_dirt_textures.STATES)
    parser.add_argument("--skip-build-steps", action="store_true")
    args = parser.parse_args()

    if not args.skip_build_steps:
        if not (GLASS_MODELS_DIR / "vehicle/truck/volvo_vnl2025/accessory/f_window/basic.pmd").exists():
            build_glass_models.main()
        if not (BODY_STATES_DIR / "winter" / "rain_washed" / "vnl_dirt_auto_rear_acc.dds").exists():
            generate_dirt_textures.generate_edition_body_textures("standard", False)
            generate_dirt_textures.generate_edition_body_textures("winter", False)
        if not (GLASS_STATES_DIR / "winter" / args.state / "windshield_dirt.dds").exists():
            generate_glass_dirt_textures.generate_all_glass_textures(("standard", "winter"))

    all_ok = True
    static_stage = BUILD_DIR / "_static_pkg_stage"

    for edition in ("standard", "winter"):
        spec = EDITION_SPECS[edition]
        folder_mod = spec["folder_mod"]
        scs_out = spec["scs_out"]
        ws_dir = spec["ws_dir"]
        ws_uni = ws_dir / "universal"

        # 1. 本地全自动文件夹型 Mod（包含独立的 vnl_dirt_auto*.dds 动态全车同步贴图）
        populate_mod_root(folder_mod, edition, args.state, is_workshop=False, dynamic_auto_dds=True)

        # 2. 单文件静态 .scs 包（auto 槽零开销复用 60%，保持 .scs 轻量不膨胀）
        populate_mod_root(static_stage, edition, args.state, is_workshop=False, dynamic_auto_dds=False)
        package_zip_stored(static_stage, scs_out)
        if edition == "standard":
            shutil.copy2(scs_out, DIST_DIR / "volvo_vnl2025_dirt_combined.scs")

        # 3. Steam 创意工坊上传目录
        if ws_dir.exists():
            shutil.rmtree(ws_dir)
        populate_mod_root(ws_uni, edition, args.state, is_workshop=True, dynamic_auto_dds=False)
        (ws_dir / "versions.sii").write_text(
            'SiiNunit\n{\npackage_version_info : .universal\n{\n    package_name: "universal"\n}\n}\n',
            encoding="utf-8",
        )
        make_edition_cover((640, 360), spec["preview_jpg"], edition)
        spec["desc_txt"].write_text(build_description_text(edition), encoding="utf-8")

        if not validate_combined_mod(folder_mod, f"{edition}-folder-dynamic", expect_dynamic_auto_dds=True):
            all_ok = False
        if not validate_combined_mod(ws_uni, f"{edition}-workshop-lean", expect_dynamic_auto_dds=False):
            all_ok = False

    if static_stage.exists():
        shutil.rmtree(static_stage)

    # 同步快捷双击启动器到 dist/ 方便直接双击使用
    for bat in ("start_auto_dirt.bat", "switch_dirt_state.bat"):
        bat_src = ROOT / "github_repo" / bat
        if bat_src.exists():
            shutil.copy2(bat_src, DIST_DIR / bat)

    print("\n=== 双版本构建产物汇总 (v2.2.0) ===")
    for ed in ("standard", "winter"):
        sp = EDITION_SPECS[ed]
        sz = sp["scs_out"].stat().st_size / (1024 * 1024)
        print(f"  [{ed.upper():8s}] 文件夹 Mod (全车动态): {sp['folder_mod']}")
        print(f"  [{ed.upper():8s}] 单文件 SCS (精简直装): {sp['scs_out']} ({sz:.2f} MB)")
        print(f"  [{ed.upper():8s}] 创意工坊目录:          {sp['ws_dir']}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
