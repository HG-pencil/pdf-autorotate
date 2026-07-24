"""PDF AutoRotate - PDF読み込み・回転・保存"""

import pymupdf
from PIL import Image
import io
import logging

logger = logging.getLogger(__name__)


class PDFDocument:
    """PDFファイルのラッパークラス"""

    def __init__(self):
        self._doc: pymupdf.Document | None = None
        self._path: str = ""

    @property
    def path(self) -> str:
        return self._path

    @property
    def is_open(self) -> bool:
        return self._doc is not None

    def open(self, path: str) -> None:
        """PDFファイルを開く"""
        if self._doc is not None:
            self.close()
        self._doc = pymupdf.open(path)
        self._path = path
        logger.info(f"PDF opened: {path} ({self.page_count} pages)")

    def close(self) -> None:
        """PDFファイルを閉じる"""
        if self._doc is not None:
            self._doc.close()
            self._doc = None
            self._path = ""

    @property
    def page_count(self) -> int:
        """ページ数を取得"""
        if self._doc is None:
            raise RuntimeError("PDFが開かれていません")
        return len(self._doc)

    def render_page_to_image(self, page_num: int, dpi: int = 200) -> Image.Image:
        """指定ページをPIL Imageに変換

        Args:
            page_num: ページ番号（0始まり）
            dpi: 画像解像度（デフォルト200）

        Returns:
            PIL Image（RGB形式）
        """
        if self._doc is None:
            raise RuntimeError("PDFが開かれていません")
        if page_num < 0 or page_num >= len(self._doc):
            raise ValueError(f"ページ番号が範囲外です: {page_num}")

        page = self._doc[page_num]

        # dpi指定でPixmapを生成（72dpiが基準）
        zoom = dpi / 72.0
        mat = pymupdf.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=mat)

        # PIL Imageに変換
        img_data = pix.tobytes("png")
        image = Image.open(io.BytesIO(img_data))

        # RGBに変換（後続のOCR処理はRGB形式を前提とするため）
        if image.mode != "RGB":
            image = image.convert("RGB")

        return image

    def get_current_rotation(self, page_num: int) -> int:
        """ページの現在の回転角度を取得"""
        if self._doc is None:
            raise RuntimeError("PDFが開かれていません")
        return self._doc[page_num].rotation

    def rotate_page(self, page_num: int, angle: int) -> None:
        """ページを指定角度だけ回転する

        PyMuPDF の set_rotation は絶対角度を設定するため、
        現在の回転値を考慮して最終角度を計算する。

        Args:
            page_num: ページ番号（0始まり）
            angle: 回転補正角度（0, 90, 180, 270）
        """
        if self._doc is None:
            raise RuntimeError("PDFが開かれていません")
        if angle not in (0, 90, 180, 270):
            raise ValueError(f"無効な回転角度: {angle} (0, 90, 180, 270 のいずれか)")

        if angle == 0:
            return  # 回転不要

        page = self._doc[page_num]
        current = page.rotation
        new_rotation = (current - angle) % 360

        page.set_rotation(new_rotation)
        logger.debug(f"Page {page_num}: {current}° -> {new_rotation}° (correction: {angle}°)")

    def save(self, output_path: str) -> None:
        """PDFを保存する

        Args:
            output_path: 出力ファイルパス
        """
        if self._doc is None:
            raise RuntimeError("PDFが開かれていません")

        # incremental save はソースと同じファイルの場合のみ可能
        # 別名保存の場合は通常保存
        self._doc.save(output_path, garbage=3, deflate=True)
        logger.info(f"PDF saved: {output_path}")

    def save_overwrite(self) -> None:
        """元のファイルに上書き保存する"""
        if self._doc is None:
            raise RuntimeError("PDFが開かれていません")

        # PyMuPDFのsaveはソースと同じパスを指定するとエラーになるため、
        # 一時ファイルに保存してからリネームする
        import tempfile
        import os
        import shutil

        dir_name = os.path.dirname(self._path)
        fd, temp_path = tempfile.mkstemp(suffix=".pdf", dir=dir_name)
        os.close(fd)

        try:
            self._doc.save(temp_path, garbage=3, deflate=True)
            self._doc.close()
            self._doc = None

            # 一時ファイルを元のファイルに置換
            shutil.move(temp_path, self._path)
            logger.info(f"PDF overwritten: {self._path}")

            # 再オープン
            self._doc = pymupdf.open(self._path)
        except Exception:
            # エラー時は一時ファイルを削除
            if os.path.exists(temp_path):
                os.remove(temp_path)
            raise

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False
