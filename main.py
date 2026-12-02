"""DICOM Reader desktop program (PySide6). Run: python main.py  — or the packaged DICOMReader.exe."""
import multiprocessing
import os
import sys
import traceback
from pathlib import Path


def _state_dir():
    # Kept free of project imports so a startup error can always be written down.
    path = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "DICOMReader"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _arabic():
    try:
        from desktop.i18n import is_arabic
        return is_arabic()
    except Exception:
        return False


# Text found in the error when the packaged program lacks Python or one of its libraries.
_MISSING_PARTS = ("No module named", "ModuleNotFoundError", "ImportError", "DLL load failed",
                  "Could not load the Qt platform plugin", "cannot load library")


def explain_startup_error(details):
    """Return (clear first line, exact error the program hit) for a startup failure."""
    lines = [line for line in details.strip().splitlines() if line.strip()]
    exact = lines[-1].strip() if lines else "unknown error"
    if any(part.lower() in details.lower() for part in _MISSING_PARTS):
        head = ("PACKAGE INCOMPLETE: the program could not start because Python or one of its libraries "
                "is missing from the program folder (_internal). Copy the whole folder again or rebuild the program.")
    else:
        head = "PROGRAM ERROR: the program could not start."
    return head, exact


def _show_fatal(message):
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
        QApplication.instance() or QApplication(sys.argv)
        QMessageBox.critical(None, "DICOM Reader", message)
    except Exception:
        print(message, file=sys.stderr)


def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    multiprocessing.freeze_support()
    try:
        from desktop.i18n import device_locale, select_language, is_arabic
        os.environ.setdefault("DICOM_DEVICE_LANGUAGE", select_language(device_locale()))
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QFont
        from PySide6.QtWidgets import QApplication
        from gui.style import stylesheet

        app = QApplication.instance() or QApplication(argv)
        app.setApplicationName("DICOMReader")
        app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if is_arabic() else Qt.LayoutDirection.LeftToRight)
        app.setFont(QFont("Segoe UI", 11))
        app.setStyleSheet(stylesheet(is_arabic()))

        from gui.main_window import MainWindow
        window = MainWindow()
        window.show()
        # Opening a file with the program (e.g. double-click on a .dcm) loads it directly.
        paths = [a for a in argv[1:] if not a.startswith("--") and os.path.isfile(a)]
        if paths:
            window.open_path(paths[0])
        return app.exec()
    except BaseException as error:
        if isinstance(error, SystemExit):
            raise
        details = traceback.format_exc()
        head, exact = explain_startup_error(details)
        written = f"{head}\nExact error shown by the program: {exact}\n\n{details}"
        try:
            (_state_dir() / "startup.log").write_text(written, encoding="utf-8")
        except OSError:
            pass
        missing = head.startswith("PACKAGE INCOMPLETE")
        if _arabic():
            intro = ("البرنامج لم يعمل لأن Python أو إحدى مكتباته غير موجودة داخل مجلد البرنامج (_internal). "
                     "انسخ المجلد كاملاً أو أعد بناء البرنامج." if missing else "تعذر فتح البرنامج.")
            where = "سجل الخطأ في %LOCALAPPDATA%\\DICOMReader\\startup.log."
        else:
            intro = ("The program could not start because Python or one of its libraries is missing from the "
                     "program folder (_internal). Copy the whole folder again or rebuild the program."
                     if missing else "Unable to open the program.")
            where = "Error log: %LOCALAPPDATA%\\DICOMReader\\startup.log."
        _show_fatal(f"{intro}\n{where}\n\n{exact}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
