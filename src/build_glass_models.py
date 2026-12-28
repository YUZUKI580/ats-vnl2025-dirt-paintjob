#!/usr/bin/env python3
"""
为 2025 Volvo VNL (volvo.vnl2025) 生成并编译 6 组「原位无损叠层」玻璃污渍 3D 模型 (.pmd/.pmg)：
  1. accessory/f_window/basic.pmd/.pmg        (外饰普通风挡 +1.5mm 污渍壳体)
  2. accessory/f_window/defrost.pmd/.pmg      (外饰除霜风挡 +1.5mm 污渍壳体)
  3. accessory/f_window/basic_int.pmd/.pmg    (内饰普通风挡 +1.0mm 污渍壳体)
  4. accessory/f_window/defrost_int.pmd/.pmg  (内饰除霜风挡 +1.0mm 污渍壳体)
  5. cabin/win_open.pmd/.pmg                  (外饰可升降侧窗 +1.5mm 蒙皮污渍壳体，随窗升降)
  6. interior/anim/anim.pmd/.pmg              (内饰可升降侧窗 +1.0mm 蒙皮污渍壳体，随窗升降)

特性：
  - 100% 保留原厂网格、骨骼、Look/Variant 表和原厂 /automat/.../*.mat 材质槽；
  - 侧窗污渍仅保留面向摄像机的单侧玻璃面（防止双面叠绘变暗），并完整继承原车窗升降骨骼权重；
  - 由官方 SCS Conversion Tools v2.21 (pim2pmg.exe / pit2pmd.exe) 编译二进制。
"""

from __future__ import annotations

import math
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parent.parent
REF_ORIG = ROOT / "ref_vnl2025"
REF_PIX = ROOT / "ref_vnl2025_pix"
WORK_PIX = ROOT / "build" / "_glass_pix"
OUT_MODELS = ROOT / "build" / "glass_models"

CONV_TOOLS = ROOT / "tools" / "conversion_tools"
CONV_BASE = CONV_TOOLS / "base"
CONV_CACHE = CONV_TOOLS / "rsrc" / "base" / "@cache"
RESCONVERT = CONV_TOOLS / "bin" / "win_x64" / "tools" / "resconvert.exe"

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import pmd_patcher  # noqa: E402

# 与 bake_wiper_mask.py 严格一致的风挡规范 UV 映射范围（PIM 空间 X=左右, Y=上下）
WS_X_MIN, WS_X_MAX = -0.940, 0.940
WS_Y_MIN, WS_Y_MAX = -0.345, 0.390

TARGETS = [
    # (rel_base, glass_piece_idx, mode, offset_m, mat_virtual_path)
    ("vehicle/truck/volvo_vnl2025/accessory/f_window/basic", 0, "windshield_ext", 0.0015, "/material/westplay_vnl2025_glass/windshield_dirt_ext.mat"),
    ("vehicle/truck/volvo_vnl2025/accessory/f_window/defrost", 0, "windshield_ext", 0.0015, "/material/westplay_vnl2025_glass/windshield_dirt_ext.mat"),
    ("vehicle/truck/volvo_vnl2025/accessory/f_window/basic_int", 0, "windshield_int", 0.0010, "/material/westplay_vnl2025_glass/windshield_dirt_int.mat"),
    ("vehicle/truck/volvo_vnl2025/accessory/f_window/defrost_int", 0, "windshield_int", 0.0010, "/material/westplay_vnl2025_glass/windshield_dirt_int.mat"),
    ("vehicle/truck/volvo_vnl2025/cabin/win_open", 0, "sidewindow_ext", 0.0015, "/material/westplay_vnl2025_glass/sidewindow_dirt_ext.mat"),
    ("vehicle/truck/volvo_vnl2025/interior/anim/anim", 8, "sidewindow_int", 0.0010, "/material/westplay_vnl2025_glass/sidewindow_dirt_int.mat"),
]


def parse_hex_float(tok: str) -> float:
    tok = tok.strip()
    if tok.startswith("&"):
        return struct.unpack(">f", bytes.fromhex(tok[1:]))[0]
    return float(tok)


