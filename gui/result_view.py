# -*- coding: utf-8 -*-
"""
Clinical examination view: single medical report title, Enter-key activation, PageUp/PageDown navigation.
"""
import hashlib
from datetime import datetime
from html import escape
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QGridLayout, QVBoxLayout, QHBoxLayout, QTableWidget,
    QTableWidgetItem, QHeaderView, QComboBox
)

from core.processing import build_excel, build_slices_excel, tts_bytes, GTTS_OK
from desktop.i18n import tr
from gui.style import ImageView
from gui.widgets import (
    label, button, notice, save_bytes, AudioBlock, AccessibleCheckBox
)
from gui.workers import run_task

_audio_cache = {}


def clinical_meta_table(meta, include_patient=False):
    table = QTableWidget()
    table.setColumnCount(2)
    table.setHorizontalHeaderLabels([tr('البيان الطبي'), tr('القيمة')])
    table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
    table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)

    patient_keys = {
        tr('معرّف المريض'), tr('اسم المريض'), tr('عمر المريض'), tr('جنس المريض')
    }

    display_items = [
        (k, str(v)) for k, v in meta.items()
        if include_patient or (k not in patient_keys)
    ]

    table.setRowCount(len(display_items))
    for row, (k, v) in enumerate(display_items):
        item_k = QTableWidgetItem(k)
        item_k.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        item_v = QTableWidgetItem(v)
        item_v.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        table.setItem(row, 0, item_k)
        table.setItem(row, 1, item_v)
    return table


class ResultView(QWidget):
    def __init__(self, idx, meta, analysis, report_lines, slice_number=None):
        super().__init__()
        self.idx = idx
        self.meta = meta
        self.analysis = analysis
        self.lines = report_lines
        self.slice_number = slice_number
        self.text = " ".join(report_lines)
        self.audio_key = hashlib.sha256(self.text.encode("utf-8")).hexdigest()

        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(24)

        # عمود الصورة وبيانات الفحص
        left = QVBoxLayout()
        caption = tr('{v0} - الشريحة {v1}',
                     v0=meta.get(tr('الجزء المفحوص'), tr('فحص طبي')),
                     v1=meta.get(tr('الشريحة الحالية'), '1'))
        left.addWidget(ImageView(analysis["norm"], caption))

        self.patient_toggle = AccessibleCheckBox(tr('إظهار بيانات المريض'))
        self.patient_toggle.setToolTip(tr('اضغط Enter لإظهار بيانات المريض في الجدول لقراءتها'))
        self.patient_toggle.setShortcut("Alt+P")
        left.addWidget(self.patient_toggle)

        self.table = clinical_meta_table(self.meta, include_patient=False)
        left.addWidget(self.table)
        self.patient_toggle.toggled.connect(self._refresh_table)
        left.addStretch(1)

        # عمود التقرير - عنوان واحد فقط صريح
        right = QVBoxLayout()
        report_title = tr('التقرير الطبي للشريحة') if slice_number is not None else tr('التقرير الطبي')
        right.addWidget(label(report_title, "h3"))

        report = label("<br>".join(escape(line) for line in report_lines), "report", rich=True)
        report.setAccessibleName(report_title)
        report.setAccessibleDescription(self.text)
        right.addWidget(report)

        row = QHBoxLayout()
        self.play_btn = button(tr('🔊 الاستماع للتقرير'), tip=tr('يحوّل نص التقرير إلى كلام مسموع'))
        self.excel_btn = button(tr('⬇️ تنزيل التقرير (Excel)'), "download")
        row.addWidget(self.play_btn)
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

        self.play_btn.clicked.connect(self.listen)
        self.excel_btn.clicked.connect(self.save_excel)

        if self.audio_key in _audio_cache:
            self._show_audio(_audio_cache[self.audio_key], autoplay=False)

    def _refresh_table(self):
        parent_layout = self.layout().itemAtPosition(0, 0).layout()
        idx = parent_layout.indexOf(self.table)
        self.table.deleteLater()
        self.table = clinical_meta_table(self.meta, include_patient=self.patient_toggle.isChecked())
        parent_layout.insertWidget(idx, self.table)

    def _set_status(self, widget):
        while self.status.count():
            w = self.status.takeAt(0).widget()
            if w:
                w.deleteLater()
        if widget:
            self.status.addWidget(widget)

    def listen(self):
        if not GTTS_OK:
            self._set_status(notice(tr('خدمة الصوت غير متوفرة حالياً.')))
            return
        self.play_btn.setEnabled(False)
        self._set_status(label(tr('جارٍ تجهيز الصوت...'), "caption"))
        run_task(tts_bytes, self.text, on_done=self._audio_ready, on_error=self._audio_failed)

    def _audio_ready(self, mp3):
        self.play_btn.setEnabled(True)
        self._set_status(None)
        _audio_cache[self.audio_key] = mp3
        self._show_audio(mp3, autoplay=True)

    def _audio_failed(self, _error):
        self.play_btn.setEnabled(True)
        self._set_status(notice(tr('تعذّر الاتصال بخدمة الصوت.')))

    def _show_audio(self, mp3, autoplay=False):
        while self.audio_box.count():
            w = self.audio_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        block = AudioBlock(mp3, default_name=f"report_{self.idx + 1}.mp3",
                           title=tr('صوت التقرير الطبي'), autoplay=autoplay)
        self.audio_box.addWidget(block)

    def save_excel(self):
        data = build_excel(self.meta, self.analysis, self.lines)
        name = f"medical_report_{self.idx + 1}.xlsx"
        save_bytes(self, data, name, "Excel Files (*.xlsx)")


