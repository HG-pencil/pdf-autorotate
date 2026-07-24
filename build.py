"""PDF AutoRotate - 配布用パッケージビルドスクリプト"""

import os
import sys
import glob
import shutil
import subprocess
import zipfile
import urllib.request

APP_NAME = "PDFAutoRotate"
ZIP_NAME = "PDFAutoRotate_portable.zip"
DELIVERABLES_DIR = r"G:\マイドライブ\Google Antigravity\deliverables"
TESSERACT_SYSTEM_DIR = r"C:\Program Files\Tesseract-OCR"

# jpn.traineddata がシステムに無い場合のダウンロードURL
TESSDATA_GITHUB_BASE = "https://github.com/tesseract-ocr/tessdata/raw/main"
REQUIRED_TRAINEDDATA = ["osd.traineddata", "jpn.traineddata", "eng.traineddata"]


def print_banner(msg):
    print("=" * 60)
    print(f"  {msg}")
    print("=" * 60)


def run_cmd(cmd):
    print(f"[RUN] {' '.join(cmd)}")
    r = subprocess.run(cmd)
    if r.returncode != 0:
        print(f"[ERROR] Command failed (exit {r.returncode})")
        sys.exit(r.returncode)


def download_file(url, dest):
    """URLからファイルをダウンロードする"""
    print(f"[DOWNLOAD] {url}")
    print(f"       -> {dest}")
    try:
        urllib.request.urlretrieve(url, dest)
        size_kb = os.path.getsize(dest) // 1024
        print(f"       OK ({size_kb} KB)")
    except Exception as e:
        print(f"[ERROR] Download failed: {e}")
        raise


def prepare_tesseract_portable(project_root):
    """Tesseract OCR のポータブル版を準備する"""
    dest = os.path.join(project_root, "tesseract_portable")
    if os.path.exists(dest):
        shutil.rmtree(dest)
    os.makedirs(dest, exist_ok=True)

    if not os.path.exists(TESSERACT_SYSTEM_DIR):
        print(f"[ERROR] Tesseract not found at {TESSERACT_SYSTEM_DIR}")
        sys.exit(1)

    print(f"[INFO] Copying Tesseract from {TESSERACT_SYSTEM_DIR} ...")

    # tesseract.exe
    shutil.copy2(os.path.join(TESSERACT_SYSTEM_DIR, "tesseract.exe"), dest)

    # DLLファイル
    for dll in glob.glob(os.path.join(TESSERACT_SYSTEM_DIR, "*.dll")):
        shutil.copy2(dll, dest)
        print(f"  -> {os.path.basename(dll)}")

    # tessdata
    tessdata_src = os.path.join(TESSERACT_SYSTEM_DIR, "tessdata")
    tessdata_dest = os.path.join(dest, "tessdata")
    os.makedirs(tessdata_dest, exist_ok=True)

    for fname in REQUIRED_TRAINEDDATA:
        src_file = os.path.join(tessdata_src, fname)
        dest_file = os.path.join(tessdata_dest, fname)

        if os.path.exists(src_file):
            shutil.copy2(src_file, dest_file)
            print(f"  -> tessdata/{fname} ({os.path.getsize(dest_file) // 1024} KB) [local]")
        else:
            # ローカルに無い場合はGitHubからダウンロード
            print(f"  [INFO] {fname} not found locally, downloading from GitHub...")
            url = f"{TESSDATA_GITHUB_BASE}/{fname}"
            download_file(url, dest_file)

    # tessdata/configs (OSD設定ファイル)
    configs_src = os.path.join(tessdata_src, "configs")
    if os.path.exists(configs_src):
        shutil.copytree(configs_src, os.path.join(tessdata_dest, "configs"), dirs_exist_ok=True)

    print(f"[INFO] Tesseract portable ready: {dest}")
    return dest


def zip_directory(src_dir, zip_path):
    """ディレクトリ全体をZIPに圧縮"""
    print(f"[INFO] Creating ZIP: {zip_path}")
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(src_dir):
            for f in files:
                fp = os.path.join(root, f)
                arcname = os.path.join(APP_NAME, os.path.relpath(fp, src_dir))
                zf.write(fp, arcname)


