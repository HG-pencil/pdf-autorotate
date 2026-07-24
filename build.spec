# -*- mode: python ; coding: utf-8 -*-

import sys
import os
from PyInstaller.utils.hooks import collect_all, collect_data_files

project_root = os.path.abspath(os.getcwd())

# customtkinter
datas_ctk, binaries_ctk, hiddenimports_ctk = collect_all('customtkinter')

# tkinterdnd2
datas_dnd = collect_data_files('tkinterdnd2')

# Tesseract portable: datas として登録（binariesにするとDLL依存解析で二重コピーが発生するため）
datas_tesseract = []
tesseract_src = os.path.join(project_root, 'tesseract_portable')
if os.path.exists(tesseract_src):
    for root_dir, dirs, files in os.walk(tesseract_src):
        for f in files:
            src_file = os.path.join(root_dir, f)
            rel_dir = os.path.relpath(root_dir, tesseract_src)
            dest_dir = os.path.join('tesseract', rel_dir) if rel_dir != '.' else 'tesseract'
            datas_tesseract.append((src_file, dest_dir))

datas = datas_ctk + datas_dnd + datas_tesseract
binaries = binaries_ctk  # Tesseract は datas に移動済み

hiddenimports = [
    'src', 'src.config',
    'src.core', 'src.core.pdf_handler', 'src.core.orientation_detector', 'src.core.processor',
    'src.gui', 'src.gui.app', 'src.gui.widgets',
    'tkinterdnd2',
] + hiddenimports_ctk

a = Analysis(
    ['main.py'],
    pathex=[project_root],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name='PDFAutoRotate',
    debug=False,
    strip=False,
    upx=True,
    console=False,
)

coll = COLLECT(
    exe, a.binaries, a.zipfiles, a.datas,
    strip=False, upx=True, upx_exclude=[],
    name='PDFAutoRotate',
)
