# -*- coding: utf-8 -*-
"""
Build DICOMReader.exe on Windows: python build_windows.py (after installing requirements-desktop.txt).
"""
import sys
from pathlib import Path
import PyInstaller.__main__

if sys.platform != "win32":
    raise SystemExit("Windows EXE must be built on Windows (use GitHub Actions).")

root = Path(__file__).resolve().parent
voices_dir = root / "assets" / "voices"

args = [
    "--noconfirm",
    "--clean",
    "--onedir",
    "--windowed",
    "--name=DICOMReader",
    "--paths=" + str(root),
    "--add-data=" + str(root / "desktop" / "translations.json") + ";desktop",
    "--copy-metadata=pydicom",
    "--hidden-import=pydicom.pixels.decoders.pylibjpeg",
    "--hidden-import=PySide6.QtMultimedia",
    "--hidden-import=lameenc",
    # Unused heavy Qt parts are excluded to keep the program small and fast to start.
    "--exclude-module=PySide6.QtWebEngineCore",
    "--exclude-module=PySide6.QtWebEngineWidgets",
    "--exclude-module=PySide6.Qt3DCore",
    "--exclude-module=PySide6.QtQuick3D",
    "--exclude-module=tkinter",
]

if voices_dir.is_dir():
    args += ["--add-data=" + str(voices_dir) + ";assets/voices"]

for package in ["pydicom", "pylibjpeg", "libjpeg", "openjpeg", "piper_tts", "onnxruntime"]:
    args += ["--collect-all=" + package]

args += [str(root / "main.py")]
PyInstaller.__main__.run(args)