# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

# 素材目录：逐文件收集，便于精确排除不参与打包的原始录屏
ASSETS_DIR = Path(SPECPATH) / "assests"
# 仅保留在仓库中，不写入 exe：
# - 原始录屏文件
# - 已提取纯音频的视频源（运行时只使用 finished_audio.m4a）
EXCLUDED_ASSETS = {"12月16日 (2).mp4", "finished.mp4"}

datas = []
for asset in ASSETS_DIR.rglob("*"):
    if not asset.is_file() or asset.name in EXCLUDED_ASSETS:
        continue
    relative_parent = asset.parent.relative_to(ASSETS_DIR)
    datas.append((str(asset), str(Path("assests") / relative_parent)))
print(f"[打包] 素材文件 {len(datas)} 项，已排除 {sorted(EXCLUDED_ASSETS)}")
datas += collect_data_files('mediapipe')


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['jax', 'jaxlib', 'IPython'],
    noarchive=False,
    optimize=0,
)
import os
idx = next(i for i, item in enumerate(a.scripts) if item[0] == 'pyi_rth_pyqt5')
a.scripts.insert(idx, ('packaging_imports', os.path.join(SPECPATH, 'packaging_imports.py'), 'PYSOURCE'))
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='PosturePet',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
