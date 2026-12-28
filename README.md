# ATS 2025 Volvo VNL Dirt & Frosty Winter Pack (Body Paintjobs + Instant 3D Glass & Telemetry Daemon)

《美国卡车模拟》（American Truck Simulator **1.62+**）**2025 Volvo VNL (`volvo.vnl2025`)** 双季节写实污渍与雪景残雪自动化工程，一次构建同时产出**两份完整独立版本**：
1. **原版（Standard Edition — 日常晴雨 / 兼容 Realistic Rain v5.2.1）**：照片级微砂砾颗粒、真实双雨刮极坐标同心刮丝、精细化后视镜上方斜房檐（挡雨檐）积灰与随窗升降侧窗 + 精细化 860 车身/侧裙三档涂装。
2. **冬季版（Frosty Winter Edition — 专为 Grimes Frosty Winter v6.2 调优）**：在原版精细颗粒与同心刮痕基础上，于左 A 柱折返边、左下三角窝及底部雨刮槽保留少量写实半融颗粒残雪与公路融雪盐霜膜，侧窗斜底胶条与斜房檐窝藏细微霜雪粒 + 860 冬季盐霜雪泥三档涂装。

![Standard vs Frosty Winter Comparison](assets/vnl2025_glass_edition_comparison.png)

## Key Highlights / 核心特性

- **Mod 管理器点开即生效（无需进修理厂，零存档污染）**：
  - 原位无损叠层 6 组模型（`f_window/basic`、`defrost`、`basic_int`、`defrost_int`、`cabin/win_open`、`interior/anim/anim`），由官方 `SCS Conversion Tools v2.21` 编译，`pmd_patcher.py` 100% 保留原厂 `/automat/...` 着色器与全部 7/5 Look、Variant 表。
- **精细化侧窗梯形房檐 & 860 车身门框房檐积灰**：
  - 侧窗严格对齐真实 3D 梯形边界（后视镜上方斜向门框挡雨檐 `y_top = max(0, 0.65 - 2.32*x)` 窝风积灰与悬垂滴水痕 + 前低后高斜底刮水胶条 `y_bot = 1.00 - 0.23*x` 积灰与摇窗纵向微刮丝），100% 绑定升降骨骼随摇窗同步移动。
  - 860 车身 UV 精细贴合车门上房檐、风挡上方车顶前檐、高顶导流凹槽折线与左右后视镜迎风壳，彻底消除硬切色块。
- **全自动里程演进 + 雨/雪刮水联动守护进程 (`dirt_daemon.py`)**：
  - 自动识别 `standard` / `winter` 目录，按真实里程推进 `clean → light_30 (~150 km) → medium_60 (~450 km) → heavy_100 (~900 km)`，持续开雨刮 ≥ 40 秒自动切换至 `rain_washed`（雨后水痕 / 风雪半融冰碴水痕态）。

## Dual-Edition Deliverables / 双版本构建产物

运行 `python src/build_combined_mod.py` 后在 `dist/` 与工坊目录输出两套独立产物（请按当前游玩季节**二选一启用**）：

| 版本 | 单文件即开即用包 (`.scs`) | 本地全自动文件夹型 Mod（配合 `dirt_daemon.py`） | Steam 创意工坊上传目录 |
| :--- | :--- | :--- | :--- |
| **原版（日常晴雨 / Realistic Rain）** | `dist/volvo_vnl2025_dirt_standard.scs` | `dist/volvo_vnl2025_dirt_mod/` | `workshop_upload/` |
| **冬季版（适配 Frosty Winter v6.2）** | `dist/volvo_vnl2025_dirt_winter.scs` | `dist/volvo_vnl2025_dirt_mod_winter/` | `workshop_upload_winter/` |

## Usage / 安装与自动演进用法

### 1. 静态单包即开即用
- 日常晴雨：复制 `dist/volvo_vnl2025_dirt_standard.scs` 到 `文档\American Truck Simulator\mod\` 并勾选启用；
- 冬季雪景（开启 `frosty_ats_v6_2` 时）：复制 `dist/volvo_vnl2025_dirt_winter.scs` 到 `mod\` 并勾选启用（停用原版包）。

### 2. 本地全自动演进模式（里程积灰 + 雨/雪刮水动态换图）
将 `dist/volvo_vnl2025_dirt_mod`（或冬季版 `dist/volvo_vnl2025_dirt_mod_winter`）复制到 `文档\American Truck Simulator\mod\` 并在 Mod 管理器勾选，安装 [RenCloud/scs-sdk-plugin](https://github.com/RenCloud/scs-sdk-plugin/releases) 的 `scs-telemetry.dll` 后运行：

```powershell
# 原版全自动守护
python src/dirt_daemon.py --mod-dir "$env:USERPROFILE\Documents\American Truck Simulator\mod\volvo_vnl2025_dirt_mod"

# 冬季版全自动守护（目录名含 winter 会自动切换冬季残雪贴图库）
python src/dirt_daemon.py --mod-dir "$env:USERPROFILE\Documents\American Truck Simulator\mod\volvo_vnl2025_dirt_mod_winter"

# 随时手动秒切任意状态调试 (0 | 30 | 60 | 100 | rain | snow)
python src/set_dirt_state.py snow --mod-dir "$env:USERPROFILE\Documents\American Truck Simulator\mod\volvo_vnl2025_dirt_mod_winter"
```

### 3. 一键完整重构建
```bash
python src/generate_dirt_textures.py --edition both --regen-masters
python src/generate_glass_dirt_textures.py --edition both
python src/build_combined_mod.py
```

## License

MIT License.
