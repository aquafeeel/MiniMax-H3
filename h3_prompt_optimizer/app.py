from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .client import (
    APIError,
    OPENAI_PROVIDER,
    PROVIDERS,
    SEEDANCE_PROVIDER,
    WORKSHOP_PROVIDER,
    PromptLLMClient,
    ProviderConfig,
)
from .config import load_settings, save_settings
from .modes import IMAGE_SUFFIXES, MODE_LABELS, MODE_SPECS, VIDEO_SUFFIXES, Mode, media_kind, validate_inputs
from .prompt_builder import build_system_prompt, build_user_prompt
from .seedance import (
    SEEDANCE_TITLES,
    SEEDANCE_LABELS,
    SeedanceMode,
    build_seedance_system_prompt,
    build_seedance_user_prompt,
    validate_seedance_inputs,
)
from .validator import reorder_fields, validate_output


COLORS = {
    "bg": "#f4f1ea",
    "card": "#fffdf8",
    "ink": "#17211c",
    "muted": "#66736b",
    "accent": "#176b4d",
    "accent_hover": "#0f533b",
    "line": "#d9ded8",
    "warning": "#9a5b13",
}

MODE_BY_LABEL = {label: mode for mode, label in MODE_LABELS.items()}
SEEDANCE_BY_LABEL = {label: mode for mode, label in SEEDANCE_LABELS.items()}
REWRITE_LABELS = {"严格改写": "strict", "平衡优化": "balanced", "创意增强": "creative"}
PURPOSE_OPTIONS = (
    "作为起始画面",
    "作为结束画面",
    "锁定人物外貌",
    "参考服装造型",
    "参考产品或道具",
    "参考场景构图",
    "参考画面风格",
    "参考动作表演",
    "参考镜头运动",
    "参考光线色彩",
    "作为待编辑视频",
    "作为待延长视频",
    "作为轨道片段",
)
IMAGE_REFERENCE_PURPOSES = {
    "锁定人物外貌",
    "参考服装造型",
    "参考产品或道具",
    "参考场景构图",
    "参考画面风格",
    "参考动作表演",
    "参考光线色彩",
}
VIDEO_REFERENCE_PURPOSES = IMAGE_REFERENCE_PURPOSES | {"参考镜头运动"}


def available_asset_purposes(
    target: str,
    mode: Mode | SeedanceMode,
    kind: str,
    index: int,
    is_first_of_kind: bool = True,
) -> tuple[str, ...]:
    """Return only purposes relevant to the selected mode and media item."""
    available = set(IMAGE_REFERENCE_PURPOSES if kind == "image" else VIDEO_REFERENCE_PURPOSES)
    if target == "MiniMax H3":
        if kind == "image" and mode is Mode.I2VA:
            available.add("作为起始画面")
        elif kind == "image" and mode is Mode.FL2VA:
            available.add("作为起始画面" if index == 0 else "作为结束画面")
        elif kind == "image" and mode is Mode.L2VA:
            available.add("作为结束画面")
    else:
        if mode is SeedanceMode.AUTO:
            if kind == "image":
                available.update(("作为起始画面", "作为结束画面"))
            else:
                available.update(("作为待编辑视频", "作为待延长视频", "作为轨道片段"))
        elif kind == "image" and mode is SeedanceMode.I2V:
            available.add("作为起始画面")
        elif kind == "image" and mode is SeedanceMode.FL_I2V:
            available.add("作为起始画面" if index == 0 else "作为结束画面")
        elif kind == "video" and mode in {SeedanceMode.VIDEO_EDIT, SeedanceMode.COMBINED} and is_first_of_kind:
            available.add("作为待编辑视频")
        elif kind == "video" and mode is SeedanceMode.VIDEO_EXTEND and is_first_of_kind:
            available.add("作为待延长视频")
        elif kind == "video" and mode is SeedanceMode.TRACK_FILL:
            available.add("作为轨道片段")
    return tuple(purpose for purpose in PURPOSE_OPTIONS if purpose in available)


