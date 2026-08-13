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
from .modes import AUDIO_SUFFIXES, IMAGE_SUFFIXES, MODE_SPECS, VIDEO_SUFFIXES, Mode, media_kind, validate_inputs
from .prompt_builder import build_system_prompt, build_user_prompt
from .seedance import (
    SEEDANCE_TITLES,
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


class PromptStudio(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("AI 视频提示词优化器")
        self.geometry("1220x840")
        self.minsize(1040, 720)
        self.configure(bg=COLORS["bg"])

        settings = load_settings()
        self.target = tk.StringVar(value="MiniMax H3")
        self.mode = tk.StringVar(value=Mode.T2VA.value)
        self.duration = tk.StringVar(value="6")
        self.aspect = tk.StringVar(value="16:9")
        self.rewrite_mode = tk.StringVar(value="balanced")
        self.shot_count = tk.StringVar(value="AUTO")
        self.provider = tk.StringVar(value=settings.get("provider", SEEDANCE_PROVIDER))
        self.api_key = tk.StringVar(value="")
        self.base_url = tk.StringVar(value=settings.get("base_url", ""))
        self.model = tk.StringVar(value=settings.get("model", ""))
        self.output_language = tk.StringVar(value="中文")
        self.complexity = tk.StringVar(value="AUTO")
        self.reference_syntax = tk.StringVar(value="火山官方（@图片N）")
        self.subtitle_policy = tk.StringVar(value="AUTO")
        self.stability = tk.StringVar(value="AUTO")
        self.status = tk.StringVar(value="就绪")
        self.assets: list[Path] = []
        self.asset_notes: dict[str, str] = {}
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
        ttk.Label(shell, text="AI 视频提示词优化器", style="Title.TLabel").pack(anchor="w")
        ttk.Label(shell, text="独立优化 MiniMax H3 与 Seedance 2.0 提示词；视觉模型只理解文字和素材，不负责生成视频。", style="Muted.TLabel").pack(anchor="w", pady=(2, 14))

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
        self.mode_box = ttk.Combobox(target_row, state="readonly", textvariable=self.mode, values=[mode.value for mode in Mode])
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
        ttk.Combobox(control_row, state="readonly", width=10, textvariable=self.rewrite_mode, values=("strict", "balanced", "creative")).pack(side="left", padx=(7, 20))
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
        ttk.Label(self.seedance_controls_2, text="引用语法", style="Card.TLabel").pack(side="left")
        ttk.Combobox(
            self.seedance_controls_2,
            state="readonly",
            width=24,
            textvariable=self.reference_syntax,
            values=("火山官方（@图片N）", "Seedance.nz（@Image N）"),
        ).pack(side="left", padx=(5, 14))
        ttk.Label(self.seedance_controls_2, text="稳定性", style="Card.TLabel").pack(side="left")
        ttk.Combobox(self.seedance_controls_2, state="readonly", width=8, textvariable=self.stability, values=("AUTO", "精简", "强约束")).pack(side="left", padx=5)

        ttk.Label(left, text="2. 用口语描述你想要的视频", style="Card.TLabel", font=("Segoe UI Semibold", 12)).grid(row=7, column=0, sticky="w", pady=(16, 7))
        self.description = tk.Text(left, height=9, wrap="word", relief="solid", borderwidth=1, font=("Segoe UI", 10), undo=True)
        self.description.grid(row=8, column=0, sticky="ew")
        self.description.insert("1.0", "示例：雨夜的便利店门口，一个女孩撑开透明雨伞，镜头缓慢后拉。不要旁白，只有雨声和轻柔钢琴。")

        asset_head = ttk.Frame(left, style="Card.TFrame")
        asset_head.grid(row=9, column=0, sticky="ew", pady=(16, 7))
        ttk.Label(asset_head, text="3. 添加参考素材", style="Card.TLabel", font=("Segoe UI Semibold", 12)).pack(side="left")
        ttk.Button(asset_head, text="添加", command=self._add_assets).pack(side="right")
        ttk.Button(asset_head, text="删除", command=self._remove_asset).pack(side="right", padx=6)
        ttk.Button(asset_head, text="用途说明", command=self._edit_note).pack(side="right")

        assets_frame = ttk.Frame(left, style="Card.TFrame")
        assets_frame.grid(row=10, column=0, sticky="nsew")
        assets_frame.columnconfigure(0, weight=1)
        assets_frame.rowconfigure(0, weight=1)
        self.asset_list = tk.Listbox(assets_frame, height=6, relief="solid", borderwidth=1, font=("Segoe UI", 9))
        self.asset_list.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(assets_frame, orient="vertical", command=self.asset_list.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.asset_list.configure(yscrollcommand=scrollbar.set)

        self.output_title = ttk.Label(right, text="H3 规范提示词", style="Card.TLabel", font=("Segoe UI Semibold", 12))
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
        return Mode(self.mode.get())

    def _selected_seedance_mode(self) -> SeedanceMode:
        return SeedanceMode(self.mode.get())

    def _on_target_changed(self) -> None:
        if self.target.get() == "MiniMax H3":
            self.mode_box.configure(values=[mode.value for mode in Mode])
            self.mode.set(Mode.T2VA.value)
            self.duration_box.configure(values=tuple(str(value) for value in range(4, 16)))
            if self.duration.get() == "AUTO":
                self.duration.set("6")
            self.seedance_controls.grid_remove()
            self.seedance_controls_2.grid_remove()
            self.output_title.configure(text="MiniMax H3 规范提示词")
            self.footer_spec.configure(text="MiniMax H3：4–15 秒 · 24 FPS · 原生立体声音频")
        else:
            self.mode_box.configure(values=[mode.value for mode in SeedanceMode])
            self.mode.set(SeedanceMode.AUTO.value)
            self.duration_box.configure(values=("AUTO",) + tuple(str(value) for value in range(4, 16)))
            self.duration.set("AUTO")
            self.seedance_controls.grid()
            self.seedance_controls_2.grid()
            self.output_title.configure(text="Seedance 2.0 规范提示词")
            self.footer_spec.configure(text="Seedance 2.0：文字 / 图片 / 视频 / 音频多模态提示词")
        self._on_mode_changed()

    def _on_mode_changed(self) -> None:
        if self.target.get() == "Seedance 2.0":
            mode = self._selected_seedance_mode()
            requirements = {
                SeedanceMode.AUTO: "根据口语意图与素材自动判断任务",
                SeedanceMode.T2V: "仅文字，不添加素材",
                SeedanceMode.I2V: "上传 1 张首帧图片",
                SeedanceMode.FL_I2V: "依次上传首帧、尾帧两张图片",
                SeedanceMode.MULTI_REF: "最多 9 图、3 视频、3 音频，总数最多 12",
                SeedanceMode.VIDEO_EDIT: "第一个视频是被编辑源视频",
                SeedanceMode.VIDEO_EXTEND: "第一个视频是待向前或向后延长的源视频",
                SeedanceMode.TRACK_FILL: "至少两个视频，按添加顺序衔接",
                SeedanceMode.COMBINED: "第一个视频是编辑目标，其余素材提供参考",
            }[mode]
            self.mode_help.configure(text=f"{SEEDANCE_TITLES[mode]}：{requirements}")
            self.reference_syntax.set("火山官方（@图片N）" if self.output_language.get() == "中文" else "Seedance.nz（@Image N）")
            self.assets.clear()
            self.asset_notes.clear()
            self._refresh_assets()
            return
        spec = MODE_SPECS[self._selected_mode()]
        requirements = []
        for label, limits in (("图片", spec.image_range), ("视频", spec.video_range), ("音频", spec.audio_range)):
            if limits[1]:
                requirements.append(f"{label} {limits[0]}–{limits[1]} 个")
        suffix = "；" + "，".join(requirements) if requirements else "；无需素材"
        self.mode_help.configure(text=f"{spec.title}：{spec.summary}{suffix}")
        self.assets.clear()
        self.asset_notes.clear()
        self._refresh_assets()

    def _add_assets(self) -> None:
        if self.target.get() == "MiniMax H3":
            mode = self._selected_mode()
            no_assets = mode is Mode.T2VA
            allowed = IMAGE_SUFFIXES if mode is not Mode.REF2VA else IMAGE_SUFFIXES | VIDEO_SUFFIXES | AUDIO_SUFFIXES
        else:
            mode = self._selected_seedance_mode()
            no_assets = mode is SeedanceMode.T2V
            allowed = IMAGE_SUFFIXES | VIDEO_SUFFIXES | AUDIO_SUFFIXES
        if no_assets:
            messagebox.showinfo("无需素材", "文生视频模式不需要上传素材。")
            return
        allowed = sorted(allowed)
        paths = filedialog.askopenfilenames(title="选择参考素材", filetypes=[("支持的素材", " ".join(f"*{suffix}" for suffix in allowed)), ("所有文件", "*.*")])
        for raw in paths:
            path = Path(raw)
            if path not in self.assets:
                self.assets.append(path)
        self._refresh_assets()

    def _remove_asset(self) -> None:
        selected = list(self.asset_list.curselection())
        for index in reversed(selected):
            path = self.assets.pop(index)
            self.asset_notes.pop(str(path), None)
        self._refresh_assets()

    def _edit_note(self) -> None:
        selected = self.asset_list.curselection()
        if len(selected) != 1:
            messagebox.showinfo("选择素材", "请先选择一个素材，再填写它的用途说明。")
            return
        path = self.assets[selected[0]]
        dialog = tk.Toplevel(self)
        dialog.title(f"素材用途：{path.name}")
        dialog.geometry("560x270")
        dialog.transient(self)
        dialog.grab_set()
        ttk.Label(dialog, text="说明要保留什么、素材扮演什么角色；音频请注明对白/音色/BGM/音效和原文。", wraplength=520).pack(anchor="w", padx=18, pady=(16, 8))
        editor = tk.Text(dialog, wrap="word", height=8, font=("Segoe UI", 10))
        editor.pack(fill="both", expand=True, padx=18)
        editor.insert("1.0", self.asset_notes.get(str(path), ""))

        def save_note() -> None:
            self.asset_notes[str(path)] = editor.get("1.0", "end-1c").strip()
            self._refresh_assets()
            dialog.destroy()

        ttk.Button(dialog, text="保存", style="Accent.TButton", command=save_note).pack(anchor="e", padx=18, pady=14)

    def _refresh_assets(self) -> None:
        self.asset_list.delete(0, "end")
        counters = {"image": 0, "video": 0, "audio": 0}
        if self.target.get() == "Seedance 2.0":
            names = {"image": "图片", "video": "视频", "audio": "音频"}
        else:
            names = {"image": "Picture", "video": "Video", "audio": "Audio"}
        for path in self.assets:
            try:
                kind = media_kind(path)
                counters[kind] += 1
                note = " · 已说明用途" if self.asset_notes.get(str(path), "").strip() else ""
                label = f"@{names[kind]}{counters[kind]}" if self.target.get() == "Seedance 2.0" else f"<{names[kind]} {counters[kind]}>"
                self.asset_list.insert("end", f"{label}  {path.name}{note}")
            except ValueError:
                self.asset_list.insert("end", f"不支持  {path.name}")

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

        rewrite_mode = self.rewrite_mode.get()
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
