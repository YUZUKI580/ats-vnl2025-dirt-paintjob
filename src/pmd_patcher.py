#!/usr/bin/env python3
"""
SCS .pmd (Version 4) 二进制解析、材质表无损修补与校验器。

用途：
  使用官方 Conversion Tools (pim2pmg + pit2pmd) 编译追加了污渍网格层的模型后，
  将原厂既有材质槽 (0..N-1) 的路径 100% 还原为原厂 dlc_volvo_vnl2025.scs 里的
  /automat/xx/xxxxxxxx.mat（零风险保留原厂玻璃/除霜丝/仪表新版着色器），
  仅将新增的第 N 个材质槽指向自定义污渍材质路径（例如 /material/westplay_vnl2025_glass/...）。
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Dict, List, Tuple


def parse_pmd(path: Path) -> Dict:
    data = path.read_bytes()
    if len(data) < 64:
        raise ValueError(f"{path} too small ({len(data)} bytes)")
    hdr = struct.unpack("<16I", data[:64])
    (
        version,
        mat_count,
        look_count,
        piece_count,
        variant_count,
        part_count,
        attrib_count,
        attrib_val_size,
        mat_block_size,
        look_offset,
        variant_offset,
        part_attrib_offset,
        attrib_offset,
        attrib_val_offset,
        mat_offsets_offset,
        mat_block_offset,
    ) = hdr

    if version != 4:
        raise ValueError(f"{path}: unsupported PMD version {version} (expected 4)")

    total_slots = mat_count * look_count
    offs = struct.unpack(
        f"<{total_slots}I",
        data[mat_offsets_offset : mat_offsets_offset + 4 * total_slots],
    )
    materials: List[List[str]] = []
    for lk in range(look_count):
        row = []
        for m in range(mat_count):
            o = offs[lk * mat_count + m]
            end = data.index(0, o)
            row.append(data[o:end].decode("ascii"))
        materials.append(row)

    return {
        "version": version,
        "mat_count": mat_count,
        "look_count": look_count,
        "piece_count": piece_count,
        "variant_count": variant_count,
        "part_count": part_count,
        "attrib_count": attrib_count,
        "attrib_val_size": attrib_val_size,
        "mat_block_size": mat_block_size,
        "look_offset": look_offset,
        "variant_offset": variant_offset,
        "part_attrib_offset": part_attrib_offset,
        "attrib_offset": attrib_offset,
        "attrib_val_offset": attrib_val_offset,
        "mat_offsets_offset": mat_offsets_offset,
        "mat_block_offset": mat_block_offset,
        "materials": materials,
        "raw": data,
    }


def patch_pmd_materials(
    compiled_pmd: Path,
    original_pmd: Path,
    dirt_mat_virtual_path: str,
    out_pmd: Path,
) -> Dict:
    """
    将 compiled_pmd (mat_count = N+1) 中的:
      - 槽位 0..N-1 还原为 original_pmd (mat_count = N) 中对应 look 的原厂 /automat/... 路径
      - 新增槽位 N 替换为 dirt_mat_virtual_path
    并重新计算偏移表与 mat_block_size 写出到 out_pmd。
    """
    comp = parse_pmd(compiled_pmd)
    orig = parse_pmd(original_pmd)

    if comp["look_count"] != orig["look_count"]:
        raise ValueError(
            f"Look count mismatch for {compiled_pmd.name}: "
            f"compiled={comp['look_count']} vs original={orig['look_count']}"
        )
    if comp["variant_count"] != orig["variant_count"]:
        raise ValueError(
            f"Variant count mismatch for {compiled_pmd.name}: "
            f"compiled={comp['variant_count']} vs original={orig['variant_count']}"
        )
    if comp["mat_count"] != orig["mat_count"] + 1:
        raise ValueError(
            f"Material count mismatch for {compiled_pmd.name}: "
            f"compiled={comp['mat_count']} vs expected {orig['mat_count'] + 1}"
        )

    raw = comp["raw"]
    mat_offsets_offset = comp["mat_offsets_offset"]
    look_count = comp["look_count"]
    new_mat_count = comp["mat_count"]
    total_slots = look_count * new_mat_count

    # 头部至 mat_offsets_offset 之前的所有结构（Look/Variant/Part/Attrib 表）保持原样
    prefix = raw[:mat_offsets_offset]
    new_mat_block_offset = mat_offsets_offset + 4 * total_slots

    # 按 Look 顺序构建新的 null-terminated 字符串块与偏移数组
    new_offsets: List[int] = []
    str_chunks: List[bytes] = []
    cur_off = new_mat_block_offset

    for lk in range(look_count):
        orig_row = orig["materials"][lk]
        for m in range(orig["mat_count"]):
            b_str = orig_row[m].encode("ascii") + b"\x00"
            new_offsets.append(cur_off)
            str_chunks.append(b_str)
            cur_off += len(b_str)
        # 新增污渍材质槽
        b_dirt = dirt_mat_virtual_path.encode("ascii") + b"\x00"
        new_offsets.append(cur_off)
        str_chunks.append(b_dirt)
        cur_off += len(b_dirt)

    mat_block = b"".join(str_chunks)
    new_mat_block_size = len(mat_block)

    # 更新 64 字节头部的 mat_block_size (index 8) 与 mat_block_offset (index 15)
    hdr = list(struct.unpack("<16I", prefix[:64]))
    hdr[8] = new_mat_block_size
    hdr[15] = new_mat_block_offset
    new_hdr = struct.pack("<16I", *hdr)

    out_bytes = (
        new_hdr
        + prefix[64:]
        + struct.pack(f"<{total_slots}I", *new_offsets)
        + mat_block
    )
    out_pmd.parent.mkdir(parents=True, exist_ok=True)
    out_pmd.write_bytes(out_bytes)

    # 回读自校验
    verified = parse_pmd(out_pmd)
    for lk in range(look_count):
        assert verified["materials"][lk][:-1] == orig["materials"][lk], "Orig mat restore failed"
        assert verified["materials"][lk][-1] == dirt_mat_virtual_path, "Dirt mat slot failed"
    return verified


if __name__ == "__main__":
    print("pmd_patcher module OK")
