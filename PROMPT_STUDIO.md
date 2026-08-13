# AI邪修视频提示词优化器（尹晨俱乐部会员专用版）

作者：大师兄。软件右上角提供“联系作者”入口，点击可显示作者微信二维码。

一个不依赖 ComfyUI 的 Python 桌面端。它分别为 MiniMax H3 和 Seedance 2.0 优化提示词，不调用视频生成、轮询或视频下载接口。

素材区提供图片和视频首帧缩略图，鼠标悬停可放大查看，单击可用系统默认程序打开图片或播放视频。生成提示词时，结果区会显示工作状态和动态进度条。

每次成功生成的提示词会写入本机历史记录。历史窗口支持按关键词搜索原始描述和提示词正文、按 MiniMax H3 / Seedance 2.0 筛选、按日期正序或倒序排列；双击记录可查看完整详情并一键复制。历史记录不包含 API Key，最多保留最近 1000 条。

应用中的 API 是“提示词理解模型 API”：负责理解用户口语、图片和完整视频，并生成目标视频模型可使用的提示词。它不是 MiniMax H3 或 Seedance 2.0 的视频生成 API。

## 支持能力

### MiniMax H3

| 模式 | 桌面端输入 | 官方输出结构 |
| --- | --- | --- |
| T2VA 文生视频 | 文字 | 三字段完整视听时间线 |
| I2VA 图生视频 | 1 张起始图 | 首帧对齐指令 + 三字段 |
| FL2VA 首尾帧生视频 | 2 张图 | 首尾帧对齐指令 + 连续变化路径 |
| L2VA 尾帧生视频 | 1 张尾帧图 | 尾帧对齐指令 + 收束路径 |
| Ref2VA 全参考 | 最多 9 张图片、3 个视频，总文件数最多 12 | 六字段全参考结构 |

时长限制为 4–15 秒，画幅提供 21:9、16:9、4:3、1:1、3:4、9:16。

### Seedance 2.0

- AUTO 自动判断
- T2V 文生视频
- I2V 图生视频
- FL-I2V 首尾帧生视频
- MultiRef 多模态参考生成
- VideoEdit 视频编辑
- VideoExtend 视频向前或向后延长
- TrackFill 多视频轨道补齐和衔接
- Combined 参考素材与视频编辑组合任务

Seedance 2.0 支持中文或英文正文、简单或复杂分镜、AUTO/固定 1–20 镜头、字幕策略和稳定性策略。素材引用统一使用官方 `@图片1/@视频1` 格式；图片和视频分别从 1 开始编号，并与下游生成平台中的素材顺序保持一致。

## 自定义提示词理解接口

软件不再内置或推荐第三方提示词平台。用户自行填写 OpenAI 兼容 FastAPI 的 Base URL、API Key 与视觉模型 ID。

接口要求：

- 支持 `POST /v1/chat/completions`，也可直接填写完整的 `/chat/completions` 地址。
- 请求体使用 OpenAI 兼容的 `model`、`messages`、`temperature` 和 `stream` 字段。
- 图片使用 `image_url` Data URL，视频使用 `video_url` Data URL。
- 视觉模型必须支持图片和完整视频理解。
- 返回值需包含 `choices[0].message.content`。

API Key 默认只保留在当前运行内存中。勾选“记住 API Key”后，Windows 会保存到系统凭据管理器，macOS 会保存到钥匙串；明文 Key 不会写入 `config.json`。也可分别使用 `SEEDANCE_API_KEY`、`T8STAR_API_KEY`、`OPENAI_API_KEY` 和 `OPENAI_BASE_URL` 环境变量。

## 设计边界

- 应用只优化提示词，不调用 H3 视频生成接口。
- 官方 Skill 是写作规范，不是本地语言模型，因此优化动作需要一个视觉语言模型 API。
- 应用只接受图片和视频参考素材，两者都会送入所配置的视觉模型进行理解。
- MiniMax 官方仓库还提供 `/v2/h3_context_ir` 作为另一条官方扩写链路。本工具当前不接入该接口，只把用户选择的本地图片和视频直传给已配置的视觉模型，不会未经同意把素材上传到匿名第三方存储。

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
4. 按模式添加素材；界面只显示与当前能力和素材类型相关的用途，用鼠标勾选一个或多个选项，只有特殊需求才勾选“自定义用途”并补充文字。
5. 在“模型与 API 设置”填写自己的 FastAPI Base URL、API Key 和视觉模型 ID。
6. 查看本地格式校验提醒，复制或保存结果；需要复用旧提示词时，点击顶部“历史记录”搜索并查看详情。

改写强度：

- `严格改写`：只补官方格式与最低限度连续性。
- `平衡优化`：补合理构图、灯光、镜头、动作连续性和声音，默认推荐。
- `创意增强`：允许更丰富的视觉、转场和声音设计，但不改变用户事实。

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
- 架构参考 `T8mars/comfyui-minimax-h3-prompt-enhancer-T8` 的约束优先级、改写强度、镜头控制、结果清洗与输入安全思想；未引入其 ComfyUI 节点、前端扩展或第三方平台上传接口代码。
