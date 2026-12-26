# ATS 2025 Volvo VNL 860 Static Graded Dirt Paintjobs

《美国卡车模拟》（American Truck Simulator）**2025 Volvo VNL 860 (`volvo.vnl2025`)** 静态分级污渍涂装自动化构建工程。

支持一键合成 **30% / 60% / 100%** 三档污渍贴图、导出 **BC3/DXT5 DDS（含 Mipmaps）**、生成合法 SCS **二进制 `.tobj`**、校验 `.sii` ↔ `.tobj` 路径一致性，并打包为 `.scs` 或 Steam 创意工坊上传目录。

![Workshop Preview](workshop_assets/workshop_preview.jpg)

## Features / 功能特点

- **3 个静态分级档位**（无需里程积累，修理厂涂装栏直接切换）：
  - `30%` — Light Rain & Dust（轻度雨后水痕与浮灰）
  - `60%` — Medium Dry Dust & Mud（中度干灰与前轮眉泥点）
  - `100%` — Heavy Mud Road（重度泥路污渍）
- **贴合 2025 Volvo VNL 860 真实 UV 分布**：
  - 4096×4096 车身贴图：迎风鼻锥虫渍与纵向气流灰纹、前轮眉双层甩泥、门缝/后视镜/行李舱门垂直重力雨痕、卧铺后墙负压涡流积灰、车顶轻度浮灰。
  - 2048×2048 配套侧裙贴图：通过 `simple_paint_job_data` 与 `acc_list[]` 绑定喷漆侧裙，保持整车观感连贯。
- **物理 Alpha 光泽控制**：干净车漆保持高 Alpha（清漆高光），干灰覆盖区压低 Alpha（哑光磨砂感）。
- **零玻璃材质冲突**：不改动原车玻璃 shader，兼容各类雨滴与画质 Mod，适配 **ATS 1.62+**。
- **纯 Python 自动化工具链**：自带 SCS 二进制 `.tobj` 生成与校验器（`01 0A B1 70` 标准头部）。

## Directory Structure / 目录结构

```text
.
├── src/
│   ├── tobj_writer.py             # SCS 二进制 .tobj 生成与回读校验器
│   ├── generate_dirt_textures.py  # 贴图合成（RGB + Alpha 光泽）与 DDS 导出封装
│   ├── build_mod.py               # 生成 Mod 结构、ZIP_STORED 打包 .scs 并校验路径
│   └── build_workshop.py          # 生成 SCS Workshop Uploader 合规上传目录
├── assets/
│   ├── base_color.png             # 4096×4096 底色底图（缺失时自动生成纯白底）
│   ├── dirt_master.png            # 4096×4096 RGBA 透明底车身污渍主图
│   └── sideskirt_dirt_master.png  # 2048×2048 RGBA 透明底侧裙污渍主图
├── workshop_assets/
│   ├── workshop_preview.jpg       # 640×360 创意工坊预览图
│   └── description.txt            # 中英双语 BBCode 简介
├── requirements.txt
└── .gitignore
```

## Prerequisites / 环境依赖

1. **Python 3.10+**
   ```bash
   pip install -r requirements.txt
   ```
2. **BC3/DXT5 DDS 转换工具**（任选其一，推荐 `texconv.exe`）：
   - **DirectXTex `texconv.exe`（推荐）**：从 [DirectXTex Releases](https://github.com/microsoft/DirectXTex/releases) 下载，放到 `tools/texconv.exe` 或加入系统 `PATH`。
   - 或安装 `nvcompress`（NVIDIA Texture Tools）或 `ImageMagick`（`magick`）。

## Usage / 快速构建

1. **构建本地 `.scs` Mod 包**（输出至 `dist/volvo_vnl_dirt_static.scs`）：
   ```bash
   python src/build_mod.py
   ```
   将生成的 `dist/volvo_vnl_dirt_static.scs` 直接放入 `Documents/American Truck Simulator/mod/` 根目录即可。

2. **生成 Steam 创意工坊上传目录**（输出至 `workshop_upload/`）：
   ```bash
   python src/build_workshop.py
   ```
   打开 `SCS Workshop Uploader` 选择 `workshop_upload/`，预览图选择 `workshop_assets/workshop_preview.jpg`（640×360），直接上传即可。

3. **自定义手绘污渍图或更换车型**：
   - 将你的透明底手绘污渍稿保存为 `assets/dirt_master.png`（可选 `assets/sideskirt_dirt_master.png`、`assets/base_color.png`），重新运行 `python src/build_mod.py`。
   - 更换车型时修改 `src/build_mod.py` 顶部的 `TRUCK_CODE = "volvo.vnl2025"`。

## Disclaimer / 说明

- 本仓库不包含 ATS 原版游戏文件及第三方 UV 模板图（`assets/template_*.png` 已加入 `.gitignore`）。
- 如需手动对齐手绘稿，请前往 [SCS 官方论坛模板汇总帖](https://forum.scssoft.com/viewtopic.php?t=288778) 获取 Volvo VNL 2025 UV 模板。

## License

MIT License.