def fmt_hex_float(val: float) -> str:
    return "&" + struct.pack(">f", float(val)).hex()


def extract_top_level_block(text: str, block_name: str, index: int = 0) -> Tuple[int, int, str]:
    """定位顶层块 `block_name { ... }` 的起止字符索引（支持嵌套大括号）。"""
    pattern = re.compile(rf"^{block_name}\s*\{{", re.M)
    matches = list(pattern.finditer(text))
    if index >= len(matches):
        raise ValueError(f"Block {block_name}[{index}] not found (found {len(matches)})")
    m = matches[index]
    start = m.start()
    depth = 0
    pos = m.end() - 1
    while pos < len(text):
        ch = text[pos]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return start, pos + 1, text[start : pos + 1]
        pos += 1
    raise ValueError(f"Unclosed block {block_name}[{index}]")


def parse_piece_streams(piece_text: str) -> Tuple[List[List[float]], List[List[float]], List[Tuple[int, int, int]]]:
    """解析 Piece 块中的 _POSITION、_NORMAL 和 Triangles。"""
    streams = re.findall(r'Stream\s*\{\s*Format:\s*(\S+)\s*Tag:\s*"([^"]+)"(.*?)\}', piece_text, re.S)
    pos = None
    nrm = None
    for fmt, tag, body in streams:
        rows = re.findall(r"\(\s*([^)]+)\)", body)
        if tag == "_POSITION":
            pos = [[parse_hex_float(x) for x in r.split()] for r in rows]
        elif tag == "_NORMAL":
            nrm = [[parse_hex_float(x) for x in r.split()] for r in rows]
    tri_m = re.search(r"Triangles\s*\{(.*?)\}", piece_text, re.S)
    tris = []
    if tri_m:
        for r in re.findall(r"\(\s*(\d+)\s+(\d+)\s+(\d+)\s*\)", tri_m.group(1)):
            tris.append((int(r[0]), int(r[1]), int(r[2])))
    assert pos is not None and nrm is not None, "Missing _POSITION or _NORMAL"
    return pos, nrm, tris


def compute_uvs(pos: List[List[float]], mode: str) -> List[Tuple[float, float]]:
    """
    为风挡或侧窗计算规整 UV：
      - 风挡：u=0(左) -> 1(右), v=0(底) -> 1(顶)（与 bake_wiper_mask.py 完全对齐）
      - 侧窗：u=0(前/后视镜侧) -> 1(后/B柱侧), v=0(底密封条) -> 1(顶框)
        左右两侧窗对称映射至同一张 sidewindow_dirt.dds！
    """
    uvs: List[Tuple[float, float]] = []
    if mode.startswith("windshield"):
        for x, y, z in pos:
            u = max(0.0, min(1.0, (x - WS_X_MIN) / (WS_X_MAX - WS_X_MIN)))
            v = max(0.0, min(1.0, (y - WS_Y_MIN) / (WS_Y_MAX - WS_Y_MIN)))
            uvs.append((u, v))
    else:
        # 侧窗按当前片内 (Z=前后, Y=上下) 归一化：在 SCS 坐标系中 -Z 为车头方向，+Z 为车尾方向
        zs = [p[2] for p in pos]
        ys = [p[1] for p in pos]
        z_min, z_max = min(zs), max(zs)
        y_min, y_max = min(ys), max(ys)
        dz = max(1e-5, z_max - z_min)
        dy = max(1e-5, y_max - y_min)
        for x, y, z in pos:
            u = max(0.0, min(1.0, (z - z_min) / dz))  # z_min(车头/后视镜侧)=0 -> z_max(B柱)=1
            v = max(0.0, min(1.0, (y - y_min) / dy))  # y_min(底胶条)=0 -> y_max(顶框)=1
            uvs.append((u, v))
    return uvs


