# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for p7m2pdf — cross-platform build."""

import platform

block_cipher = None

a = Analysis(
    ['src/app.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('fonts/DejaVuSans.ttf', 'fonts'),
        ('assets/icon.png', 'assets'),
    ],
    hiddenimports=[
        'asn1crypto',
        'asn1crypto.cms',
        'asn1crypto.x509',
        'PIL',
        'fpdf',
        'docx',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# Icon path (Windows uses .ico, macOS uses .icns — .ico works for both in PyInstaller)
_icon = 'assets/icon.ico' if platform.system() == 'Windows' else None

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='p7m2pdf',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon=_icon,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='p7m2pdf',
)

# macOS: create .app bundle
if platform.system() == 'Darwin':
    app = BUNDLE(
        coll,
        name='p7m2pdf.app',
        icon=None,
        bundle_identifier='com.p7m2pdf.app',
        info_plist={
            'CFBundleShortVersionString': '1.0.0',
            'NSHighResolutionCapable': True,
        },
    )
