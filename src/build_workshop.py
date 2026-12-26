#!/usr/bin/env python3
"""
生成可直接供 SCS Workshop Uploader 上传的 Steam 创意工坊目录：H:\\WestPlay\\workshop_upload\\

目录结构：
  workshop_upload/
    versions.sii            # 声明 universal 版本包
    mod_icon.jpg            # 276x162 封面缩略图（备用拷贝）
    workshop_preview.jpg    # 640x360 创意工坊预览图（SCS Uploader 强制尺寸）
    description.txt         # 工坊页面简介文案（BBCode，中英双语）
    universal/              # Mod 本体（自动排除 build/_temp/）
      manifest.sii
      mod_icon.jpg
      description.txt
      def/
      material/
      vehicle/
"""

from __future__ import annotations

import shutil
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
BUILD_DIR = ROOT / "build"
WS_DIR = ROOT / "workshop_upload"
WS_ASSETS_DIR = ROOT / "workshop_assets"
UNI_DIR = WS_DIR / "universal"

MOD_NAME = "Volvo VNL 2025 Static Graded Dirt Paintjobs"
MOD_AUTHOR = "WestPlay User"
MOD_VERSION = "1.0.0"


def make_cover(size: tuple[int, int], out_path: Path) -> None:
    """生成干净的封面缩略图 / 工坊预览图（占位用，后续可替换为游戏实拍截图）。"""
    w, h = size
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]

    blend = np.clip((xx * 0.72 + yy * 0.58 - 0.18) * 1.15, 0.0, 1.0)
    clean = np.array([232.0, 236.0, 240.0], dtype=np.float32)
    dirt = np.array([92.0, 79.0, 62.0], dtype=np.float32)
    rgb = clean * (1.0 - blend[..., None]) + dirt * blend[..., None]
    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))

    draw = ImageDraw.Draw(img)
    rng = np.random.default_rng(20250860)
    dot_count = max(80, int(w * h / 280))
    for _ in range(dot_count):
        px = int(rng.uniform(0, w))
        py = int(rng.uniform(h * 0.25, h))
        r = max(1, int(rng.integers(1, max(2, w // 120))))
        draw.ellipse((px - r, py - r, px + r, py + r), fill=(68, 56, 44))

    bar_h = max(40, int(h * 0.30))
    draw.rectangle((0, 0, w, bar_h), fill=(20, 24, 30))
    draw.rectangle((0, bar_h - 3, w, bar_h), fill=(194, 152, 92))
    draw.text((int(w * 0.05), int(bar_h * 0.18)), "VOLVO VNL 2025 (860)", fill=(245, 245, 245))
    draw.text((int(w * 0.05), int(bar_h * 0.56)), "STATIC GRADED DIRT PAINTJOBS", fill=(214, 178, 120))

    labels = ["30% LIGHT", "60% MEDIUM", "100% HEAVY"]
    bw = int(w * 0.28)
    bh = max(24, int(h * 0.18))
    gap = int(w * 0.03)
    x0 = int(w * 0.05)
    y0 = h - bh - int(h * 0.10)
    for i, lbl in enumerate(labels):
        bx = x0 + i * (bw + gap)
        shade = 210 - i * 52
        draw.rectangle(
            (bx, y0, bx + bw, y0 + bh),
            fill=(shade, shade - 12, shade - 28),
            outline=(35, 30, 25),
            width=1,
        )
        draw.text((bx + 6, y0 + max(4, (bh - 11) // 2)), lbl, fill=(20, 18, 15) if i == 0 else (245, 242, 236))

    img.save(out_path, "JPEG", quality=92)


def main() -> None:
    if WS_DIR.exists():
        shutil.rmtree(WS_DIR)
    UNI_DIR.mkdir(parents=True, exist_ok=True)
    WS_ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. 复制 build/ 至 workshop_upload/universal/（跳过 _temp/）
    for p in BUILD_DIR.rglob("*"):
        rel = p.relative_to(BUILD_DIR)
        if rel.parts and rel.parts[0] == "_temp":
            continue
        dst = UNI_DIR / rel
        if p.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dst)

    # 2. 生成 mod_icon.jpg (276x162，放入 universal/) 与 workshop_preview.jpg (640x360，放入 workshop_assets/)
    make_cover((276, 162), UNI_DIR / "mod_icon.jpg")
    make_cover((640, 360), WS_ASSETS_DIR / "workshop_preview.jpg")

    # 3. 写入中英双语简介 description.txt（放进 universal/ 与 workshop_assets/，不放 workshop_upload 根目录）
    desc = (
        "Static graded dirt paintjobs for the 2025 Volvo VNL 860 (volvo.vnl2025) "
        "in American Truck Simulator.\n\n"
        "[h1]Included Tiers (Equip at any Service Shop)[/h1]\n"
        "[*] [b]30% - Light Rain & Dust[/b]: Subtle road mist, door-seam rain streaks, and light dust.\n"
        "[*] [b]60% - Medium Dry Dust & Mud[/b]: Visible dry road dust, front wheel-arch mud splatters, and lower-panel spray.\n"
        "[*] [b]100% - Heavy Mud Road[/b]: Heavy mud buildup along lower cab, fenders, rear sleeper wall, and painted sideskirts.\n\n"
        "[h1]Features[/h1]\n"
        "[*] Built on the official 2025 Volvo VNL 860 4096x4096 UV layout + 2048x2048 matching painted sideskirts.\n"
        "[*] Physical Alpha gloss control: clean paint keeps clear-coat shine while dry dust renders matte.\n"
        "[*] Zero glass shader overrides - 100% compatible with rain/graphics mods.\n"
        "[*] Compatible with ATS 1.62+.\n\n"
        "[hr][/hr]\n"
        "2025 Volvo VNL 860 静态分级污渍涂装（无需里程积累，修理厂涂装栏直接切换 30% / 60% / 100% 三档）。"
        "包含车身与配套侧裙贴图，不改动原车玻璃材质，兼容雨滴与画质 Mod。\n"
    )
    (UNI_DIR / "description.txt").write_text(desc, encoding="utf-8")
    (WS_ASSETS_DIR / "description.txt").write_text(desc, encoding="utf-8")

    # 4. 更新 universal/manifest.sii（工坊版省略 display_name，避免 WARN [00002]）
    manifest = (
        "SiiNunit\n"
        "{\n"
        "mod_package : .package_name\n"
        "{\n"
        f'    package_version: "{MOD_VERSION}"\n'
        f'    author: "{MOD_AUTHOR}"\n\n'
        '    category[]: "paint_job"\n'
        '    icon: "mod_icon.jpg"\n'
        '    description_file: "description.txt"\n'
        "}\n"
        "}\n"
    )
    (UNI_DIR / "manifest.sii").write_text(manifest, encoding="utf-8")

    # 5. 生成 workshop_upload/versions.sii
    versions = (
        "SiiNunit\n"
        "{\n"
        "package_version_info : .universal\n"
        "{\n"
        '    package_name: "universal"\n'
        "}\n"
        "}\n"
    )
    (WS_DIR / "versions.sii").write_text(versions, encoding="utf-8")

    # 6. 打印汇总
    total = 0
    print("=== workshop_upload 目录结构 ===")
    for p in sorted(WS_DIR.rglob("*")):
        if p.is_file():
            sz = p.stat().st_size
            total += sz
            print(f"  {p.relative_to(WS_DIR).as_posix()} ({sz:,} bytes)")
    print(f"\n总大小: {total:,} bytes ({total / (1024 * 1024):.2f} MB)")


if __name__ == "__main__":
    main()
