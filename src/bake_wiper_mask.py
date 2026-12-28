#!/usr/bin/env python3
"""
从 Blender 3.6 参考工程 (build/vnl2025_glass_ref.blend) 中采样 2025 Volvo VNL
双雨刮并联动画 (wiper_anim_action 1..15 帧) 的真实 3D 刮片扫掠包络，
并投影到与风挡外饰/内饰共享的规范 UV 空间，生成:
  - assets/vnl2025_wiper_mask.png (2048x1024 灰度图: 255=未刮盲区, 0=雨刮扫掠区)
  - assets/vnl2025_wiper_preview.png (可视化预览图，叠加风挡轮廓与扫掠弧线)

运行方式（由 Python 3.12 自动调用便携版 Blender 3.6）:
  python src/bake_wiper_mask.py
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
BLENDER_EXE = ROOT / "tools" / "blender-3.6" / "blender.exe"
REF_BLEND = ROOT / "build" / "vnl2025_glass_ref.blend"
TEMP_JSON = ROOT / "build" / "_temp" / "wiper_sweep_uv.json"
MASK_OUT = ROOT / "assets" / "vnl2025_wiper_mask.png"
PREVIEW_OUT = ROOT / "assets" / "vnl2025_wiper_preview.png"

# 与 build_glass_models.py 严格共享的风挡规范 UV 映射范围（f_window 局部坐标）
# u = (x - UV_X_MIN) / (UV_X_MAX - UV_X_MIN)
# v = (z - UV_Z_MIN) / (UV_Z_MAX - UV_Z_MIN)  (图像 y=0 为顶部 -> y = (1 - v) * H)
UV_X_MIN, UV_X_MAX = -0.940, 0.940
UV_Z_MIN, UV_Z_MAX = -0.345, 0.390

MASK_W, MASK_H = 2048, 1024

BLENDER_SAMPLE_SCRIPT = r'''
import json
import sys
from pathlib import Path
import bpy
from mathutils import Vector

out_json = Path(sys.argv[-1])
out_json.parent.mkdir(parents=True, exist_ok=True)

bpy.ops.wm.open_mainfile(filepath=r"H:\WestPlay\build\vnl2025_glass_ref.blend")

# 1. 找到 s74h 驾驶室下的 f_window 挂点偏移（将驾驶室空间转换到 f_window 局部空间）
f_win_loc = None
for obj in bpy.data.objects:
    if obj.name == "f_window" and obj.parent and obj.parent.name == "s74h":
        f_win_loc = obj.matrix_world.translation.copy()
        break
if f_win_loc is None:
    f_win_loc = Vector((0.0, 2.703, 2.357))

print("f_window world offset:", tuple(f_win_loc))

# 2. 采样风挡外饰 (basic) 网格多边形顶点（用于验证风挡轮廓）
basic_root = bpy.data.objects["basic"]
basic_mesh_obj = [c for c in basic_root.children_recursive if c.type == "MESH"][0]
glass_polys = []
for poly in basic_mesh_obj.data.polygons:
    pts = []
    for vi in poly.vertices:
        v = basic_mesh_obj.matrix_world @ basic_mesh_obj.data.vertices[vi].co
        pts.append([round(v.x, 5), round(v.z, 5)])
    glass_polys.append(pts)

# 3. 绑定雨刮动画并沿 1.0..8.5 帧（完整半周期扫掠）高密度采样两根刮片末端 (wiper_l_tip / wiper_r_tip)
wiper_root = bpy.data.objects["wiper"]
wiper_arm = [c for c in wiper_root.children_recursive if c.type == "ARMATURE"][0]
wiper_mesh = [c for c in wiper_root.children_recursive if c.type == "MESH"][0]
act = bpy.data.actions["wiper_anim_action"]
if not wiper_arm.animation_data:
    wiper_arm.animation_data_create()
wiper_arm.animation_data.action = act

vg_l = wiper_mesh.vertex_groups["wiper_l_tip"].index
vg_r = wiper_mesh.vertex_groups["wiper_r_tip"].index

l_verts = [v.index for v in wiper_mesh.data.vertices if any(g.group == vg_l and g.weight > 0.5 for g in v.groups)]
r_verts = [v.index for v in wiper_mesh.data.vertices if any(g.group == vg_r and g.weight > 0.5 for g in v.groups)]
print(f"Blade verts: L={len(l_verts)}, R={len(r_verts)}")

depsgraph = bpy.context.evaluated_depsgraph_get()

def sample_blade_segment(eval_mesh, world_mat, vert_indices):
    """取刮片顶点在 f_window 局部 (x, z) 平面上的两个最远端点（刮片两头）。"""
    pts = []
    for vi in vert_indices:
        p = (world_mat @ eval_mesh.vertices[vi].co) - f_win_loc
        pts.append((p.x, p.z))
    # 用主方向投影找刮片两端点
    xs = [p[0] for p in pts]
    zs = [p[1] for p in pts]
    cx = sum(xs) / len(xs)
    cz = sum(zs) / len(zs)
    # 协方差主轴
    sxx = sum((x - cx) ** 2 for x in xs)
    szz = sum((z - cz) ** 2 for z in zs)
    sxz = sum((x - cx) * (z - cz) for x, z in pts)
    import math
    ang = 0.5 * math.atan2(2.0 * sxz, sxx - szz)
    dx, dz = math.cos(ang), math.sin(ang)
    projs = [((x - cx) * dx + (z - cz) * dz, x, z) for x, z in pts]
    p_min = min(projs, key=lambda t: t[0])
    p_max = max(projs, key=lambda t: t[0])
    return [[round(p_min[1], 5), round(p_min[2], 5)], [round(p_max[1], 5), round(p_max[2], 5)]]

l_segments = []
r_segments = []
steps = 150
for i in range(steps + 1):
    frame = 1.0 + (7.5 * i / steps)  # 1.0 -> 8.5 覆盖全扫掠行程
    int_f = int(frame)
    sub_f = frame - int_f
    bpy.context.scene.frame_set(int_f, subframe=sub_f)
    bpy.context.view_layer.update()
    eval_obj = wiper_mesh.evaluated_get(depsgraph)
    eval_mesh = eval_obj.to_mesh()
    wmat = eval_obj.matrix_world
    l_segments.append(sample_blade_segment(eval_mesh, wmat, l_verts))
    r_segments.append(sample_blade_segment(eval_mesh, wmat, r_verts))
    eval_obj.to_mesh_clear()

data = {
    "f_window_offset": [round(f_win_loc.x, 5), round(f_win_loc.y, 5), round(f_win_loc.z, 5)],
    "glass_polys": glass_polys,
    "l_segments": l_segments,
    "r_segments": r_segments,
}
out_json.write_text(json.dumps(data), encoding="utf-8")
print("WROTE:", out_json)
'''


def xz_to_px(x: float, z: float) -> tuple[float, float]:
    u = (x - UV_X_MIN) / (UV_X_MAX - UV_X_MIN)
    v = (z - UV_Z_MIN) / (UV_Z_MAX - UV_Z_MIN)
    return (u * MASK_W, (1.0 - v) * MASK_H)


def rasterize_mask(data: dict) -> None:
    # 1. 绘制雨刮扫掠区（255=被雨刮扫过，0=未扫盲区）
    wiped = Image.new("L", (MASK_W, MASK_H), 0)
    draw_w = ImageDraw.Draw(wiped)

    for segs in (data["l_segments"], data["r_segments"]):
        # 相邻两帧刮片构成一个四边形扫掠带，完全无锯齿空隙
        for i in range(len(segs) - 1):
            a0, a1 = segs[i]
            b0, b1 = segs[i + 1]
            # 对齐端点顺序防交叉
            if (a0[0] - b0[0]) ** 2 + (a0[1] - b0[1]) ** 2 > (a0[0] - b1[0]) ** 2 + (a0[1] - b1[1]) ** 2:
                b0, b1 = b1, b0
            quad = [xz_to_px(*a0), xz_to_px(*a1), xz_to_px(*b1), xz_to_px(*b0)]
            draw_w.polygon(quad, fill=255)

    # 轻微羽化刮水边缘（模拟真实雨刮胶条推灰过渡带）
    wiped_soft = wiped.filter(ImageFilter.GaussianBlur(radius=9))
    wiped_arr = np.asarray(wiped_soft, dtype=np.float32) / 255.0

    # 反转：255 = 未刮盲区（污渍区），0 = 雨刮扫掠洁净区
    unwiped_arr = np.clip(1.0 - wiped_arr, 0.0, 1.0)
    mask_img = Image.fromarray((unwiped_arr * 255.0).astype(np.uint8), mode="L")
    MASK_OUT.parent.mkdir(parents=True, exist_ok=True)
    mask_img.save(MASK_OUT)

    # 2. 生成带风挡网格轮廓的可视化预览图（方便人工核对盲区形状）
    prev = Image.new("RGB", (MASK_W, MASK_H), (18, 22, 28))
    prev_arr = np.asarray(prev, dtype=np.float32)
    # 盲区标暖沙色，扫掠区标深蓝灰
    dirt_col = np.array([196.0, 166.0, 122.0], dtype=np.float32)
    clean_col = np.array([32.0, 58.0, 82.0], dtype=np.float32)
    vis = clean_col * (1.0 - unwiped_arr[..., None]) + dirt_col * unwiped_arr[..., None]
    prev = Image.fromarray(np.clip(vis, 0, 255).astype(np.uint8), mode="RGB")
    draw_p = ImageDraw.Draw(prev)
    for poly in data["glass_polys"]:
        pts = [xz_to_px(x, z) for x, z in poly]
        draw_p.polygon(pts, outline=(95, 220, 150))
    # 标出起止刮片位置
    for segs, col in ((data["l_segments"], (255, 90, 90)), (data["r_segments"], (255, 210, 70))):
        for idx in (0, len(segs) // 2, len(segs) - 1):
            p0, p1 = xz_to_px(*segs[idx][0]), xz_to_px(*segs[idx][1])
            draw_p.line([p0, p1], fill=col, width=4)
    prev.save(PREVIEW_OUT)

    unwiped_ratio = float((unwiped_arr > 0.5).mean() * 100.0)
    print(f"[OK] Saved wiper mask:    {MASK_OUT} ({MASK_W}x{MASK_H}, unwiped={unwiped_ratio:.1f}%)")
    print(f"[OK] Saved wiper preview: {PREVIEW_OUT}")


def main() -> int:
    TEMP_JSON.parent.mkdir(parents=True, exist_ok=True)
    tmp_script = TEMP_JSON.parent / "_blender_sample_wipers.py"
    tmp_script.write_text(BLENDER_SAMPLE_SCRIPT, encoding="utf-8")

    cmd = [
        str(BLENDER_EXE),
        "--background",
        "--python",
        str(tmp_script),
        "--",
        str(TEMP_JSON),
    ]
    print("[RUN] Sampling 3D tandem wipers in Blender 3.6 ...")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not TEMP_JSON.exists():
        print(proc.stdout)
        print(proc.stderr)
        return 1

    data = json.loads(TEMP_JSON.read_text(encoding="utf-8"))
    rasterize_mask(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
