"""PDF AutoRotate - 方向検出モジュール (Tesseract OSD)"""

import os
import sys
import subprocess
import logging
from dataclasses import dataclass
from PIL import Image, ImageOps, ImageEnhance
import io

logger = logging.getLogger(__name__)


@dataclass
class OrientationResult:
    """方向検出の結果"""
    angle: int          # 補正に必要な回転角度 (0, 90, 180, 270)
    reliable: bool      # 検出結果の信頼性
    confidence: float   # 信頼度


class OrientationDetector:
    """Tesseract OCR OSD を使用した日本語/英語文書画像の方向検出器"""

    def __init__(self):
        self._tesseract_path = self._resolve_tesseract_path()
        self._tessdata_path = self._resolve_tessdata_path()
        logger.info(f"Tesseract path resolved: {self._tesseract_path}")
        logger.info(f"Tessdata path resolved: {self._tessdata_path}")

    def _resolve_tesseract_path(self) -> str:
        """Tesseractバイナリのパスを動的に解決する"""
        if getattr(sys, 'frozen', False):
            bundled_path = os.path.join(sys._MEIPASS, 'tesseract', 'tesseract.exe')
            if os.path.exists(bundled_path):
                return bundled_path

        # Search in local tesseract_portable folder for development/testing environment
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        local_path = os.path.join(base_dir, 'tesseract_portable', 'tesseract.exe')
        if os.path.exists(local_path):
            return local_path

        default_paths = [
            os.path.join(r"C:\Program Files\Tesseract-OCR", "tesseract.exe"),
            os.path.join(r"C:\Program Files (x86)\Tesseract-OCR", "tesseract.exe"),
        ]
        for path in default_paths:
            if os.path.exists(path):
                return path

        import shutil
        path_in_env = shutil.which("tesseract")
        if path_in_env:
            return path_in_env

        raise RuntimeError(
            "Tesseract-OCR not found.\n"
            "Please install it in C:\\Program Files\\Tesseract-OCR."
        )

    def _resolve_tessdata_path(self) -> str:
        """tessdataのパスを解決する"""
        if "TESSDATA_PREFIX" in os.environ:
            return os.environ["TESSDATA_PREFIX"]

        tesseract_dir = os.path.dirname(self._tesseract_path)
        tessdata_dir = os.path.join(tesseract_dir, "tessdata")
        if os.path.exists(tessdata_dir):
            return tessdata_dir

        if getattr(sys, 'frozen', False):
            bundled_tessdata = os.path.join(sys._MEIPASS, 'tessdata')
            if os.path.exists(bundled_tessdata):
                return bundled_tessdata

        raise RuntimeError("tessdata folder not found.")

    @property
    def is_available(self) -> bool:
        """検出器が利用可能か"""
        return os.path.exists(self._tesseract_path)

    def preprocess_image(self, image: Image.Image) -> Image.Image:
        """OCR速度向上のため画像を前処理・縮小する"""
        img = ImageOps.grayscale(image)
        enhancer = ImageEnhance.Contrast(img)
        img = enhancer.enhance(2.0)
        sharpener = ImageEnhance.Sharpness(img)
        img = sharpener.enhance(1.5)

        # Max width/height to 1000px for faster OCR
        max_size = 1000
        if img.width > max_size or img.height > max_size:
            img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)

        return img

    def detect(self, image: Image.Image) -> OrientationResult:
        """Detect the orientation of the image using multi-angle OCR validation.

        Args:
            image: PIL Image

        Returns:
            OrientationResult: The result of detection
        """
        import re

        # Preprocess the image (resize and enhance for faster OCR)
        processed_img = self.preprocess_image(image)
        
        # 1. Test 0 degrees (no rotation) first
        text_0 = self._run_ocr(processed_img, 0)
        score_0 = self._evaluate_text(text_0)
        logger.debug(f"Angle 0 score: {score_0} (len: {len(text_0)})")
        
        # Early exit condition for Japanese consecutive characters or English words
        ja_seq_count_0 = sum(len(m) for m in re.findall(r'[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9faf]{2,}', text_0))
        en_count_0 = len(re.findall(r'\b[a-zA-Z]{3,}\b', text_0))
        
        # Threshold 20 (high enough to prevent false early exits on garbage OCR results)
        if ja_seq_count_0 >= 20 or en_count_0 >= 20:
            logger.info(f"OSD (Early Exit): Angle 0 confirmed. JaSeq={ja_seq_count_0}, En={en_count_0}")
            return OrientationResult(angle=0, reliable=True, confidence=100.0)
            
        # 2. If not early exited, test other angles (180, 90, 270)
        angles = [180, 90, 270]
        scores = {0: score_0}
        
        for angle in angles:
            text = self._run_ocr(processed_img, angle)
            score = self._evaluate_text(text)
            scores[angle] = score
            logger.debug(f"Angle {angle} score: {score}")
            
            # Early exit for other angles if extremely high score found
            ja_seq_count = sum(len(m) for m in re.findall(r'[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9faf]{2,}', text))
            en_count = len(re.findall(r'\b[a-zA-Z]{3,}\b', text))
            if ja_seq_count >= 20 or en_count >= 20:
                logger.info(f"OSD (Early Exit): Angle {angle} confirmed. JaSeq={ja_seq_count}, En={en_count}")
                return OrientationResult(angle=angle, reliable=True, confidence=100.0)
                
        # Find the angle with the highest score
        best_angle = max(scores, key=scores.get)
        best_score = scores[best_angle]
        
        # Reliability check (must have at least score 5 to prevent false rotation on images/empty pages)
        reliable = best_score >= 5
        
        logger.info(f"OSD Final: Best Angle={best_angle} (Score={best_score}), Reliable={reliable}")
        
        if reliable:
            return OrientationResult(angle=best_angle, reliable=True, confidence=float(best_score))
        else:
            return OrientationResult(angle=0, reliable=False, confidence=0.0)

    def _run_ocr(self, image: Image.Image, angle: int) -> str:
        """Run OCR on the rotated image using jpn+eng languages."""
        if angle != 0:
            rotated_img = image.rotate(angle, expand=True)
        else:
            rotated_img = image
            
        img_byte_arr = io.BytesIO()
        rotated_img.save(img_byte_arr, format='PNG')
        img_bytes = img_byte_arr.getvalue()
        
        # Tesseract command using both Japanese and English languages
        cmd = [
            self._tesseract_path,
            "stdin",
            "stdout",
            "-l", "jpn+eng",
            "--psm", "6",
            "--dpi", "150"
        ]
        
        env = os.environ.copy()
        env["TESSDATA_PREFIX"] = self._tessdata_path
        
        if getattr(sys, 'frozen', False):
            meipass = sys._MEIPASS
            current_path = env.get("PATH", "")
            env["PATH"] = meipass + os.pathsep + current_path
            
        try:
            startupinfo = None
            if sys.platform == "win32":
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = subprocess.SW_HIDE
                
            process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                startupinfo=startupinfo
            )
            stdout_data, stderr_data = process.communicate(input=img_bytes)
            
            if process.returncode != 0:
                return ""
                
            return stdout_data.decode("utf-8", errors="ignore")
        except Exception:
            return ""

    def _evaluate_text(self, text: str) -> int:
        """Evaluate text quality for orientation decision."""
        import re
        if not text:
            return 0
            
        # Count sequential Japanese characters (Hiragana, Katakana, Kanji) of length >= 2
        # Use ASCII-safe Unicode escapes to avoid non-ASCII characters in source code
        ja_pattern = r'[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9faf]{2,}'
        ja_seq_matches = re.findall(ja_pattern, text)
        ja_seq_chars = sum(len(m) for m in ja_seq_matches)
        
        # Count English words of length >= 3 (weight 2)
        en_words = len(re.findall(r'\b[a-zA-Z]{3,}\b', text))
        
        # We ignore isolated single Japanese characters to filter out OCR noise.
        # Score formula balances Japanese consecutive character counts and English words.
        score = (ja_seq_chars * 3) + (en_words * 2)
        return score