def filter_single_sided_triangles(
    pos: List[List[float]],
    nrm: List[List[float]],
    tris: List[Tuple[int, int, int]],
    mode: str,
) -> List[Tuple[int, int, int]]:
    """
    侧窗玻璃模型（如 win_open）常包含外表面+内表面双层网格。
    过滤出严格面向当前摄像机的单侧三角面，避免污渍层双面叠绘变暗：
      - sidewindow_ext: 仅保留法线朝向车外（normal.x * (pos.x - mid_x) > 0）的面
      - sidewindow_int: 仅保留法线朝向车内（normal.x * (pos.x - mid_x) < 0）的面
      - windshield_*:   原厂风挡已为单侧壳体，全部保留
    """
    if mode.startswith("windshield"):
        return tris

    mid_x = 0.5 * (min(p[0] for p in pos) + max(p[0] for p in pos))
    kept: List[Tuple[int, int, int]] = []
    for a, b, c in tris:
        cx = (pos[a][0] + pos[b][0] + pos[c][0]) / 3.0
        nx = (nrm[a][0] + nrm[b][0] + nrm[c][0]) / 3.0
        outward = nx * (cx - mid_x)
        if mode == "sidewindow_ext" and outward > 0.0:
            kept.append((a, b, c))
        elif mode == "sidewindow_int" and outward < 0.0:
            kept.append((a, b, c))
    # 若某模型原本就已是单侧网格（如全部朝同一侧），兜底防空
    return kept if kept else tris


def build_dirt_piece_block(
    new_piece_idx: int,
    new_mat_idx: int,
    pos: List[List[float]],
    nrm: List[List[float]],
    tris: List[Tuple[int, int, int]],
    uvs: List[Tuple[float, float]],
    offset_m: float,
) -> Tuple[str, List[List[float]]]:
    """构造标准 PIM v5 Piece 文本块并返回偏移后的顶点坐标列表（用于同步更新 Skin）。"""
    new_pos: List[List[float]] = []
    for (x, y, z), (nx, ny, nz) in zip(pos, nrm):
        ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        new_pos.append([x + offset_m * nx / ln, y + offset_m * ny / ln, z + offset_m * nz / ln])

    lines = [
        "Piece {",
        f"     Index: {new_piece_idx}",
        f"     Material: {new_mat_idx}",
        f"     VertexCount: {len(new_pos)}",
        f"     TriangleCount: {len(tris)}",
        "     StreamCount: 4",
        "     Stream {",
        "          Format: FLOAT3",
        '          Tag: "_POSITION"',
    ]
    for i, (x, y, z) in enumerate(new_pos):
        lines.append(f"          {i:<4d} ( {fmt_hex_float(x)}  {fmt_hex_float(y)}  {fmt_hex_float(z)} )")
    lines += [
        "     }",
        "     Stream {",
        "          Format: FLOAT3",
        '          Tag: "_NORMAL"',
    ]
    for i, (nx, ny, nz) in enumerate(nrm):
        lines.append(f"          {i:<4d} ( {fmt_hex_float(nx)}  {fmt_hex_float(ny)}  {fmt_hex_float(nz)} )")
    lines += [
        "     }",
        "     Stream {",
        "          Format: FLOAT2",
        '          Tag: "_UV0"',
    ]
    for i, (u, v) in enumerate(uvs):
        # SCS PIM UV0 与 DDS 图像坐标系对齐（v=0 顶部 或 v=0 底部取决于读取方式；
        # OpenGL/SCS 标准 V=0 为底、V=1 为顶，与图像 y=(1-v)*H 对应，此处用 1.0-v 还是 v？
        # 注：SCS pim2pmg 将 PIM _UV0 原样写入 PMG，游戏采样 DDS 时 V=0 在纹理底部、V=1 在顶部 -> 直接写入 (u, 1.0 - v) 使 DDS 顶部对应风挡顶部）
        lines.append(f"          {i:<4d} ( {fmt_hex_float(u)}  {fmt_hex_float(1.0 - v)} )")
    lines += [
        "     }",
        "     Stream {",
        "          Format: FLOAT4",
        '          Tag: "_RGBA"',
    ]
    white = f"{fmt_hex_float(0.5)}  {fmt_hex_float(0.5)}  {fmt_hex_float(0.5)}  {fmt_hex_float(1.0)}"
    for i in range(len(new_pos)):
        lines.append(f"          {i:<4d} ( {white} )")
    lines += [
        "     }",
        "     Triangles {",
    ]
    for i, (a, b, c) in enumerate(tris):
        lines.append(f"          {i:<4d} ( {a:<5d} {b:<5d} {c:<5d} )")
    lines += [
        "     }",
        "}",
    ]
    return "\n".join(lines), new_pos


