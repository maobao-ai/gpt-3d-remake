# gpt-3d-remake

**简体中文** | [English](README_en.md)

> 𝕏 **Follow [@maobao_ai](https://x.com/maobao_ai) on X** for more controllable AI visual skills（关注 X 获取更多可控 AI 视觉开源 Skill）

> **参考视频 → 音画节拍拆解 → 角色 IP 替换与质感统一 → Blender MCP 1:1 场景/动作复刻 → 几何与成片量化验收**  
> Agent Skill for 1:1 3D video remake & character swap via Blender MCP — supports **Antigravity (Nano Banana)** & **Codex / ChatGPT**.
>
> **推荐主模型**：推荐使用 **`gpt-6.3-astra` 及以上 / `gemini-neon` 及以上**模型运行本 Skill，以获得最佳的空间理解、Blender 建模/绑定精度、防穿模控制与多轮质检稳定性。

![gpt-3d-remake 工作流效果预览](assets/showcase_poster.png)

---

## 核心特性

* **适用范围前置门禁（仅限风格化非写实 3D 视频）**：抽帧阶段自动识别参考视频类型——**仅支持风格化非写实 3D 动画**（卡通、潮玩、盲盒、低多边形、黏土、几何等）；检测到**非 3D 视频**（实拍、2D 动画、MG、录屏等）或**写实视频**（写实 3D CG、写实风格 AI 视频）时**直接拒绝并终止**，避免无效执行。
* **全流程 1:1 3D 视频复刻（支持换角与无角色镜头）**：从参考视频自动拆解分辨率、帧率、切镜点与音轨节拍，通过 Blender MCP 逐步重建镜头、灯光、场景、材质、角色绑定与动画；无角色或仅含背景群演时自动跳过换角环节。
* **双平台生图与质感统一（Antigravity + Codex/ChatGPT）**：
  * **Antigravity 内置生图模式**：直接调用 Antigravity 内置 `image-generator`（Nano Banana），同时支持纯文生图（`generate`）与基于用户角色图 + 原片代表帧的 3D 质感转换/补视角（`edit`），单批并发上限 3 路。
  * **Codex / ChatGPT 模型名单模式**：支持显式白名单模型（`gpt-image-2.6-flare` / `gpt-image-2.6-sunburst`）。
  * **提示词强制存档与手动回退**：每次生图或改图前先将完整中英提示词按版本存档至 `prompts/`；若当前环境无可用生图能力，则自动暂停并交付全部提示词，待手动补图后无缝恢复。
* **阶段确认与断点续做**：通过 `video_remake_mapping.yaml` 持久化项目状态，在角色分配、缺图补齐与**最终角色定稿确认**节点暂停核对，支持局部修订与中断恢复。
* **内置 70 套程序化风格化 3D 预设库（直击“最容易翻车、最费 token、最容易出廉价感”三大痛点）**：
  * **50 套风格化 PBR 材质**（潮玩盲盒、黏土手作、卡通角色与服饰、高频场景道具、积木与奇幻特效），100% Blender 原生程序化节点构建，零外部贴图依赖，一行代码消除“廉价塑料感”并大幅减少反复调材质的 token 消耗；
  * **6 套电影与棚拍布光模板 + 4 套短视频/展示机位模板**（9:16 竖屏、85mm 表情浅景深、35mm 喜剧全景、16:9 展示），一步建立不发脏、不过曝的电影光影基准；
  * **10 套卡通物理与喜剧动画曲线**（挤压拉伸、碰撞惯性回弹、预备弹起、果冻余震、呼吸循环、Q版小碎步、受惊弹起、喜剧顿帧、委屈歪头、碰撞震屏），原生兼容 Blender 4.x 与 5.x 分层 Action API，彻底规避 AI 裸写 `action.fcurves` 翻车。
* **自动化数值质检**：
  * `scripts/extract_av_and_beats.py`：自动检测有声/静音轨道、峰值帧与切镜点采样，生成接触表与分析报告。
  * `scripts/split_swap_sheet.py`：自动等分裁剪「左原右新」单角色对比图。
  * `scripts/archive_prompt.py`：提示词 UTF-8 版本化存档与校验。
  * `scripts/inspect_geometry.py`：后台调用 Blender 进行亚帧 BVHTree 表面求交、最近间距上界与相机投影采样，定位穿模与脱离。
  * `scripts/check_events.py`：基于 `baseline.lock` 冻结原片基线，校验动作归属、交互时序与表情/附着物动态细节。
  * `scripts/verify_delivery.py`：解码最终成片校验分辨率、帧数、黑场/停顿与音画同步漂移。
* **中文本地化 Blender 安全规范**：内置 Blender 4.x / 5.x 跨语言节点查询（按 `node.type` 而非硬编码英文节点名）、VSE 音轨对齐与渲染引擎回退模板。

---

## 内置风格化 3D 预设库一览

![内置 50 套风格化 PBR 材质与工程预设一览](assets/presets_showcase.png)

除复刻流程自动调用外，也可通过命令行或 Blender Python 直接检索与套用全部 70 套预设（详见 [references/presets_index.md](references/presets_index.md)）：

```powershell
# 浏览全部内置预设
python scripts/presets_cli.py
python scripts/presets_cli.py --kind materials
```

```python
import sys
sys.path.insert(0, r"<SKILL_DIR>")
from presets import apply_material, apply_lighting, apply_camera, apply_motion

apply_material("Hero_Body", "vinyl_matte_toy", color="#F28B66")
apply_lighting("fridge_cool_warm_contrast", target=(0, 0, 0.9))
apply_camera("shorts_vertical_hero", target=(0, 0, 0.95))
apply_motion("Fridge_Door", "inertia_rebound", start_frame=25, duration_frames=18, axis="Z")
```

---

## 环境要求

1. **推荐主模型**：推荐使用 **`gpt-6.3-astra` 及以上 / `gemini-neon` 及以上**。
2. **Agent 运行环境**（二选一即可）：
   * [Google Antigravity](https://antigravity.google/)（内置 `image-generator` / Nano Banana 生图与改图能力）
   * OpenAI Codex / ChatGPT（搭配支持 `gpt-image-2.6` 的生图工具，或使用手动补图回退模式）
3. **Blender 4.x / 5.x + Blender MCP**：
   * 本机安装 Blender，并配置可用的 Blender MCP 服务（提供 `get_addon_status`、`get_scene_info`、`execute_blender_code`、`look` 等工具）。
   * 如需运行亚帧几何检测（`inspect_geometry.py`），确保命令行可直接调用 `blender`。
4. **FFmpeg & ffprobe**：需安装并加入系统 `PATH`。
5. **Python 3.10+** 及成片校验依赖：
   ```bash
   pip install -r requirements.txt
   ```
   *(前处理、裁图、存档与事件校验脚本均为零第三方依赖；成片音画偏移检测 `verify_delivery.py` 需要 `numpy`、`scipy`)*

---

## 安装方式

### 方式 1：全局安装（推荐，Antigravity 与 Codex 共用）

**Windows (PowerShell):**
```powershell
git clone https://github.com/maobao-ai/gpt-3d-remake.git "$env:USERPROFILE\.agents\skills\gpt-3d-remake"
pip install -r "$env:USERPROFILE\.agents\skills\gpt-3d-remake\requirements.txt"
```

**macOS / Linux:**
```bash
git clone https://github.com/maobao-ai/gpt-3d-remake.git ~/.agents/skills/gpt-3d-remake
pip install -r ~/.agents/skills/gpt-3d-remake/requirements.txt
```

### 方式 2：单项目工作区安装

```bash
git clone https://github.com/maobao-ai/gpt-3d-remake.git .agents/skills/gpt-3d-remake
pip install -r .agents/skills/gpt-3d-remake/requirements.txt
```

---

## 使用方法

启动 Blender 并连接 Blender MCP 后，在 **Antigravity** 或 **Codex** 中发送参考视频（可选附带新角色图或「左原右新」对比图）：

```text
用 gpt-3d-remake 帮我 1:1 复刻这个 3D 视频
```

或带角色替换：

```text
用 gpt-3d-remake 复刻这个 3D 视频，把主角换成我发的这张角色图，保持原片场景、镜头和音频节奏
```

Agent 会按阶段推进：
1. **原片拆解**：在工作区自动创建独立时间戳目录 `YYYYMMDD_HHMMSS/`，提取无损音轨、节拍峰值帧、切镜帧与接触表；
2. **角色分配与定稿**：识别需单独处理的角色（背景群演按原片复刻），完成角色图复用、质感 `edit` 转换或自动生成并存档全部提示词，展示整套最终造型并等待确认；
3. **场景与镜头还原**：通过 Blender MCP 重建相机、灯光、环境与道具，保存 `01_scene_base.blend` 并渲染对照；
4. **建模、绑定与动画**：完成角色建模/绑定（`02_chars_rigged.blend`）与音画同步关键帧（`03_final_animated.blend`），必要时执行亚帧几何检测排查穿模；
5. **渲染与量化验收**：输出成片并通过 `check_events.py` 与 `verify_delivery.py` 验证声画同步与细节还原。

---

## 目录结构

```text
gpt-3d-remake/
├── SKILL.md                          # Skill 主入口（渐进式披露）
├── agents/openai.yaml                # Agent 元数据配置
├── presets/
│   ├── catalog.json                  # 70 套风格化预设数据清单（50 材质 + 6 布光 + 4 机位 + 10 动画曲线）
│   └── blender_presets.py            # 跨语言 Blender 4.x / 5.x 程序化预设调用库
├── references/
│   ├── video-analysis.md             # 原片拆解与时序基线规范
│   ├── production.md                 # 角色分配、生图模式、建模与控制规范
│   ├── quality-review.md             # 局部重点检查、动作归属与验收规范
│   ├── blender_mcp_safety.md         # 跨语言 Blender MCP / bpy 安全速查
│   ├── presets_index.md              # 内置风格化预设库速查手册
│   └── mapping_schema.yaml           # 项目映射与断点续做数据结构
├── scripts/
│   ├── presets_cli.py                # 零依赖内置预设库浏览与查询 CLI
│   ├── extract_av_and_beats.py       # 音视频探测、峰值/切镜抽帧与接触表
│   ├── split_swap_sheet.py           # 「左原右新」对比图自动裁剪
│   ├── archive_prompt.py             # 生图提示词版本化存档
│   ├── inspect_geometry.py           # 后台 Blender 亚帧表面求交与间距采样
│   ├── check_events.py               # 基线冻结与事件/动作/细节回归校验
│   └── verify_delivery.py            # 成片解码、帧完整度与音画漂移检测
└── evals/                            # 自动化单元测试与跨任务回归用例
```

---

## 版权与免责声明 / Copyright & Takedown Notice

- **非商业技术演示**：本仓库及文档中的效果预览仅用于开源 3D 工作流的非商业技术演示与研究（Non-commercial open-source technical demonstration），不包含、也不分发任何第三方原始视频或音频文件。
- **参考出处标注**：演示海报中仅引用了一张静态参考首帧缩略图作为工作流输入示意，其原作品归属原权利人 **[@nobodysausage](https://www.youtube.com/@nobodysausage)**；复刻示例中的新角色造型、Blender 3D 模型、骨骼绑定与渲染画面均为独立重建的原创演示素材。
- **使用者合规责任**：使用本 Skill 处理任何参考视频、图片或音频素材时，请自行确保已获得合法授权或符合适用法律下的合理使用范围，禁止将本工具用于侵犯第三方知识产权或未经授权的商业搬运。
- **联系与快速移除**：如权利人认为本仓库中的任何演示素材涉及侵权或希望撤下，请通过 [GitHub Issues](https://github.com/maobao-ai/gpt-3d-remake/issues) 或 X 私信 [@maobao_ai](https://x.com/maobao_ai) 联系，我们承诺在收到有效通知后的 **24 小时内**移除相关内容。

---

## Author

* X (Twitter): [@maobao_ai](https://x.com/maobao_ai)
* License: [Apache-2.0](LICENSE)
