"""PDF AutoRotate - バッチ処理プロセッサ"""

import os
import queue
import logging
from dataclasses import dataclass
from typing import Callable, List, Optional
from src.core.pdf_handler import PDFDocument
from src.core.orientation_detector import OrientationDetector, OrientationResult
from src.config import DEFAULT_DPI, CONFIDENCE_THRESHOLD

logger = logging.getLogger(__name__)


@dataclass
class ProcessResult:
    """1ファイルの処理結果"""
    input_path: str
    output_path: str
    total_pages: int
    rotated_pages: int
    skipped_pages: int
    errors: List[str]
    success: bool


class PDFProcessor:
    """複数PDFファイルをバッチ処理するクラス"""

    def __init__(self):
        self.detector = OrientationDetector()

    def process_file(
        self,
        input_path: str,
        output_path: str,
        on_progress: Optional[Callable[[int, int, str], None]] = None,
        should_cancel: Optional[Callable[[], bool]] = None
    ) -> ProcessResult:
        """1つのPDFファイルの向きを自動補正して保存する

        Args:
            input_path: 入力PDFパス
            output_path: 出力PDFパス（入力パスと同じなら上書き）
            on_progress: 進捗通知コールバック (現在のページ, 総ページ, メッセージ)
            should_cancel: キャンセル判定用コールバック。Trueを返すと中断

        Returns:
            ProcessResult
        """
        errors = []
        rotated_count = 0
        skipped_count = 0
        total_pages = 0
        success = False

        # 入出力パスが同じ（上書き）かどうかのフラグ
        is_overwrite = os.path.normpath(input_path) == os.path.normpath(output_path)

        doc = PDFDocument()
        try:
            doc.open(input_path)
            total_pages = doc.page_count

            for page_idx in range(total_pages):
                # 中断要求チェック
                if should_cancel and should_cancel():
                    logger.info("処理がユーザーによってキャンセルされました。")
                    errors.append("ユーザーによりキャンセルされました。")
                    break

                page_num_display = page_idx + 1
                if on_progress:
                    on_progress(page_idx, total_pages, f"{page_num_display} / {total_pages} ページ目を解析中...")

                # 1. ページを画像にレンダリング
                try:
                    img = doc.render_page_to_image(page_idx, dpi=DEFAULT_DPI)
                except Exception as e:
                    msg = f"{page_num_display}ページの画像化に失敗: {e}"
                    logger.error(msg)
                    errors.append(msg)
                    skipped_count += 1
                    continue

                # 2. 方向検出
                try:
                    detect_res = self.detector.detect(img)
                except Exception as e:
                    msg = f"{page_num_display}ページの方向検出中にエラー: {e}"
                    logger.error(msg)
                    errors.append(msg)
                    skipped_count += 1
                    continue

                # 3. 必要に応じて回転
                if detect_res.reliable and detect_res.confidence >= CONFIDENCE_THRESHOLD:
                    if detect_res.angle != 0:
                        doc.rotate_page(page_idx, detect_res.angle)
                        rotated_count += 1
                        logger.info(f"Page {page_num_display}: {detect_res.angle}° 回転補正")
                    else:
                        logger.debug(f"Page {page_num_display}: 回転不要(0°)")
                else:
                    msg = f"{page_num_display}ページ: 検出信頼度が低いため回転をスキップしました (信頼度: {detect_res.confidence:.2f})"
                    logger.warning(msg)
                    errors.append(msg)
                    skipped_count += 1

            # キャンセルされていなければ保存
            if not (should_cancel and should_cancel()):
                if on_progress:
                    on_progress(total_pages, total_pages, "ファイルを保存中...")

                if is_overwrite:
                    doc.save_overwrite()
                else:
                    # 出力先ディレクトリが存在することを確認
                    out_dir = os.path.dirname(output_path)
                    if out_dir and not os.path.exists(out_dir):
                        os.makedirs(out_dir, exist_ok=True)
                    doc.save(output_path)
                
                success = True
            else:
                success = False

        except Exception as e:
            msg = f"ファイル処理エラー ({os.path.basename(input_path)}): {e}"
            logger.error(msg)
            errors.append(msg)
            success = False
        finally:
            doc.close()

        return ProcessResult(
            input_path=input_path,
            output_path=output_path,
            total_pages=total_pages,
            rotated_pages=rotated_count,
            skipped_pages=skipped_count,
            errors=errors,
            success=success
        )
