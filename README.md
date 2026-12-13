# blender-3d-remake

**简体中文** | [English](README_en.md)

> **参考视频 → 音画节拍拆解 → 角色 IP 替换与质感统一 → Blender MCP 1:1 场景/动作复刻 → 几何与成片量化验收**  
> Agent Skill for 1:1 3D video remake & character swap via Blender MCP — supports **Antigravity (Nano Banana)** & **Codex / ChatGPT**.
>
> **推荐主模型**：强烈推荐使用 **`chatgpt-6.3-astra` 及以上**模型运行本 Skill；**其他模型效果不保证**（如空间理解、Blender 建模/绑定精度、防穿模控制与多轮质检稳定性均可能明显下降）。

---

## 核心特性

* **适用范围前置门禁（仅限风格化非写实 3D 视频）**：抽帧检查阶段自动识别参考视频类型——**仅支持风格化非写实 3D 动画**（卡通、潮玩、盲盒、低多边形、黏土、几何等）；若检测到**非 3D 视频**（实拍、2D 动画、MG、录屏等）或**写实视频**（写实 3D CG、写实风格 AI 视频），会**直接拒绝并终止**，避免无效消耗。
* **全流程 1:1 3D 视频复刻（支持换角与无角色镜头）**：从参考视频自动拆解分辨率、帧率、切镜点与音轨节拍，通过 Blender MCP 逐步重建镜头、灯光、场景、材质、角色绑定与动画；全片无角色或仅有背景群演时自动跳过换角环节直接制作。
* **双平台生图与质感统一（Antigravity + Codex/ChatGPT）**：
  * **Antigravity 内置生图模式**：直接调用 Antigravity 内置 `image-generator`（Nano Banana），同时支持纯文生图（`generate`）与基于用户角色图 + 原片代表帧的 3D 质感转换/补视角（`edit`），单批并发上限 3 路。
  * **Codex / ChatGPT 模型名单模式**：支持显式白名单模型（`gpt-image-2.6-flare` / `gpt-image-2.6-sunburst`）。
  * **强制提示词存档与无痛回退**：每次生图/改图前先版本化存档完整中英提示词到 `prompts/`；若环境无合格生图能力，自动暂停并交付全部提示词，等待手工补图后无缝续跑。
* **严格的门禁与断点续做**：通过 `video_remake_mapping.yaml` 持久化项目状态，在角色分配、缺图补齐与**最终角色定稿确认**节点暂停对齐，支持局部修订与中途恢复。
* **代码化多维度质检（不止靠肉眼）**：
  * `scripts/extract_av_and_beats.py`：自动检测有声/静音轨道、峰值帧与切镜点采样，生成接触表与分析报告。
  * `scripts/split_swap_sheet.py`：自动等分裁剪「左原右新」单角色对比图。
  * `scripts/archive_prompt.py`：提示词 UTF-8 版本化存档与校验。
  * `scripts/inspect_geometry.py`：后台调用 Blender 进行亚帧 BVHTree 表面求交、最近间距上界与相机投影采样，定位穿模与脱离。
  * `scripts/check_events.py`：基于 `baseline.lock` 冻结原片基线，校验动作归属、交互时序与表情/附着物动态细节。
  * `scripts/verify_delivery.py`：解码最终成片校验分辨率、帧数、黑场/停顿与音画同步漂移。
* **中文本地化 Blender 安全规范**：内置 Blender 4.x / 5.x 跨语言节点查询（按 `node.type` 而非硬编码英文节点名）、VSE 音轨对齐与渲染引擎回退模板。

---

## 环境要求

1. **推荐主模型**：**`chatgpt-6.3-astra` 及以上**（其他模型不保证 1:1 复刻精度、绑定质量与稳定性）。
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
git clone https://github.com/maobao-ai/blender-3d-remake.git "$env:USERPROFILE\.agents\skills\blender-3d-remake"
pip install -r "$env:USERPROFILE\.agents\skills\blender-3d-remake\requirements.txt"
```

**macOS / Linux:**
```bash
git clone https://github.com/maobao-ai/blender-3d-remake.git ~/.agents/skills/blender-3d-remake
pip install -r ~/.agents/skills/blender-3d-remake/requirements.txt
```

### 方式 2：单项目工作区安装

```bash
git clone https://github.com/maobao-ai/blender-3d-remake.git .agents/skills/blender-3d-remake
pip install -r .agents/skills/blender-3d-remake/requirements.txt
```

---

## 使用方法

确保 Blender 已打开并连上 Blender MCP 后，在 **Antigravity** 或 **Codex** 中发送参考视频（可选附带新角色图或「左原右新」对比图）：

```text
用 blender-3d-remake 帮我 1:1 复刻这个 3D 视频
```

或带角色替换：

```text
用 blender-3d-remake 复刻这个 3D 视频，把主角换成我发的这张角色图，保持原片场景、镜头和音频节奏
```

Agent 会按阶段推进：
1. **原片拆解**：在工作区自动创建独立时间戳目录 `YYYYMMDD_HHMMSS/`，提取无损音轨、节拍峰值帧、切镜帧与接触表；
2. **角色分配与定稿**：识别需单独处理的角色（背景群演直接按原片复刻），完成角色图复用 / 质感 `edit` 转换 / 自动生成并存档全部提示词，展示整套最终造型等待你确认；
3. **场景与镜头还原**：通过 Blender MCP 搭好相机、灯光、环境与道具，保存 `01_scene_base.blend` 并渲染对照；
4. **建模、绑定与动画**：完成角色建模/绑定（`02_chars_rigged.blend`）与音画同步关键帧（`03_final_animated.blend`），必要时执行亚帧几何检测排查穿模；
5. **渲染与量化验收**：输出成片并通过 `check_events.py` 与 `verify_delivery.py` 验证声画同步与细节还原。

---

## 目录结构

```text
blender-3d-remake/
├── SKILL.md                          # Skill 主入口（渐进式披露）
├── agents/openai.yaml                # Agent 元数据配置
├── references/
│   ├── video-analysis.md             # 原片拆解与时序基线规范
│   ├── production.md                 # 角色分配、生图模式、建模与控制规范
│   ├── quality-review.md             # 局部重点检查、动作归属与验收规范
│   ├── blender_mcp_safety.md         # 跨语言 Blender MCP / bpy 安全速查
│   └── mapping_schema.yaml           # 项目映射与断点续做数据结构
├── scripts/
│   ├── extract_av_and_beats.py       # 音视频探测、峰值/切镜抽帧与接触表
│   ├── split_swap_sheet.py           # 「左原右新」对比图自动裁剪
│   ├── archive_prompt.py             # 生图提示词版本化存档
│   ├── inspect_geometry.py           # 后台 Blender 亚帧表面求交与间距采样
│   ├── check_events.py               # 基线冻结与事件/动作/细节回归校验
│   └── verify_delivery.py            # 成片解码、帧完整度与音画漂移检测
└── evals/                            # 自动化单元测试与跨任务回归用例
```

---

## 运行自检测试

```bash
python -B -m unittest discover -s evals -v
```

如需运行后台 Blender 几何测试：

```bash
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P evals/test_geometry_blender.py
```

---

## Related Skills

* [banana3-25d-parallax](https://github.com/maobao-ai/banana3-25d-parallax) — 一张静态平面图 → 并行原生 RGBA 拆层 → 60fps 真实 3D 视差短视频

## Author

* X (Twitter): [@maobao_ai](https://x.com/maobao_ai)
* License: [MIT](LICENSE)
