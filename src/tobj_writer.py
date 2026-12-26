#!/usr/bin/env python3
"""
SCS Software (ATS / ETS2) 二进制 .tobj 文件生成器与校验器。

标准二进制 .tobj 文件结构（48 字节固定头部 + ASCII 虚拟路径，无末尾空字节）：
  0x00 (4B): Magic / Version = 01 0A B1 70 (uint32 LE: 0x70B10A01)
  0x04 (16B): Reserved zeros
  0x14 (4B): 01 00 00 00 (unknown5 = 1)
  0x18 (1B): texture_type   (0x02 = 2D, 0x05 = Cube)
  0x19 (1B): unknown6       (0x00)
  0x1A (1B): mag_filter     (0x02 = nearest, 0x03 = linear)
  0x1B (1B): min_filter     (0x02 = nearest, 0x03 = linear)
  0x1C (1B): mip_filter     (0x00 = nomips/default, 0x03 = trilinear)
  0x1D (1B): unknown7       (0x00)
  0x1E (1B): addr_u         (0x00 = repeat, 0x01 = clamp, 0x02 = clamp_to_edge)
  0x1F (1B): addr_v         (0x00 = repeat, 0x01 = clamp, 0x02 = clamp_to_edge)
  0x20 (1B): addr_w         (0x00 = repeat, 0x01 = clamp, 0x02 = clamp_to_edge)
  0x21 (1B): compress       (0x00 = default/compressed, 0x01 = nocompress)
  0x22 (1B): unknown8       (0x00)
  0x23 (1B): anisotropic    (0x00 = default, 0x01 = disable)
  0x24 (1B): unknown9       (0x00)
  0x25 (1B): unknown10      (0x01)
  0x26 (1B): tsnormal       (0x00 = false, 0x01 = true)
  0x27 (1B): color_space    (0x00 = sRGB, 0x01 = linear)
  0x28 (4B): uint32 LE 路径长度（不含末尾 '\0'）
  0x2C (4B): Reserved zeros
  0x30 (NB): ASCII 虚拟路径（必须以 '/' 开头，例如 /vehicle/truck/.../xxx.dds）
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Dict, Any

TOBJ_MAGIC = b"\x01\x0a\xb1\x70"
HEADER_SIZE = 48

# 常用预设：区分车身涂装贴图与 UI 图标的参数
TOBJ_PRESETS: Dict[str, Dict[str, int]] = {
    # 车身涂装：2D、线性/三线性 Mipmaps、repeat 寻址、允许压缩、启用各向异性过滤
    "paintjob": {
        "texture_type": 0x02,
        "mag_filter": 0x03,
        "min_filter": 0x03,
        "mip_filter": 0x03,
        "addr_u": 0x00,
        "addr_v": 0x00,
        "addr_w": 0x00,
        "compress": 0x00,
        "anisotropic": 0x00,
        "tsnormal": 0x00,
        "color_space": 0x00,
    },
    # UI 图标：2D、线性过滤、无 Mipmaps、clamp_to_edge、无各向异性过滤
    "ui": {
        "texture_type": 0x02,
        "mag_filter": 0x03,
        "min_filter": 0x03,
        "mip_filter": 0x00,
        "addr_u": 0x02,
        "addr_v": 0x02,
        "addr_w": 0x02,
        "compress": 0x01,
        "anisotropic": 0x01,
        "tsnormal": 0x00,
        "color_space": 0x00,
    },
}


def build_tobj_bytes(virtual_dds_path: str, preset: str = "paintjob") -> bytes:
    """
    构建合法的 SCS 二进制 .tobj 字节序列。

    :param virtual_dds_path: 游戏内虚拟路径，例如 '/vehicle/truck/upgrade/paintjob/vnl_dirt/vnl_dirt_30.dds'
    :param preset: 'paintjob'（车身贴图）或 'ui'（修理厂 UI 图标）
    """
    if preset not in TOBJ_PRESETS:
        raise ValueError(f"未知的 TOBJ 预设: {preset!r}，可选值: {list(TOBJ_PRESETS)}")

    normalized_path = virtual_dds_path.replace("\\", "/")
    if not normalized_path.startswith("/"):
        normalized_path = "/" + normalized_path

    try:
        path_bytes = normalized_path.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ValueError(f"SCS .tobj 虚拟路径必须为纯 ASCII 字符: {normalized_path!r}") from exc

    cfg = TOBJ_PRESETS[preset]

    header = bytearray(HEADER_SIZE)
    # 0x00..0x03: Magic
    header[0x00:0x04] = TOBJ_MAGIC
    # 0x04..0x13: Reserved zeros (default 0)
    # 0x14..0x17: unknown5 = 1 (uint32 LE)
    struct.pack_into("<I", header, 0x14, 1)
    # 0x18..0x27: 纹理参数字节
    header[0x18] = cfg["texture_type"]
    header[0x19] = 0x00
    header[0x1A] = cfg["mag_filter"]
    header[0x1B] = cfg["min_filter"]
    header[0x1C] = cfg["mip_filter"]
    header[0x1D] = 0x00
    header[0x1E] = cfg["addr_u"]
    header[0x1F] = cfg["addr_v"]
    header[0x20] = cfg["addr_w"]
    header[0x21] = cfg["compress"]
    header[0x22] = 0x00
    header[0x23] = cfg["anisotropic"]
    header[0x24] = 0x00
    header[0x25] = 0x01
    header[0x26] = cfg["tsnormal"]
    header[0x27] = cfg["color_space"]
    # 0x28..0x2B: uint32 小端序路径长度（不含 null terminator）
    struct.pack_into("<I", header, 0x28, len(path_bytes))
    # 0x2C..0x2F: Reserved zeros

    return bytes(header) + path_bytes


def write_tobj(output_path: str | Path, virtual_dds_path: str, preset: str = "paintjob") -> Path:
    """将二进制 .tobj 写入指定文件路径。"""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(build_tobj_bytes(virtual_dds_path, preset=preset))
    return out


def read_tobj(tobj_path: str | Path) -> Dict[str, Any]:
    """解析二进制 .tobj 文件，用于校验 Magic、路径长度与虚拟路径。"""
    data = Path(tobj_path).read_bytes()
    if len(data) < HEADER_SIZE:
        raise ValueError(f"{tobj_path}: 文件过短 ({len(data)} bytes < {HEADER_SIZE})")

    magic = data[0x00:0x04]
    if magic != TOBJ_MAGIC:
        raise ValueError(f"{tobj_path}: 非法 TOBJ 魔数 {magic.hex()}，期望 {TOBJ_MAGIC.hex()}")

    declared_len = struct.unpack_from("<I", data, 0x28)[0]
    raw_path = data[HEADER_SIZE:]
    # 兼容末尾可能存在的 null terminator 校验
    if len(raw_path) != declared_len:
        raise ValueError(
            f"{tobj_path}: 路径长度不匹配，头部声明={declared_len}，实际字节={len(raw_path)}"
        )

    decoded_path = raw_path.decode("ascii")
    return {
        "magic": magic.hex(),
        "path_length": declared_len,
        "path": decoded_path,
        "mip_filter": data[0x1C],
        "addr_u": data[0x1E],
        "addr_v": data[0x1F],
        "compress": data[0x21],
    }


if __name__ == "__main__":
    # 简单自测
    sample_path = "/vehicle/truck/upgrade/paintjob/vnl_dirt/vnl_dirt_30.dds"
    blob = build_tobj_bytes(sample_path, preset="paintjob")
    print(f"Paintjob TOBJ len={len(blob)} bytes, magic={blob[:4].hex()}, declared_len={struct.unpack_from('<I', blob, 0x28)[0]}")
    print(f"Embedded path: {blob[HEADER_SIZE:].decode('ascii')}")
