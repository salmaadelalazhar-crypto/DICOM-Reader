# -*- coding: utf-8 -*-
"""
Clinical examination view: single medical report title, Enter-key activation, PageUp/PageDown navigation.
"""
import hashlib
import os
from datetime import datetime
from html import escape

import shiboken6
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QGridLayout, QVBoxLayout, QHBoxLayout, QTableWidget,
    QTableWidgetItem, QHeaderView, QComboBox
)

from core.processing import (
    GTTS_OK, build_examination_summary, examination_excel_bytes, to_excel_bytes, tts_bytes
)
from desktop.i18n import tr
from gui.widgets import (
    AccessibleCheckBox, AudioBlock, ImageView, button, label, notice, save_bytes
)
from gui.workers import run_task

_audio_cache = {}

_PATIENT_LABELS = ('معرّف المريض', 'اسم المريض', 'عمر المريض', 'جنس المريض')


def _patient_keys():
    return {tr(k) for k in _PATIENT_LABELS}


def clinical_meta_table(meta):
    """Examination data table; patient data is never shown here (see patient_label)."""
    patient = _patient_keys()
    items = [(k, str(v)) for k, v in meta.items() if k not in patient]

    table = QTableWidget(len(items), 2)
    table.setHorizontalHeaderLabels([tr('البيان الطبي'), tr('القيمة')])
    table.setAccessibleName(tr('معلومات الفحص'))
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
    table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
    for row, (k, v) in enumerate(items):
        for col, text in enumerate((k, v)):
            item = QTableWidgetItem(text)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            table.setItem(row, col, item)
    return table


def _file_stem(name):
    stem = os.path.splitext(os.path.basename(str(name or '')))[0]
    return stem or 'report'


class SingleResultView(QWidget):
    """Report of one image/slice: picture, data table, hidden patient data, audio and Excel."""

    def __init__(self, name, meta, analysis, report_lines, slice_number=None):
        super().__init__()
        self.name = name
        self.meta = meta
        self.analysis = analysis
        self.lines = list(report_lines)
        self.slice_number = slice_number
        self._tts_task = None
        self.text = " ".join(self.lines)
        self.audio_key = hashlib.sha256(self.text.encode("utf-8")).hexdigest()
        stem = _file_stem(name)
        self.file_stem = f"{stem}_slice_{slice_number}" if slice_number is not None else stem

        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(24)

        # image and examination data column
        left = QVBoxLayout()
        caption = tr('{v0} - الشريحة {v1}',
                     v0=meta.get(tr('الجزء المفحوص'), tr('فحص طبي')),
                     v1=slice_number if slice_number is not None else meta.get(tr('الشريحة الحالية'), '1'))
        left.addWidget(ImageView(analysis["norm"], caption))

        self.table = clinical_meta_table(self.meta)
        left.addWidget(self.table)

        self.patient_toggle = AccessibleCheckBox(tr('إظهار بيانات المريض'))
        self.patient_toggle.setToolTip(tr('اضغط Enter لإظهار بيانات المريض أو إخفائها'))
        self.patient_toggle.setShortcut("Alt+P")
        self.patient_toggle.setChecked(False)
        left.addWidget(self.patient_toggle)

        patient = _patient_keys()
        patient_lines = [f"{k}: {v}" for k, v in meta.items() if k in patient]
        self.patient_label = label("\n".join(patient_lines) or tr('غير متوفر'), "report")
        self.patient_label.setAccessibleName(tr('بيانات المريض'))
        self.patient_label.setVisible(False)
        left.addWidget(self.patient_label)
        self.patient_toggle.toggled.connect(self.patient_label.setVisible)
        left.addStretch(1)

        # report column - one explicit title only
        right = QVBoxLayout()
        report_title = tr('التقرير الطبي للشريحة') if slice_number is not None else tr('التقرير الطبي')
        right.addWidget(label(report_title, "h3"))

        report = label("<br>".join(escape(line) for line in self.lines), "report", rich=True)
        report.setAccessibleName(report_title)
        report.setAccessibleDescription(self.text)
        right.addWidget(report)

        row = QHBoxLayout()
        self.listen_btn = button(tr('🔊 الاستماع للتقرير'), tip=tr('يحوّل نص التقرير إلى كلام مسموع'))
        self.play_btn = self.listen_btn  # old name
        self.excel_btn = button(tr('⬇️ تنزيل التقرير (Excel)'), "download")
        row.addWidget(self.listen_btn)
        row.addWidget(self.excel_btn)
        right.addLayout(row)

        self.status = QVBoxLayout()
        right.addLayout(self.status)
        self.audio_box = QVBoxLayout()
        right.addLayout(self.audio_box)
        right.addStretch(1)

        grid.addLayout(left, 0, 0)
        grid.addLayout(right, 0, 1)
        grid.setColumnStretch(0, 10)
        grid.setColumnStretch(1, 13)

        self.listen_btn.clicked.connect(self.listen)
        self.excel_btn.clicked.connect(self.save_excel)

        if self.audio_key in _audio_cache:
            self._show_audio(_audio_cache[self.audio_key], autoplay=False)

    def _set_status(self, widget):
        while self.status.count():
            w = self.status.takeAt(0).widget()
            if w:
                w.deleteLater()
        if widget:
            self.status.addWidget(widget)

    def listen(self):
        if not GTTS_OK:
            self._set_status(notice(tr('خدمة الصوت غير متوفرة حالياً.'), "warning"))
            return
        self.listen_btn.setEnabled(False)
        self._set_status(label(tr('جارٍ تجهيز الصوت...'), "caption"))
        # keep a reference so the worker is not garbage-collected before it finishes
        self._tts_task = run_task(tts_bytes, self.text, on_done=self._audio_ready, on_error=self._audio_failed)

    def _audio_ready(self, mp3):
        _audio_cache[self.audio_key] = mp3
        self._tts_task = None
        if not shiboken6.isValid(self):  # view closed while the audio was being prepared
            return
        self.listen_btn.setEnabled(True)
        self._set_status(None)
        self._show_audio(mp3, autoplay=True)

    def _audio_failed(self, _error):
        self._tts_task = None
        if not shiboken6.isValid(self):
            return
        self.listen_btn.setEnabled(True)
        self._set_status(notice(tr('تعذّر الاتصال بخدمة الصوت.'), "error"))

    def _show_audio(self, mp3, autoplay=False):
        while self.audio_box.count():
            w = self.audio_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        block = AudioBlock(mp3, default_name=f"{self.file_stem}.mp3",
                           title=tr('صوت التقرير الطبي'), autoplay=autoplay)
        self.audio_box.addWidget(block)

    def stop_audio(self):
        for i in range(self.audio_box.count()):
            w = self.audio_box.itemAt(i).widget()
            if w is not None and hasattr(w, "stop_audio"):
                w.stop_audio()

    def save_excel(self):
        data = to_excel_bytes(self.meta, self.analysis, self.lines)
        save_bytes(self, data, f"medical_report_{self.file_stem}.xlsx", "Excel Files (*.xlsx)")


