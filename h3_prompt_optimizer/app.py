from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .client import APIError, MiniMaxClient, MiniMaxConfig
from .config import load_settings, save_settings
from .modes import AUDIO_SUFFIXES, IMAGE_SUFFIXES, MODE_SPECS, VIDEO_SUFFIXES, Mode, media_kind, validate_inputs
from .prompt_builder import build_system_prompt, build_user_prompt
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
        self.title("MiniMax H3 提示词优化器")
        self.geometry("1180x780")
        self.minsize(960, 680)
        self.configure(bg=COLORS["bg"])

        settings = load_settings()
        self.mode = tk.StringVar(value=Mode.T2VA.value)
        self.duration = tk.StringVar(value="6")
        self.aspect = tk.StringVar(value="16:9")
        self.rewrite_mode = tk.StringVar(value="balanced")
        self.shot_count = tk.StringVar(value="AUTO")
        self.api_key = tk.StringVar(value=os.environ.get("MINIMAX_API_KEY", ""))
        self.base_url = tk.StringVar(value=settings.get("base_url", "https://api.minimax.io/anthropic"))
        self.model = tk.StringVar(value=settings.get("model", "MiniMax-M3"))
        self.status = tk.StringVar(value="就绪")
        self.assets: list[Path] = []
        self.asset_notes: dict[str, str] = {}
        self._result_queue: queue.Queue[tuple[str, object]] = queue.Queue()

        self._configure_styles()
        self._build_ui()
        self._on_mode_changed()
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
        ttk.Label(shell, text="MiniMax H3 提示词优化器", style="Title.TLabel").pack(anchor="w")
        ttk.Label(shell, text="把口语创意和参考素材整理为官方 H3 Skill 格式；不直接生成视频。", style="Muted.TLabel").pack(anchor="w", pady=(2, 14))

        self.tabs = ttk.Notebook(shell)
        self.tabs.pack(fill="both", expand=True)
        self.create_tab = ttk.Frame(self.tabs, padding=14)
        self.settings_tab = ttk.Frame(self.tabs, padding=18)
        self.tabs.add(self.create_tab, text="创作")
        self.tabs.add(self.settings_tab, text="API 设置")
        self._build_create_tab()
        self._build_settings_tab()

        footer = ttk.Frame(shell)
        footer.pack(fill="x", pady=(10, 0))
        ttk.Label(footer, textvariable=self.status, style="Muted.TLabel").pack(side="left")
        ttk.Label(footer, text="官方规格：4–15 秒 · 24 FPS · 原生立体声音频", style="Muted.TLabel").pack(side="right")

    def _build_create_tab(self) -> None:
        self.create_tab.columnconfigure(0, weight=1)
        self.create_tab.columnconfigure(1, weight=1)
        self.create_tab.rowconfigure(0, weight=1)

        left = ttk.Frame(self.create_tab, style="Card.TFrame", padding=16)
        right = ttk.Frame(self.create_tab, style="Card.TFrame", padding=16)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        right.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(8, weight=1)
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)

        ttk.Label(left, text="1. 选择生成能力", style="Card.TLabel", font=("Segoe UI Semibold", 12)).grid(row=0, column=0, sticky="w")
        mode_box = ttk.Combobox(left, state="readonly", textvariable=self.mode, values=[mode.value for mode in Mode])
        mode_box.grid(row=1, column=0, sticky="ew", pady=(7, 4))
        mode_box.bind("<<ComboboxSelected>>", lambda _event: self._on_mode_changed())
        self.mode_help = ttk.Label(left, style="Card.TLabel", foreground=COLORS["muted"], wraplength=490)
        self.mode_help.grid(row=2, column=0, sticky="w", pady=(0, 12))

        settings_row = ttk.Frame(left, style="Card.TFrame")
        settings_row.grid(row=3, column=0, sticky="ew")
        ttk.Label(settings_row, text="时长（秒）", style="Card.TLabel").pack(side="left")
        ttk.Spinbox(settings_row, from_=4, to=15, increment=1, width=6, textvariable=self.duration).pack(side="left", padx=(7, 20))
        ttk.Label(settings_row, text="画幅", style="Card.TLabel").pack(side="left")
        ttk.Combobox(settings_row, state="readonly", width=8, textvariable=self.aspect, values=("21:9", "16:9", "4:3", "1:1", "3:4", "9:16")).pack(side="left", padx=7)

        control_row = ttk.Frame(left, style="Card.TFrame")
        control_row.grid(row=4, column=0, sticky="ew", pady=(10, 0))
        ttk.Label(control_row, text="改写强度", style="Card.TLabel").pack(side="left")
        ttk.Combobox(control_row, state="readonly", width=10, textvariable=self.rewrite_mode, values=("strict", "balanced", "creative")).pack(side="left", padx=(7, 20))
        ttk.Label(control_row, text="镜头数", style="Card.TLabel").pack(side="left")
        ttk.Combobox(control_row, state="readonly", width=7, textvariable=self.shot_count, values=("AUTO", "1", "2", "3", "4", "5", "6", "7", "8")).pack(side="left", padx=7)

        ttk.Label(left, text="2. 用口语描述你想要的视频", style="Card.TLabel", font=("Segoe UI Semibold", 12)).grid(row=5, column=0, sticky="w", pady=(16, 7))
        self.description = tk.Text(left, height=9, wrap="word", relief="solid", borderwidth=1, font=("Segoe UI", 10), undo=True)
        self.description.grid(row=6, column=0, sticky="ew")
        self.description.insert("1.0", "示例：雨夜的便利店门口，一个女孩撑开透明雨伞，镜头缓慢后拉。不要旁白，只有雨声和轻柔钢琴。")

        asset_head = ttk.Frame(left, style="Card.TFrame")
        asset_head.grid(row=7, column=0, sticky="ew", pady=(16, 7))
        ttk.Label(asset_head, text="3. 添加参考素材", style="Card.TLabel", font=("Segoe UI Semibold", 12)).pack(side="left")
        ttk.Button(asset_head, text="添加", command=self._add_assets).pack(side="right")
        ttk.Button(asset_head, text="删除", command=self._remove_asset).pack(side="right", padx=6)
        ttk.Button(asset_head, text="用途说明", command=self._edit_note).pack(side="right")

        assets_frame = ttk.Frame(left, style="Card.TFrame")
        assets_frame.grid(row=8, column=0, sticky="nsew")
        assets_frame.columnconfigure(0, weight=1)
        assets_frame.rowconfigure(0, weight=1)
        self.asset_list = tk.Listbox(assets_frame, height=6, relief="solid", borderwidth=1, font=("Segoe UI", 9))
        self.asset_list.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(assets_frame, orient="vertical", command=self.asset_list.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.asset_list.configure(yscrollcommand=scrollbar.set)

        ttk.Label(right, text="H3 规范提示词", style="Card.TLabel", font=("Segoe UI Semibold", 12)).grid(row=0, column=0, sticky="w")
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
        ttk.Label(self.settings_tab, text="MiniMax API Key").grid(row=0, column=0, sticky="w", pady=8)
        ttk.Entry(self.settings_tab, textvariable=self.api_key, show="•").grid(row=0, column=1, sticky="ew", padx=(12, 0), pady=8)
        ttk.Label(self.settings_tab, text="API Base URL").grid(row=1, column=0, sticky="w", pady=8)
        ttk.Entry(self.settings_tab, textvariable=self.base_url).grid(row=1, column=1, sticky="ew", padx=(12, 0), pady=8)
        ttk.Label(self.settings_tab, text="理解模型").grid(row=2, column=0, sticky="w", pady=8)
        ttk.Entry(self.settings_tab, textvariable=self.model).grid(row=2, column=1, sticky="ew", padx=(12, 0), pady=8)
        ttk.Label(
            self.settings_tab,
            text="推荐 MiniMax-M3：官方文档声明其支持文字、图片和视频输入。API Key 仅保留在本次运行内，不写入磁盘；也可设置 MINIMAX_API_KEY 环境变量。",
            wraplength=760,
            foreground=COLORS["muted"],
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 14))
        ttk.Button(self.settings_tab, text="保存非敏感设置", command=self._save_settings).grid(row=4, column=0, columnspan=2, sticky="w")

    def _selected_mode(self) -> Mode:
        return Mode(self.mode.get())

    def _on_mode_changed(self) -> None:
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
        mode = self._selected_mode()
        if mode is Mode.T2VA:
            messagebox.showinfo("无需素材", "文生视频模式不需要上传素材。")
            return
        allowed = sorted(IMAGE_SUFFIXES if mode is not Mode.REF2VA else IMAGE_SUFFIXES | VIDEO_SUFFIXES | AUDIO_SUFFIXES)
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
        names = {"image": "Picture", "video": "Video", "audio": "Audio"}
        for path in self.assets:
            try:
                kind = media_kind(path)
                counters[kind] += 1
                note = " · 已说明用途" if self.asset_notes.get(str(path), "").strip() else ""
                self.asset_list.insert("end", f"<{names[kind]} {counters[kind]}>  {path.name}{note}")
            except ValueError:
                self.asset_list.insert("end", f"不支持  {path.name}")

    def _generate(self) -> None:
        description = self.description.get("1.0", "end-1c").strip()
        if not description:
            messagebox.showerror("缺少描述", "请先用口语描述你想要的视频。")
            return
        if not self.api_key.get().strip():
            self.tabs.select(self.settings_tab)
            messagebox.showerror("缺少 API Key", "请填写 MiniMax API Key，或设置 MINIMAX_API_KEY 环境变量。")
            return
        try:
            duration = float(self.duration.get())
        except ValueError:
            messagebox.showerror("时长无效", "时长必须是 4–15 之间的数字。")
            return
        mode = self._selected_mode()
        errors = validate_inputs(mode, duration, self.assets)
        if errors:
            messagebox.showerror("输入不符合官方规格", "\n".join(f"• {item}" for item in errors))
            return

        rewrite_mode = self.rewrite_mode.get()
        shot_count = 0 if self.shot_count.get() == "AUTO" else int(self.shot_count.get())
        system_prompt = build_system_prompt(mode, rewrite_mode, shot_count)
        user_prompt = build_user_prompt(
            mode, description, duration, self.aspect.get(), self.assets, self.asset_notes,
            rewrite_mode=rewrite_mode, shot_count=shot_count,
        )
        config = MiniMaxConfig(self.api_key.get().strip(), self.base_url.get().strip(), self.model.get().strip())
        self.generate_button.configure(state="disabled")
        self.status.set("正在理解描述和参考素材……")
        threading.Thread(target=self._run_request, args=(config, system_prompt, user_prompt, list(self.assets), mode, duration), daemon=True).start()

    def _run_request(self, config: MiniMaxConfig, system_prompt: str, user_prompt: str, assets: list[Path], mode: Mode, duration: float) -> None:
        try:
            result = reorder_fields(mode, MiniMaxClient(config).optimize(system_prompt, user_prompt, assets))
            warnings = validate_output(mode, result, duration)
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
        path = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("文本文件", "*.txt")], initialfile=f"H3-{self.mode.get()}-prompt.txt")
        if path:
            Path(path).write_text(value, encoding="utf-8")
            self.status.set(f"已保存：{path}")

    def _save_settings(self) -> None:
        save_settings(self.base_url.get().strip(), self.model.get().strip())
        self.status.set("非敏感设置已保存；API Key 未写入磁盘")


def main() -> None:
    app = PromptStudio()
    app.mainloop()


if __name__ == "__main__":
    main()