class MultiFrameResultView(QWidget):
    """View for multi-slice DICOM examination."""
    activeChanged = Signal(int)

    def __init__(self, slices):
        super().__init__()
        self.slices = tuple(slices)
        self.current = -1
        self.view = None
        self.views = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        navigation = QHBoxLayout()
        self.previous_btn = button(tr('الشريحة السابقة (Page Up)'), "solid")
        self.previous_btn.setShortcut("Page Up")
        self.slice_box = QComboBox()
        self.slice_box.setAccessibleName(tr('اختيار الشريحة'))
        for index in range(len(self.slices)):
            self.slice_box.addItem(tr('الشريحة {v0} من {v1}', v0=index + 1, v1=len(self.slices)))
        self.next_btn = button(tr('الشريحة التالية (Page Down)'), "solid")
        self.next_btn.setShortcut("Page Down")

        navigation.addWidget(self.previous_btn)
        navigation.addWidget(self.slice_box, 1)
        navigation.addWidget(self.next_btn)
        layout.addLayout(navigation)

        self.view_box = QVBoxLayout()
        layout.addLayout(self.view_box)

        actions = QHBoxLayout()
        self.all_excel_btn = button(tr('تنزيل ملخص الفحص بالكامل (Excel)'), "download")
        actions.addWidget(self.all_excel_btn)
        layout.addLayout(actions)

        self.slice_box.currentIndexChanged.connect(self.set_current)
        self.previous_btn.clicked.connect(lambda: self.set_current(self.current - 1))
        self.next_btn.clicked.connect(lambda: self.set_current(self.current + 1))
        self.all_excel_btn.clicked.connect(self.save_all_excel)
        self.set_current(0)

    def set_current(self, index):
        if not 0 <= index < len(self.slices) or index == self.current:
            return
        if self.view is not None:
            self.view.setVisible(False)
        self.current = index
        if self.slice_box.currentIndex() != index:
            self.slice_box.blockSignals(True)
            self.slice_box.setCurrentIndex(index)
            self.slice_box.blockSignals(False)

        self.previous_btn.setEnabled(index > 0)
        self.next_btn.setEnabled(index < len(self.slices) - 1)
        if index not in self.views:
            self.views[index] = ResultView(index, *self.slices[index], slice_number=index + 1)
            self.view_box.addWidget(self.views[index])
        self.view = self.views[index]
        self.view.setVisible(True)
        self.activeChanged.emit(index)

    def save_all_excel(self):
        data = build_slices_excel(self.slices)
        save_bytes(self, data, f"slices_summary_{datetime.now():%Y%m%d_%H%M%S}.xlsx", "Excel (*.xlsx)")