class ExaminationResultView(QWidget):
    """Whole examination (multi-frame file or ZIP): one slice at a time, PageUp/PageDown."""
    activeChanged = Signal(int)

    def __init__(self, slices, is_archive=False):
        super().__init__()
        self.slices = list(slices)
        self.is_archive = is_archive
        self.active_index = -1
        self.view = None
        self.views = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        title = tr('ملخص الفحص بالكامل')
        layout.addWidget(label(title, "h2"))
        summary_lines = build_examination_summary(self.slices)
        summary = label("<br>".join(escape(line) for line in summary_lines[1:]), "report", rich=True)
        summary.setAccessibleName(title)
        summary.setAccessibleDescription(" ".join(summary_lines))
        layout.addWidget(summary)

        navigation = QHBoxLayout()
        self.previous_btn = button(tr('الشريحة السابقة (Page Up)'), "solid")
        self.slice_box = QComboBox()
        self.slice_box.setAccessibleName(tr('اختيار الشريحة'))
        for index in range(len(self.slices)):
            self.slice_box.addItem(tr('الشريحة {v0} من {v1}', v0=index + 1, v1=len(self.slices)))
        self.next_btn = button(tr('الشريحة التالية (Page Down)'), "solid")
        navigation.addWidget(self.previous_btn)
        navigation.addWidget(self.slice_box, 1)
        navigation.addWidget(self.next_btn)
        layout.addLayout(navigation)

        self.view_box = QVBoxLayout()
        layout.addLayout(self.view_box)

        actions = QHBoxLayout()
        self.exam_excel_btn = button(tr('تنزيل ملخص الفحص بالكامل (Excel)'), "download")
        self.all_excel_btn = self.exam_excel_btn  # old name
        actions.addWidget(self.exam_excel_btn)
        layout.addLayout(actions)

        self.slice_box.currentIndexChanged.connect(self.set_current)
        self.previous_btn.clicked.connect(self.prev_slice)
        self.next_btn.clicked.connect(self.next_slice)
        self.exam_excel_btn.clicked.connect(self.save_all_excel)
        self.set_current(0)

    @property
    def current(self):
        return self.active_index

    def set_current(self, index):
        if not 0 <= index < len(self.slices) or index == self.active_index:
            return
        if self.view is not None:
            self.view.stop_audio()
            self.view.setVisible(False)
        self.active_index = index
        if self.slice_box.currentIndex() != index:
            self.slice_box.blockSignals(True)
            self.slice_box.setCurrentIndex(index)
            self.slice_box.blockSignals(False)

        self.previous_btn.setEnabled(index > 0)
        self.next_btn.setEnabled(index < len(self.slices) - 1)
        if index not in self.views:
            item = self.slices[index]
            name = item.meta.get(tr('اسم الملف'), 'scan')
            self.views[index] = SingleResultView(name, item.meta, item.analysis, item.lines,
                                                 slice_number=index + 1)
            self.view_box.addWidget(self.views[index])
        self.view = self.views[index]
        self.view.setVisible(True)
        self.activeChanged.emit(index)

    def next_slice(self):
        self.set_current(self.active_index + 1)

    def prev_slice(self):
        self.set_current(self.active_index - 1)

    previous_slice = prev_slice

    def stop_audio(self):
        for view in self.views.values():
            view.stop_audio()

    def save_all_excel(self):
        data = examination_excel_bytes(self.slices)
        save_bytes(self, data, f"examination_summary_{datetime.now():%Y%m%d_%H%M%S}.xlsx", "Excel (*.xlsx)")


# old names, kept so existing imports keep working
ResultView = SingleResultView
MultiFrameResultView = ExaminationResultView
