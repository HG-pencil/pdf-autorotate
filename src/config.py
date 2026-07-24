"""PDF AutoRotate - アプリケーション設定"""

import sys
import os

# アプリケーション情報
APP_NAME = "PDF AutoRotate"
APP_VERSION = "1.1.0"
APP_AUTHOR = "H.G.pencil"

# ウィンドウサイズ（コンパクト設計：高DPI環境でもはみ出さない）
WINDOW_WIDTH = 600
WINDOW_HEIGHT = 650
WINDOW_MIN_WIDTH = 500
WINDOW_MIN_HEIGHT = 550

# PDF処理設定
DEFAULT_DPI = 200  # 方向検出用の画像解像度（高すぎると遅く、低すぎると検出精度低下）
DEFAULT_SUFFIX = "_rotated"  # 別名保存時の接尾辞

# 方向検出設定 (Tesseract OSD の orientation_conf 値; 2.0以上で信頼とみなす)
CONFIDENCE_THRESHOLD = 2.0

# GUI更新間隔（ミリ秒）
GUI_UPDATE_INTERVAL_MS = 100


def is_frozen() -> bool:
    """PyInstallerでビルドされた実行ファイルかどうか"""
    return getattr(sys, 'frozen', False)


def get_base_path() -> str:
    """アプリケーションのベースパスを取得"""
    if is_frozen():
        return sys._MEIPASS
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_resource_path(relative_path: str) -> str:
    """リソースファイルの絶対パスを取得（PyInstaller対応）"""
    return os.path.join(get_base_path(), relative_path)


def setup_environment():
    """アプリケーション環境のセットアップ"""
    # PyInstallerバンドル時のパス設定
    if is_frozen():
        base = sys._MEIPASS
        os.environ.setdefault('PATH', '')
        os.environ['PATH'] = base + os.pathsep + os.environ['PATH']
