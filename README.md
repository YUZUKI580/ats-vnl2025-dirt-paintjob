# ATS 2025 Volvo VNL Dirt & Frosty Winter Pack (v2.3.0 — Custom Paint Colors + Full-Truck Auto-Sync + 3D Glass)

《美国卡车模拟》（American Truck Simulator **1.62+**）**2025 Volvo VNL (`volvo.vnl2025`)** 双季节写实污渍与雪景残雪自动化工程，一次构建同时产出**两份完整独立版本**：
1. **原版（Standard Edition — 日常晴雨 / 兼容 Realistic Rain v5.2.1）**：照片级微砂砾颗粒、真实双雨刮极坐标同心刮丝、精细化后视镜上方斜房檐（挡雨檐）积灰与随窗升降侧窗 + **支持自由换色的精细化 860 全车污渍涂装**。
2. **冬季版（Frosty Winter Edition — 专为 Grimes Frosty Winter v6.2 调优）**：在原版精细颗粒与同心刮痕基础上，于左 A 柱折返边、左下三角窝及底部雨刮槽保留少量写实半融颗粒残雪与公路融雪盐霜膜 + **支持自由换色的 860 冬季盐霜雪泥全车涂装**。

![Standard vs Frosty Winter Comparison](assets/vnl2025_glass_edition_comparison.png)
![Custom Paint Color Support](assets/vnl2025_custom_colors_preview.png)

## Key Highlights / 核心特性 (v2.3.0)

- **解锁修理厂任意底漆自由换色 & 包体瘦身 `-70%`（`86 MB → ~25.5 MB`）**：
  - 采用 SCS 原厂 `airbrush + flipflake` 透明污渍叠层机制：干净区域 100% 透出玩家自选的金属/纯色清漆高光，泥灰与盐霜覆盖区自动压制金属闪粉呈现干泥哑光感；
  - 内置 **6 款沃尔沃原厂级预设色板**（冰川珍珠白、曜石午夜黑、沃尔沃深海金属蓝、宝石红、液态钛银、松林墨绿）并开放完整三色调色盘；
  - 由 4K 母图超采样输出原厂标准规格 DDS（`2048 / 1024 / 256` + Mipmaps），画质锐利且单包体积直降 **70%**！

- **Mod 管理器点开即生效（无需进修理厂，零存档污染）**：
  - 原位无损叠层 6 组模型（`f_window/basic`、`defrost`、`basic_int`、`defrost_int`、`cabin/win_open`、`interior/anim/anim`），由官方 `SCS Conversion Tools v2.21` 编译，`pmd_patcher.py` 100% 保留原厂 `/automat/...` 着色器与全部 7/5 Look、Variant 表。
- **全车内外一体自动演进（3D 玻璃 + 860 车身 + 侧裙 + 后导流保险杠同步变脏与冲刷）**：
  - 修理厂「喷漆/涂装」栏新增 **`VNL 860 Dirt / Winter - AUTO (Telemetry Dynamic Sync)`** 动态涂装（另有 `30% / 60% / 100%` 三档静态预设）；
  - 选定 `AUTO` 涂装后，双击运行 **`start_auto_dirt.bat`**，`dirt_daemon.py` 将根据真实行驶里程与雨/雪刮水事件，**同步切换 3D 玻璃与整车外观（车身 + 侧裙 + 后杠）** 的 5 种物理状态：`clean (0%) → light_30 (~150 km) → medium_60 (~450 km) → heavy_100 (~900 km) ↔ rain_washed`（雨后水痕 / 风雪半融冰碴态）。
- **无死角喷漆配件覆盖**：
  - 完整映射 `sideskirt.std_pnt_74 / 42 / dc`、`sideskirt.std_pla_74 / 42 / dc`、**`r_bumper.fl_pnt`（车尾 FlowBelow 喷漆导流后保险杠）** 与 **`cabdefl.std_74m`（侧导流板）**，彻底消除车尾“白板新漆”割裂感。
- **精细化侧窗梯形房檐 & 摇窗同步升降**：
  - 侧窗严格对齐真实 3D 梯形边界（后视镜上方斜向门框挡雨檐窝风积灰与悬垂滴水痕 + 前低后高斜底刮水胶条积灰与摇窗纵向微刮丝），100% 绑定车窗升降骨骼随摇窗同步移动。

## Dual-Edition Deliverables / 双版本构建产物

运行 `python src/build_combined_mod.py` 后在 `dist/` 与工坊目录输出两套独立产物（请按当前游玩季节**二选一启用**）：

| 版本 | 单文件即开即用包 (`.scs`) | 本地全车自动演进文件夹 Mod | Steam 创意工坊上传目录 |
| :--- | :--- | :--- | :--- |
| **原版（日常晴雨 / Realistic Rain）** | `dist/volvo_vnl2025_dirt_standard.scs` | `dist/volvo_vnl2025_dirt_mod/` | `workshop_upload/` |
| **冬季版（适配 Frosty Winter v6.2）** | `dist/volvo_vnl2025_dirt_winter.scs` | `dist/volvo_vnl2025_dirt_mod_winter/` | `workshop_upload_winter/` |

## Usage / 安装与一键启动用法

### 1. 静态单包即开即用
- 日常晴雨：复制 `dist/volvo_vnl2025_dirt_standard.scs` 到 `文档\American Truck Simulator\mod\` 并勾选启用；
- 冬季雪景（开启 `frosty_ats_v6_2` 时）：复制 `dist/volvo_vnl2025_dirt_winter.scs` 到 `mod\` 并勾选启用（停用原版包）。

### 2. 本地全车自动演进模式（双击 `.bat` 即可，免敲命令）
1. 将 `dist/volvo_vnl2025_dirt_mod`（或冬季版 `dist/volvo_vnl2025_dirt_mod_winter`）复制到 `文档\American Truck Simulator\mod\` 并在 Mod 管理器勾选（若希望车身也自动变脏，在修理厂涂装栏选一次 **`AUTO (Telemetry Dynamic Sync)`**）。
2. 安装 [RenCloud/scs-sdk-plugin](https://github.com/RenCloud/scs-sdk-plugin/releases) 的 `scs-telemetry.dll` 到游戏目录 `bin\win_x64\plugins\`。
3. **直接双击 `start_auto_dirt.bat`**：脚本会自动识别你安装的是原版还是冬季版并启动遥测守护进程！
4. **随时手动秒切档位调试**：直接双击 **`switch_dirt_state.bat`**，按数字 `0 / 1 / 2 / 3 / 4` 即可一键切换 `clean / 30% / 60% / 100% / 雨雪冲刷态`。

### 3. 一键完整重构建
```bash
python src/generate_dirt_textures.py --edition both
python src/generate_glass_dirt_textures.py --edition both
python src/build_combined_mod.py
```

## License

MIT License.
