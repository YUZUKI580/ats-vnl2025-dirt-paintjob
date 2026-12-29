#!/usr/bin/env python3
"""
ATS 2025 Volvo VNL 860 静态分级污渍涂装 Mod 一键构建与校验脚本。

使用前请确认下方 TRUCK_CODE 车型内部代号（默认按 volvo.vnl2018 占位，一键替换）。
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from pathlib import Path
from typing import Dict, List, Tuple

# ==============================================================================
# 车型内部代号：2025 Volvo VNL 860 (volvo.vnl2025)
# ==============================================================================
TRUCK_CODE = "volvo.vnl2025"

MOD_NAME = "Volvo VNL 860 Static Graded Dirt Paintjobs"
MOD_AUTHOR = "WestPlay User"
MOD_VERSION = "1.0.0"
MOD_OUTPUT_NAME = "volvo_vnl_dirt_static.scs"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BUILD_DIR = PROJECT_ROOT / "build"
DIST_DIR = PROJECT_ROOT / "dist"
SCS_OUTPUT_PATH = DIST_DIR / MOD_OUTPUT_NAME

# 确保同目录脚本可导入
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import tobj_writer  # noqa: E402
import generate_dirt_textures  # noqa: E402

TIERS = [
    ("30", "VNL 860 Dirt - 30% (Light Rain & Dust)", 1500),
    ("60", "VNL 860 Dirt - 60% (Medium Dry Dust & Mud)", 2000),
    ("100", "VNL 860 Dirt - 100% (Heavy Mud Road)", 2500),
]


def write_manifest() -> Path:
    manifest_content = f"""SiiNunit
{{
mod_package : .package_name
{{
    package_version: "{MOD_VERSION}"
    display_name: "{MOD_NAME}"
    author: "{MOD_AUTHOR}"

    category[]: "paint_job"
    icon: ""
    description_file: ""
}}
}}
"""
    path = BUILD_DIR / "manifest.sii"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(manifest_content, encoding="utf-8")
    return path


def write_paintjob_definitions() -> List[Path]:
    """生成 def/vehicle/truck/{TRUCK_CODE}/paint_job/ 下的三档主 .sii 及侧裙附件映射。"""
    def_dir = BUILD_DIR / "def" / "vehicle" / "truck" / TRUCK_CODE / "paint_job"
    acc_dir = def_dir / "accessory"
    def_dir.mkdir(parents=True, exist_ok=True)
    acc_dir.mkdir(parents=True, exist_ok=True)
    created: List[Path] = []

    sideskirt_acc_tokens = [
        "sideskirt.std_pnt_74",
        "sideskirt.std_pnt_42",
        "sideskirt.std_pnt_dc",
        "sideskirt.std_pla_74",
        "sideskirt.std_pla_42",
        "sideskirt.std_pla_dc",
    ]

    for tier_key, display_name, price in TIERS:
        unit_name = f"vnl_dirt_{tier_key}"
        tobj_virtual_path = f"/vehicle/truck/upgrade/paintjob/vnl_dirt/{unit_name}.tobj"
        sii_text = f"""SiiNunit
{{
accessory_paint_job_data : {unit_name}.{TRUCK_CODE}.paint_job
{{
    name: "{display_name}"
    price: {price}
    unlock: 0
    icon: "{unit_name}"
    part_type: "aftermarket"
    airbrush: true
    flipflake: true
    alternate_flipflake_uvset: true
    base_color: (0.830000, 0.840000, 0.860000)
    base_color_locked: false
    flip_color: (0.620000, 0.650000, 0.700000)
    flip_color_locked: false
    flip_strength: 0.930000
    flake_color: (0.950000, 0.960000, 0.980000)
    flake_color_locked: false
    flake_uvscale: 20.000000
    flake_density: 0.600000
    flake_shininess: 30.000000
    flake_clearcoat_rolloff: 5.000000
    paint_job_mask: "{tobj_virtual_path}"
    suitable_for[]: "74h.{TRUCK_CODE}.cabin"
}}
}}
"""
        sii_path = def_dir / f"{unit_name}.sii"
        sii_path.write_text(sii_text, encoding="utf-8")
        created.append(sii_path)

        # 配套侧裙 + 车尾 FlowBelow 喷漆后保险杠/侧导流板附件映射（simple_paint_job_data）
        skirt_tobj_virtual = f"/vehicle/truck/upgrade/paintjob/vnl_dirt/{unit_name}_sideskirt.tobj"
        rear_tobj_virtual = f"/vehicle/truck/upgrade/paintjob/vnl_dirt/{unit_name}_rear_acc.tobj"
        acc_lines = "\n".join(f'    acc_list[]: "{tok}"' for tok in sideskirt_acc_tokens)
        acc_sii_text = f"""SiiNunit
{{
simple_paint_job_data : .ovr0
{{
    paint_job_mask: "{skirt_tobj_virtual}"
{acc_lines}
}}

simple_paint_job_data : .ovr1
{{
    paint_job_mask: "{rear_tobj_virtual}"
    acc_list[]: "r_bumper.fl_pnt"
    acc_list[]: "cabdefl.std_74m"
}}
}}
"""
        acc_sii_path = acc_dir / f"{unit_name}.sii"
        acc_sii_path.write_text(acc_sii_text, encoding="utf-8")
        created.append(acc_sii_path)

    return created


def write_tobj_and_mat_files() -> Tuple[List[Path], List[Path]]:
    """生成车身、侧裙 .tobj 与修理厂 UI 图标的 .tobj 和 .mat 文件。"""
    paintjob_dir = BUILD_DIR / "vehicle" / "truck" / "upgrade" / "paintjob" / "vnl_dirt"
    ui_dir = BUILD_DIR / "material" / "ui" / "accessory"
    paintjob_dir.mkdir(parents=True, exist_ok=True)
    ui_dir.mkdir(parents=True, exist_ok=True)

    tobj_files: List[Path] = []
    mat_files: List[Path] = []

    for tier_key, _, _ in TIERS:
        unit_name = f"vnl_dirt_{tier_key}"

        # 车身涂装 .tobj
        body_dds_virtual = f"/vehicle/truck/upgrade/paintjob/vnl_dirt/{unit_name}.dds"
        body_tobj_path = paintjob_dir / f"{unit_name}.tobj"
        tobj_writer.write_tobj(body_tobj_path, body_dds_virtual, preset="paintjob")
        tobj_files.append(body_tobj_path)

        # 侧裙配套 .tobj
        skirt_dds_virtual = f"/vehicle/truck/upgrade/paintjob/vnl_dirt/{unit_name}_sideskirt.dds"
        skirt_tobj_path = paintjob_dir / f"{unit_name}_sideskirt.tobj"
        tobj_writer.write_tobj(skirt_tobj_path, skirt_dds_virtual, preset="paintjob")
        tobj_files.append(skirt_tobj_path)

        # 后导流保险杠/侧导流配套 .tobj
        rear_dds_virtual = f"/vehicle/truck/upgrade/paintjob/vnl_dirt/{unit_name}_rear_acc.dds"
        rear_tobj_path = paintjob_dir / f"{unit_name}_rear_acc.tobj"
        tobj_writer.write_tobj(rear_tobj_path, rear_dds_virtual, preset="paintjob")
        tobj_files.append(rear_tobj_path)

        # UI 图标 .tobj
        ui_dds_virtual = f"/material/ui/accessory/{unit_name}.dds"
        ui_tobj_path = ui_dir / f"{unit_name}.tobj"
        tobj_writer.write_tobj(ui_tobj_path, ui_dds_virtual, preset="ui")
        tobj_files.append(ui_tobj_path)

        # UI 图标 .mat（引用同目录 .tobj）
        mat_text = f"""material : "ui"
{{
    texture : "{unit_name}.tobj"
    texture_name : "texture"
}}
"""
        mat_path = ui_dir / f"{unit_name}.mat"
        mat_path.write_text(mat_text, encoding="utf-8")
        mat_files.append(mat_path)

    return tobj_files, mat_files


def package_scs() -> Path:
    """使用 ZIP_STORED（无压缩）将 build/ 下所有 Mod 文件打包为 .scs。"""
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(SCS_OUTPUT_PATH, mode="w", compression=zipfile.ZIP_STORED) as zf:
        for file_path in sorted(BUILD_DIR.rglob("*")):
            if not file_path.is_file():
                continue
            rel = file_path.relative_to(BUILD_DIR)
            # 跳过中间临时 PNG 目录
            if rel.parts and rel.parts[0] == "_temp":
                continue
            arcname = rel.as_posix()
            zf.write(file_path, arcname=arcname)
    return SCS_OUTPUT_PATH


def validate_paths() -> bool:
    """
    校验每个 .sii 引用的 paint_job_mask / icon 路径与对应 .tobj 内写入的二进制路径一致性，
    以及 .mat 引用的 .tobj 与 UI .tobj 内路径一致性。
    """
    print("\n=== 路径一致性校验 ===")
    all_ok = True
    def_dir = BUILD_DIR / "def" / "vehicle" / "truck" / TRUCK_CODE / "paint_job"

    for tier_key, _, _ in TIERS:
        unit_name = f"vnl_dirt_{tier_key}"
        sii_path = def_dir / f"{unit_name}.sii"
        sii_text = sii_path.read_text(encoding="utf-8")

        mask_match = re.search(r'paint_job_mask:\s*"([^"]+)"', sii_text)
        icon_match = re.search(r'icon:\s*"([^"]+)"', sii_text)

        if not mask_match or not icon_match:
            print(f"[FAIL] {sii_path.name}: 缺少 paint_job_mask 或 icon 字段")
            all_ok = False
            continue

        sii_mask_tobj = mask_match.group(1)
        sii_icon_name = icon_match.group(1)

        # 1) 校验车身 .tobj
        expected_body_dds = sii_mask_tobj.replace(".tobj", ".dds")
        body_tobj_fs = BUILD_DIR / sii_mask_tobj.lstrip("/")
        try:
            body_info = tobj_writer.read_tobj(body_tobj_fs)
            ok = body_info["path"] == expected_body_dds
            status = "PASS" if ok else "FAIL"
            print(
                f"[{status}] {sii_path.name} paint_job_mask -> {sii_mask_tobj}\n"
                f"       TOBJ 内写入路径: {body_info['path']} (len={body_info['path_length']}, magic={body_info['magic']})"
            )
            if not ok:
                all_ok = False
        except Exception as exc:
            print(f"[FAIL] 无法解析 {body_tobj_fs}: {exc}")
            all_ok = False

        # 2) 校验侧裙附件 .sii 与 .tobj
        acc_sii_path = def_dir / "accessory" / f"{unit_name}.sii"
        acc_text = acc_sii_path.read_text(encoding="utf-8")
        acc_mask = re.search(r'paint_job_mask:\s*"([^"]+)"', acc_text)
        if not acc_mask:
            print(f"[FAIL] accessory/{acc_sii_path.name}: 缺少 paint_job_mask 字段")
            all_ok = False
        else:
            skirt_tobj_virtual = acc_mask.group(1)
            expected_skirt_dds = skirt_tobj_virtual.replace(".tobj", ".dds")
            skirt_tobj_fs = BUILD_DIR / skirt_tobj_virtual.lstrip("/")
            try:
                skirt_info = tobj_writer.read_tobj(skirt_tobj_fs)
                ok = skirt_info["path"] == expected_skirt_dds
                status = "PASS" if ok else "FAIL"
                print(
                    f"[{status}] accessory/{acc_sii_path.name} -> {skirt_tobj_virtual}\n"
                    f"       Sideskirt TOBJ 内写入路径: {skirt_info['path']} (len={skirt_info['path_length']}, magic={skirt_info['magic']})"
                )
                if not ok:
                    all_ok = False
            except Exception as exc:
                print(f"[FAIL] 无法解析 {skirt_tobj_fs}: {exc}")
                all_ok = False

        # 3) 校验 UI .mat 与 .tobj
        mat_path = BUILD_DIR / "material" / "ui" / "accessory" / f"{sii_icon_name}.mat"
        mat_text = mat_path.read_text(encoding="utf-8")
        tex_match = re.search(r'texture\s*:\s*"([^"]+)"', mat_text)
        ui_tobj_fs = BUILD_DIR / "material" / "ui" / "accessory" / (tex_match.group(1) if tex_match else "")
        expected_ui_dds = f"/material/ui/accessory/{sii_icon_name}.dds"

        try:
            ui_info = tobj_writer.read_tobj(ui_tobj_fs)
            ok = ui_info["path"] == expected_ui_dds
            status = "PASS" if ok else "FAIL"
            print(
                f"[{status}] {sii_path.name} icon='{sii_icon_name}' -> {mat_path.name} -> {ui_tobj_fs.name}\n"
                f"       UI TOBJ 内写入路径: {ui_info['path']} (len={ui_info['path_length']}, magic={ui_info['magic']})"
            )
            if not ok:
                all_ok = False
        except Exception as exc:
            print(f"[FAIL] 无法解析 {ui_tobj_fs}: {exc}")
            all_ok = False

    return all_ok


def print_scs_summary(scs_path: Path) -> None:
    size_bytes = scs_path.stat().st_size
    size_mb = size_bytes / (1024 * 1024)
    print(f"\n=== 打包结果 ===")
    print(f"输出文件: {scs_path}")
    print(f"文件大小: {size_bytes:,} bytes ({size_mb:.2f} MB)")
    print("压缩模式: ZIP_STORED (无压缩)")
    print("\n=== .scs 内部目录树 ===")
    with zipfile.ZipFile(scs_path, "r") as zf:
        for info in zf.infolist():
            print(f"  - {info.filename} ({info.file_size:,} bytes)")


def main() -> int:
    parser = argparse.ArgumentParser(description="构建 ATS 2025 Volvo VNL 860 静态污渍涂装 Mod")
    parser.add_argument("--skip-textures", action="store_true", help="跳过贴图合成，仅重新生成定义、TOBJ 并打包")
    args = parser.parse_args()

    print(f"[提示] 当前车型内部代号 TRUCK_CODE = '{TRUCK_CODE}'（可在 src/build_mod.py 顶部一键替换）")

    if not args.skip_textures:
        generate_dirt_textures.generate_all_textures()

    write_manifest()
    write_paintjob_definitions()
    write_tobj_and_mat_files()
    scs_path = package_scs()
    print_scs_summary(scs_path)
    ok = validate_paths()

    print("\n=== 替换手绘污渍图后重新打包命令 ===")
    print("  将手绘稿保存为 assets/dirt_master.png 后运行：")
    print("  python src/build_mod.py")

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
