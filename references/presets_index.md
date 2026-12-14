# 内置风格化 3D 预设库（Presets Library）

本技能内置 **70 套纯程序化、跨语言安全（Blender 4.x / 5.x）可执行预设**，包含：
- **50 套风格化 PBR 材质**（潮玩盲盒 / 黏土手作 / 卡通角色 / 高频场景道具 / 积木特效）
- **6 套电影与棚拍布光模板**（三点柔光、暖调室内、冷暖撞色、清晨窗光、喜剧聚光、定格顶侧光）
- **4 套短视频与展示机位模板**（9:16 竖屏主角、85mm 表情浅景深、35mm 喜剧全景、16:9 展示机位）
- **10 套卡通物理与喜剧动画曲线**（挤压拉伸、碰撞惯性回弹、预备蓄力、果冻余震、呼吸循环、小碎步、受惊弹起、喜剧顿帧、委屈歪头、碰撞震屏）

全部预设均以纯 Python / 程序化节点生成，**无外部贴图依赖、支持中英文 Blender 界面、支持 Blender 4.x 传统 `fcurves` 与 Blender 5.x 分层 `Action`**。

### 为什么制作时必须优先用预设起手（再按原片微调）
1. **防廉价感**：避免从零猜测 `Roughness` / SSS / 清漆 / 凹凸参数导致全员发灰、发塑料，一步拿到潮玩、黏土、皮肤、泪膜、玻璃、烤漆等物理底子。
2. **省 token、少返工**：一行调用替代几十行容易漏连的 Shader、灯光和阻尼曲线代码，显著减少反复 `look` 返工轮次。
3. **防底层 API 翻车**：内部统一屏蔽中英文 Blender 节点名差异、sRGB→Linear 色域错误以及 Blender 5.x 移除旧版 `action.fcurves` 导致的报错，让模型把算力集中在镜头与表演微调上。

---

## 快速查询（CLI）

```powershell
python "<SKILL_DIR>/scripts/presets_cli.py"
python "<SKILL_DIR>/scripts/presets_cli.py" --kind materials
python "<SKILL_DIR>/scripts/presets_cli.py" --id vinyl_matte_toy
```

## 在 `execute_blender_code` 中一键调用

```python
import sys
sys.path.insert(0, r"<SKILL_DIR>")
from presets import apply_material, apply_lighting, apply_camera, apply_motion

# 1) 套用风格化程序化材质（支持自定义十六进制固有色）
apply_material("Hero_Body", "vinyl_matte_toy", color="#F28B66")
apply_material("Hero_Eye_L", "glossy_cartoon_eye")
apply_material("Tear_Meniscus", "wet_tear_film")

# 2) 套用场景布光与机位
apply_lighting("fridge_cool_warm_contrast", target=(0.0, 0.0, 0.9), scale=1.0)
apply_camera("shorts_vertical_hero", target=(0.0, 0.0, 0.95))

# 3) 叠加卡通物理/表演动画曲线（基于当前帧姿态做相对叠加）
apply_motion("Fridge_Door", "inertia_rebound", start_frame=25, duration_frames=18, intensity=0.32, axis="Z")
apply_motion("Hero_Root", "squash_and_stretch", start_frame=60, duration_frames=16, intensity=0.22)
apply_motion("Cam_shorts_vertical_hero", "impact_camera_shake", start_frame=25, duration_frames=12, intensity=0.06)
```

---

## 预设速查索引

### 1. 风格化 PBR 材质（50 套）

