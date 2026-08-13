# AI 视频提示词优化器

一个不依赖 ComfyUI 的 Python 桌面端。它分别为 MiniMax H3 和 Seedance 2.0 优化提示词，不调用视频生成、轮询或视频下载接口。

应用中的 API 是“提示词理解模型 API”：负责理解用户口语、图片和完整视频，并生成目标视频模型可使用的提示词。它不是 MiniMax H3 或 Seedance 2.0 的视频生成 API。

## 支持能力

### MiniMax H3

| 模式 | 桌面端输入 | 官方输出结构 |
| --- | --- | --- |
| T2VA 文生视频 | 文字 | 三字段完整视听时间线 |
| I2VA 首帧生视频 | 1 张首帧图 | 首帧对齐指令 + 三字段 |
| FL2VA 首尾帧生视频 | 2 张图 | 首尾帧对齐指令 + 连续变化路径 |
| L2VA 尾帧生视频 | 1 张尾帧图 | 尾帧对齐指令 + 收束路径 |
| Ref2VA 全参考 | 最多 9 图、3 视频、3 音频，总文件数最多 12 | 六字段全参考结构 |

时长限制为 4–15 秒，画幅提供 21:9、16:9、4:3、1:1、3:4、9:16。

### Seedance 2.0

- AUTO 自动判断
- T2V 文生视频
- I2V 首帧生视频
- FL-I2V 首尾帧生视频
- MultiRef 多模态参考生成
- VideoEdit 视频编辑
- VideoExtend 视频向前或向后延长
- TrackFill 多视频轨道补齐和衔接
- Combined 参考素材与视频编辑组合任务

Seedance 2.0 支持中文或英文输出、简单或复杂分镜、AUTO/固定 1–20 镜头、字幕策略、稳定性策略，以及 `@图片1/@视频1/@音频1` 和 `@Image 1/@Video 1/@Audio 1` 两种引用语法。

## 提示词理解供应商

| 供应商 | 固定接口/默认模型 | 素材方式 |
| --- | --- | --- |
| 贞贞平价小屋 | `api.seedance.nz` / `bytedance/doubao-seed-evolving` | 本地素材上传后参与同一次多模态请求 |
| 贞贞的 AI 工坊 | `ai.t8star.org` / `gemini-3.5-flash` | 图片与完整视频使用 Base64 Data URL |
| OpenAI 兼容 | 用户填写 Base URL 与视觉模型 ID | 图片 `image_url`，视频 `video_url` |

API Key 只保留在内存中，不写入配置文件。可分别使用 `SEEDANCE_API_KEY`、`T8STAR_API_KEY`、`OPENAI_API_KEY` 和 `OPENAI_BASE_URL` 环境变量。

## 设计边界

- 应用只优化提示词，不调用 H3 视频生成接口。
- 官方 Skill 是写作规范，不是本地语言模型，因此优化动作需要一个视觉语言模型 API。
- 图片和完整视频会送入所配置的视觉模型。独立音频目前只将文件名和用户填写的“用途说明”提供给优化模型；请在用途说明中写清对白原文、音色、BGM、节奏或音效。应用不会谎称已经听取音频。
- MiniMax 官方仓库还提供 `/v2/h3_context_ir`，可原生处理公开的图片、视频和音频 URL；它是另一条官方扩写链路，但本地文件需要用户自己的对象存储或受信上传服务。本工具当前采用本地素材直传视觉模型的方式，不会未经同意把素材上传到匿名第三方存储。

## 运行

Windows PowerShell：

```powershell
cd D:\Code\Minimax-H3-prompt\MiniMax-H3
python -m h3_prompt_optimizer
```

macOS Terminal：

```bash
cd /path/to/MiniMax-H3
python3 -m h3_prompt_optimizer
```

Python 需要包含 Tk。python.org 的 Windows 与 macOS 官方安装包默认包含。

## 使用

1. 选择目标视频模型 MiniMax H3 或 Seedance 2.0，再选择对应能力。
2. 设置 4–15 秒时长、画幅、改写强度和镜头数。
3. 用中文口语写明主体、动作、镜头、对白、声音和禁止事项。
4. 按模式添加素材；为每个参考素材填写用途，尤其是音频。
5. 在“提示词模型设置”选择平价小屋、AI 工坊或 OpenAI 兼容接口，填写对应 Key。
6. 查看本地格式校验提醒，复制或保存结果。

改写强度：

- `strict`：只补官方格式与最低限度连续性。
- `balanced`：补合理构图、灯光、镜头、动作连续性和声音，默认推荐。
- `creative`：允许更丰富的视觉、转场和声音设计，但不改变用户事实。

## 测试

项目只使用 Python 标准库：

```powershell
python -m unittest discover -s tests -v
python -m compileall h3_prompt_optimizer tests
```

## 打包

Windows：

```powershell
.\scripts\build-prompt-studio.ps1
```

macOS（必须在 macOS 上执行）：

```bash
chmod +x scripts/build-prompt-studio.sh
./scripts/build-prompt-studio.sh
```

PyInstaller 不能从 Windows 交叉编译 macOS `.app`，因此两个平台需各自构建一次。

## 参考与归属

- 核心规范来自本仓库官方 `skills/h3-prompt-writing`。
- 架构参考 `T8mars/comfyui-minimax-h3-prompt-enhancer-T8` 的约束优先级、改写强度、镜头控制、结果清洗与输入安全思想；未引入其 ComfyUI 节点、前端扩展或商业上传接口代码。
