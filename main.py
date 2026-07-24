"""PDF AutoRotate - アプリケーション起動スクリプト"""

import sys
import os
import logging

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.config import setup_environment

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("main")


def main():
    logger.info("PDF AutoRotate 起動中...")
    try:
        setup_environment()
        from src.gui.app import PDFAutoRotateApp
        app = PDFAutoRotateApp()
        app.mainloop()
    except Exception as e:
        logger.critical(f"起動エラー: {e}", exc_info=True)
        try:
            from tkinter import messagebox, Tk
            root = Tk()
            root.withdraw()
            messagebox.showerror("起動エラー", f"PDF AutoRotate を起動できませんでした。\n\n{e}")
            root.destroy()
        except Exception:
            pass
        sys.exit(1)


if __name__ == "__main__":
    main()
