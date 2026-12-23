# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files

datas = [('assests', 'assests')]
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