| 分组 | 预设 ID（中英文） |
| :--- | :--- |
| **潮玩 / 盲盒 (10)** | `vinyl_matte_toy` 哑光软胶潮玩 · `vinyl_satin_pastel` 柔雾马卡龙软胶 · `flocked_plush_velvet` 植绒毛绒公仔 · `jelly_gummy_resin` 半透果冻树脂 · `frosted_acrylic_toy` 磨砂半透亚克力 · `pearlescent_candy_coat` 珠光糖果涂装 · `ceramic_glaze_toy` 釉面陶瓷潮玩 · `electroplated_chrome_toy` 电镀潮玩金属 · `brushed_champagne_gold` 拉丝香槟金潮玩 · `soft_silicone_squishy` 液态硅胶捏捏乐 |
| **黏土 / 手作定格 (10)** | `hand_sculpted_clay` 手捏超轻黏土 · `terracotta_pottery` 素烧红陶土 · `felt_wool_craft` 羊毛毡手作 · `painted_wood_toy` 哑光木雕玩具 · `raw_birch_wood` 原木白桦积木 · `matte_plaster_maquette` 素模石膏白模 · `craft_cardboard_paper` 牛皮纸手工卡纸 · `pastel_origami_paper` 折纸彩卡纸 · `cork_board_craft` 软木塞手作 · `wax_candle_sculpture` 蜡质微透雕塑 |
| **卡通角色与服饰 (10)** | `pixar_soft_skin` 卡通柔光皮肤 · `warm_tan_skin` 暖棕卡通皮肤 · `glossy_cartoon_eye` 高光果冻眼珠 · `wet_tear_film` 水润泪光眼膜 · `soft_knit_fabric` 针织毛衣布料 · `cotton_hoodie_cloth` 卫衣纯棉布料 · `denim_stylized_cloth` 卡通牛仔布 · `stylized_soft_hair` 卡通丝柔发丝 · `patent_leather_shoe` 亮面漆皮鞋 · `soft_rubber_sole` 哑光橡胶鞋底 |
| **高频场景与道具 (10)** | `enamel_appliance_metal` 烤漆家电金属 · `brushed_stainless_steel` 拉丝不锈钢五金 · `clear_beverage_glass` 透明饮料玻璃瓶 · `amber_soda_glass` 琥珀汽水玻璃瓶 · `warm_wood_floor` 暖色调木地板 · `soft_pastel_wall` 马卡龙哑光墙漆 · `glazed_kitchen_tile` 亮面厨房瓷砖 · `terrazzo_countertop` 水磨石台面 · `matte_food_packaging` 食品哑光纸盒 · `fresh_fruit_peel` 卡通果皮表皮 |
| **积木 / 奇幻与特效 (10)** | `abs_glossy_brick` 高光 ABS 积木塑料 · `matte_modular_block` 哑光低多边形积木 · `toon_cel_gradient` 三渲二柔光色块 · `holographic_foil` 全息镭射炫彩 · `crystal_ice_cube` 通透冰块晶体 · `golden_coin_prop` 卡通金币道具 · `copper_steampunk_metal` 复古红铜金属 · `obsidian_glossy_stone` 黑曜石光面石 · `emissive_neon_accent` 霓虹薄荷发光 · `emissive_warm_lamp` 暖黄台灯灯罩 |

### 2. 布光模板（6 套）

- `blindbox_studio_softbox`：盲盒三点柔光棚拍（万能安全棚拍光）
- `pixar_warm_kitchen`：皮克斯暖调室内光（暖主光 + 冷天光补光）
- `fridge_cool_warm_contrast`：冷暖撞色内透光（冷蓝内透 + 暖环境反差）
- `morning_window_pastel`：清晨治愈窗光（斜射暖日光 + 奶油补光）
- `dramatic_comedy_spot`：喜剧悬疑单束聚光（暗调环境 + 戏剧顶聚光）
- `clay_stopmotion_topsoft`：黏土定格顶侧柔光（突出手作凹凸与落地阴影）

### 3. 机位模板（4 套）

- `shorts_vertical_hero`：9:16 竖屏主角中景（50mm，f/4.0）
- `emotion_closeup_dof`：情绪表情特写浅景深（85mm，f/2.0）
- `comedy_locked_wide`：喜剧定格锁定全景（35mm，f/5.6）
- `turntable_showcase`：16:9 角色质感展示机位（65mm，f/4.0）

### 4. 卡通物理与喜剧动画曲线（10 套）

- `squash_and_stretch`：挤压拉伸弹性（体积守恒）
- `inertia_rebound`：碰撞/关门惯性回弹（支持 `axis="X"|"Y"|"Z"`）
- `anticipation_pop`：预备蓄力弹起（下蹲蓄力 → 爆发弹跳 → 缓冲落地）
- `jelly_wobble`：果冻余震摇晃（多周期阻尼衰减）
- `idle_breath_loop`：呼吸起伏循环（静帧角色保活）
- `chibi_walk_bounce`：Q版小碎步弹跳（双频上下弹跳 + 左右摇摆）
- `startle_hop`：受惊原地弹起（瞬跳 + 滞空 + 缓冲）
- `comedic_hold`：喜剧定格顿帧（CONSTANT 阶跃锁帧）
- `head_tilt_sympathy`：委屈/疑惑歪头抬头（缓慢起势 + 情感停顿）
- `impact_camera_shake`：碰撞镜头微震（高频衰减抖动）

> **注意**：预设只提供工程起点；复刻时仍须以参考视频的实际色调、粗糙度、光位、焦段和动作幅度为准进行微调与量化复核。
