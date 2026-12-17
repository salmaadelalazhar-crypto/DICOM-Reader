# -*- coding: utf-8 -*-
"""
Main window for medical DICOM reader: keyboard-driven, high contrast, clean clinical reports.
"""
import os
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QMainWindow,
    QProgressBar,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.processing import examination_slices
from desktop.i18n import is_arabic, tr
from desktop.runtime import resolve_sample_path
from gui.result_view import MultiFrameResultView, ResultView
from gui.widgets import Collapsible, button, clear_layout, label, notice
from gui.workers import ReadWorker


class MainWindow(QMainWindow):
    """Accessible main window for DICOM examination reading."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle(tr("قارئ ملفات DICOM - الإصدار السريري الميسر"))
        self.resize(1020, 840)
        self.worker = None
        self.results = []
        self.failed = []
        self.slice_view = None
        self.is_archive = False

        self._build_ui()
        self._setup_shortcuts()
        self._show_idle()

    def _build_ui(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        self.root = QVBoxLayout(container)
        self.root.setSpacing(14)
        self.root.setContentsMargins(20, 20, 20, 20)
        scroll.setWidget(container)
        self.setCentralWidget(scroll)

        header = QHBoxLayout()
        self.title_label = label(tr("قارئ ملفات DICOM"), "h1")
        header.addWidget(self.title_label, 1)

        self.open_btn = button(tr("📂 فتح ملف أشعة أو مضغوط (Ctrl+O)"), "primary")
        self.open_btn.clicked.connect(self.choose_file)
        header.addWidget(self.open_btn)

        sample = resolve_sample_path()
        if sample and os.path.exists(sample):
            self.sample_btn = button(tr("🧪 تجربة ملف العينة السريرية"), "solid")
            self.sample_btn.clicked.connect(lambda: self.open_path(sample))
            header.addWidget(self.sample_btn)

        self.root.addLayout(header)

        self.status = QVBoxLayout()
        self.root.addLayout(self.status)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.root.addWidget(self.progress)

        self.results_box = QVBoxLayout()
        self.root.addLayout(self.results_box)

    def _setup_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+O"), self, self.choose_file)
        QShortcut(QKeySequence("PageDown"), self, self._shortcut_next_slice)
        QShortcut(QKeySequence("PageUp"), self, self._shortcut_prev_slice)

    def _shortcut_next_slice(self):
        if self.slice_view is not None:
            self.slice_view.next_slice()

    def _shortcut_prev_slice(self):
        if self.slice_view is not None:
            self.slice_view.previous_slice()

    def choose_file(self):
        filters = tr("ملفات الأشعة والمحفوظات (*.dcm *.DCM *.zip *.ZIP);;جميع الملفات (*.*)")
        path, _ = QFileDialog.getOpenFileName(self, tr("اختر ملف أشعة أو ملف مضغوط"), "", filters)
        if path:
            self.open_path(path)

    def open_path(self, path):
        if not path or not os.path.exists(path):
            return
        self._clear_results()
        self.is_archive = path.lower().endswith(".zip")
        self._set_status(notice(tr("جارٍ قراءة الملف وتحليل القياسات الطبية...")))
        self.progress.setRange(0, 0)
        self.progress.setVisible(True)
        self.open_btn.setEnabled(False)

        self.worker = ReadWorker(path)
        self.worker.finished.connect(self._analyzed)
        self.worker.failed.connect(self._analysis_failed)
        self.worker.start()

    def _finish_loading(self):
        self.progress.setVisible(False)
        self.open_btn.setEnabled(True)
        clear_layout(self.status)

    def _analysis_failed(self, message):
        self._finish_loading()
        self._set_status(notice(message or tr("تعذر فتح الملف. تأكد أنه ملف أشعة DICOM سليم."), "error"))

    def _analyzed(self, outcome):
        self._finish_loading()
        self.results, self.failed = outcome
        box = self.results_box

        if self.failed:
            failed_lines = "\n".join(f"- {n}: {e}" for n, e in self.failed)
            failed_widget = Collapsible(
                tr("⚠️ ملفات تعذّرت قراءتها ({v0})", v0=len(self.failed)),
                lambda: label(failed_lines)
            )
            box.addWidget(failed_widget)

        if not self.results:
            box.addWidget(notice(tr("تعذّرت قراءة الملفات. تأكد أنها ملفات DICOM سليمة تحتوي على صور."), "error"))
            return

        if self.is_archive or len(self.results) > 1 or self.results[0].slices:
            slices = examination_slices(self.results)
            self.slice_view = MultiFrameResultView(slices)
            box.addWidget(self.slice_view)
        else:
            box.addWidget(ResultView(0, *self.results[0]))

    def _clear_results(self):
        if self.slice_view is not None:
            self.slice_view.stop_audio()
            self.slice_view = None
        clear_layout(self.results_box)
        self.results, self.failed = [], []

    def _set_status(self, widget):
        clear_layout(self.status)
        if widget is not None:
            self.status.addWidget(widget)

    def _show_idle(self):
        self._set_status(notice(tr("لم يتم رفع أي ملف بعد. بانتظار ملف الأشعة أو الملف المضغوط.")))
