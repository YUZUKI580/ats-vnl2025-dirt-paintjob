#!/usr/bin/env python3
"""
一键切换 2025 Volvo VNL 玻璃污渍状态（同时支持「原版 Standard」与「冬季版 Frosty Winter」文件夹型 Mod）。

支持状态及简写：
  clean       (简写: 0)
  light_30    (简写: 30)
  medium_60   (简写: 60)
  heavy_100   (简写: 100)
  rain_washed (简写: rain | snow | slush)

示例：
  # 原版切档
  python src/set_dirt_state.py rain --mod-dir "%USERPROFILE%\\Documents\\American Truck Simulator\\mod\\volvo_vnl2025_dirt_mod"
  # 冬季版切档（路径含 winter 会自动识别为冬季版贴图库）
  python src/set_dirt_state.py snow --mod-dir "%USERPROFILE%\\Documents\\American Truck Simulator\\mod\\volvo_vnl2025_dirt_mod_winter"
"""

from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATES_DIR = ROOT / "build" / "glass_states"
DEFAULT_MOD_DIR = ROOT / "dist" / "volvo_vnl2025_dirt_mod"
STATE_JSON = ROOT / "build" / "dirt_state.json"

ALIASES = {
    "0": "clean",
    "clean": "clean",
    "30": "light_30",
    "light": "light_30",
    "light_30": "light_30",
    "60": "medium_60",
    "medium": "medium_60",
    "medium_60": "medium_60",
    "100": "heavy_100",
    "heavy": "heavy_100",
    "heavy_100": "heavy_100",
    "rain": "rain_washed",
    "snow": "rain_washed",
    "slush": "rain_washed",
    "rain_washed": "rain_washed",
}


def resolve_edition(edition: str, mod_dir: Path) -> str:
    if edition in ("standard", "winter"):
        return edition
    return "winter" if "winter" in mod_dir.name.lower() else "standard"


def apply_state(
    state: str,
    mod_dir: Path,
    state_file: Path = STATE_JSON,
    edition: str = "auto",
) -> str:
    canonical = ALIASES.get(state.lower())
    if not canonical:
        raise ValueError(f"Unsupported state '{state}'. Valid: {sorted(set(ALIASES.values()))}")

    ed = resolve_edition(edition, mod_dir)
    src_dir = STATES_DIR / ed / canonical
    if not (src_dir / "windshield_dirt.dds").exists():
        # 回退兼容旧目录结构
        src_dir = STATES_DIR / canonical
    if not (src_dir / "windshield_dirt.dds").exists():
        raise FileNotFoundError(
            f"Missing textures for '{ed}/{canonical}' in {src_dir}. Run python src/generate_glass_dirt_textures.py first."
        )

    dst_tex_dir = mod_dir / "vehicle" / "truck" / "upgrade" / "vnl2025_glass_dirt"
    if not dst_tex_dir.exists():
        raise FileNotFoundError(
            f"Target mod texture folder not found: {dst_tex_dir}\n"
            "Make sure you copied dist/volvo_vnl2025_dirt_mod (or _winter) into Documents\\American Truck Simulator\\mod\\ first."
        )

    for fname in ("windshield_dirt.dds", "sidewindow_dirt.dds"):
        tmp = dst_tex_dir / (fname + ".tmp")
        shutil.copy2(src_dir / fname, tmp)
        tmp.replace(dst_tex_dir / fname)

    data = {}
    if state_file.exists():
        try:
            data = json.loads(state_file.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data["edition"] = ed
    data["current_state"] = canonical
    data["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    if canonical == "clean":
        data["dry_km"] = 0.0
    elif canonical == "light_30":
        data["dry_km"] = max(float(data.get("dry_km", 0.0)), 150.0)
    elif canonical == "medium_60":
        data["dry_km"] = max(float(data.get("dry_km", 0.0)), 450.0)
    elif canonical == "heavy_100":
        data["dry_km"] = max(float(data.get("dry_km", 0.0)), 900.0)
    elif canonical == "rain_washed":
        data["dry_km"] = 120.0

    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return canonical


def main() -> int:
    parser = argparse.ArgumentParser(description="一键切换 2025 Volvo VNL 玻璃污渍状态（支持原版/冬季版）")
    parser.add_argument("state", help="目标状态: clean(0) | light_30(30) | medium_60(60) | heavy_100(100) | rain_washed(rain/snow)")
    parser.add_argument(
        "--mod-dir",
        type=Path,
        default=DEFAULT_MOD_DIR,
        help="目标文件夹型 Mod 路径（默认 H:\\WestPlay\\dist\\volvo_vnl2025_dirt_mod）",
    )
    parser.add_argument(
        "--edition",
        choices=["auto", "standard", "winter"],
        default="auto",
        help="贴图版本（默认 auto：目录名含 winter 自动选用冬季版）",
    )
    args = parser.parse_args()
    ed = resolve_edition(args.edition, args.mod_dir)
    canonical = apply_state(args.state, args.mod_dir, edition=ed)
    print(f"[OK] Switched [{ed}] glass dirt state -> '{canonical}' in {args.mod_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
