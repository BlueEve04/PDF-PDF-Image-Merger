"""
PDF 合并工具 - GUI 界面
支持拖入 PDF 文件、排序、转换为图片后合并为单个 PDF
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import os
import re
import threading
from pathlib import Path

# 尝试导入拖拽支持
try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    HAS_DND = True
except ImportError:
    HAS_DND = False

from pdf_processor import PDFProcessor, IMAGE_EXTENSIONS

# 允许拖入的文件后缀
ALLOWED_EXTENSIONS = {".pdf"} | IMAGE_EXTENSIONS

# ── 颜色常量 ──
BG = "#f0f2f5"
ACCENT = "#4F46E5"
DANGER = "#EF4444"
TEXT = "#1F2937"
SECONDARY = "#6B7280"
SURFACE = "#ffffff"
DROP_BG = "#DBEAFE"
DROP_BORDER = "#3B82F6"
SELECTED_BG = "#EEF2FF"


class PDFMergerApp:
    """PDF 合并工具主界面"""

    def __init__(self):
        # 根据是否有拖拽支持选择基类
        if HAS_DND:
            self.root = TkinterDnD.Tk()
        else:
            self.root = tk.Tk()

        self.root.title("PDF 合并工具 by BlueEve")
        self.root.geometry("750x600")
        self.root.minsize(500, 400)
        self.root.configure(bg=BG)

        # 数据存储：[(filepath, filename, page_count), ...]
        self.pdf_list: list = []

        # 当前选中的索引（用于上移/下移）
        self.selected_index: int | None = None

        # 图片质量设置（仅影响图片页的 JPEG 压缩；PDF 页面为无损复制）
        self.image_quality_var = tk.IntVar(value=90)

        # 进度共享变量（线程安全）
        self._progress_lock = threading.Lock()
        self._progress_value = 0
        self._progress_text = ""

        # 构建界面
        self._build_ui()

        # 居中窗口
        self._center_window()

        # ── 注册拖拽（必须在窗口完全初始化后）──
        if HAS_DND:
            self.root.update()  # 确保窗口已映射到屏幕
            self._setup_dnd()

    def _setup_dnd(self):
        """设置拖拽支持"""
        try:
            self.root.drop_target_register(DND_FILES)
            self.root.dnd_bind("<<Drop>>", self._on_drop)
            self.root.dnd_bind("<<DropEnter>>", self._on_drag_enter)
            self.root.dnd_bind("<<DropLeave>>", self._on_drag_leave)
        except Exception:
            pass

        for widget in [self.drop_frame, self.main_frame]:
            try:
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind("<<Drop>>", self._on_drop)
                widget.dnd_bind("<<DropEnter>>", self._on_drag_enter)
                widget.dnd_bind("<<DropLeave>>", self._on_drag_leave)
            except Exception:
                pass

    # ═══════════════════════════════════════
    #  UI 构建
    # ═══════════════════════════════════════

    def _build_ui(self):
        """构建完整界面"""
        self.main_frame = tk.Frame(self.root, bg=BG)
        self.main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=15)

        self._build_header(self.main_frame)
        self._build_drop_zone(self.main_frame)
        self._build_list_area(self.main_frame)
        self._build_bottom_bar(self.main_frame)
        self._build_progress_bar(self.main_frame)
        self._build_estimate_bar(self.main_frame)
        self._build_status_bar(self.main_frame)

    def _build_header(self, parent):
        """标题区域"""
        header = tk.Frame(parent, bg=BG)
        header.pack(fill=tk.X, pady=(0, 10))

        tk.Label(header, text="📄 PDF 合并工具",
                 font=("Microsoft YaHei", 16, "bold"),
                 bg=BG, fg=TEXT).pack(anchor="w")

        tk.Label(header, text="by BlueEve",
                 font=("Microsoft YaHei", 8),
                 bg=BG, fg="#9CA3AF").pack(anchor="w", pady=(0, 0))

        tk.Label(header,
                 text="拖入 PDF / 图片文件 → 自由排序 → 一键合并为完整 PDF",
                 font=("Microsoft YaHei", 9),
                 bg=BG, fg=SECONDARY).pack(anchor="w", pady=(2, 0))

    def _build_drop_zone(self, parent):
        """拖放区域"""
        drop_text = (
            "📥  将 PDF / 图片拖拽到此处（或点击添加）"
            if HAS_DND else
            "📥  点击添加 PDF / 图片文件（拖拽功能需安装 tkinterdnd2）"
        )

        self.drop_frame = tk.Frame(
            parent, bg="#F8FAFC",
            highlightbackground=DROP_BORDER if HAS_DND else "#D1D5DB",
            highlightthickness=2,
            relief=tk.FLAT,
        )
        self.drop_frame.pack(fill=tk.X, pady=(0, 10))

        self.drop_label = tk.Label(
            self.drop_frame, text=drop_text,
            font=("Microsoft YaHei", 10),
            bg="#F8FAFC", fg="#475569",
            padx=20, pady=18, cursor="hand2",
        )
        self.drop_label.pack()

        self.drop_label.bind("<Button-1>", lambda e: self._add_files())
        self.drop_frame.bind("<Button-1>", lambda e: self._add_files())

    def _build_list_area(self, parent):
        """PDF 文件列表区域"""
        list_container = tk.Frame(parent, bg=SURFACE,
                                  highlightbackground="#D1D5DB",
                                  highlightthickness=1)
        list_container.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

        # 列表标题栏
        title_bar = tk.Frame(list_container, bg="#F9FAFB", height=36)
        title_bar.pack(fill=tk.X)
        title_bar.pack_propagate(False)

        tk.Label(title_bar, text="序号", font=("Microsoft YaHei", 9, "bold"),
                 bg="#F9FAFB", fg=SECONDARY, width=6).pack(side=tk.LEFT, padx=(12, 0))
        tk.Label(title_bar, text="文件名", font=("Microsoft YaHei", 9, "bold"),
                 bg="#F9FAFB", fg=SECONDARY).pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Label(title_bar, text="页数", font=("Microsoft YaHei", 9, "bold"),
                 bg="#F9FAFB", fg=SECONDARY, width=10).pack(side=tk.RIGHT, padx=(0, 12))

        ttk.Separator(list_container, orient=tk.HORIZONTAL).pack(fill=tk.X)

        # 可滚动列表
        self._build_scrollable_list(list_container)

    def _build_scrollable_list(self, parent):
        """可滚动的 PDF 列表 (Canvas + Scrollbar)"""
        self.list_canvas = tk.Canvas(parent, bg=SURFACE, highlightthickness=0)
        scrollbar = ttk.Scrollbar(parent, orient=tk.VERTICAL,
                                  command=self.list_canvas.yview)
        self.list_canvas.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.list_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.list_frame = tk.Frame(self.list_canvas, bg=SURFACE)
        self._canvas_window = self.list_canvas.create_window(
            (0, 0), window=self.list_frame, anchor="nw", tags="list_frame")

        self.list_frame.bind("<Configure>",
                             lambda e: self.list_canvas.configure(
                                 scrollregion=self.list_canvas.bbox("all")))

        # Canvas 宽度跟随
        self.list_canvas.bind("<Configure>", self._on_canvas_configure)

        # 鼠标滚轮
        self.list_canvas.bind("<Enter>", lambda e: self.list_canvas.bind_all(
            "<MouseWheel>", self._on_mousewheel))
        self.list_canvas.bind("<Leave>", lambda e: self.list_canvas.unbind_all(
            "<MouseWheel>"))

        # 点击空白处取消选中
        self.list_canvas.bind("<Button-1>", self._on_canvas_click)

        # 初始空状态
        self._show_empty_state()

    def _on_canvas_configure(self, event):
        """Canvas 宽度变化时调整内部 frame 宽度"""
        self.list_canvas.itemconfig(self._canvas_window, width=event.width)

    def _show_empty_state(self):
        """显示空状态提示"""
        for w in self.list_frame.winfo_children():
            w.destroy()
        tk.Label(self.list_frame,
                 text="暂无文件\n拖入 PDF 或图片文件，或点击下方按钮添加",
                 font=("Microsoft YaHei", 11),
                 bg=SURFACE, fg="#9CA3AF", pady=40).pack(fill=tk.X)

    def _build_bottom_bar(self, parent):
        """底部按钮栏"""
        bottom = tk.Frame(parent, bg=BG)
        bottom.pack(fill=tk.X, pady=(0, 10))

        # 左侧按钮
        left = tk.Frame(bottom, bg=BG)
        left.pack(side=tk.LEFT)

        self._make_btn(left, "📂  添加文件", ACCENT, "white",
                       self._add_files).pack(side=tk.LEFT, padx=(0, 6))
        self._make_btn(left, "🗑  清空", "#FEE2E2", "#991B1B",
                       self._clear_all).pack(side=tk.LEFT)

        # 右侧按钮
        right = tk.Frame(bottom, bg=BG)
        right.pack(side=tk.RIGHT)

        self._make_btn(right, "▲", "#E5E7EB", "#374151",
                       self._move_up, padx=10).pack(side=tk.LEFT, padx=(0, 2))
        self._make_btn(right, "▼", "#E5E7EB", "#374151",
                       self._move_down, padx=10).pack(side=tk.LEFT, padx=(0, 8))

        tk.Label(right, text="图片质量:", font=("Microsoft YaHei", 9),
                 bg=BG, fg=SECONDARY).pack(side=tk.LEFT)

        ttk.Spinbox(right, from_=1, to=100, increment=1,
                    textvariable=self.image_quality_var, width=5,
                    font=("Microsoft YaHei", 9)).pack(side=tk.LEFT, padx=(4, 12))

        self.merge_btn = self._make_btn(
            right, "🔗  开始合并", "#059669", "white",
            self._start_merge, font_size=10, bold=True, padx=20, pady=7)
        self.merge_btn.pack(side=tk.LEFT)

        # 监听质量变化，自动重新预估
        self.image_quality_var.trace_add("write", lambda *_: self._update_estimate())

    def _make_btn(self, parent, text, bg_color, fg_color, command,
                  font_size=9, bold=False, padx=14, pady=6):
        """创建自定义按钮"""
        weight = "bold" if bold else "normal"
        return tk.Button(
            parent, text=text,
            font=("Microsoft YaHei", font_size, weight),
            bg=bg_color, fg=fg_color,
            activebackground=self._darken(bg_color), activeforeground=fg_color,
            relief=tk.FLAT, padx=padx, pady=pady,
            cursor="hand2", bd=0,
            command=command,
        )

    @staticmethod
    def _darken(hex_color: str, factor: float = 0.9) -> str:
        """颜色加深"""
        hex_color = hex_color.lstrip("#")
        r, g, b = int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16)
        r, g, b = int(r * factor), int(g * factor), int(b * factor)
        return f"#{r:02x}{g:02x}{b:02x}"

    def _build_progress_bar(self, parent):
        """进度条"""
        frame = tk.Frame(parent, bg=BG)
        frame.pack(fill=tk.X, pady=(0, 3))

        self.progress = ttk.Progressbar(frame, mode="determinate", length=400)
        self.progress.pack(fill=tk.X)

        self.progress_label = tk.Label(
            frame, text="", font=("Microsoft YaHei", 8),
            bg=BG, fg=SECONDARY)
        self.progress_label.pack(anchor="e")

    def _build_estimate_bar(self, parent):
        """预估输出大小显示栏"""
        est_frame = tk.Frame(parent, bg="#F0FDF4",
                             highlightbackground="#86EFAC",
                             highlightthickness=1)
        est_frame.pack(fill=tk.X, pady=(0, 5))

        self.estimate_var = tk.StringVar(value="预估: 暂无文件")
        tk.Label(est_frame, textvariable=self.estimate_var,
                 font=("Microsoft YaHei", 9),
                 bg="#F0FDF4", fg="#166534",
                 padx=10, pady=4).pack(anchor="w")

    def _build_status_bar(self, parent):
        """状态栏"""
        self.status_var = tk.StringVar(value="就绪 — 请拖入 PDF 或图片文件开始")
        tk.Label(parent, textvariable=self.status_var,
                 font=("Microsoft YaHei", 8), bg=BG, fg="#9CA3AF",
                 anchor="w").pack(fill=tk.X)

    # ═══════════════════════════════════════
    #  拖拽处理
    # ═══════════════════════════════════════

    def _on_drag_enter(self, event):
        """拖拽进入"""
        self.drop_frame.configure(highlightbackground=ACCENT, bg=DROP_BG)
        self.drop_label.configure(bg=DROP_BG, fg=ACCENT)

    def _on_drag_leave(self, event):
        """拖拽离开"""
        self.drop_frame.configure(highlightbackground=DROP_BORDER, bg="#F8FAFC")
        self.drop_label.configure(bg="#F8FAFC", fg="#475569")

    def _on_drop(self, event):
        """处理文件拖放"""
        self._on_drag_leave(event)  # 恢复样式

        data = event.data
        files = self._parse_drop_data(data)

        if files:
            self._add_pdf_files(files)
        else:
            # 尝试直接作为路径处理
            data_stripped = data.strip().strip('"').strip("'")
            if data_stripped.lower().endswith(".pdf") and os.path.isfile(data_stripped):
                self._add_pdf_files([data_stripped])
            else:
                self._update_status("未能识别拖放的文件，请尝试用按钮添加")

    def _parse_drop_data(self, data: str) -> list[str]:
        """
        解析拖放数据中的文件路径。
        Windows 上 tkinterdnd2 格式:
          - {C:/path/file1.pdf} {C:/path/file2.pdf}
          - C:/path/file1.pdf C:/path/file2.pdf
        """
        files = []
        data = data.strip()
        if not data:
            return files

        def _is_allowed(path: str) -> bool:
            """检查文件是否为允许的类型"""
            ext = os.path.splitext(path)[1].lower()
            return ext in ALLOWED_EXTENSIONS and os.path.isfile(path)

        # 策略1：花括号包裹的路径
        brace_files = re.findall(r'\{(.+?)\}', data)
        if brace_files:
            for p in brace_files:
                p = p.strip().strip('"').strip("'")
                if _is_allowed(p):
                    files.append(p)
            if files:
                return files

        # 策略2：按空格拆分
        parts = data.split()
        for part in parts:
            part = part.strip().strip('"').strip("'")
            if _is_allowed(part):
                files.append(part)

        # 策略3：整个字符串作为一个路径
        if not files:
            data_clean = data.replace('\n', '').replace('\r', '').strip().strip('"').strip("'")
            if _is_allowed(data_clean):
                files.append(data_clean)

        return files

    # ═══════════════════════════════════════
    #  文件操作
    # ═══════════════════════════════════════

    def _add_files(self):
        """通过文件对话框添加文件"""
        files = filedialog.askopenfilenames(
            title="选择 PDF 或图片文件",
            filetypes=[
                ("支持的文件", "*.pdf *.png *.jpg *.jpeg *.bmp *.tiff *.tif *.gif *.webp"),
                ("PDF 文件", "*.pdf"),
                ("图片文件", "*.png *.jpg *.jpeg *.bmp *.tiff *.tif *.gif *.webp"),
                ("所有文件", "*.*"),
            ],
        )
        if files:
            self._add_pdf_files(list(files))

    def _add_pdf_files(self, filepaths: list[str]):
        """添加 PDF 文件到列表"""
        added = 0
        skipped = 0
        errors = 0

        for fp in filepaths:
            fp = os.path.normpath(fp)
            if not os.path.isfile(fp):
                continue
            if any(item[0] == fp for item in self.pdf_list):
                skipped += 1
                continue
            try:
                info = PDFProcessor.get_file_info(fp)
                self.pdf_list.append((fp, info["filename"], info["pages"], info.get("type", "")))
                added += 1
            except Exception as e:
                errors += 1
                messagebox.showwarning(
                    "文件错误",
                    f"无法读取文件:\n{os.path.basename(fp)}\n\n{str(e)}"
                )

        if added > 0:
            self.selected_index = len(self.pdf_list) - 1
            self._refresh_list()
            self._update_estimate()
            parts = [f"已添加 {added} 个"]
            if skipped:
                parts.append(f"跳过 {skipped} 个重复")
            if errors:
                parts.append(f"{errors} 个失败")
            self._update_status("，".join(parts) + f"（共 {len(self.pdf_list)} 个文件）")
        elif skipped == 0 and errors == 0:
            self._update_status("未添加任何文件")

    # ═══════════════════════════════════════
    #  列表渲染
    # ═══════════════════════════════════════

    def _refresh_list(self):
        """刷新列表显示"""
        for widget in self.list_frame.winfo_children():
            widget.destroy()

        if not self.pdf_list:
            self._show_empty_state()
            self.selected_index = None
            return

        for i, (fp, fname, pages, ftype) in enumerate(self.pdf_list):
            self._create_list_item(i, fname, pages, ftype)

        self.list_frame.update_idletasks()
        self.list_canvas.configure(scrollregion=self.list_canvas.bbox("all"))

    def _create_list_item(self, index: int, filename: str, pages: int, ftype: str = ""):
        """创建单个列表项"""
        is_selected = (index == self.selected_index)
        bg = SELECTED_BG if is_selected else (
            SURFACE if index % 2 == 0 else "#F9FAFB")

        item_frame = tk.Frame(self.list_frame, bg=bg, height=44)
        item_frame.pack(fill=tk.X, padx=2)
        item_frame.pack_propagate(False)

        # 点击选中
        for child_click in [item_frame]:
            child_click.bind("<Button-1>", lambda e, i=index: self._select_item(i))

        # 悬停效果
        def on_enter(e, f=item_frame, i=index):
            if i != self.selected_index:
                f.configure(bg="#F3F4F6")

        def on_leave(e, f=item_frame, i=index):
            if i != self.selected_index:
                f.configure(bg=SURFACE if i % 2 == 0 else "#F9FAFB")

        item_frame.bind("<Enter>", on_enter)
        item_frame.bind("<Leave>", on_leave)

        # ── 拖拽手柄 ──
        handle = tk.Label(item_frame, text="⋮⋮", font=("Microsoft YaHei", 8),
                          bg=bg, fg="#D1D5DB", cursor="fleur", width=3)
        handle.pack(side=tk.LEFT, padx=(4, 0))
        handle.bind("<Button-1>", lambda e, i=index: self._select_item(i))

        # ── 序号 ──
        seq = tk.Label(item_frame, text=str(index + 1),
                       font=("Microsoft YaHei", 9), bg=bg, fg="#9CA3AF",
                       width=5, anchor="center")
        seq.pack(side=tk.LEFT, padx=(4, 0))
        seq.bind("<Button-1>", lambda e, i=index: self._select_item(i))

        # ── 图标（PDF 或图片）──
        icon_text = "🖼" if "图片" in ftype else "📄"
        icon = tk.Label(item_frame, text=icon_text, font=("Segoe UI Emoji", 11), bg=bg)
        icon.pack(side=tk.LEFT, padx=(6, 0))
        icon.bind("<Button-1>", lambda e, i=index: self._select_item(i))

        # ── 文件名 ──
        name_lbl = tk.Label(item_frame, text=filename,
                            font=("Microsoft YaHei", 9), bg=bg, fg=TEXT, anchor="w")
        name_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 10))
        name_lbl.bind("<Button-1>", lambda e, i=index: self._select_item(i))

        # ── 页数 / 类型 ──
        if ftype and "图片" in ftype:
            page_text = "1 页(图)"
        else:
            page_text = f"{pages} 页"
        pages_lbl = tk.Label(item_frame, text=page_text,
                             font=("Microsoft YaHei", 9), bg=bg, fg=SECONDARY,
                             width=8, anchor="e")
        pages_lbl.pack(side=tk.RIGHT, padx=(0, 4))
        pages_lbl.bind("<Button-1>", lambda e, i=index: self._select_item(i))

        # ── 删除按钮 ──
        del_btn = tk.Button(
            item_frame, text="✕",
            font=("Microsoft YaHei", 9, "bold"),
            bg=bg, fg=DANGER,
            activebackground="#FEE2E2", activeforeground=DANGER,
            relief=tk.FLAT, padx=8, pady=0,
            cursor="hand2", bd=0,
            command=lambda idx=index: self._remove_item(idx),
        )
        del_btn.pack(side=tk.RIGHT, padx=(0, 4))

    def _select_item(self, index: int):
        """选中列表项"""
        self.selected_index = index
        self._refresh_list()
        _, fname, pages, ftype = self.pdf_list[index]
        type_hint = f"({ftype})" if ftype else ""
        self._update_status(f"已选中: {fname} {type_hint} —  使用 ▲▼ 调整顺序")

    def _on_canvas_click(self, event):
        """点击 Canvas 空白处取消选中"""
        self.selected_index = None
        self._refresh_list()
        self._update_status(f"共 {len(self.pdf_list)} 个文件待处理")

    # ═══════════════════════════════════════
    #  列表操作
    # ═══════════════════════════════════════

    def _remove_item(self, index: int):
        """删除指定项"""
        if 0 <= index < len(self.pdf_list):
            del self.pdf_list[index]
            if self.selected_index is not None:
                if self.selected_index >= len(self.pdf_list):
                    self.selected_index = len(self.pdf_list) - 1 if self.pdf_list else None
            self._refresh_list()
            self._update_estimate()
            self._update_status(f"已移除，剩余 {len(self.pdf_list)} 个文件")

    def _move_up(self):
        """上移选中项"""
        if self.selected_index is None:
            messagebox.showinfo("提示", "请先在列表中点击选中一个文件，再使用 ▲▼ 排序")
            return
        if self.selected_index > 0:
            i = self.selected_index
            self.pdf_list[i], self.pdf_list[i - 1] = self.pdf_list[i - 1], self.pdf_list[i]
            self.selected_index = i - 1
            self._refresh_list()
            self._update_estimate()
            self._update_status(f"已上移: {self.pdf_list[self.selected_index][1]}")

    def _move_down(self):
        """下移选中项"""
        if self.selected_index is None:
            messagebox.showinfo("提示", "请先在列表中点击选中一个文件，再使用 ▲▼ 排序")
            return
        if self.selected_index < len(self.pdf_list) - 1:
            i = self.selected_index
            self.pdf_list[i], self.pdf_list[i + 1] = self.pdf_list[i + 1], self.pdf_list[i]
            self.selected_index = i + 1
            self._refresh_list()
            self._update_estimate()
            self._update_status(f"已下移: {self.pdf_list[self.selected_index][1]}")

    def _clear_all(self):
        """清空所有文件"""
        if self.pdf_list and messagebox.askyesno("确认清空", "确定要清空所有文件吗？"):
            self.pdf_list.clear()
            self.selected_index = None
            self._refresh_list()
            self._update_estimate()
            self._update_status("列表已清空")

    # ═══════════════════════════════════════
    #  合并处理
    # ═══════════════════════════════════════

    def _start_merge(self):
        """开始合并"""
        if not self.pdf_list:
            messagebox.showwarning("无文件", "请先添加 PDF 文件")
            return

        output_path = filedialog.asksaveasfilename(
            title="保存合并的 PDF",
            defaultextension=".pdf",
            filetypes=[("PDF 文件", "*.pdf")],
            initialfile="merged_output.pdf",
        )
        if not output_path:
            return

        # 重置进度
        self.progress["value"] = 0
        self.progress_label.configure(text="正在准备...")
        self.merge_btn.configure(state=tk.DISABLED, text="⏳ 处理中...")
        self._update_status("正在合并文件...")

        # 后台线程处理
        thread = threading.Thread(
            target=self._do_merge,
            args=(output_path,),
            daemon=True,
        )
        thread.start()
        self._poll_progress(thread)

    def _do_merge(self, output_path: str):
        """执行合并（后台线程）"""
        try:
            filepaths = [item[0] for item in self.pdf_list]
            image_quality = self.image_quality_var.get()

            def progress_cb(current, total):
                with self._progress_lock:
                    self._progress_value = int(current / total * 90)
                    self._progress_text = f"合并文件: {current}/{total} 个"

            # 直接合并：PDF 页面无损复制，图片页按质量压缩
            total_pages = PDFProcessor.merge_files_direct(
                filepaths,
                output_path,
                progress_callback=progress_cb,
                image_quality=image_quality,
            )

            with self._progress_lock:
                self._progress_value = 100
                self._progress_text = "✅ 完成！"

            self.root.after(0, lambda: self._on_merge_complete(
                output_path, total_pages))

        except Exception as e:
            with self._progress_lock:
                self._progress_text = f"❌ 错误: {e}"
            self.root.after(0, lambda: self._on_merge_error(str(e)))

    def _poll_progress(self, thread):
        """轮询进度更新 UI"""
        if thread.is_alive():
            with self._progress_lock:
                val = self._progress_value
                txt = self._progress_text
            self.progress["value"] = val
            if txt:
                self.progress_label.configure(text=txt)
            self.root.after(150, lambda: self._poll_progress(thread))
        else:
            with self._progress_lock:
                val = self._progress_value
                txt = self._progress_text
            self.progress["value"] = val
            if txt:
                self.progress_label.configure(text=txt)

    def _on_merge_complete(self, output_path: str, total_pages: int):
        """合并完成"""
        self.merge_btn.configure(state=tk.NORMAL, text="🔗  开始合并")
        self._update_status(f"✅ 合并完成 → {output_path}（共 {total_pages} 页）")

        if messagebox.askyesno("完成",
                               f"PDF 合并完成！\n\n"
                               f"输出文件: {os.path.basename(output_path)}\n"
                               f"共 {total_pages} 页\n\n"
                               f"是否打开文件所在文件夹？"):
            os.startfile(os.path.dirname(output_path))

    def _on_merge_error(self, error_msg: str):
        """合并出错"""
        self.progress["value"] = 0
        self.merge_btn.configure(state=tk.NORMAL, text="🔗  开始合并")
        messagebox.showerror("处理错误", f"合并过程中发生错误:\n\n{error_msg}")
        self._update_status("❌ 处理失败")

    # ═══════════════════════════════════════
    #  辅助方法
    # ═══════════════════════════════════════

    def _update_estimate(self):
        """更新预估输出大小"""
        if not self.pdf_list:
            self.estimate_var.set("预估: 暂无文件")
            return

        try:
            filepaths = [item[0] for item in self.pdf_list]
            est = PDFProcessor.estimate_output_size(filepaths)

            pages = est["total_pages"]
            mb = est["estimated_mb"]

            if mb >= 1:
                size_str = f"~{mb:.1f} MB"
            else:
                size_str = f"~{mb * 1024:.0f} KB"

            self.estimate_var.set(
                f"预估: 共 {pages} 页, 输出约 {size_str}")
        except Exception:
            self.estimate_var.set("预估: 计算失败")

    def _update_status(self, message: str):
        """更新状态栏"""
        self.status_var.set(message)

    def _on_mousewheel(self, event):
        """鼠标滚轮滚动列表"""
        self.list_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _center_window(self):
        """窗口居中"""
        self.root.update_idletasks()
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.root.geometry(f"+{x}+{y}")

    def run(self):
        """启动应用"""
        self.root.mainloop()


def main():
    app = PDFMergerApp()
    app.run()


if __name__ == "__main__":
    main()