def update_pim_text(
    pim_text: str,
    glass_piece_idx: int,
    mode: str,
    offset_m: float,
) -> Tuple[str, int]:
    """在原厂 .pim 文本中无损追加 Material、Piece、Part.Pieces 及 Skin 绑定项。"""
    # 读取 Global 计数
    orig_v = int(re.search(r"VertexCount:\s*(\d+)", pim_text).group(1))
    orig_t = int(re.search(r"TriangleCount:\s*(\d+)", pim_text).group(1))
    orig_m = int(re.search(r"MaterialCount:\s*(\d+)", pim_text).group(1))
    orig_p = int(re.search(r"PieceCount:\s*(\d+)", pim_text).group(1))

    # 解析原玻璃 Piece
    _, _, glass_block = extract_top_level_block(pim_text, "Piece", glass_piece_idx)
    pos, nrm, tris = parse_piece_streams(glass_block)
    kept_tris = filter_single_sided_triangles(pos, nrm, tris, mode)
    uvs = compute_uvs(pos, mode)

    new_piece_idx = orig_p
    new_mat_idx = orig_m
    dirt_piece_block, new_pos = build_dirt_piece_block(
        new_piece_idx, new_mat_idx, pos, nrm, kept_tris, uvs, offset_m
    )

    # 1. 更新 Global 头部计数
    out = pim_text
    out = re.sub(r"(VertexCount:\s*)\d+", rf"\g<1>{orig_v + len(new_pos)}", out, count=1)
    out = re.sub(r"(TriangleCount:\s*)\d+", rf"\g<1>{orig_t + len(kept_tris)}", out, count=1)
    out = re.sub(r"(MaterialCount:\s*)\d+", rf"\g<1>{orig_m + 1}", out, count=1)
    out = re.sub(r"(PieceCount:\s*)\d+", rf"\g<1>{orig_p + 1}", out, count=1)

    # 2. 在最后一个 Material 块之后插入新 Material
    _, last_mat_end, _ = extract_top_level_block(out, "Material", orig_m - 1)
    new_mat_block = '\nMaterial {\n     Alias: "mat_westplay_dirt"\n     Effect: "eut2.dif.spec.over"\n}'
    out = out[:last_mat_end] + new_mat_block + out[last_mat_end:]

    # 3. 在最后一个 Piece 块之后插入新 Piece
    _, last_piece_end, _ = extract_top_level_block(out, "Piece", orig_p - 1)
    out = out[:last_piece_end] + "\n" + dirt_piece_block + out[last_piece_end:]

    # 4. 更新包含 glass_piece_idx 的 Part 的 PieceCount 与 Pieces 列表
    part_matches = list(re.finditer(r"^Part\s*\{", out, re.M))
    for pi in range(len(part_matches)):
        ps, pe, pb = extract_top_level_block(out, "Part", pi)
        pm = re.search(r"Pieces:\s*([^\n]+)", pb)
        if not pm:
            continue
        piece_ids = [int(x) for x in pm.group(1).split()]
        if glass_piece_idx in piece_ids:
            piece_ids.append(new_piece_idx)
            pb_new = re.sub(r"(PieceCount:\s*)\d+", rf"\g<1>{len(piece_ids)}", pb, count=1)
            pb_new = re.sub(
                r"Pieces:\s*[^\n]+",
                "Pieces: " + " ".join(str(x) for x in piece_ids),
                pb_new,
                count=1,
            )
            out = out[:ps] + pb_new + out[pe:]
            break

    # 5. 如果存在 Skin 块（骨骼蒙皮模型 win_open / anim），为新 Piece 的每个顶点复制骨骼权重
    if re.search(r"^Skin\s*\{", out, re.M):
        ss, se, sb = extract_top_level_block(out, "Skin", 0)
        item_count_m = re.search(r"ItemCount:\s*(\d+)", sb)
        tw_m = re.search(r"TotalWeightCount:\s*(\d+)", sb)
        tc_m = re.search(r"TotalCloneCount:\s*(\d+)", sb)
        orig_items = int(item_count_m.group(1))
        orig_tw = int(tw_m.group(1))
        orig_tc = int(tc_m.group(1))
        # 查找所有 Clones 指向 glass_piece_idx 的项，提取其 Weights 行
        item_pat = re.compile(
            r"(\d+)\s*\(\s*\([^)]+\)\s*(Weights:\s*(\d+)[^\n]*)\s*Clones:\s*(\d+)([^)]+)\)",
            re.S,
        )
        vert_to_weights = {}
        for im in item_pat.finditer(sb):
            w_line = im.group(2).strip()
            w_cnt = int(im.group(3))
            clone_nums = [int(x) for x in im.group(5).split()]
            for k in range(0, len(clone_nums) - 1, 2):
                if clone_nums[k] == glass_piece_idx:
                    vert_to_weights[clone_nums[k + 1]] = (w_line, w_cnt)

        if len(vert_to_weights) != len(new_pos):
            raise RuntimeError(
                f"Skin mapping incomplete: mapped {len(vert_to_weights)} / {len(new_pos)} verts"
            )

        extra_items: List[str] = []
        added_weights = 0
        next_id = orig_items
        for vi, (x, y, z) in enumerate(new_pos):
            w_line, w_cnt = vert_to_weights[vi]
            added_weights += w_cnt
            extra_items.append(
                f"          {next_id:<5d} ( ( {fmt_hex_float(x)}  {fmt_hex_float(y)}  {fmt_hex_float(z)} )\n"
                f"                    {w_line}\n"
                f"                    Clones: 1      {new_piece_idx}    {vi}\n"
                f"                )"
            )
            next_id += 1

        sb_new = re.sub(r"(ItemCount:\s*)\d+", rf"\g<1>{orig_items + len(extra_items)}", sb, count=1)
        sb_new = re.sub(r"(TotalWeightCount:\s*)\d+", rf"\g<1>{orig_tw + added_weights}", sb_new, count=1)
        sb_new = re.sub(r"(TotalCloneCount:\s*)\d+", rf"\g<1>{orig_tc + len(extra_items)}", sb_new, count=1)
        # 插入到 Skin 内部 Stream 闭合大括号之前（倒数第二个 '}'）
        last_brace = sb_new.rfind("}")
        stream_close = sb_new.rfind("}", 0, last_brace)
        sb_new = sb_new[:stream_close] + "\n".join(extra_items) + "\n     " + sb_new[stream_close:]
        out = out[:ss] + sb_new + out[se:]

    return out, len(kept_tris)