class PromptStudio(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("AI邪修视频提示词优化器")
        self.geometry("1220x840")
        self.minsize(1040, 720)
        self.configure(bg=COLORS["bg"])

        settings = load_settings()
        self.target = tk.StringVar(value="MiniMax H3")
        self.mode = tk.StringVar(value=MODE_LABELS[Mode.T2VA])
        self.duration = tk.StringVar(value="6")
        self.aspect = tk.StringVar(value="16:9")
        self.rewrite_mode = tk.StringVar(value="平衡优化")
        self.shot_count = tk.StringVar(value="AUTO")
        self.provider = tk.StringVar(value=settings.get("provider", SEEDANCE_PROVIDER))
        self.api_key = tk.StringVar(value="")
        self.base_url = tk.StringVar(value=settings.get("base_url", ""))
        self.model = tk.StringVar(value=settings.get("model", ""))
        self.output_language = tk.StringVar(value="中文")
        self.complexity = tk.StringVar(value="AUTO")
        self.reference_syntax = tk.StringVar(value="火山官方中文（@图片1 / @视频1）")
        self.subtitle_policy = tk.StringVar(value="AUTO")
        self.stability = tk.StringVar(value="AUTO")
        self.status = tk.StringVar(value="就绪")
        self.assets: list[Path] = []
        self.asset_notes: dict[str, str] = {}
        self.asset_purposes: dict[str, set[str]] = {}
        self.asset_custom_notes: dict[str, str] = {}
        self.purpose_vars = {purpose: tk.BooleanVar(value=False) for purpose in PURPOSE_OPTIONS}
        self.custom_purpose_enabled = tk.BooleanVar(value=False)
        self.custom_purpose_editor = tk.StringVar(value="")
        self._active_asset: Path | None = None
        self._refreshing_assets = False
        self._result_queue: queue.Queue[tuple[str, object]] = queue.Queue()

        self._configure_styles()
        self._build_ui()
        self._on_target_changed()
        self.after(120, self._poll_result)

    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("TFrame", background=COLORS["bg"])
        style.configure("Card.TFrame", background=COLORS["card"])
        style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["ink"], font=("Segoe UI", 10))
        style.configure("Card.TLabel", background=COLORS["card"], foreground=COLORS["ink"], font=("Segoe UI", 10))
        style.configure("Title.TLabel", background=COLORS["bg"], foreground=COLORS["ink"], font=("Segoe UI Semibold", 22))
        style.configure("Muted.TLabel", background=COLORS["bg"], foreground=COLORS["muted"], font=("Segoe UI", 10))
        style.configure("Accent.TButton", font=("Segoe UI Semibold", 10), foreground="white", background=COLORS["accent"], padding=(16, 10))
        style.map("Accent.TButton", background=[("active", COLORS["accent_hover"]), ("disabled", "#93a39a")])
        style.configure("TNotebook", background=COLORS["bg"], borderwidth=0)
        style.configure("TNotebook.Tab", font=("Segoe UI Semibold", 10), padding=(14, 9))

    def _build_ui(self) -> None:
        shell = ttk.Frame(self, padding=20)
        shell.pack(fill="both", expand=True)
        header = ttk.Frame(shell)
        header.pack(fill="x")
        ttk.Label(header, text="AI邪修视频提示词优化器", style="Title.TLabel").pack(side="left")
        ttk.Label(header, text="作者：大师兄    微信：1921515", style="Muted.TLabel").pack(side="right", anchor="s", pady=(9, 0))
        ttk.Label(shell, text="独立优化 MiniMax H3 与 Seedance 2.0 提示词；视觉模型只理解文字、图片和视频，不负责生成视频。", style="Muted.TLabel").pack(anchor="w", pady=(2, 14))

        self.tabs = ttk.Notebook(shell)
        self.tabs.pack(fill="both", expand=True)
        self.create_tab = ttk.Frame(self.tabs, padding=14)
        self.settings_tab = ttk.Frame(self.tabs, padding=18)
        self.tabs.add(self.create_tab, text="创作")
        self.tabs.add(self.settings_tab, text="提示词模型设置")
        self._build_create_tab()
        self._build_settings_tab()

        footer = ttk.Frame(shell)
        footer.pack(fill="x", pady=(10, 0))
        ttk.Label(footer, textvariable=self.status, style="Muted.TLabel").pack(side="left")
        self.footer_spec = ttk.Label(footer, text="MiniMax H3：4–15 秒 · 24 FPS · 原生立体声音频", style="Muted.TLabel")
        self.footer_spec.pack(side="right")

    def _build_create_tab(self) -> None:
        self.create_tab.columnconfigure(0, weight=1)
        self.create_tab.columnconfigure(1, weight=1)
        self.create_tab.rowconfigure(0, weight=1)

        left = ttk.Frame(self.create_tab, style="Card.TFrame", padding=16)
        right = ttk.Frame(self.create_tab, style="Card.TFrame", padding=16)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        right.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(10, weight=1)
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)

        ttk.Label(left, text="1. 选择目标模型与能力", style="Card.TLabel", font=("Segoe UI Semibold", 12)).grid(row=0, column=0, sticky="w")
        target_row = ttk.Frame(left, style="Card.TFrame")
        target_row.grid(row=1, column=0, sticky="ew", pady=(7, 4))
        target_row.columnconfigure(0, weight=1)
        target_row.columnconfigure(1, weight=1)
        target_box = ttk.Combobox(target_row, state="readonly", textvariable=self.target, values=("MiniMax H3", "Seedance 2.0"))
        target_box.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        target_box.bind("<<ComboboxSelected>>", lambda _event: self._on_target_changed())
        self.mode_box = ttk.Combobox(target_row, state="readonly", textvariable=self.mode, values=list(MODE_LABELS.values()))
        self.mode_box.grid(row=0, column=1, sticky="ew", padx=(4, 0))
        self.mode_box.bind("<<ComboboxSelected>>", lambda _event: self._on_mode_changed())
        self.mode_help = ttk.Label(left, style="Card.TLabel", foreground=COLORS["muted"], wraplength=490)
        self.mode_help.grid(row=2, column=0, sticky="w", pady=(0, 12))

        settings_row = ttk.Frame(left, style="Card.TFrame")
        settings_row.grid(row=3, column=0, sticky="ew")
        ttk.Label(settings_row, text="时长（秒）", style="Card.TLabel").pack(side="left")
        self.duration_box = ttk.Combobox(settings_row, state="readonly", width=8, textvariable=self.duration, values=tuple(str(value) for value in range(4, 16)))
        self.duration_box.pack(side="left", padx=(7, 20))
        ttk.Label(settings_row, text="画幅", style="Card.TLabel").pack(side="left")
        ttk.Combobox(settings_row, state="readonly", width=8, textvariable=self.aspect, values=("21:9", "16:9", "4:3", "1:1", "3:4", "9:16")).pack(side="left", padx=7)

        control_row = ttk.Frame(left, style="Card.TFrame")
        control_row.grid(row=4, column=0, sticky="ew", pady=(10, 0))
        ttk.Label(control_row, text="改写强度", style="Card.TLabel").pack(side="left")
        ttk.Combobox(control_row, state="readonly", width=10, textvariable=self.rewrite_mode, values=tuple(REWRITE_LABELS)).pack(side="left", padx=(7, 20))
        ttk.Label(control_row, text="镜头数", style="Card.TLabel").pack(side="left")
        ttk.Combobox(control_row, state="readonly", width=7, textvariable=self.shot_count, values=("AUTO",) + tuple(str(value) for value in range(1, 21))).pack(side="left", padx=7)

        self.seedance_controls = ttk.Frame(left, style="Card.TFrame")
        self.seedance_controls.grid(row=5, column=0, sticky="ew", pady=(8, 0))
        ttk.Label(self.seedance_controls, text="语言", style="Card.TLabel").pack(side="left")
        ttk.Combobox(self.seedance_controls, state="readonly", width=7, textvariable=self.output_language, values=("中文", "English")).pack(side="left", padx=(5, 10))
        ttk.Label(self.seedance_controls, text="结构", style="Card.TLabel").pack(side="left")
        ttk.Combobox(self.seedance_controls, state="readonly", width=7, textvariable=self.complexity, values=("AUTO", "简单", "复杂")).pack(side="left", padx=(5, 10))
        ttk.Label(self.seedance_controls, text="字幕", style="Card.TLabel").pack(side="left")
        ttk.Combobox(self.seedance_controls, state="readonly", width=9, textvariable=self.subtitle_policy, values=("AUTO", "不要字幕", "需要字幕", "保留原要求")).pack(side="left", padx=5)

        self.seedance_controls_2 = ttk.Frame(left, style="Card.TFrame")
        self.seedance_controls_2.grid(row=6, column=0, sticky="ew", pady=(8, 0))
        ttk.Label(self.seedance_controls_2, text="素材编号格式", style="Card.TLabel").pack(side="left")
        ttk.Combobox(
            self.seedance_controls_2,
            state="readonly",
            width=34,
            textvariable=self.reference_syntax,
            values=("火山官方中文（@图片1 / @视频1）", "Seedance.nz 英文（@Image 1 / @Video 1）"),
        ).pack(side="left", padx=(5, 14))
        ttk.Label(self.seedance_controls_2, text="稳定性", style="Card.TLabel").pack(side="left")
        ttk.Combobox(self.seedance_controls_2, state="readonly", width=8, textvariable=self.stability, values=("AUTO", "精简", "强约束")).pack(side="left", padx=5)

        ttk.Label(left, text="2. 用口语描述你想要的视频", style="Card.TLabel", font=("Segoe UI Semibold", 12)).grid(row=7, column=0, sticky="w", pady=(16, 7))
        self.description = tk.Text(left, height=9, wrap="word", relief="solid", borderwidth=1, font=("Segoe UI", 10), undo=True)
        self.description.grid(row=8, column=0, sticky="ew")
        self.description.insert("1.0", "示例：雨夜的便利店门口，一个女孩撑开透明雨伞，镜头缓慢后拉。不要旁白，只有雨声和轻柔钢琴。")

        asset_head = ttk.Frame(left, style="Card.TFrame")
        asset_head.grid(row=9, column=0, sticky="ew", pady=(16, 7))
        ttk.Label(asset_head, text="3. 添加参考素材并说明用途", style="Card.TLabel", font=("Segoe UI Semibold", 12)).pack(side="left")
        ttk.Button(asset_head, text="添加", command=self._add_assets).pack(side="right")
        ttk.Button(asset_head, text="删除", command=self._remove_asset).pack(side="right", padx=6)

        assets_frame = ttk.Frame(left, style="Card.TFrame")
        assets_frame.grid(row=10, column=0, sticky="nsew")
        assets_frame.columnconfigure(0, weight=1)
        assets_frame.rowconfigure(0, weight=1)
        self.asset_list = ttk.Treeview(assets_frame, columns=("label", "file", "note"), show="headings", height=5, selectmode="browse")
        self.asset_list.heading("label", text="素材编号")
        self.asset_list.heading("file", text="文件名")
        self.asset_list.heading("note", text="已选用途")
        self.asset_list.column("label", width=95, stretch=False)
        self.asset_list.column("file", width=190, stretch=True)
        self.asset_list.column("note", width=250, stretch=True)
        self.asset_list.grid(row=0, column=0, sticky="nsew")
        self.asset_list.bind("<<TreeviewSelect>>", self._on_asset_selected)
        scrollbar = ttk.Scrollbar(assets_frame, orient="vertical", command=self.asset_list.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.asset_list.configure(yscrollcommand=scrollbar.set)

        purpose_box = ttk.LabelFrame(assets_frame, text="所选素材用途（可多选）", padding=(8, 5))
        purpose_box.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(7, 0))
        for column in range(4):
            purpose_box.columnconfigure(column, weight=1)
        self.purpose_checks: dict[str, ttk.Checkbutton] = {}
        for purpose in PURPOSE_OPTIONS:
            check = ttk.Checkbutton(
                purpose_box,
                text=purpose,
                variable=self.purpose_vars[purpose],
                command=self._save_asset_purposes,
            )
            self.purpose_checks[purpose] = check

        self.custom_purpose_check = ttk.Checkbutton(
            purpose_box,
            text="自定义用途",
            variable=self.custom_purpose_enabled,
            command=self._toggle_custom_purpose,
        )
        self.custom_purpose_entry = ttk.Entry(purpose_box, textvariable=self.custom_purpose_editor, state="disabled")
        self.custom_purpose_entry.bind("<Return>", self._save_asset_purposes)
        self.custom_purpose_entry.bind("<FocusOut>", self._save_asset_purposes)
        self.custom_purpose_entry.bind("<KeyRelease>", self._save_asset_purposes)
        self.purpose_hint = ttk.Label(
            purpose_box,
            text="请先在上方素材表格中选择一项。",
            foreground=COLORS["muted"],
        )
        self._layout_purpose_controls(None)
        self._set_purpose_controls_enabled(False)

        self.output_title = ttk.Label(right, text="4. MiniMax H3 规范提示词", style="Card.TLabel", font=("Segoe UI Semibold", 12))
        self.output_title.grid(row=0, column=0, sticky="w")
        self.output = tk.Text(right, wrap="word", relief="solid", borderwidth=1, font=("Consolas", 10), undo=True)
        self.output.grid(row=1, column=0, sticky="nsew", pady=(7, 10))
        button_row = ttk.Frame(right, style="Card.TFrame")
        button_row.grid(row=2, column=0, sticky="ew")
        self.generate_button = ttk.Button(button_row, text="生成规范提示词", style="Accent.TButton", command=self._generate)
        self.generate_button.pack(side="left")
        ttk.Button(button_row, text="复制结果", command=self._copy_output).pack(side="left", padx=8)
        ttk.Button(button_row, text="保存为 TXT", command=self._save_output).pack(side="left")

    def _build_settings_tab(self) -> None:
        self.settings_tab.columnconfigure(1, weight=1)
        ttk.Label(self.settings_tab, text="提示词模型供应商").grid(row=0, column=0, sticky="w", pady=8)
        provider_box = ttk.Combobox(self.settings_tab, state="readonly", textvariable=self.provider, values=PROVIDERS)
        provider_box.grid(row=0, column=1, sticky="ew", padx=(12, 0), pady=8)
        provider_box.bind("<<ComboboxSelected>>", lambda _event: self._on_provider_changed())
        ttk.Label(self.settings_tab, text="供应商 API Key").grid(row=1, column=0, sticky="w", pady=8)
        ttk.Entry(self.settings_tab, textvariable=self.api_key, show="•").grid(row=1, column=1, sticky="ew", padx=(12, 0), pady=8)
        ttk.Label(self.settings_tab, text="OpenAI Base URL").grid(row=2, column=0, sticky="w", pady=8)
        self.base_url_entry = ttk.Entry(self.settings_tab, textvariable=self.base_url)
        self.base_url_entry.grid(row=2, column=1, sticky="ew", padx=(12, 0), pady=8)
        ttk.Label(self.settings_tab, text="视觉模型 ID").grid(row=3, column=0, sticky="w", pady=8)
        self.model_entry = ttk.Entry(self.settings_tab, textvariable=self.model)
        self.model_entry.grid(row=3, column=1, sticky="ew", padx=(12, 0), pady=8)
        self.provider_help = ttk.Label(
            self.settings_tab,
            wraplength=760,
            foreground=COLORS["muted"],
        )
        self.provider_help.grid(row=4, column=0, columnspan=2, sticky="w", pady=(8, 14))
        ttk.Button(self.settings_tab, text="保存非敏感设置", command=self._save_settings).grid(row=5, column=0, columnspan=2, sticky="w")
        self._on_provider_changed()

    def _selected_mode(self) -> Mode:
        return MODE_BY_LABEL[self.mode.get()]

    def _selected_seedance_mode(self) -> SeedanceMode:
        return SEEDANCE_BY_LABEL[self.mode.get()]

    def _on_target_changed(self) -> None:
        if self.target.get() == "MiniMax H3":
            self.mode_box.configure(values=list(MODE_LABELS.values()))
            self.mode.set(MODE_LABELS[Mode.T2VA])
            self.duration_box.configure(values=tuple(str(value) for value in range(4, 16)))
            if self.duration.get() == "AUTO":
                self.duration.set("6")
            self.seedance_controls.grid_remove()
            self.seedance_controls_2.grid_remove()
            self.output_title.configure(text="4. MiniMax H3 规范提示词")
            self.footer_spec.configure(text="MiniMax H3：4–15 秒 · 24 FPS · 原生立体声音频")
        else:
            self.mode_box.configure(values=list(SEEDANCE_LABELS.values()))
            self.mode.set(SEEDANCE_LABELS[SeedanceMode.AUTO])
            self.duration_box.configure(values=("AUTO",) + tuple(str(value) for value in range(4, 16)))
            self.duration.set("AUTO")
            self.seedance_controls.grid()
            self.seedance_controls_2.grid()
            self.output_title.configure(text="4. Seedance 2.0 规范提示词")
            self.footer_spec.configure(text="Seedance 2.0：文字 / 图片 / 视频多模态提示词")
        self._on_mode_changed()

    def _on_mode_changed(self) -> None:
        self._active_asset = None
        self._clear_purpose_editor()
        if self.target.get() == "Seedance 2.0":
            mode = self._selected_seedance_mode()
            requirements = {
                SeedanceMode.AUTO: "根据口语意图与素材自动判断任务",
                SeedanceMode.T2V: "仅文字，不添加素材",
                SeedanceMode.I2V: "上传 1 张起始图片",
                SeedanceMode.FL_I2V: "依次上传首帧、尾帧两张图片",
                SeedanceMode.MULTI_REF: "最多 9 张图片、3 个视频，总数最多 12",
                SeedanceMode.VIDEO_EDIT: "第一个视频是被编辑源视频",
                SeedanceMode.VIDEO_EXTEND: "第一个视频是待向前或向后延长的源视频",
                SeedanceMode.TRACK_FILL: "至少两个视频，按添加顺序衔接",
                SeedanceMode.COMBINED: "第一个视频是编辑目标，其余素材提供参考",
            }[mode]
            self.mode_help.configure(text=f"{SEEDANCE_TITLES[mode]}：{requirements}")
            self.reference_syntax.set("火山官方中文（@图片1 / @视频1）" if self.output_language.get() == "中文" else "Seedance.nz 英文（@Image 1 / @Video 1）")
            self.assets.clear()
            self.asset_notes.clear()
            self.asset_purposes.clear()
            self.asset_custom_notes.clear()
            self._refresh_assets()
            return
        spec = MODE_SPECS[self._selected_mode()]
        requirements = []
        for label, limits in (("图片", spec.image_range), ("视频", spec.video_range)):
            if limits[1]:
                requirements.append(f"{label} {limits[0]}–{limits[1]} 个")
        suffix = "；" + "，".join(requirements) if requirements else "；无需素材"
        self.mode_help.configure(text=f"{spec.title}：{spec.summary}{suffix}")
        self.assets.clear()
        self.asset_notes.clear()
        self.asset_purposes.clear()
        self.asset_custom_notes.clear()
        self._refresh_assets()

    def _add_assets(self) -> None:
        if self.target.get() == "MiniMax H3":
            mode = self._selected_mode()
            no_assets = mode is Mode.T2VA
            allowed = IMAGE_SUFFIXES if mode is not Mode.REF2VA else IMAGE_SUFFIXES | VIDEO_SUFFIXES
        else:
            mode = self._selected_seedance_mode()
            no_assets = mode is SeedanceMode.T2V
            allowed = IMAGE_SUFFIXES | VIDEO_SUFFIXES
        if no_assets:
            messagebox.showinfo("无需素材", "文生视频模式不需要上传素材。")
            return
        allowed = sorted(allowed)
        paths = filedialog.askopenfilenames(title="选择参考素材", filetypes=[("支持的素材", " ".join(f"*{suffix}" for suffix in allowed)), ("所有文件", "*.*")])
        for raw in paths:
            path = Path(raw)
            if path not in self.assets:
                self.assets.append(path)
                defaults = self._default_asset_purposes(len(self.assets) - 1)
                self.asset_purposes[str(path)] = defaults
                self.asset_notes[str(path)] = "；".join(purpose for purpose in PURPOSE_OPTIONS if purpose in defaults)
        selected = self.assets[-1] if paths and self.assets else None
        self._refresh_assets(selected)

    def _default_asset_purposes(self, index: int) -> set[str]:
        if self.target.get() == "MiniMax H3":
            mode = self._selected_mode()
            if mode is Mode.I2VA:
                return {"作为起始画面"}
            if mode is Mode.FL2VA:
                return {"作为起始画面"} if index == 0 else {"作为结束画面"} if index == 1 else set()
            if mode is Mode.L2VA:
                return {"作为结束画面"}
            return set()
        mode = self._selected_seedance_mode()
        if mode is SeedanceMode.I2V:
            return {"作为起始画面"}
        if mode is SeedanceMode.FL_I2V:
            return {"作为起始画面"} if index == 0 else {"作为结束画面"} if index == 1 else set()
        is_first_video = media_kind(self.assets[index]) == "video" and not any(
            media_kind(path) == "video" for path in self.assets[:index]
        )
        if mode in {SeedanceMode.VIDEO_EDIT, SeedanceMode.COMBINED} and is_first_video:
            return {"作为待编辑视频"}
        if mode is SeedanceMode.VIDEO_EXTEND and is_first_video:
            return {"作为待延长视频"}
        if mode is SeedanceMode.TRACK_FILL:
            return {"作为轨道片段"}
        return set()

    def _remove_asset(self) -> None:
        self._save_asset_purposes()
        selected = self.asset_list.selection()
        if not selected:
            return
        index = self.asset_list.index(selected[0])
        path = self.assets.pop(index)
        self.asset_notes.pop(str(path), None)
        self.asset_purposes.pop(str(path), None)
        self.asset_custom_notes.pop(str(path), None)
        self._active_asset = None
        self._clear_purpose_editor()
        self._refresh_assets()

    def _on_asset_selected(self, _event=None) -> None:
        if self._refreshing_assets:
            return
        self._save_asset_purposes()
        selected = self.asset_list.selection()
        if not selected:
            self._active_asset = None
            self._clear_purpose_editor()
            return
        index = self.asset_list.index(selected[0])
        self._active_asset = self.assets[index]
        self._load_purpose_editor(self._active_asset)

    def _save_asset_purposes(self, _event=None) -> None:
        if self._active_asset is None or self._refreshing_assets:
            return
        key = str(self._active_asset)
        selected = {purpose for purpose, variable in self.purpose_vars.items() if variable.get()}
        custom_note = self.custom_purpose_editor.get().strip()
        self.asset_purposes[key] = selected
        self.asset_custom_notes[key] = custom_note
        notes = [purpose for purpose in PURPOSE_OPTIONS if purpose in selected]
        if self.custom_purpose_enabled.get() and custom_note:
            notes.append(custom_note)
        note = "；".join(notes)
        self.asset_notes[key] = note
        try:
            index = self.assets.index(self._active_asset)
            item = self.asset_list.get_children()[index]
        except (ValueError, IndexError):
            return
        values = list(self.asset_list.item(item, "values"))
        if len(values) == 3:
            values[2] = note
            self.asset_list.item(item, values=values)

    def _toggle_custom_purpose(self) -> None:
        if self._active_asset is None:
            self.custom_purpose_enabled.set(False)
            return
        if not self.custom_purpose_enabled.get():
            self.custom_purpose_editor.set("")
        self.custom_purpose_entry.configure(state="normal" if self.custom_purpose_enabled.get() else "disabled")
        self._save_asset_purposes()
        if self.custom_purpose_enabled.get():
            self.custom_purpose_entry.focus_set()

    def _set_purpose_controls_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for check in self.purpose_checks.values():
            check.configure(state=state)
        self.custom_purpose_check.configure(state=state)
        custom_state = "normal" if enabled and self.custom_purpose_enabled.get() else "disabled"
        self.custom_purpose_entry.configure(state=custom_state)

    def _clear_purpose_editor(self) -> None:
        for variable in self.purpose_vars.values():
            variable.set(False)
        self.custom_purpose_enabled.set(False)
        self.custom_purpose_editor.set("")
        self._layout_purpose_controls(None)
        self._set_purpose_controls_enabled(False)

    def _load_purpose_editor(self, path: Path) -> None:
        key = str(path)
        selected = self.asset_purposes.get(key, set())
        for purpose, variable in self.purpose_vars.items():
            variable.set(purpose in selected)
        custom_note = self.asset_custom_notes.get(key, "")
        self.custom_purpose_editor.set(custom_note)
        self.custom_purpose_enabled.set(bool(custom_note))
        self._layout_purpose_controls(path)
        self._set_purpose_controls_enabled(True)

    def _layout_purpose_controls(self, path: Path | None) -> None:
        for check in self.purpose_checks.values():
            check.grid_remove()
        self.custom_purpose_check.grid_remove()
        self.custom_purpose_entry.grid_remove()
        self.purpose_hint.grid_remove()
        if path is None:
            self.purpose_hint.configure(text="请先在上方素材表格中选择一项。")
            self.purpose_hint.grid(row=0, column=0, columnspan=4, sticky="w", pady=2)
            return
        try:
            index = self.assets.index(path)
            kind = media_kind(path)
        except (ValueError, IndexError):
            return
        mode = self._selected_mode() if self.target.get() == "MiniMax H3" else self._selected_seedance_mode()
        is_first_of_kind = not any(media_kind(previous) == kind for previous in self.assets[:index])
        visible = available_asset_purposes(self.target.get(), mode, kind, index, is_first_of_kind)
        for position, purpose in enumerate(visible):
            self.purpose_checks[purpose].grid(
                row=position // 4,
                column=position % 4,
                sticky="w",
                padx=(0, 8),
                pady=2,
            )
        custom_row = (len(visible) + 3) // 4
        self.custom_purpose_check.grid(row=custom_row, column=0, sticky="w", pady=(5, 0))
        self.custom_purpose_entry.grid(row=custom_row, column=1, columnspan=3, sticky="ew", padx=(6, 0), pady=(5, 0))

    def _refresh_assets(self, select_path: Path | None = None) -> None:
        self._refreshing_assets = True
        for item in self.asset_list.get_children():
            self.asset_list.delete(item)
        counters = {"image": 0, "video": 0}
        if self.target.get() == "Seedance 2.0":
            names = {"image": "图片", "video": "视频"}
        else:
            names = {"image": "图片", "video": "视频"}
        for path in self.assets:
            try:
                kind = media_kind(path)
                counters[kind] += 1
                if self.target.get() == "Seedance 2.0":
                    label = f"@{names[kind]}{counters[kind]}"
                else:
                    role = "参考图" if kind == "image" else "参考视频"
                    label = f"{role}{counters[kind]}"
                item = self.asset_list.insert("", "end", values=(label, path.name, self.asset_notes.get(str(path), "")))
                if select_path == path:
                    self.asset_list.selection_set(item)
                    self.asset_list.focus(item)
            except ValueError:
                self.asset_list.insert("", "end", values=("不支持", path.name, ""))
        self._refreshing_assets = False
        if select_path is not None:
            self._active_asset = select_path
            self._load_purpose_editor(select_path)

    def _generate(self) -> None:
        description = self.description.get("1.0", "end-1c").strip()
        if not description:
            messagebox.showerror("缺少描述", "请先用口语描述你想要的视频。")
            return
        config = ProviderConfig(self.provider.get(), self.api_key.get(), self.base_url.get(), self.model.get())
        if not config.resolved_key:
            self.tabs.select(self.settings_tab)
            messagebox.showerror("缺少 API Key", "请填写当前提示词模型供应商的 API Key，或配置对应环境变量。")
            return
        try:
            duration = 0 if self.duration.get() == "AUTO" else int(self.duration.get())
        except ValueError:
            messagebox.showerror("时长无效", "时长必须是 AUTO 或 4–15 之间的整数。")
            return
        is_h3 = self.target.get() == "MiniMax H3"
        mode = self._selected_mode() if is_h3 else self._selected_seedance_mode()
        errors = validate_inputs(mode, duration, self.assets) if is_h3 else validate_seedance_inputs(mode, duration, self.assets)
        if errors:
            messagebox.showerror("输入不符合目标模型规格", "\n".join(f"• {item}" for item in errors))
            return

        rewrite_mode = REWRITE_LABELS[self.rewrite_mode.get()]
        shot_count = 0 if self.shot_count.get() == "AUTO" else int(self.shot_count.get())
        if is_h3:
            system_prompt = build_system_prompt(mode, rewrite_mode, shot_count)
            user_prompt = build_user_prompt(
                mode, description, duration, self.aspect.get(), self.assets, self.asset_notes,
                rewrite_mode=rewrite_mode, shot_count=shot_count,
            )
            label_style = "h3"
        else:
            system_prompt = build_seedance_system_prompt(
                mode, rewrite_mode, shot_count, self.output_language.get(), self.complexity.get(),
                self._seedance_syntax_key(), self.subtitle_policy.get(), self.stability.get(),
            )
            user_prompt = build_seedance_user_prompt(
                mode, description, duration, self.aspect.get(), self.assets, self.asset_notes,
                self._seedance_syntax_key(),
            )
            label_style = self._seedance_syntax_key()
        self.generate_button.configure(state="disabled")
        self.status.set("正在理解描述和参考素材……")
        threading.Thread(
            target=self._run_request,
            args=(config, system_prompt, user_prompt, list(self.assets), mode, duration, label_style, is_h3),
            daemon=True,
        ).start()

    def _run_request(
        self, config: ProviderConfig, system_prompt: str, user_prompt: str, assets: list[Path],
        mode: Mode | SeedanceMode, duration: int, label_style: str, is_h3: bool,
    ) -> None:
        try:
            result = PromptLLMClient(config).optimize(system_prompt, user_prompt, assets, label_style)
            if is_h3:
                result = reorder_fields(mode, result)
                warnings = validate_output(mode, result, duration)
            else:
                warnings = []
                if any(marker in result for marker in ("integrated_multimodal_description:", "subject_definitions:", "[Shot 1]")):
                    warnings.append("输出疑似混入 MiniMax H3 格式，请重新生成。")
            self._result_queue.put(("success", (result, warnings)))
        except (APIError, OSError, ValueError) as exc:
            self._result_queue.put(("error", str(exc)))

    def _poll_result(self) -> None:
        try:
            kind, payload = self._result_queue.get_nowait()
        except queue.Empty:
            self.after(120, self._poll_result)
            return
        self.generate_button.configure(state="normal")
        if kind == "success":
            result, warnings = payload
            self.output.delete("1.0", "end")
            self.output.insert("1.0", result)
            if warnings:
                self.status.set(f"已生成，但检测到 {len(warnings)} 项格式提醒")
                messagebox.showwarning("格式校验提醒", "\n".join(f"• {item}" for item in warnings))
            else:
                self.status.set("已生成并通过本地格式校验")
        else:
            self.status.set("生成失败")
            messagebox.showerror("生成失败", str(payload))
        self.after(120, self._poll_result)

    def _copy_output(self) -> None:
        value = self.output.get("1.0", "end-1c").strip()
        if value:
            self.clipboard_clear()
            self.clipboard_append(value)
            self.status.set("提示词已复制")

    def _save_output(self) -> None:
        value = self.output.get("1.0", "end-1c").strip()
        if not value:
            return
        prefix = "H3" if self.target.get() == "MiniMax H3" else "Seedance-2.0"
        path = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("文本文件", "*.txt")], initialfile=f"{prefix}-{self.mode.get()}-prompt.txt")
        if path:
            Path(path).write_text(value, encoding="utf-8")
            self.status.set(f"已保存：{path}")

    def _save_settings(self) -> None:
        save_settings(self.provider.get(), self.base_url.get().strip(), self.model.get().strip())
        self.status.set("非敏感设置已保存；API Key 未写入磁盘")

    def _seedance_syntax_key(self) -> str:
        return "seedance_cn" if self.reference_syntax.get().startswith("火山官方") else "seedance_en"

    def _on_provider_changed(self) -> None:
        provider = self.provider.get()
        if provider == SEEDANCE_PROVIDER:
            self.base_url.set("https://api.seedance.nz/v1/chat/completions")
            self.model.set("bytedance/doubao-seed-evolving")
            self.base_url_entry.configure(state="disabled")
            self.model_entry.configure(state="disabled")
            self.provider_help.configure(
                text="Key 只用于提示词增强。固定调用 api.seedance.nz，视觉模型为 bytedance/doubao-seed-evolving；本地图片/视频先上传至该服务。环境变量：SEEDANCE_API_KEY。"
            )
        elif provider == WORKSHOP_PROVIDER:
            self.base_url.set("https://ai.t8star.org/v1/chat/completions")
            if self.model.get().strip() in {"", "bytedance/doubao-seed-evolving"}:
                self.model.set("gemini-3.5-flash")
            self.base_url_entry.configure(state="disabled")
            self.model_entry.configure(state="normal")
            self.provider_help.configure(
                text="Key 只用于提示词增强。固定调用 ai.t8star.org；默认 gemini-3.5-flash，也可填写该平台支持图片/视频理解的 Custom 模型。环境变量：T8STAR_API_KEY。"
            )
        else:
            if self.base_url.get().startswith(("https://api.seedance.nz", "https://ai.t8star.org")):
                self.base_url.set("")
            if self.model.get() in {"bytedance/doubao-seed-evolving", "gemini-3.5-flash"}:
                self.model.set("")
            self.base_url_entry.configure(state="normal")
            self.model_entry.configure(state="normal")
            self.provider_help.configure(
                text="填写兼容服务商的 Base URL 与视觉模型 ID。图片以 image_url Data URL 发送，视频以 video_url Data URL 发送；供应商必须支持完整视频理解。环境变量：OPENAI_API_KEY / OPENAI_BASE_URL。"
            )


def main() -> None:
    app = PromptStudio()
    app.mainloop()


if __name__ == "__main__":
    main()
