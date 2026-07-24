"""PDF AutoRotate - メインアプリケーションウィンドウ"""

import os
import queue
import threading
import logging
from typing import List
import customtkinter as ctk
from tkinter import filedialog, messagebox

from src.config import (
    APP_NAME, APP_VERSION, WINDOW_WIDTH, WINDOW_HEIGHT,
    WINDOW_MIN_WIDTH, WINDOW_MIN_HEIGHT, DEFAULT_SUFFIX,
    GUI_UPDATE_INTERVAL_MS
)
from src.core.processor import PDFProcessor, ProcessResult
from src.gui.widgets import FileDropZone, FileListView, LogView

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("dark-blue")


def _create_app_window():
    """TkinterDnD対応のルートウィンドウを生成する。DnDが使えない環境では通常のCTkにフォールバック。"""
    dnd_available = False
    try:
        import tkinterdnd2
        # TkinterDnD.Tk() はtkのTkクラスを拡張したもの
        root = tkinterdnd2.TkinterDnD.Tk()
        dnd_available = True
    except Exception:
        root = ctk.CTk()
    return root, dnd_available


class PDFAutoRotateApp:
    """メインアプリケーション"""

    def __init__(self):
        self.root, self.dnd_available = _create_app_window()

        # customtkinterの外観設定をrootに適用
        ctk.set_appearance_mode("Dark")

        self.root.title(f"{APP_NAME} v{APP_VERSION}")
        self.root.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}")
        self.root.minsize(WINDOW_MIN_WIDTH, WINDOW_MIN_HEIGHT)

        self.selected_files: List[str] = []
        self.processor = PDFProcessor()
        self.progress_queue: queue.Queue = queue.Queue()
        self.is_processing = False
        self.cancel_requested = False
        self.worker_thread: threading.Thread | None = None

        self._setup_ui()

    def mainloop(self):
        self.root.mainloop()

    def _setup_ui(self):
        """UIコンポーネントの配置（Gridレイアウトによる折半表示とスレートカラー適用）"""
        root = self.root
        
        # 親ウィンドウ自体にも背景色を設定（隙間から白が露出するのを防止）
        root.configure(bg="#0F172A")

        # --- 全体を覆うメインコンテナ ---
        self.main_container = ctk.CTkFrame(root, fg_color="#0F172A", corner_radius=0)
        self.main_container.pack(fill="both", expand=True)

        # Grid の行と列の伸縮設定 (行3:リストビュー、行5:ログビューを伸縮させ、1:1で折半する)
        self.main_container.grid_columnconfigure(0, weight=1)
        self.main_container.grid_rowconfigure(0, weight=0)  # ヘッダー
        self.main_container.grid_rowconfigure(1, weight=0)  # ドロップゾーン
        self.main_container.grid_rowconfigure(2, weight=0)  # 対象ファイルヘッダー
        self.main_container.grid_rowconfigure(3, weight=1)  # ファイルリスト (可変)
        self.main_container.grid_rowconfigure(4, weight=0)  # ログヘッダー
        self.main_container.grid_rowconfigure(5, weight=1)  # 処理ログ (可変)
        self.main_container.grid_rowconfigure(6, weight=0)  # 保存設定
        self.main_container.grid_rowconfigure(7, weight=0)  # 進捗バー・操作ボタン

        # --- 1. ヘッダー (Row 0) ---
        header = ctk.CTkFrame(self.main_container, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=15, pady=(10, 2))
        
        title_lbl = ctk.CTkLabel(header, text=f"{APP_NAME}", font=ctk.CTkFont(size=18, weight="bold"), text_color="#F8FAFC")
        title_lbl.pack(side="left")
        
        subtitle_lbl = ctk.CTkLabel(header, text="スキャンPDF向き自動補正", font=ctk.CTkFont(size=11), text_color="#94A3B8")
        subtitle_lbl.pack(side="left", padx=10, pady=(4, 0))

        # --- 2. ファイルドロップゾーン (Row 1) ---
        self.drop_zone = FileDropZone(self.main_container, on_files_added=self._add_files)
        self.drop_zone.grid(row=1, column=0, sticky="ew", padx=15, pady=4)

        # DnD登録
        if self.dnd_available:
            self.drop_zone.register_dnd(root)

        # --- 3. 対象ファイルリストヘッダー (Row 2) ---
        list_header = ctk.CTkFrame(self.main_container, fg_color="transparent")
        list_header.grid(row=2, column=0, sticky="ew", padx=15, pady=(4, 0))
        
        list_lbl = ctk.CTkLabel(list_header, text="対象ファイル:", font=ctk.CTkFont(size=11, weight="bold"), text_color="#CBD5E1")
        list_lbl.pack(side="left")
        
        ctk.CTkButton(
            list_header, text="全クリア", width=60, height=24, 
            fg_color="#475569", hover_color="#334155", text_color="#F8FAFC",
            font=ctk.CTkFont(size=10), command=self._clear_all_files
        ).pack(side="right")

        # --- 4. ファイルリスト (Row 3 - 可変) ---
        self.file_list_view = FileListView(self.main_container, on_change_callback=self._on_file_list_changed)
        self.file_list_view.grid(row=3, column=0, sticky="nsew", padx=15, pady=(2, 4))
        self.file_list_view.update_list(self.selected_files)

        # --- 5. 処理ログヘッダー (Row 4) ---
        log_lbl = ctk.CTkLabel(self.main_container, text="処理ログ:", font=ctk.CTkFont(size=11, weight="bold"), text_color="#CBD5E1", anchor="w")
        log_lbl.grid(row=4, column=0, sticky="ew", padx=17, pady=(4, 0))
        
        # --- 6. 処理ログ (Row 5 - 可変) ---
        self.log_view = LogView(self.main_container)
        self.log_view.grid(row=5, column=0, sticky="nsew", padx=15, pady=(0, 4))

        # --- 7. 保存設定 (Row 6 - 横並び化して縦幅圧縮) ---
        settings = ctk.CTkFrame(self.main_container, fg_color="#1E293B", border_color="#334155", border_width=1, corner_radius=8)
        settings.grid(row=6, column=0, sticky="ew", padx=15, pady=4)
        
        settings_lbl = ctk.CTkLabel(settings, text="保存設定:", font=ctk.CTkFont(size=11, weight="bold"), text_color="#F8FAFC")
        settings_lbl.pack(anchor="w", padx=12, pady=(4, 2))

        self.save_mode_var = ctk.StringVar(value="suffix")

        # ラジオボタンを横並びにするコンテナフレーム
        radio_frame = ctk.CTkFrame(settings, fg_color="transparent")
        radio_frame.pack(fill="x", padx=12, pady=2)

        ctk.CTkRadioButton(
            radio_frame, text="別名で保存 (_rotated)", variable=self.save_mode_var,
            value="suffix", font=ctk.CTkFont(size=11), text_color="#E2E8F0",
            command=self._on_save_mode_changed
        ).pack(side="left", padx=(0, 16), pady=2)
        
        ctk.CTkRadioButton(
            radio_frame, text="上書き保存 (バックアップなし)", variable=self.save_mode_var,
            value="overwrite", font=ctk.CTkFont(size=11), text_color="#E2E8F0",
            command=self._on_save_mode_changed
        ).pack(side="left", padx=16, pady=2)
        
        ctk.CTkRadioButton(
            radio_frame, text="フォルダ指定して保存", variable=self.save_mode_var,
            value="dir", font=ctk.CTkFont(size=11), text_color="#E2E8F0",
            command=self._on_save_mode_changed
        ).pack(side="left", padx=16, pady=2)

        self.output_dir_frame = ctk.CTkFrame(settings, fg_color="transparent")
        self.output_dir_path_var = ctk.StringVar(value="")
        self.output_dir_entry = ctk.CTkEntry(
            self.output_dir_frame, textvariable=self.output_dir_path_var, 
            state="disabled", height=26, fg_color="#0F172A", border_color="#475569", text_color="#F8FAFC"
        )
        self.output_dir_entry.pack(side="left", fill="x", expand=True, padx=(12, 6))
        self.output_dir_btn = ctk.CTkButton(
            self.output_dir_frame, text="参照...", width=60, height=26, state="disabled",
            fg_color="#475569", hover_color="#334155", text_color="#F8FAFC",
            command=self._select_output_dir
        )
        self.output_dir_btn.pack(side="right", padx=6)
        # 初期は非表示
        self._on_save_mode_changed()

        # --- 8. 進捗バーと操作ボタン (Row 7) ---
        bottom = ctk.CTkFrame(self.main_container, fg_color="#1E293B", border_color="#334155", border_width=1, corner_radius=8)
        bottom.grid(row=7, column=0, sticky="ew", padx=15, pady=(4, 10))

        self.progress_label = ctk.CTkLabel(bottom, text="準備完了", font=ctk.CTkFont(size=11), text_color="#E2E8F0")
        self.progress_label.pack(anchor="w", padx=12, pady=(6, 0))

        self.progress_bar = ctk.CTkProgressBar(bottom, height=10, progress_color="#10B981", fg_color="#475569")
        self.progress_bar.pack(fill="x", padx=12, pady=6)
        self.progress_bar.set(0)

        btn_row = ctk.CTkFrame(bottom, fg_color="transparent")
        btn_row.pack(fill="x", padx=12, pady=(0, 6))

        self.cancel_btn = ctk.CTkButton(
            btn_row, text="■ キャンセル", 
            fg_color="#1E293B", text_color="#F8FAFC", text_color_disabled="#475569",
            state="disabled", height=32, font=ctk.CTkFont(size=12, weight="bold"), 
            command=self._request_cancel
        )
        self.cancel_btn.pack(side="right", padx=(6, 0))

        self.start_btn = ctk.CTkButton(
            btn_row, text="▶ 回転処理を開始", 
            fg_color="#10B981", text_color="#F8FAFC", text_color_disabled="#475569",
            height=32, font=ctk.CTkFont(size=13, weight="bold"), 
            command=self._start_processing
        )
        self.start_btn.pack(side="right", padx=(6, 0))



    # --- ファイル操作 ---
    def _add_files(self, files: List[str]):
        for f in files:
            norm = os.path.normpath(f)
            if norm not in self.selected_files:
                self.selected_files.append(norm)
        self.file_list_view.update_list(self.selected_files)
        self.log_view.log(f"{len(files)} 個のファイルを追加しました。")

    def _on_file_list_changed(self):
        self.selected_files = list(self.file_list_view.files)

    def _clear_all_files(self):
        if self.is_processing:
            return
        self.selected_files.clear()
        self.file_list_view.update_list(self.selected_files)

    # --- 保存設定 ---
    def _on_save_mode_changed(self):
        if self.save_mode_var.get() == "dir":
            self.output_dir_frame.pack(fill="x", pady=(0, 4))
            self.output_dir_entry.configure(state="normal")
            self.output_dir_btn.configure(state="normal")
        else:
            self.output_dir_frame.pack_forget()

    def _select_output_dir(self):
        path = filedialog.askdirectory(title="出力先フォルダーを選択")
        if path:
            self.output_dir_path_var.set(os.path.normpath(path))

    # --- 処理実行 ---
    def _start_processing(self):
        if not self.selected_files:
            messagebox.showwarning("警告", "処理するPDFが選択されていません。")
            return
        if self.save_mode_var.get() == "dir" and not self.output_dir_path_var.get():
            messagebox.showwarning("警告", "保存先フォルダが指定されていません。")
            return
        if self.save_mode_var.get() == "overwrite":
            if not messagebox.askyesno("確認", "元のファイルを上書きします。よろしいですか？\n（事前にバックアップを推奨します）"):
                return

        self.is_processing = True
        self.cancel_requested = False
        self.start_btn.configure(state="disabled", fg_color="#1E293B")
        self.cancel_btn.configure(state="normal", fg_color="#EF4444")
        self.progress_bar.set(0)
        self.progress_label.configure(text="処理開始...")
        self.log_view.clear()
        self.log_view.log("--- 処理を開始しました ---")

        self.worker_thread = threading.Thread(target=self._run_batch, daemon=True)
        self.worker_thread.start()
        self.root.after(GUI_UPDATE_INTERVAL_MS, self._poll_progress)

    def _request_cancel(self):
        if self.is_processing:
            self.cancel_requested = True
            self.cancel_btn.configure(state="disabled", fg_color="#1E293B")
            self.log_view.log("キャンセルをリクエストしました。", "WARN")

    def _run_batch(self):
        save_mode = self.save_mode_var.get()
        out_dir = self.output_dir_path_var.get() if save_mode == "dir" else None
        total_files = len(self.selected_files)

        for file_idx, input_path in enumerate(self.selected_files):
            if self.cancel_requested:
                break
            filename = os.path.basename(input_path)
            self.progress_queue.put({"type": "file_start", "index": file_idx, "total": total_files, "filename": filename})

            if save_mode == "overwrite":
                output_path = input_path
            elif save_mode == "suffix":
                base, ext = os.path.splitext(input_path)
                output_path = f"{base}{DEFAULT_SUFFIX}{ext}"
            else:
                output_path = os.path.join(out_dir, filename)

            def on_page_progress(c, t, msg):
                self.progress_queue.put({"type": "page_progress", "current_page": c, "total_pages": t, "message": msg})

            res = self.processor.process_file(
                input_path=input_path, output_path=output_path,
                on_progress=on_page_progress,
                should_cancel=lambda: self.cancel_requested
            )
            self.progress_queue.put({"type": "file_end", "index": file_idx, "total": total_files, "result": res})

        self.progress_queue.put({"type": "all_done"})

    def _poll_progress(self):
        if not self.is_processing:
            return
        try:
            while True:
                msg = self.progress_queue.get_nowait()
                t = msg.get("type")
                if t == "file_start":
                    self.progress_label.configure(text=f"処理中: {msg['filename']} ({msg['index']+1}/{msg['total']})")
                    self.log_view.log(f"[{msg['filename']}] 処理開始...")
                elif t == "page_progress":
                    if msg["total_pages"] > 0:
                        self.progress_bar.set(msg["current_page"] / msg["total_pages"])
                elif t == "file_end":
                    res: ProcessResult = msg["result"]
                    fname = os.path.basename(res.input_path)
                    if res.success:
                        self.log_view.log(f"[{fname}] 完了 (総{res.total_pages}頁, 回転{res.rotated_pages}頁, スキップ{res.skipped_pages}頁)")
                        for e in res.errors:
                            self.log_view.log(f" └ {e}", "WARN")
                    else:
                        self.log_view.log(f"[{fname}] 失敗: {'; '.join(res.errors)}", "ERROR")
                    self.progress_bar.set((msg["index"] + 1) / msg["total"])
                elif t == "all_done":
                    self.is_processing = False
                    self.start_btn.configure(state="normal", fg_color="#10B981")
                    self.cancel_btn.configure(state="disabled", fg_color="#1E293B")
                    if self.cancel_requested:
                        self.progress_label.configure(text="中断されました")
                        self.log_view.log("--- 処理が中断されました ---", "WARN")
                    else:
                        self.progress_label.configure(text="全処理完了")
                        self.progress_bar.set(1.0)
                        self.log_view.log("--- すべての処理を完了しました ---")
                        messagebox.showinfo("完了", "処理が完了しました！")
                    break
        except queue.Empty:
            pass
        if self.is_processing:
            self.root.after(GUI_UPDATE_INTERVAL_MS, self._poll_progress)