def update_pit_text(pit_text: str) -> str:
    """在原厂 .pit 的每一个 Look 中追加一个占位 mat_westplay_dirt 材质定义，并递增 MaterialCount。"""
    orig_m = int(re.search(r"MaterialCount:\s*(\d+)", pit_text).group(1))
    out = re.sub(r"(MaterialCount:\s*)\d+", rf"\g<1>{orig_m + 1}", pit_text, count=1)

    dirt_mat_block = """    Material {
        Alias: "mat_westplay_dirt"
        Effect: "eut2.dif.spec.over"
        Flags: 0
        AttributeCount: 4
        TextureCount: 1
        Attribute {
            Format: FLOAT
            Tag: "add_ambient"
            Value: ( 0.000000 )
        }
        Attribute {
            Format: FLOAT3
            Tag: "diffuse"
            Value: ( 0.850000  0.850000  0.850000 )
        }
        Attribute {
            Format: FLOAT
            Tag: "shininess"
            Value: ( 12.000000 )
        }
        Attribute {
            Format: FLOAT3
            Tag: "specular"
            Value: ( 0.040000  0.040000  0.040000 )
        }
        Texture {
            Tag: "texture[0]:texture_base"
            Value: "/vehicle/truck/upgrade/vnl2025_glass_dirt/windshield_dirt"
        }
    }
"""
    # 遍历每个 Look 块，从后往前插入以保持偏移有效
    look_starts = list(re.finditer(r"^Look\s*\{", out, re.M))
    for li in range(len(look_starts) - 1, -1, -1):
        ls, le, lb = extract_top_level_block(out, "Look", li)
        # 在 Look 块最后的 '}' 前插入
        lb_new = lb[:-1] + dirt_mat_block + "}"
        out = out[:ls] + lb_new + out[le:]

    return out


