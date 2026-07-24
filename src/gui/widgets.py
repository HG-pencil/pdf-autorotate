"""PDF AutoRotate - GUIカスタムウィジェット"""

import os
import customtkinter as ctk
from typing import List, Callable, Optional


class FileDropZone(ctk.CTkFrame):
    """ファイルドロップ領域（クリックでもファイル選択可能）"""

    def __init__(self, master, on_files_added: Optional[Callable[[List[str]], None]] = None, **kwargs):
        super().__init__(master, height=80, fg_color="#1E293B", border_width=1, border_color="#334155", corner_radius=8, **kwargs)
        self.on_files_added = on_files_added
        self.pack_propagate(False)

        self.label = ctk.CTkLabel(
            self,
            text="📄 ここにPDFファイルをドラッグ＆ドロップ\nまたはクリックして追加",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#CBD5E1",
            justify="center"
        )
        self.label.pack(expand=True, fill="both", padx=10, pady=10)

        # クリックでファイル選択ダイアログを開く
        self.label.bind("<Button-1>", lambda e: self._open_file_dialog())
        self.bind("<Button-1>", lambda e: self._open_file_dialog())

    def _open_file_dialog(self):
        from tkinter import filedialog
        files = filedialog.askopenfilenames(
            title="PDFファイルを選択してください",
            filetypes=[("PDF Files", "*.pdf")]
        )
        if files and self.on_files_added:
            self.on_files_added(list(files))

    def register_dnd(self, widget):
        """tkinterdnd2のドロップイベントを登録する"""
        try:
            widget.drop_target_register('DND_Files')
            widget.dnd_bind('<<Drop>>', self._on_drop)
            widget.dnd_bind('<<DragEnter>>', self._on_drag_enter)
            widget.dnd_bind('<<DragLeave>>', self._on_drag_leave)
        except Exception:
            pass  # DnDライブラリが利用不可の場合はサイレントにスキップ

    def _on_drop(self, event):
        """ドロップイベントのハンドラ"""
        raw = event.data
        # Windowsでは{path with spaces}の形式で渡される場合がある
        files = self._parse_drop_data(raw)
        pdf_files = [f for f in files if f.lower().endswith('.pdf')]
        if pdf_files and self.on_files_added:
            self.on_files_added(pdf_files)
        self.configure(fg_color="#1E293B", border_color="#334155")
        self.label.configure(text_color="#CBD5E1")

    def _on_drag_enter(self, event):
        self.configure(fg_color="#334155", border_color="#3B82F6")
        self.label.configure(text_color="#3B82F6")

    def _on_drag_leave(self, event):
        self.configure(fg_color="#1E293B", border_color="#334155")
        self.label.configure(text_color="#CBD5E1")

    def _parse_drop_data(self, data: str) -> List[str]:
        """ドロップデータからファイルパスをパースする"""
        files = []
        # {}で囲まれたパス（スペース含むパス）を処理
        i = 0
        while i < len(data):
            if data[i] == '{':
                end = data.index('}', i)
                files.append(data[i + 1:end])
                i = end + 2  # } の後のスペースをスキップ
            elif data[i] == ' ':
                i += 1
            else:
                # スペースなしのパス
                end = data.find(' ', i)
                if end == -1:
                    end = len(data)
                files.append(data[i:end])
                i = end + 1
        return [os.path.normpath(f) for f in files if f.strip()]


class FileListView(ctk.CTkFrame):
    """追加されたPDFファイルの一覧を表示するリストビュー"""

    def __init__(self, master, on_change_callback: Optional[Callable[[], None]] = None, **kwargs):
        super().__init__(master, **kwargs)
        self.on_change_callback = on_change_callback
        self.files: List[str] = []

        # 初期高さを100に縮小して、下部ボタン用の余白を確保。スレートカラーを適用
        self.scroll_frame = ctk.CTkScrollableFrame(
            self, height=100, fg_color="#1E293B", border_color="#334155", border_width=1, corner_radius=6
        )
        self.scroll_frame.pack(fill="both", expand=True, padx=2, pady=2)

        self.file_widgets: List[ctk.CTkFrame] = []

    def update_list(self, files: List[str]):
        """ファイルリストを更新して描画"""
        self.files = list(files)
        for w in self.file_widgets:
            w.destroy()
        self.file_widgets.clear()

        if not files:
            empty_label = ctk.CTkLabel(
                self.scroll_frame,
                text="ファイルが選択されていません",
                text_color="#94A3B8",
                font=ctk.CTkFont(size=11)
            )
            empty_label.pack(pady=20)
            self.file_widgets.append(empty_label)
            return

        for idx, file_path in enumerate(files):
            row = ctk.CTkFrame(self.scroll_frame, fg_color="transparent")
            row.pack(fill="x", padx=4, pady=2)

            filename = os.path.basename(file_path)
            lbl = ctk.CTkLabel(row, text=f"{idx+1}. {filename}", anchor="w", font=ctk.CTkFont(size=11), text_color="#F8FAFC")
            lbl.pack(side="left", fill="x", expand=True, padx=4)

            btn = ctk.CTkButton(
                row, text="✕", width=26, height=22,
                fg_color="#EF4444", hover_color="#DC2626", text_color="#F8FAFC",
                font=ctk.CTkFont(size=10, weight="bold"),
                command=lambda p=file_path: self._remove(p)
            )
            btn.pack(side="right", padx=2)
            self.file_widgets.append(row)

    def _remove(self, path: str):
        if path in self.files:
            self.files.remove(path)
            self.update_list(self.files)
            if self.on_change_callback:
                self.on_change_callback()


class LogView(ctk.CTkFrame):
    """処理ログを表示するスクロール可能なテキストエリア"""

    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        
        # スレートカラー、枠線、テキスト色を適用
        self.text_area = ctk.CTkTextbox(
            self, height=80,
            font=ctk.CTkFont(family="Consolas", size=10), 
            fg_color="#1E293B", border_color="#334155", border_width=1, text_color="#F8FAFC"
        )
        self.text_area.pack(fill="both", expand=True, padx=2, pady=2)
        self.text_area.configure(state="disabled")

    def log(self, message: str, level: str = "INFO"):
        self.text_area.configure(state="normal")
        self.text_area.insert("end", f"[{level}] {message}\n")
        self.text_area.see("end")
        self.text_area.configure(state="disabled")

    def clear(self):
        self.text_area.configure(state="normal")
        self.text_area.delete("0.0", "end")
        self.text_area.configure(state="disabled")