def cleanup_dist(dist_dir):
    """dist フォルダから不要ファイルを除去する"""
    print("[INFO] Cleaning up dist folder...")
    removed_count = 0
    removed_size = 0

    # 1. __pycache__ フォルダの除去
    for root, dirs, files in os.walk(dist_dir):
        for d in dirs:
            if d == "__pycache__":
                path = os.path.join(root, d)
                size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(path) for f in fs)
                shutil.rmtree(path)
                removed_size += size
                removed_count += 1
                print(f"  [DEL] {os.path.relpath(path, dist_dir)} ({size // 1024} KB)")

    # 2. .pyc ファイルの除去 (残存する場合)
    for root, dirs, files in os.walk(dist_dir):
        for f in files:
            if f.endswith('.pyc'):
                path = os.path.join(root, f)
                size = os.path.getsize(path)
                os.remove(path)
                removed_size += size
                removed_count += 1

    # 3. dist-info フォルダの除去 (パッケージメタデータ、実行時不要)
    internal_dir = os.path.join(dist_dir, "_internal")
    if os.path.exists(internal_dir):
        for item in os.listdir(internal_dir):
            if item.endswith('.dist-info'):
                path = os.path.join(internal_dir, item)
                size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(path) for f in fs)
                shutil.rmtree(path)
                removed_size += size
                removed_count += 1
                print(f"  [DEL] _internal/{item} ({size // 1024} KB)")

    # 4. _internal/tesseract/ 内のDLLと _internal/ 直下の重複チェック
    #    Python本体のモジュール(Pillow, PyMuPDF等)は _internal/ 直下のDLLを必要とするため、
    #    _internal/ 直下は絶対に残す。tesseract/ 内の重複DLLを削除する。
    #    tesseract.exe 実行時には _internal/ をPATHに含めてDLLを参照させる。
    tesseract_dir = os.path.join(internal_dir, "tesseract") if internal_dir else None
    if tesseract_dir and os.path.exists(tesseract_dir):
        internal_dlls = set()
        for f in os.listdir(internal_dir):
            if f.lower().endswith('.dll'):
                internal_dlls.add(f)

        for f in list(os.listdir(tesseract_dir)):
            if f.lower().endswith('.dll') and f in internal_dlls:
                internal_path = os.path.join(internal_dir, f)
                tesseract_path = os.path.join(tesseract_dir, f)
                if os.path.getsize(internal_path) == os.path.getsize(tesseract_path):
                    size = os.path.getsize(tesseract_path)
                    os.remove(tesseract_path)
                    removed_size += size
                    removed_count += 1
                    print(f"  [DEL] tesseract/{f} ({size // 1024} KB) [duplicate of _internal/{f}]")

    print(f"[INFO] Cleanup done: {removed_count} items removed, {removed_size // (1024*1024)} MB freed")


def main():
    print_banner("PDF AutoRotate - Build Start")

    project_root = os.path.dirname(os.path.abspath(__file__))
    os.chdir(project_root)

    pyinstaller_exe = os.path.join(project_root, "venv", "Scripts", "pyinstaller.exe")
    if not os.path.exists(pyinstaller_exe):
        print("[ERROR] PyInstaller not found in venv.")
        sys.exit(1)

    # 1. Tesseract ポータブル版準備 (jpn.traineddataが無ければ自動DL)
    prepare_tesseract_portable(project_root)

    # 2. 古いビルド削除
    for d in ["build", "dist"]:
        p = os.path.join(project_root, d)
        if os.path.exists(p):
            shutil.rmtree(p)
    if os.path.exists(ZIP_NAME):
        os.remove(ZIP_NAME)

    # 3. PyInstaller ビルド
    print("[INFO] Running PyInstaller ...")
    run_cmd([pyinstaller_exe, "--clean", "--noconfirm", "build.spec"])

    dist_dir = os.path.join(project_root, "dist", APP_NAME)
    exe_path = os.path.join(dist_dir, f"{APP_NAME}.exe")
    if not os.path.exists(exe_path):
        print(f"[ERROR] Build failed: {exe_path} not found")
        sys.exit(1)
    print(f"[INFO] Build OK: {exe_path}")

    # 4. ゴミデータ除去
    cleanup_dist(dist_dir)

    # 5. README同梱
    readme = os.path.join(project_root, "README.md")
    if os.path.exists(readme):
        shutil.copy(readme, os.path.join(dist_dir, "README.txt"))

    # 6. 最終サイズ確認
    total_size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(dist_dir) for f in fs)
    print(f"[INFO] Final dist size: {total_size // (1024*1024)} MB")

    # 7. ZIP圧縮
    zip_directory(dist_dir, ZIP_NAME)
    zip_size = os.path.getsize(ZIP_NAME) // (1024 * 1024)
    print(f"[INFO] ZIP created: {ZIP_NAME} ({zip_size} MB)")

    # 8. 納品先コピー
    if os.path.exists(DELIVERABLES_DIR):
        dest_zip = os.path.join(DELIVERABLES_DIR, ZIP_NAME)
        shutil.copy(ZIP_NAME, dest_zip)
        print(f"[INFO] Delivered to: {dest_zip}")
    else:
        print("[INFO] Deliverables folder not found, ZIP stays in project root.")

    print_banner("Build Complete!")


if __name__ == "__main__":
    main()