def prepare_one(rel_base: str, glass_piece_idx: int, mode: str, offset_m: float) -> int:
    src_pim = REF_PIX / f"{rel_base}.pim"
    src_pit = REF_PIX / f"{rel_base}.pit"
    src_pis = REF_PIX / f"{rel_base}.pis"

    work_pim = CONV_BASE / f"{rel_base}.pim"
    work_pit = CONV_BASE / f"{rel_base}.pit"
    work_pis = CONV_BASE / f"{rel_base}.pis"
    work_pim.parent.mkdir(parents=True, exist_ok=True)

    pim_new, kept_tris = update_pim_text(
        src_pim.read_text(encoding="utf-8", errors="ignore"),
        glass_piece_idx,
        mode,
        offset_m,
    )
    pit_new = update_pit_text(src_pit.read_text(encoding="utf-8", errors="ignore"))
    work_pim.write_text(pim_new, encoding="utf-8")
    work_pit.write_text(pit_new, encoding="utf-8")
    if src_pis.exists():
        shutil.copy2(src_pis, work_pis)
    return kept_tris


def main() -> int:
    # 仅清理 conversion_tools/base 与 cache 中由本项目生成的 vehicle/truck/volvo_vnl2025 目录
    for d in (CONV_BASE / "vehicle" / "truck" / "volvo_vnl2025", CONV_CACHE / "vehicle" / "truck" / "volvo_vnl2025", OUT_MODELS):
        if d.exists():
            shutil.rmtree(d)

    print("=== Step 1/3: Generating 6 Layered PIX Models ===")
    kept_map = {}
    for rel_base, g_idx, mode, offset_m, _ in TARGETS:
        kept_map[rel_base] = prepare_one(rel_base, g_idx, mode, offset_m)

    print("=== Step 2/3: Compiling via Official SCS Conversion Tools v2.21 (resconvert) ===")
    proc = subprocess.run(
        [str(RESCONVERT), "-update", "-root", "base"],
        cwd=str(RESCONVERT.parent),
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr)
        log_file = RESCONVERT.parent / "mass_convert.log"
        if log_file.exists():
            print("=== mass_convert.log ===")
            print(log_file.read_text(errors="ignore")[-2000:])
        raise RuntimeError("resconvert failed")

    print("=== Step 3/3: Patching PMDs to Preserve 100% Factory /automat/ Shaders ===")
    for rel_base, _, _, _, mat_v in TARGETS:
        compiled_pmg = CONV_CACHE / f"{rel_base}.pmg"
        compiled_pmd = CONV_CACHE / f"{rel_base}.pmd"
        orig_pmd = REF_ORIG / f"{rel_base}.pmd"

        if not compiled_pmg.exists() or not compiled_pmd.exists():
            raise FileNotFoundError(f"Missing compiled output for {rel_base}")

        out_pmg = OUT_MODELS / f"{rel_base}.pmg"
        out_pmd = OUT_MODELS / f"{rel_base}.pmd"
        out_pmg.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(compiled_pmg, out_pmg)

        info = pmd_patcher.patch_pmd_materials(compiled_pmd, orig_pmd, mat_v, out_pmd)
        print(
            f"[PASS] {rel_base:52s} | tris_dirt={kept_map[rel_base]:3d} | "
            f"looks={info['look_count']} vars={info['variant_count']} mats={info['mat_count']} | "
            f"pmg={out_pmg.stat().st_size:,}B pmd={out_pmd.stat().st_size:,}B"
        )

    print("\n=== ALL 6 MODELS COMPILED & PMD-VERIFIED ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
