# MiniMax H3 提示词优化器

一个不依赖 ComfyUI 的 Python 桌面端。用户选择 H3 能力、输入口语描述并添加参考素材，应用使用官方 `h3-prompt-writing` Skill 将内容改写为可直接用于 MiniMax H3 的规范英文提示词。

## 支持能力

| 模式 | 桌面端输入 | 官方输出结构 |
| --- | --- | --- |
| T2VA 文生视频 | 文字 | 三字段完整视听时间线 |
| I2VA 首帧生视频 | 1 张首帧图 | 首帧对齐指令 + 三字段 |
| FL2VA 首尾帧生视频 | 2 张图 | 首尾帧对齐指令 + 连续变化路径 |
| L2VA 尾帧生视频 | 1 张尾帧图 | 尾帧对齐指令 + 收束路径 |
| Ref2VA 全参考 | 最多 9 图、3 视频、3 音频，总文件数最多 12 | 六字段全参考结构 |

时长限制为 4–15 秒，画幅提供 21:9、16:9、4:3、1:1、3:4、9:16。

## 设计边界

- 应用只优化提示词，不调用 H3 视频生成接口。
- 官方 Skill 是写作规范，不是本地语言模型，因此优化动作需要一个视觉语言模型 API。
- 默认配置使用 MiniMax Anthropic 兼容端点与 `MiniMax-M3`。API Key 不落盘，也可通过 `MINIMAX_API_KEY` 环境变量传入。
- 图片和视频以多模态内容块送入所配置的模型。独立音频目前只将文件名和用户填写的“用途说明”提供给优化模型；请在用途说明中写清对白原文、音色、BGM、节奏或音效。应用不会谎称已经听取音频。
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

1. 选择 T2VA、I2VA、FL2VA、L2VA 或 Ref2VA。
2. 设置 4–15 秒时长、画幅、改写强度和镜头数。
3. 用中文口语写明主体、动作、镜头、对白、声音和禁止事项。
4. 按模式添加素材；为每个参考素材填写用途，尤其是音频。
5. 在“API 设置”填写 Key，点击“生成规范提示词”。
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
