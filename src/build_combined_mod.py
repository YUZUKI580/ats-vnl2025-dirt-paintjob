#!/usr/bin/env python3
"""
构建 2025 Volvo VNL (volvo.vnl2025) 双季节整合版污渍 Mod（全部位于 H:\\WestPlay 内部）：

一次性交付两份完整独立版本（原版 Standard + 冬季版 Frosty Winter v6.2 适配版）：
  【第一份：原版 Standard Edition（日常晴雨 + 兼容 Realistic Rain v5.2.1）】
    - 本地全自动直装文件夹：H:\\WestPlay\\dist\\volvo_vnl2025_dirt_mod\\
    - 单文件 .scs 直装包：  H:\\WestPlay\\dist\\volvo_vnl2025_dirt_standard.scs
      （同时同步一份 H:\\WestPlay\\dist\\volvo_vnl2025_dirt_combined.scs 保持向后兼容）
    - Steam 创意工坊目录：  H:\\WestPlay\\workshop_upload\\

  【第二份：冬季版 Frosty Winter Edition（适配 Grimes Frosty Winter v6.2，少量写实残雪 + 融雪盐灰）】
    - 本地全自动直装文件夹：H:\\WestPlay\\dist\\volvo_vnl2025_dirt_mod_winter\\
    - 单文件 .scs 直装包：  H:\\WestPlay\\dist\\volvo_vnl2025_dirt_winter.scs
    - Steam 创意工坊目录：  H:\\WestPlay\\workshop_upload_winter\\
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
GLASS_MODELS_DIR = BUILD_DIR / "glass_models"
GLASS_STATES_DIR = BUILD_DIR / "glass_states"
DIST_DIR = ROOT / "dist"
WS_ASSETS_DIR = ROOT / "workshop_assets"

MOD_VERSION = "2.1.0"
MOD_AUTHOR = "WestPlay User"

EDITION_SPECS = {
    "standard": {
        "display_name": "Volvo VNL 2025 Dirt Pack (Standard Edition)",
        "folder_mod": DIST_DIR / "volvo_vnl2025_dirt_mod",
        "scs_out": DIST_DIR / "volvo_vnl2025_dirt_standard.scs",
        "ws_dir": ROOT / "workshop_upload",
        "preview_jpg": WS_ASSETS_DIR / "workshop_preview.jpg",
        "desc_txt": WS_ASSETS_DIR / "description.txt",
        "paintjob_labels": [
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
    w, h = size
    is_win = edition == "winter"
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    blend = np.clip((xx * 0.72 + yy * 0.58 - 0.18) * 1.15, 0.0, 1.0)

    if not is_win:
        clean = np.array([232.0, 236.0, 240.0], dtype=np.float32)
        dirt = np.array([92.0, 79.0, 62.0], dtype=np.float32)
        accent = (194, 152, 92)
        sub_txt = "STANDARD DIRT + 3D GLASS PACK"
    else:
        clean = np.array([235.0, 242.0, 250.0], dtype=np.float32)
        dirt = np.array([108.0, 124.0, 146.0], dtype=np.float32)
        accent = (135, 200, 248)
        sub_txt = "FROSTY WINTER SNOW & SALT PACK"

    rgb = clean * (1.0 - blend[..., None]) + dirt * blend[..., None]
    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(img)
    bar_h = max(40, int(h * 0.32))
    draw.rectangle((0, 0, w, bar_h), fill=(18, 22, 30))
    draw.rectangle((0, bar_h - 3, w, bar_h), fill=accent)
    draw.text((int(w * 0.05), int(bar_h * 0.16)), "VOLVO VNL 2025 (860)", fill=(245, 245, 245))
    draw.text((int(w * 0.05), int(bar_h * 0.55)), sub_txt, fill=accent)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "JPEG", quality=92)


def build_description_text(edition: str) -> str:
    if edition == "winter":
        return (
            "Frosty Winter Edition Dirt & Residual Snow Pack for the 2025 Volvo VNL (volvo.vnl2025) in ATS 1.62+.\n"
            "Designed specifically to pair with Grimes Frosty Winter Weather Mod (zero file conflicts).\n\n"
            "[h1]1. Instant-Activation 3D Winter Glass (Subtle Residual Snow + Road-Salt Film)[/h1]\n"
            "[*] Enable in Mod Manager and load your save — works immediately on your truck without visiting a repair shop!\n"
            "[*] Subtle, realistic packed snow/slush pushed along the left A-pillar wiper reversal edge, lower-left corner, and bottom wiper trough.\n"
            "[*] Refined trapezoid side-window dust & frost tucked under the slanted mirror-brow overhang eave and sloping lower sill (rolls down with windows!).\n\n"
            "[h1]2. Winter Road-Salt & Slush Body Paintjobs (VNL 860 / 74h)[/h1]\n"
            "[*] 30% / 60% / 100% graded North American salted winter highway grime + matching sideskirts in Service Shop -> Paintjobs.\n\n"
            "[hr][/hr]\n"
            "2025 Volvo VNL 冬季雪景专版（适配 Grimes Frosty Winter v6.2）：\n"
            "1. 3D 风挡与侧窗冬季效果：Mod 管理器勾选即生效！在原版精细颗粒与同心雨刮划丝基础上，于左 A 柱折返边、左下角与雨刮槽底保留少量写实半融残雪与公路盐霜膜；侧窗贴合后视镜上方斜房檐与斜底胶条并随窗升降。\n"
            "2. 860 冬季盐霜雪泥车身+侧裙三档涂装（修理厂涂装栏可选 30%/60%/100%）。\n"
        )
    return (
        "Standard Edition Photorealistic Dirt Pack for the 2025 Volvo VNL (volvo.vnl2025) in ATS 1.62+.\n\n"
        "[h1]1. Instant-Activation 3D Glass Dirt (Windshield & Rolling Side Windows)[/h1]\n"
        "[*] Enable in Mod Manager and load your save — works immediately on your current truck with ZERO repair shop visit!\n"
        "[*] Photorealistic dried mineral granulation, jagged wiper-stop ridge, and true pivot-aligned concentric wiper smear arcs.\n"
        "[*] Refined trapezoid side-window dust & drip streaks tucked under the slanted mirror-brow overhang eave and sloping lower sill (rolls down with windows!).\n"
        "[*] Zero-conflict with Realistic Rain v5.2.1, Realistic Headlighting, Weather 4.0, True Mirror FOV, and Sound Fixes Pack.\n\n"
        "[h1]2. Refined Body & Sideskirt Dirt Paintjobs (VNL 860 / 74h)[/h1]\n"
        "[*] Equip under Paintjobs in any Service Shop: 30% Light / 60% Medium / 100% Heavy (refined mirror-brow overhang, roof brow & sideskirts).\n\n"
        "[hr][/hr]\n"
        "2025 Volvo VNL 原版写实污渍整合包（适配日常晴雨 & Realistic Rain v5.2.1）：\n"
        "1. 3D 透明玻璃污渍：Mod 管理器勾选即生效！照片级微砂砾颗粒、真实双雨刮同心刮丝、精细化后视镜上方斜房檐积灰与随窗升降侧窗。\n"
        "2. 精细化 860 车身（含门框房檐、车顶前檐、后视镜壳）+ 侧裙三档污渍涂装。\n"
    )


def write_edition_paintjob_sii(target_dir: Path, labels: list[tuple[str, str, int]]) -> None:
    def_dir = target_dir / "def" / "vehicle" / "truck" / "volvo.vnl2025" / "paint_job"
    acc_dir = def_dir / "accessory"
    def_dir.mkdir(parents=True, exist_ok=True)
    acc_dir.mkdir(parents=True, exist_ok=True)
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
            "    base_color: (1.0, 1.0, 1.0)\n"
            "    base_color_locked: true\n"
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
            "}\n}\n"
        )
        (acc_dir / f"{unit}.sii").write_text(acc_sii, encoding="utf-8")


def populate_mod_root(target_dir: Path, edition: str, default_state: str, is_workshop: bool) -> None:
    if target_dir.exists():
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    spec = EDITION_SPECS[edition]

    # 1. 复制对应季节的车身/侧裙 DDS 与 UI 图标 DDS + 写入 .tobj / .mat / .sii
    # 先复制 build/ 下的通用 .tobj 与 UI .mat
    for sub in ("material", "vehicle"):
        src = BUILD_DIR / sub
        if src.exists():
            shutil.copytree(src, target_dir / sub, dirs_exist_ok=True)
    # 若为冬季版，用 build/winter_body/ 下的冬季盐霜车身/侧裙/图标 DDS 覆盖对应 DDS
    if edition == "winter":
        for sub in ("material", "vehicle"):
            wsrc = WINTER_BODY_DIR / sub
            if wsrc.exists():
                shutil.copytree(wsrc, target_dir / sub, dirs_exist_ok=True)

    write_edition_paintjob_sii(target_dir, spec["paintjob_labels"])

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

    # 5. 封面与简介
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


def validate_combined_mod(mod_dir: Path, label: str) -> bool:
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
    for tier in ("30", "60", "100"):
        sii = (pj_dir / f"vnl_dirt_{tier}.sii").read_text(encoding="utf-8")
        acc = (pj_dir / "accessory" / f"vnl_dirt_{tier}.sii").read_text(encoding="utf-8")
        ok = (
            'part_type: "aftermarket"' in sii
            and 'suitable_for[]: "74h.volvo.vnl2025.cabin"' in sii
            and "sideskirt.std_pnt_74" in acc
            and "sideskirt.std_pnt_dc" in acc
        )
        print(f"[{'PASS' if ok else 'FAIL'}] PAINTJOB vnl_dirt_{tier}.sii")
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
    parser = argparse.ArgumentParser(description="构建 2025 Volvo VNL 原版 + 冬季版双套整合污渍 Mod")
    parser.add_argument("--state", default="medium_60", choices=generate_glass_dirt_textures.STATES)
    parser.add_argument("--skip-build-steps", action="store_true")
    args = parser.parse_args()

    # 确保基础 .tobj 与 UI .mat 已生成
    build_mod.write_manifest()
    build_mod.write_paintjob_definitions()
    build_mod.write_tobj_and_mat_files()

    if not args.skip_build_steps:
        if not (GLASS_MODELS_DIR / "vehicle/truck/volvo_vnl2025/accessory/f_window/basic.pmd").exists():
            build_glass_models.main()
        if not (WINTER_BODY_DIR / "vehicle/truck/upgrade/paintjob/vnl_dirt/vnl_dirt_60.dds").exists():
            generate_dirt_textures.generate_edition_body_textures("standard", False)
            generate_dirt_textures.generate_edition_body_textures("winter", False)
        if not (GLASS_STATES_DIR / "winter" / args.state / "windshield_dirt.dds").exists():
            generate_glass_dirt_textures.generate_all_glass_textures(("standard", "winter"))

    all_ok = True
    for edition in ("standard", "winter"):
        spec = EDITION_SPECS[edition]
        folder_mod = spec["folder_mod"]
        scs_out = spec["scs_out"]
        ws_dir = spec["ws_dir"]
        ws_uni = ws_dir / "universal"

        populate_mod_root(folder_mod, edition, args.state, is_workshop=False)
        package_zip_stored(folder_mod, scs_out)

        if edition == "standard":
            # 同步维护旧文件名兼容副本
            shutil.copy2(scs_out, DIST_DIR / "volvo_vnl2025_dirt_combined.scs")

        if ws_dir.exists():
            shutil.rmtree(ws_dir)
        populate_mod_root(ws_uni, edition, args.state, is_workshop=True)
        (ws_dir / "versions.sii").write_text(
            'SiiNunit\n{\npackage_version_info : .universal\n{\n    package_name: "universal"\n}\n}\n',
            encoding="utf-8",
        )
        make_edition_cover((640, 360), spec["preview_jpg"], edition)
        spec["desc_txt"].write_text(build_description_text(edition), encoding="utf-8")

        if not validate_combined_mod(folder_mod, f"{edition}-folder"):
            all_ok = False
        if not validate_combined_mod(ws_uni, f"{edition}-workshop"):
            all_ok = False

    print("\n=== 双版本构建产物汇总 ===")
    for ed in ("standard", "winter"):
        sp = EDITION_SPECS[ed]
        sz = sp["scs_out"].stat().st_size / (1024 * 1024)
        print(f"  [{ed.upper():8s}] 文件夹 Mod: {sp['folder_mod']}")
        print(f"  [{ed.upper():8s}] 单文件 SCS: {sp['scs_out']} ({sz:.2f} MB)")
        print(f"  [{ed.upper():8s}] 工坊目录:   {sp['ws_dir']}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
