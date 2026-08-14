from __future__ import annotations

import queue
import threading
import tkinter as tk
import ctypes
import os
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from .client import (
    APIError,
    FASTAPI_PROVIDER,
    PromptLLMClient,
    ProviderConfig,
)
from .config import load_settings, save_settings
from .credentials import CredentialError, delete_api_key, load_api_key, save_api_key
from .history import HistoryRecord, HistoryStore
from .modes import IMAGE_SUFFIXES, MODE_LABELS, MODE_SPECS, VIDEO_SUFFIXES, Mode, media_kind, validate_inputs
from .prompt_builder import build_system_prompt, build_user_prompt
from .preview import HOVER_PREVIEW_SIZE, THUMBNAIL_SIZE, load_media_preview, open_media
from .seedance import (
    SEEDANCE_TITLES,
    SEEDANCE_LABELS,
    SeedanceMode,
    build_seedance_system_prompt,
    build_seedance_user_prompt,
    validate_seedance_inputs,
)
from .skill_loader import resource_path
from .validator import reorder_fields, validate_output


COLORS = {
    "bg": "#f3f5f9",
    "card": "#ffffff",
    "card_soft": "#f8fafc",
    "ink": "#172033",
    "muted": "#687386",
    "accent": "#635bff",
    "accent_hover": "#4f46e5",
    "accent_soft": "#eeecff",
    "nav": "#111827",
    "nav_muted": "#aeb8ca",
    "line": "#dde3ec",
    "warning": "#b45309",
    "danger": "#b42318",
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


def enable_high_dpi_support() -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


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
        self.title("AI邪修视频提示词优化器（尹晨俱乐部会员专用版）")
        self._configure_adaptive_window()
        self.configure(bg=COLORS["bg"])
        self._app_icon: ImageTk.PhotoImage | None = None
        self._apply_app_icon()

        settings = load_settings()
        legacy_provider = settings.get("provider", "") != FASTAPI_PROVIDER
        self.target = tk.StringVar(value="MiniMax H3")
        self.mode = tk.StringVar(value=MODE_LABELS[Mode.T2VA])
        self.duration = tk.StringVar(value="6")
        self.aspect = tk.StringVar(value="16:9")
        self.rewrite_mode = tk.StringVar(value="平衡优化")
        self.shot_count = tk.StringVar(value="AUTO")
        self.provider = tk.StringVar(value=FASTAPI_PROVIDER)
        self.api_key = tk.StringVar(value="")
        self.remember_api_key = tk.BooleanVar(value=bool(settings.get("remember_api_key", False)))
        self.base_url = tk.StringVar(value="" if legacy_provider else settings.get("base_url", ""))
        self.model = tk.StringVar(value="" if legacy_provider else settings.get("model", ""))
        self.output_language = tk.StringVar(value="中文")
        self.complexity = tk.StringVar(value="AUTO")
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
        self._thumbnail_images: list[ImageTk.PhotoImage] = []
        self._hover_preview: tk.Toplevel | None = None
        self._hover_preview_image: ImageTk.PhotoImage | None = None
        self._result_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self._output_cache = {"MiniMax H3": "", "Seedance 2.0": ""}
        self._active_output_target = self.target.get()
        self.history_store = HistoryStore()
        self._history_window: tk.Toplevel | None = None
        self._history_items: dict[str, str] = {}
        self._loaded_key_provider = ""
        self._contact_window: tk.Toplevel | None = None
        self._contact_qr_image: ImageTk.PhotoImage | None = None
        self.connection_status = tk.StringVar(value="尚未测试连接")
        self._testing_connection = False
        self._layout_mode = "wide"
        self._layout_after_id: str | None = None

        self._configure_styles()
        self._build_ui()
        self._on_target_changed()
        self.bind("<Configure>", self._schedule_responsive_layout)
        self.after(120, self._poll_result)

    def _configure_adaptive_window(self) -> None:
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        width = min(screen_width, min(1600, max(960, int(screen_width * 0.92))))
        height = min(screen_height, min(1000, max(680, int(screen_height * 0.88))))
        self.geometry(f"{width}x{height}+{max(0, (screen_width - width) // 2)}+{max(0, (screen_height - height) // 2)}")
        self.minsize(min(1040, screen_width), min(700, screen_height))

    def _apply_app_icon(self) -> None:
        try:
            with resource_path("app-icon.png").open("rb") as stream:
                self._app_icon = ImageTk.PhotoImage(Image.open(stream).convert("RGBA"))
            self.iconphoto(True, self._app_icon)
        except OSError:
            self._app_icon = None

    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 12), background=COLORS["bg"], foreground=COLORS["ink"])
        style.configure("TFrame", background=COLORS["bg"])
        style.configure("Card.TFrame", background=COLORS["card"])
        style.configure("Soft.TFrame", background=COLORS["card_soft"])
        style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["ink"])
        style.configure("Card.TLabel", background=COLORS["card"], foreground=COLORS["ink"])
        style.configure("Title.TLabel", background=COLORS["bg"], foreground=COLORS["ink"], font=("Segoe UI Semibold", 26))
        style.configure("CardTitle.TLabel", background=COLORS["card"], foreground=COLORS["ink"], font=("Segoe UI Semibold", 15))
        style.configure("Section.TLabel", background=COLORS["card"], foreground=COLORS["ink"], font=("Segoe UI Semibold", 13))
        style.configure("Muted.TLabel", background=COLORS["bg"], foreground=COLORS["muted"], font=("Segoe UI", 11))
        style.configure("CardMuted.TLabel", background=COLORS["card"], foreground=COLORS["muted"], font=("Segoe UI", 10))
        style.configure("Accent.TButton", font=("Segoe UI Semibold", 12), foreground="white", background=COLORS["accent"], borderwidth=0, padding=(20, 13))
        style.map("Accent.TButton", background=[("active", COLORS["accent_hover"]), ("disabled", "#aaa7d7")])
        style.configure("Secondary.TButton", font=("Segoe UI", 11), background=COLORS["card"], foreground=COLORS["ink"], bordercolor=COLORS["line"], padding=(16, 11))
        style.map("Secondary.TButton", background=[("active", COLORS["card_soft"])])
        style.configure("Header.TButton", font=("Segoe UI Semibold", 11), background="#ffffff", foreground=COLORS["nav"], borderwidth=0, padding=(18, 11))
        style.map("Header.TButton", background=[("active", COLORS["accent_soft"])], foreground=[("active", COLORS["accent_hover"])])
        style.configure("Danger.TButton", font=("Segoe UI", 11), background=COLORS["card"], foreground=COLORS["danger"], bordercolor=COLORS["line"], padding=(14, 10))
        style.map("Danger.TButton", background=[("active", "#fff1f0")])
        style.configure("TNotebook", background=COLORS["bg"], borderwidth=0, tabmargins=(0, 0, 0, 0))
        style.configure("TNotebook.Tab", font=("Segoe UI Semibold", 12), padding=(20, 13), background="#e6e9f0", foreground=COLORS["muted"])
        style.map("TNotebook.Tab", background=[("selected", COLORS["card"])], foreground=[("selected", COLORS["accent"])])
        style.configure("TCombobox", padding=(10, 9), fieldbackground=COLORS["card"], background=COLORS["card"], bordercolor=COLORS["line"], arrowcolor=COLORS["muted"])
        style.map("TCombobox", bordercolor=[("focus", COLORS["accent"])], fieldbackground=[("readonly", COLORS["card"])])
        style.configure("TEntry", padding=(11, 10), fieldbackground=COLORS["card"], bordercolor=COLORS["line"])
        style.map("TEntry", bordercolor=[("focus", COLORS["accent"])])
        style.configure("Treeview", font=("Segoe UI", 11), rowheight=38, background=COLORS["card"], fieldbackground=COLORS["card"], foreground=COLORS["ink"], bordercolor=COLORS["line"])
        style.map("Treeview", background=[("selected", COLORS["accent_soft"])], foreground=[("selected", COLORS["accent_hover"])])
        style.configure("Treeview.Heading", background=COLORS["card_soft"], foreground=COLORS["muted"], font=("Segoe UI Semibold", 11), padding=(10, 10), relief="flat")
        style.configure("TLabelframe", background=COLORS["card"], bordercolor=COLORS["line"], relief="solid")
        style.configure("TLabelframe.Label", background=COLORS["card"], foreground=COLORS["muted"], font=("Segoe UI Semibold", 11))
        style.configure("TCheckbutton", font=("Segoe UI", 11), background=COLORS["card"], foreground=COLORS["ink"], padding=(3, 5))
        style.configure("Horizontal.TProgressbar", background=COLORS["accent"], troughcolor=COLORS["accent_soft"], borderwidth=0)

    def _build_ui(self) -> None:
        self.header = tk.Frame(self, background=COLORS["nav"])
        self.header.pack(fill="x")
        header = self.header
        brand = tk.Frame(header, background=COLORS["nav"])
        brand.pack(side="left", fill="both", expand=True, padx=(28, 16), pady=(16, 14))
        title_row = tk.Frame(brand, background=COLORS["nav"])
        title_row.pack(anchor="w", fill="x")
        tk.Label(
            title_row,
            text="AI邪修视频提示词优化器",
            background=COLORS["nav"],
            foreground="white",
            font=("Segoe UI Semibold", 26),
        ).pack(side="left")
        tk.Label(
            title_row,
            text="尹晨俱乐部会员专用版",
            background=COLORS["accent"],
            foreground="white",
            font=("Segoe UI Semibold", 10),
            padx=10,
            pady=4,
        ).pack(side="left", padx=(14, 0), pady=(3, 0))
        tk.Label(
            brand,
            text="把口语创意与参考素材，整理成模型可直接使用的专业提示词",
            background=COLORS["nav"],
            foreground=COLORS["nav_muted"],
            font=("Segoe UI", 12),
        ).pack(anchor="w", pady=(4, 0))
        header_actions = tk.Frame(header, background=COLORS["nav"])
        header_actions.pack(side="right", padx=(10, 28), pady=(18, 14))
        action_top = tk.Frame(header_actions, background=COLORS["nav"])
        action_top.pack(anchor="e")
        contact = tk.Label(
            action_top,
            text="联系作者",
            background=COLORS["nav"],
            foreground="#c9c6ff",
            activebackground=COLORS["nav"],
            activeforeground="white",
            cursor="hand2",
            font=("Segoe UI Semibold", 10, "underline"),
            padx=4,
            pady=4,
        )
        contact.pack(side="right")
        contact.bind("<Button-1>", lambda _event: self._open_contact_window())
        tk.Label(
            action_top,
            text="作者：大师兄  ·",
            background=COLORS["nav"],
            foreground=COLORS["nav_muted"],
            font=("Segoe UI", 10),
        ).pack(side="right", padx=(0, 4))
        ttk.Button(
            header_actions,
            text="查看历史记录",
            style="Header.TButton",
            command=self._open_history_window,
        ).pack(anchor="e", pady=(10, 0))

        self.shell = ttk.Frame(self, padding=(24, 18, 24, 12))
        self.shell.pack(fill="both", expand=True)
        shell = self.shell

        self.tabs = ttk.Notebook(shell)
        self.tabs.pack(fill="both", expand=True)
        self.create_tab = ttk.Frame(self.tabs, padding=(0, 16, 0, 0))
        self.settings_tab = ttk.Frame(self.tabs, padding=(0, 16, 0, 0))
        self.tabs.add(self.create_tab, text="创作工作台")
        self.tabs.add(self.settings_tab, text="模型与 API 设置")
        self._build_create_tab()
        self._build_settings_tab()

        footer = ttk.Frame(shell)
        footer.pack(fill="x", pady=(10, 0))
        ttk.Label(footer, textvariable=self.status, style="Muted.TLabel").pack(side="left")
        self.footer_spec = ttk.Label(footer, text="MiniMax H3：4–15 秒 · 24 FPS · 原生立体声音频", style="Muted.TLabel")
        self.footer_spec.pack(side="right")

    def _schedule_responsive_layout(self, event: tk.Event) -> None:
        if event.widget is not self:
            return
        if self._layout_after_id is not None:
            self.after_cancel(self._layout_after_id)
        self._layout_after_id = self.after(100, self._apply_responsive_layout)

    def _apply_responsive_layout(self) -> None:
        self._layout_after_id = None
        width = self.winfo_width()
        next_mode = "compact" if width < 1220 else "wide"
        if next_mode == self._layout_mode:
            return
        self._layout_mode = next_mode
        if next_mode == "compact":
            self.create_tab.columnconfigure(1, weight=0)
            self.create_tab.rowconfigure(0, weight=1)
            self.create_tab.rowconfigure(1, weight=1)
            self.create_left.grid(row=0, column=0, sticky="nsew", padx=0, pady=(0, 8))
            self.create_right.grid(row=1, column=0, sticky="nsew", padx=0, pady=(8, 0))
            self.shell.configure(padding=(14, 12, 14, 10))
        else:
            self.create_tab.columnconfigure(1, weight=1)
            self.create_tab.rowconfigure(1, weight=0)
            self.create_left.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=0)
            self.create_right.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=0)
            self.shell.configure(padding=(24, 18, 24, 12))

    def _open_contact_window(self) -> None:
        if self._contact_window is not None and self._contact_window.winfo_exists():
            self._contact_window.deiconify()
            self._contact_window.lift()
            self._contact_window.focus_force()
            return

        window = tk.Toplevel(self)
        self._contact_window = window
        window.title("联系作者")
        window.geometry("520x680")
        window.resizable(False, False)
        window.configure(bg=COLORS["bg"])
        window.transient(self)
        window.attributes("-topmost", True)
        window.protocol("WM_DELETE_WINDOW", self._close_contact_window)

        shell = ttk.Frame(window, style="Card.TFrame", padding=24)
        shell.pack(fill="both", expand=True, padx=18, pady=18)
        ttk.Label(shell, text="联系作者", style="CardTitle.TLabel").pack()
        ttk.Label(shell, text="打开微信扫一扫，添加大师兄为好友", style="CardMuted.TLabel").pack(pady=(4, 16))

        try:
            with resource_path("author-wechat.jpg").open("rb") as stream:
                image = Image.open(stream).convert("RGB")
                image.thumbnail((440, 510), Image.Resampling.LANCZOS)
                self._contact_qr_image = ImageTk.PhotoImage(image)
        except OSError as exc:
            self._close_contact_window()
            messagebox.showerror("无法显示二维码", str(exc))
            return

        qr_frame = tk.Frame(shell, background="white", highlightthickness=1, highlightbackground=COLORS["line"])
        qr_frame.pack(pady=(0, 16))
        tk.Label(qr_frame, image=self._contact_qr_image, background="white").pack(padx=8, pady=8)
        ttk.Button(shell, text="关闭", style="Secondary.TButton", command=self._close_contact_window).pack()

        window.update_idletasks()
        if self.winfo_viewable() and self.winfo_width() > 1:
            x = self.winfo_rootx() + (self.winfo_width() - window.winfo_width()) // 2
            y = self.winfo_rooty() + (self.winfo_height() - window.winfo_height()) // 2
        else:
            x = (window.winfo_screenwidth() - window.winfo_width()) // 2
            y = (window.winfo_screenheight() - window.winfo_height()) // 2
        window.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _close_contact_window(self) -> None:
        if self._contact_window is not None:
            self._contact_window.destroy()
            self._contact_window = None
        self._contact_qr_image = None

    def _build_create_tab(self) -> None:
        self.create_tab.columnconfigure(0, weight=1)
        self.create_tab.columnconfigure(1, weight=1)
        self.create_tab.rowconfigure(0, weight=1)

        left = ttk.Frame(self.create_tab, style="Card.TFrame", padding=20)
        right = ttk.Frame(self.create_tab, style="Card.TFrame", padding=20)
        self.create_left = left
        self.create_right = right
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(12, weight=1)
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)

        ttk.Label(left, text="创作输入", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            left,
            text="选择模型和能力，写下你的创意，再添加模型需要理解的参考素材。",
            style="CardMuted.TLabel",
        ).grid(row=1, column=0, sticky="w", pady=(2, 16))
        ttk.Label(left, text="01  模型与生成能力", style="Section.TLabel").grid(row=2, column=0, sticky="w")
        target_row = ttk.Frame(left, style="Card.TFrame")
        target_row.grid(row=3, column=0, sticky="ew", pady=(8, 5))
        target_row.columnconfigure(0, weight=1)
        target_row.columnconfigure(1, weight=1)
        target_box = ttk.Combobox(target_row, state="readonly", textvariable=self.target, values=("MiniMax H3", "Seedance 2.0"))
        target_box.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        target_box.bind("<<ComboboxSelected>>", lambda _event: self._on_target_changed())
        self.mode_box = ttk.Combobox(target_row, state="readonly", textvariable=self.mode, values=list(MODE_LABELS.values()))
        self.mode_box.grid(row=0, column=1, sticky="ew", padx=(4, 0))
        self.mode_box.bind("<<ComboboxSelected>>", lambda _event: self._on_mode_changed())
        self.mode_help = ttk.Label(left, style="Card.TLabel", foreground=COLORS["muted"], wraplength=490)
        self.mode_help.grid(row=4, column=0, sticky="w", pady=(0, 14))

        settings_row = ttk.Frame(left, style="Card.TFrame")
        settings_row.grid(row=5, column=0, sticky="ew")
        ttk.Label(settings_row, text="时长（秒）", style="Card.TLabel").pack(side="left")
        self.duration_box = ttk.Combobox(settings_row, state="readonly", width=8, textvariable=self.duration, values=tuple(str(value) for value in range(4, 16)))
        self.duration_box.pack(side="left", padx=(7, 20))
        ttk.Label(settings_row, text="画幅", style="Card.TLabel").pack(side="left")
        ttk.Combobox(settings_row, state="readonly", width=8, textvariable=self.aspect, values=("21:9", "16:9", "4:3", "1:1", "3:4", "9:16")).pack(side="left", padx=7)

        control_row = ttk.Frame(left, style="Card.TFrame")
        control_row.grid(row=6, column=0, sticky="ew", pady=(10, 0))
        ttk.Label(control_row, text="改写强度", style="Card.TLabel").pack(side="left")
        ttk.Combobox(control_row, state="readonly", width=10, textvariable=self.rewrite_mode, values=tuple(REWRITE_LABELS)).pack(side="left", padx=(7, 20))
        ttk.Label(control_row, text="镜头数", style="Card.TLabel").pack(side="left")
        ttk.Combobox(control_row, state="readonly", width=7, textvariable=self.shot_count, values=("AUTO",) + tuple(str(value) for value in range(1, 21))).pack(side="left", padx=7)

        self.seedance_controls = ttk.Frame(left, style="Card.TFrame")
        self.seedance_controls.grid(row=7, column=0, sticky="ew", pady=(8, 0))
        ttk.Label(self.seedance_controls, text="语言", style="Card.TLabel").pack(side="left")
        ttk.Combobox(self.seedance_controls, state="readonly", width=7, textvariable=self.output_language, values=("中文", "English")).pack(side="left", padx=(5, 10))
        ttk.Label(self.seedance_controls, text="结构", style="Card.TLabel").pack(side="left")
        ttk.Combobox(self.seedance_controls, state="readonly", width=7, textvariable=self.complexity, values=("AUTO", "简单", "复杂")).pack(side="left", padx=(5, 10))
        ttk.Label(self.seedance_controls, text="字幕", style="Card.TLabel").pack(side="left")
        ttk.Combobox(self.seedance_controls, state="readonly", width=9, textvariable=self.subtitle_policy, values=("AUTO", "不要字幕", "需要字幕", "保留原要求")).pack(side="left", padx=5)

        self.seedance_controls_2 = ttk.Frame(left, style="Card.TFrame")
        self.seedance_controls_2.grid(row=8, column=0, sticky="ew", pady=(8, 0))
        ttk.Label(self.seedance_controls_2, text="稳定性", style="Card.TLabel").pack(side="left")
        ttk.Combobox(self.seedance_controls_2, state="readonly", width=8, textvariable=self.stability, values=("AUTO", "精简", "强约束")).pack(side="left", padx=5)
        ttk.Label(
            self.seedance_controls_2,
            text="素材固定使用官方编号：@图片1 / @视频1",
            style="Card.TLabel",
            foreground=COLORS["muted"],
        ).pack(side="left", padx=(16, 0))

        ttk.Label(left, text="02  用口语描述目标视频", style="Section.TLabel").grid(row=9, column=0, sticky="w", pady=(18, 8))
        self.description = tk.Text(
            left,
            height=8,
            wrap="word",
            relief="flat",
            borderwidth=0,
            highlightthickness=1,
            highlightbackground=COLORS["line"],
            highlightcolor=COLORS["accent"],
            background=COLORS["card_soft"],
            foreground=COLORS["ink"],
            insertbackground=COLORS["accent"],
            padx=12,
            pady=10,
            font=("Segoe UI", 12),
            undo=True,
        )
        self.description.grid(row=10, column=0, sticky="ew")
        self.description.insert("1.0", "示例：雨夜的便利店门口，一个女孩撑开透明雨伞，镜头缓慢后拉。不要旁白，只有雨声和轻柔钢琴。")

        asset_head = ttk.Frame(left, style="Card.TFrame")
        asset_head.grid(row=11, column=0, sticky="ew", pady=(18, 8))
        ttk.Label(asset_head, text="03  参考素材与用途", style="Section.TLabel").pack(side="left")
        ttk.Button(asset_head, text="＋ 添加素材", style="Secondary.TButton", command=self._add_assets).pack(side="right")
        ttk.Button(asset_head, text="删除", style="Danger.TButton", command=self._remove_asset).pack(side="right", padx=7)

        assets_frame = ttk.Frame(left, style="Card.TFrame")
        assets_frame.grid(row=12, column=0, sticky="nsew")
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

        preview_box = ttk.LabelFrame(assets_frame, text="素材预览（悬停放大，单击打开/播放）", padding=(7, 5))
        preview_box.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(7, 0))
        preview_box.columnconfigure(0, weight=1)
        self.preview_canvas = tk.Canvas(
            preview_box,
            height=THUMBNAIL_SIZE[1] + 34,
            background=COLORS["card"],
            highlightthickness=0,
        )
        self.preview_canvas.grid(row=0, column=0, sticky="ew")
        preview_scrollbar = ttk.Scrollbar(preview_box, orient="horizontal", command=self.preview_canvas.xview)
        preview_scrollbar.grid(row=1, column=0, sticky="ew")
        self.preview_canvas.configure(xscrollcommand=preview_scrollbar.set)
        self.preview_strip = ttk.Frame(self.preview_canvas, style="Card.TFrame")
        self.preview_window = self.preview_canvas.create_window((0, 0), window=self.preview_strip, anchor="nw")
        self.preview_strip.bind("<Configure>", self._sync_preview_scrollregion)
        self.preview_canvas.bind("<Configure>", self._sync_preview_width)

        purpose_box = ttk.LabelFrame(assets_frame, text="所选素材用途（可多选）", padding=(8, 5))
        purpose_box.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(7, 0))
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

        self.output_title = ttk.Label(right, text="MiniMax H3 规范提示词", style="CardTitle.TLabel")
        self.output_title.grid(row=0, column=0, sticky="w")
        output_frame = ttk.Frame(right, style="Card.TFrame")
        output_frame.grid(row=1, column=0, sticky="nsew", pady=(7, 10))
        output_frame.rowconfigure(0, weight=1)
        output_frame.columnconfigure(0, weight=1)
        self.output = tk.Text(
            output_frame,
            wrap="word",
            relief="flat",
            borderwidth=0,
            highlightthickness=1,
            highlightbackground=COLORS["line"],
            highlightcolor=COLORS["accent"],
            background=COLORS["card_soft"],
            foreground=COLORS["ink"],
            insertbackground=COLORS["accent"],
            padx=14,
            pady=12,
            font=("Cascadia Mono", 12),
            undo=True,
        )
        self.output.grid(row=0, column=0, sticky="nsew")
        self.progress_overlay = ttk.Frame(output_frame, style="Card.TFrame", padding=24)
        self.progress_message = ttk.Label(
            self.progress_overlay,
            text="正在分析描述和参考素材……",
            style="Card.TLabel",
            font=("Segoe UI Semibold", 14),
        )
        self.progress_message.pack(pady=(0, 12))
        self.progress_bar = ttk.Progressbar(self.progress_overlay, mode="indeterminate", length=330)
        self.progress_bar.pack()
        ttk.Label(
            self.progress_overlay,
            text="视觉模型正在理解素材并整理官方提示词格式，请稍候。",
            style="Card.TLabel",
            foreground=COLORS["muted"],
        ).pack(pady=(9, 0))
        button_row = ttk.Frame(right, style="Card.TFrame")
        button_row.grid(row=2, column=0, sticky="ew")
        self.generate_button = ttk.Button(button_row, text="生成规范提示词", style="Accent.TButton", command=self._generate)
        self.generate_button.pack(side="right")
        ttk.Button(button_row, text="复制提示词", style="Secondary.TButton", command=self._copy_output).pack(side="right", padx=8)
        ttk.Button(button_row, text="导出 TXT", style="Secondary.TButton", command=self._save_output).pack(side="right")

    def _build_settings_tab(self) -> None:
        self.settings_tab.columnconfigure(0, weight=3)
        self.settings_tab.rowconfigure(0, weight=1)

        settings_canvas = tk.Canvas(
            self.settings_tab,
            background=COLORS["bg"],
            highlightthickness=0,
            borderwidth=0,
        )
        settings_scrollbar = ttk.Scrollbar(
            self.settings_tab, orient="vertical", command=settings_canvas.yview
        )
        settings_canvas.configure(yscrollcommand=settings_scrollbar.set)
        settings_canvas.grid(row=0, column=0, sticky="nsew")
        settings_scrollbar.grid(row=0, column=1, sticky="ns")
        settings_content = ttk.Frame(settings_canvas)
        settings_content.columnconfigure(0, weight=3)
        settings_content.columnconfigure(1, weight=2)
        content_window = settings_canvas.create_window((0, 0), window=settings_content, anchor="nw")
        settings_content.bind(
            "<Configure>",
            lambda _event: settings_canvas.configure(scrollregion=settings_canvas.bbox("all")),
        )
        settings_canvas.bind(
            "<Configure>",
            lambda event: settings_canvas.itemconfigure(content_window, width=event.width),
        )

        card = ttk.Frame(settings_content, style="Card.TFrame", padding=28)
        card.grid(row=0, column=0, sticky="new", padx=(0, 8), pady=8)
        card.columnconfigure(1, weight=1)
        ttk.Label(card, text="模型连接设置", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(
            card,
            text="推荐使用 gemini-3.5-flash。必须接入能够识别图片和视频的多模态视觉模型；这里不会调用视频生成接口。",
            style="CardMuted.TLabel",
            foreground=COLORS["warning"],
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(3, 20))
        ttk.Label(card, text="接口类型", style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=9)
        ttk.Label(
            card,
            text="OpenAI 兼容 FastAPI",
            style="Section.TLabel",
        ).grid(row=2, column=1, sticky="w", padx=(18, 0), pady=9)
        ttk.Label(card, text="API Key", style="Card.TLabel").grid(row=3, column=0, sticky="w", pady=9)
        api_key_row = ttk.Frame(card, style="Card.TFrame")
        api_key_row.grid(row=3, column=1, sticky="ew", padx=(18, 0), pady=9)
        api_key_row.columnconfigure(0, weight=1)
        self.api_key_entry = ttk.Entry(api_key_row, textvariable=self.api_key, show="•")
        self.api_key_entry.grid(row=0, column=0, sticky="ew")
        ttk.Checkbutton(
            api_key_row,
            text="记住 API Key",
            variable=self.remember_api_key,
        ).grid(row=0, column=1, padx=(12, 0))
        ttk.Label(card, text="FastAPI Base URL", style="Card.TLabel").grid(row=4, column=0, sticky="w", pady=9)
        self.base_url_entry = ttk.Entry(card, textvariable=self.base_url)
        self.base_url_entry.grid(row=4, column=1, sticky="ew", padx=(18, 0), pady=9)
        ttk.Label(card, text="视觉模型 ID", style="Card.TLabel").grid(row=5, column=0, sticky="w", pady=9)
        self.model_entry = ttk.Entry(card, textvariable=self.model)
        self.model_entry.grid(row=5, column=1, sticky="ew", padx=(18, 0), pady=9)
        if not self.model.get():
            self.model.set("gemini-3.5-flash")
        self.provider_help = ttk.Label(
            card,
            style="CardMuted.TLabel",
            wraplength=650,
            foreground=COLORS["muted"],
        )
        self.provider_help.grid(row=6, column=0, columnspan=2, sticky="w", pady=(14, 20))
        action_row = ttk.Frame(card, style="Card.TFrame")
        action_row.grid(row=7, column=0, columnspan=2, sticky="ew")
        ttk.Label(action_row, textvariable=self.connection_status, style="CardMuted.TLabel").pack(side="left")
        ttk.Button(action_row, text="保存连接设置", style="Accent.TButton", command=self._save_settings).pack(side="right")
        self.test_connection_button = ttk.Button(
            action_row, text="测试连接", style="Secondary.TButton", command=self._test_connection
        )
        self.test_connection_button.pack(side="right", padx=(0, 10))

        runninghub_card = ttk.Frame(settings_content, style="Card.TFrame", padding=28)
        runninghub_card.grid(row=0, column=1, sticky="new", padx=(8, 0), pady=8)
        runninghub_card.columnconfigure(1, weight=1)
        ttk.Label(
            runninghub_card,
            text="RunningHub 企业共享 API 配置参考",
            style="CardTitle.TLabel",
        ).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(
            runninghub_card,
            text="如果你正在使用 AI邪修工具箱，并且已经开通 RunningHub 会员套餐，可以使用 RunningHub 提供的企业级共享 API 作为本软件的多模态视觉模型接口。",
            style="CardMuted.TLabel",
            foreground=COLORS["ink"],
            wraplength=500,
            justify="left",
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 14))

        runninghub_fields = (
            ("接口类型", "OpenAI 兼容 FastAPI"),
            ("国际站 Base URL", "https://llm.runninghub.ai/v1"),
            ("推荐视觉模型 ID", "google/gemini-3.6-flash"),
            ("API Key", "填写你在 RunningHub 企业共享 API 页面获得的 API Key，不要添加 Bearer 前缀"),
        )
        for offset, (label, value) in enumerate(runninghub_fields, start=2):
            ttk.Label(runninghub_card, text=label, style="Card.TLabel").grid(
                row=offset, column=0, sticky="nw", pady=5
            )
            ttk.Label(
                runninghub_card,
                text=value,
                style="Card.TLabel",
                foreground=COLORS["accent_hover"] if "URL" in label or "模型" in label else COLORS["ink"],
                wraplength=360,
                justify="left",
            ).grid(row=offset, column=1, sticky="w", padx=(18, 0), pady=5)

        ttk.Label(
            runninghub_card,
            text="填写完成后，先点击“测试连接”。测试成功即表示地址、API Key、模型 ID、OpenAI 兼容返回格式和图片多模态能力均可正常使用。",
            style="CardMuted.TLabel",
            foreground=COLORS["muted"],
            wraplength=500,
            justify="left",
        ).grid(row=6, column=0, columnspan=2, sticky="w", pady=(12, 0))
        self._on_provider_changed()
        self._load_saved_api_key()

    def _selected_mode(self) -> Mode:
        return MODE_BY_LABEL[self.mode.get()]

    def _selected_seedance_mode(self) -> SeedanceMode:
        return SEEDANCE_BY_LABEL[self.mode.get()]

    def _on_target_changed(self) -> None:
        selected_target = self.target.get()
        if hasattr(self, "output"):
            if self._active_output_target != selected_target:
                self._output_cache[self._active_output_target] = self.output.get("1.0", "end-1c").strip()
            self._active_output_target = selected_target
            self.output.delete("1.0", "end")
            cached_output = self._output_cache[selected_target]
            if cached_output:
                self.output.insert("1.0", cached_output)
        if self.target.get() == "MiniMax H3":
            self.mode_box.configure(values=list(MODE_LABELS.values()))
            self.mode.set(MODE_LABELS[Mode.T2VA])
            self.duration_box.configure(values=tuple(str(value) for value in range(4, 16)))
            if self.duration.get() == "AUTO":
                self.duration.set("6")
            self.seedance_controls.grid_remove()
            self.seedance_controls_2.grid_remove()
            self.output_title.configure(text="MiniMax H3 规范提示词")
            self.footer_spec.configure(text="MiniMax H3：4–15 秒 · 24 FPS · 原生立体声音频")
        else:
            self.mode_box.configure(values=list(SEEDANCE_LABELS.values()))
            self.mode.set(SEEDANCE_LABELS[SeedanceMode.AUTO])
            self.duration_box.configure(values=("AUTO",) + tuple(str(value) for value in range(4, 16)))
            self.duration.set("AUTO")
            self.seedance_controls.grid()
            self.seedance_controls_2.grid()
            self.output_title.configure(text="Seedance 2.0 规范提示词")
            self.footer_spec.configure(text="Seedance 2.0：文字 / 图片 / 视频多模态提示词")
        self.status.set(f"已切换到 {selected_target}，参数和生成结果彼此独立")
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

    def _sync_preview_scrollregion(self, _event=None) -> None:
        self.preview_canvas.configure(scrollregion=self.preview_canvas.bbox("all"))

    def _sync_preview_width(self, event) -> None:
        requested_width = self.preview_strip.winfo_reqwidth()
        self.preview_canvas.itemconfigure(self.preview_window, width=max(event.width, requested_width))

    def _refresh_previews(self) -> None:
        self._hide_hover_preview()
        for child in self.preview_strip.winfo_children():
            child.destroy()
        self._thumbnail_images.clear()
        if not self.assets:
            ttk.Label(
                self.preview_strip,
                text="添加图片或视频后，这里会显示缩略图。",
                style="Card.TLabel",
                foreground=COLORS["muted"],
            ).pack(side="left", padx=8, pady=8)
            return
        for path in self.assets:
            card = ttk.Frame(self.preview_strip, style="Card.TFrame", padding=(3, 2))
            card.pack(side="left", padx=(0, 8))
            photo = ImageTk.PhotoImage(load_media_preview(path))
            self._thumbnail_images.append(photo)
            preview = ttk.Label(card, image=photo, cursor="hand2")
            preview.pack()
            preview.bind("<Enter>", lambda event, item=path: self._show_hover_preview(event, item))
            preview.bind("<Leave>", lambda _event: self._hide_hover_preview())
            preview.bind("<Button-1>", lambda _event, item=path: self._open_preview_media(item))
            caption = path.name if len(path.name) <= 18 else f"{path.name[:15]}…"
            ttk.Label(card, text=caption, style="Card.TLabel").pack(pady=(3, 0))

    def _show_hover_preview(self, event, path: Path) -> None:
        self._hide_hover_preview()
        window = tk.Toplevel(self)
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        image = ImageTk.PhotoImage(load_media_preview(path, HOVER_PREVIEW_SIZE))
        tk.Label(window, image=image, background=COLORS["ink"], borderwidth=2, relief="solid").pack()
        window.geometry(f"+{event.x_root + 18}+{max(20, event.y_root - HOVER_PREVIEW_SIZE[1] // 2)}")
        self._hover_preview = window
        self._hover_preview_image = image

    def _hide_hover_preview(self) -> None:
        if self._hover_preview is not None:
            self._hover_preview.destroy()
            self._hover_preview = None
            self._hover_preview_image = None

    def _open_preview_media(self, path: Path) -> None:
        try:
            if open_media(path):
                self.status.set(f"已使用系统默认程序打开：{path.name}")
            else:
                self.status.set("已取消打开素材")
        except OSError as exc:
            messagebox.showerror("无法打开素材", str(exc))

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
        self._refresh_previews()
        if select_path is not None:
            self._active_asset = select_path
            self._load_purpose_editor(select_path)

    def _generate(self) -> None:
        description = self.description.get("1.0", "end-1c").strip()
        if not description:
            messagebox.showerror("缺少描述", "请先用口语描述你想要的视频。")
            return
        config = ProviderConfig(self.provider.get(), self.api_key.get(), self.base_url.get(), self.model.get())
        try:
            resolved_key = config.resolved_key
        except APIError as exc:
            self.tabs.select(self.settings_tab)
            messagebox.showerror("API Key 格式错误", str(exc))
            return
        if not resolved_key:
            self.tabs.select(self.settings_tab)
            messagebox.showerror("缺少 API Key", "请填写当前提示词模型供应商的 API Key，或配置对应环境变量。")
            return
        try:
            duration = 0 if self.duration.get() == "AUTO" else int(self.duration.get())
        except ValueError:
            messagebox.showerror("时长无效", "时长必须是 AUTO 或 4–15 之间的整数。")
            return
        is_h3 = self.target.get() == "MiniMax H3"
        target_name = self.target.get()
        mode = self._selected_mode() if is_h3 else self._selected_seedance_mode()
        mode_name = MODE_LABELS[mode] if is_h3 else SEEDANCE_TITLES[mode]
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
                self.subtitle_policy.get(), self.stability.get(),
            )
            user_prompt = build_seedance_user_prompt(
                mode, description, duration, self.aspect.get(), self.assets, self.asset_notes,
            )
            label_style = "seedance"
        self.generate_button.configure(state="disabled")
        self.status.set("正在理解描述和参考素材……")
        self._show_generation_progress()
        threading.Thread(
            target=self._run_request,
            args=(
                config, system_prompt, user_prompt, list(self.assets), mode, duration, label_style, is_h3,
                target_name, mode_name, description, self.duration.get(), self.aspect.get(),
            ),
            daemon=True,
        ).start()

    def _run_request(
        self, config: ProviderConfig, system_prompt: str, user_prompt: str, assets: list[Path],
        mode: Mode | SeedanceMode, duration: int, label_style: str, is_h3: bool, target_name: str,
        mode_name: str, description: str, duration_label: str, aspect_ratio: str,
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
            history_context = (mode_name, description, duration_label, aspect_ratio)
            self._result_queue.put(("success", (target_name, result, warnings, history_context)))
        except (APIError, OSError, ValueError) as exc:
            self._result_queue.put(("error", (target_name, str(exc))))

    def _poll_result(self) -> None:
        try:
            kind, payload = self._result_queue.get_nowait()
        except queue.Empty:
            self.after(120, self._poll_result)
            return
        if kind.startswith("connection_"):
            self._testing_connection = False
            self.test_connection_button.configure(state="normal", text="测试连接")
            if kind == "connection_success":
                self.connection_status.set("✓ 连接正常，图片多模态测试已通过")
                self.status.set("API 连通测试成功")
                messagebox.showinfo(
                    "连接测试成功",
                    "API 地址、API Key、模型 ID 和 OpenAI 兼容返回格式均正常，图片多模态请求已通过。\n\n"
                    "视频理解能力仍需确认所选模型及接口服务明确支持 video_url 输入。",
                )
            else:
                self.connection_status.set("连接测试失败，请检查配置")
                self.status.set("API 连通测试失败")
                messagebox.showerror("连接测试失败", str(payload))
            self.after(120, self._poll_result)
            return
        self.generate_button.configure(state="normal")
        self._hide_generation_progress()
        if kind == "success":
            target_name, result, warnings, history_context = payload
            mode_name, description, duration_label, aspect_ratio = history_context
            self._output_cache[target_name] = result
            history_error = ""
            try:
                self.history_store.add(
                    target_name, mode_name, description, result, duration_label, aspect_ratio
                )
                self._refresh_history_list()
            except OSError as exc:
                history_error = str(exc)
            if self.target.get() == target_name:
                self.output.delete("1.0", "end")
                self.output.insert("1.0", result)
            if warnings:
                self.status.set(f"{target_name} 已生成，但检测到 {len(warnings)} 项格式提醒")
                messagebox.showwarning(f"{target_name} 格式校验提醒", "\n".join(f"• {item}" for item in warnings))
            else:
                suffix = "；切回该模型即可查看" if self.target.get() != target_name else ""
                self.status.set(f"{target_name} 已生成并通过本地格式校验{suffix}")
            if history_error:
                messagebox.showwarning("历史记录保存失败", f"提示词已生成，但无法写入本地历史记录：\n{history_error}")
        else:
            target_name, error = payload
            self.status.set(f"{target_name} 生成失败")
            messagebox.showerror(f"{target_name} 生成失败", error)
        self.after(120, self._poll_result)

    def _show_generation_progress(self) -> None:
        self.progress_message.configure(text="正在分析描述和参考素材……")
        self.progress_overlay.place(relx=0.5, rely=0.5, anchor="center")
        self.progress_overlay.lift()
        self.progress_bar.start(12)

    def _hide_generation_progress(self) -> None:
        self.progress_bar.stop()
        self.progress_overlay.place_forget()

    def _copy_output(self) -> None:
        value = self.output.get("1.0", "end-1c").strip()
        if value:
            self.clipboard_clear()
            self.clipboard_append(value)
            self.status.set("提示词已复制")

    def _open_history_window(self) -> None:
        if self._history_window is not None and self._history_window.winfo_exists():
            self._history_window.deiconify()
            self._history_window.lift()
            self._history_window.focus_force()
            self._refresh_history_list()
            return

        window = tk.Toplevel(self)
        self._history_window = window
        window.title("提示词历史记录")
        window.geometry("1060x660")
        window.minsize(860, 520)
        window.configure(bg=COLORS["bg"])
        window.transient(self)
        window.protocol("WM_DELETE_WINDOW", self._close_history_window)

        shell = ttk.Frame(window, padding=18)
        shell.pack(fill="both", expand=True)
        ttk.Label(shell, text="提示词历史记录", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            shell,
            text="历史记录仅保存在本机；可搜索原始描述或提示词正文。",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(0, 14))

        filters = ttk.Frame(shell)
        filters.pack(fill="x", pady=(0, 10))
        self.history_keyword = tk.StringVar(value="")
        self.history_target = tk.StringVar(value="全部模型")
        self.history_sort = tk.StringVar(value="最新优先")
        ttk.Label(filters, text="关键词").pack(side="left")
        search_entry = ttk.Entry(filters, textvariable=self.history_keyword, width=34)
        search_entry.pack(side="left", padx=(7, 16))
        search_entry.bind("<Return>", lambda _event: self._refresh_history_list())
        ttk.Label(filters, text="模型").pack(side="left")
        target_box = ttk.Combobox(
            filters,
            state="readonly",
            width=14,
            textvariable=self.history_target,
            values=("全部模型", "MiniMax H3", "Seedance 2.0"),
        )
        target_box.pack(side="left", padx=(7, 16))
        target_box.bind("<<ComboboxSelected>>", lambda _event: self._refresh_history_list())
        ttk.Label(filters, text="日期排序").pack(side="left")
        sort_box = ttk.Combobox(
            filters,
            state="readonly",
            width=10,
            textvariable=self.history_sort,
            values=("最新优先", "最早优先"),
        )
        sort_box.pack(side="left", padx=7)
        sort_box.bind("<<ComboboxSelected>>", lambda _event: self._refresh_history_list())
        ttk.Button(filters, text="搜索", command=self._refresh_history_list).pack(side="left", padx=(8, 0))
        ttk.Button(filters, text="重置", command=self._reset_history_filters).pack(side="left", padx=7)

        table_frame = ttk.Frame(shell, style="Card.TFrame", padding=8)
        table_frame.pack(fill="both", expand=True)
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)
        self.history_list = ttk.Treeview(
            table_frame,
            columns=("time", "target", "mode", "description"),
            show="headings",
            selectmode="browse",
        )
        self.history_list.heading("time", text="生成日期")
        self.history_list.heading("target", text="模型")
        self.history_list.heading("mode", text="能力")
        self.history_list.heading("description", text="原始描述")
        self.history_list.column("time", width=155, stretch=False)
        self.history_list.column("target", width=120, stretch=False)
        self.history_list.column("mode", width=135, stretch=False)
        self.history_list.column("description", width=490, stretch=True)
        self.history_list.grid(row=0, column=0, sticky="nsew")
        self.history_list.bind("<Double-1>", lambda _event: self._show_selected_history())
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.history_list.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.history_list.configure(yscrollcommand=scrollbar.set)

        buttons = ttk.Frame(shell)
        buttons.pack(fill="x", pady=(10, 0))
        self.history_count = ttk.Label(buttons, style="Muted.TLabel")
        self.history_count.pack(side="left")
        ttk.Button(buttons, text="关闭", command=self._close_history_window).pack(side="right")
        ttk.Button(buttons, text="复制所选提示词", command=self._copy_selected_history).pack(side="right", padx=8)
        ttk.Button(buttons, text="查看详情", style="Accent.TButton", command=self._show_selected_history).pack(side="right")

        self._refresh_history_list()
        search_entry.focus_set()

    def _close_history_window(self) -> None:
        if self._history_window is not None:
            self._history_window.destroy()
            self._history_window = None
        self._history_items.clear()

    def _reset_history_filters(self) -> None:
        self.history_keyword.set("")
        self.history_target.set("全部模型")
        self.history_sort.set("最新优先")
        self._refresh_history_list()

    def _refresh_history_list(self) -> None:
        if self._history_window is None or not self._history_window.winfo_exists():
            return
        for item in self.history_list.get_children():
            self.history_list.delete(item)
        self._history_items.clear()
        records = self.history_store.search(
            self.history_keyword.get(),
            self.history_target.get(),
            self.history_sort.get() == "最新优先",
        )
        for record in records:
            summary = " ".join(record.description.split())
            if len(summary) > 100:
                summary = f"{summary[:97]}…"
            item = self.history_list.insert(
                "",
                "end",
                values=(record.display_time, record.target, record.mode, summary),
            )
            self._history_items[item] = record.record_id
        self.history_count.configure(text=f"共 {len(records)} 条记录")

    def _selected_history_record(self) -> HistoryRecord | None:
        if self._history_window is None or not self._history_window.winfo_exists():
            return None
        selected = self.history_list.selection()
        if not selected:
            messagebox.showinfo("请选择记录", "请先在历史记录列表中选择一条记录。", parent=self._history_window)
            return None
        record_id = self._history_items.get(selected[0], "")
        return self.history_store.get(record_id)

    def _copy_selected_history(self) -> None:
        record = self._selected_history_record()
        if record is None:
            return
        self.clipboard_clear()
        self.clipboard_append(record.prompt)
        self.status.set("历史提示词已复制")

    def _show_selected_history(self) -> None:
        record = self._selected_history_record()
        if record is None:
            return
        detail = tk.Toplevel(self._history_window)
        detail.title(f"历史提示词详情 · {record.target}")
        detail.geometry("850x650")
        detail.minsize(700, 520)
        detail.transient(self._history_window)
        detail.grab_set()

        shell = ttk.Frame(detail, padding=18)
        shell.pack(fill="both", expand=True)
        ttk.Label(shell, text=f"{record.target} · {record.mode}", style="Title.TLabel").pack(anchor="w")
        duration_text = "自动" if record.duration == "AUTO" else f"{record.duration} 秒"
        metadata = f"生成时间：{record.display_time}    时长：{duration_text}    画幅：{record.aspect_ratio}"
        ttk.Label(shell, text=metadata, style="Muted.TLabel").pack(anchor="w", pady=(2, 14))

        ttk.Label(shell, text="原始描述", font=("Segoe UI Semibold", 13)).pack(anchor="w")
        description = tk.Text(shell, height=6, wrap="word", relief="solid", borderwidth=1, font=("Segoe UI", 12))
        description.pack(fill="x", pady=(6, 14))
        description.insert("1.0", record.description)
        description.configure(state="disabled")

        ttk.Label(shell, text="生成的规范提示词", font=("Segoe UI Semibold", 13)).pack(anchor="w")
        prompt_frame = ttk.Frame(shell)
        prompt_frame.pack(fill="both", expand=True, pady=(6, 12))
        prompt_frame.columnconfigure(0, weight=1)
        prompt_frame.rowconfigure(0, weight=1)
        prompt = tk.Text(prompt_frame, wrap="word", relief="solid", borderwidth=1, font=("Cascadia Mono", 12))
        prompt.grid(row=0, column=0, sticky="nsew")
        prompt_scrollbar = ttk.Scrollbar(prompt_frame, orient="vertical", command=prompt.yview)
        prompt_scrollbar.grid(row=0, column=1, sticky="ns")
        prompt.configure(yscrollcommand=prompt_scrollbar.set)
        prompt.insert("1.0", record.prompt)
        prompt.configure(state="disabled")

        buttons = ttk.Frame(shell)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="关闭", command=detail.destroy).pack(side="right")
        ttk.Button(
            buttons,
            text="复制该提示词",
            style="Accent.TButton",
            command=lambda: self._copy_history_record(record),
        ).pack(side="right", padx=8)

    def _copy_history_record(self, record: HistoryRecord) -> None:
        self.clipboard_clear()
        self.clipboard_append(record.prompt)
        self.status.set("历史提示词已复制")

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
        provider = self.provider.get()
        try:
            key = ProviderConfig(provider, self.api_key.get()).resolved_key
            if self.remember_api_key.get():
                if not key:
                    messagebox.showerror("无法保存 API Key", "勾选“记住 API Key”后，请先填写有效的 API Key。")
                    return
                save_api_key(provider, key)
            else:
                delete_api_key(provider)
            save_settings(
                provider,
                self.base_url.get().strip(),
                self.model.get().strip(),
                self.remember_api_key.get(),
            )
        except (APIError, CredentialError, OSError) as exc:
            messagebox.showerror("保存设置失败", str(exc))
            return
        if self.remember_api_key.get():
            self.status.set("设置已保存；API Key 已安全存入系统凭据库")
            detail = "连接设置已保存。\n\nAPI Key 已安全存入系统凭据库，下次启动会自动读取。"
        else:
            self.status.set("设置已保存；API Key 不会在下次启动时保留")
            detail = "连接设置已保存。\n\n当前未保存 API Key，下次启动需要重新填写。"
        self.connection_status.set("✓ 连接设置已保存")
        messagebox.showinfo("保存成功", detail)

    def _test_connection(self) -> None:
        if self._testing_connection:
            return
        config = ProviderConfig(self.provider.get(), self.api_key.get(), self.base_url.get(), self.model.get(), timeout=45)
        try:
            _ = config.endpoint
            _ = config.resolved_model
            if not config.resolved_key:
                raise APIError("请先填写 API Key。")
        except APIError as exc:
            messagebox.showerror("无法测试连接", str(exc))
            return
        self._testing_connection = True
        self.test_connection_button.configure(state="disabled", text="测试中…")
        self.connection_status.set("正在连接并验证图片多模态能力…")
        self.status.set("正在测试提示词模型连接……")
        threading.Thread(target=self._run_connection_test, args=(config,), daemon=True).start()

    def _run_connection_test(self, config: ProviderConfig) -> None:
        try:
            reply = PromptLLMClient(config).test_connection()
            self._result_queue.put(("connection_success", reply))
        except (APIError, OSError, ValueError) as exc:
            self._result_queue.put(("connection_error", str(exc)))

    def _load_saved_api_key(self) -> None:
        provider = self.provider.get()
        self._loaded_key_provider = provider
        if not self.remember_api_key.get():
            self.api_key.set("")
            return
        try:
            self.api_key.set(load_api_key(provider))
        except CredentialError as exc:
            self.api_key.set("")
            self.remember_api_key.set(False)
            self.status.set(str(exc))

    def _on_provider_changed(self) -> None:
        provider = self.provider.get()
        previous_provider = self._loaded_key_provider
        if previous_provider and previous_provider != provider:
            self.api_key.set("")
        self._loaded_key_provider = provider
        self.base_url_entry.configure(state="normal")
        self.model_entry.configure(state="normal")
        self.provider_help.configure(
            text="填写你自己的 OpenAI 兼容 FastAPI 地址和视觉模型 ID。接口需支持 POST /v1/chat/completions；图片通过 image_url Data URL 发送，视频通过 video_url Data URL 发送，并返回 choices[0].message.content。环境变量：OPENAI_API_KEY / OPENAI_BASE_URL。"
        )
        if self.remember_api_key.get():
            try:
                self.api_key.set(load_api_key(provider))
            except CredentialError as exc:
                self.api_key.set("")
                self.status.set(str(exc))


def main() -> None:
    enable_high_dpi_support()
    app = PromptStudio()
    app.mainloop()


if __name__ == "__main__":
    main()
