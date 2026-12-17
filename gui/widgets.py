# -*- coding: utf-8 -*-
"""
Accessible Qt UI components: high contrast, keyboard-driven navigation, Enter-key activation.
"""
import os
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QLabel, QPushButton, QCheckBox,
    QVBoxLayout, QHBoxLayout, QFileDialog
)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

from desktop.i18n import tr


class AccessibleButton(QPushButton):
    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.click()
            event.accept()
            return
        if event.key() == Qt.Key_Space:
            event.ignore()
            return
        super().keyPressEvent(event)


class AccessibleCheckBox(QCheckBox):
    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.toggle()
            event.accept()
            return
        if event.key() == Qt.Key_Space:
            event.ignore()
            return
        super().keyPressEvent(event)


def label(text, role=None, rich=False):
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    if rich:
        lbl.setTextFormat(Qt.RichText)
    if role:
        lbl.setProperty("role", role)
    return lbl


def button(text, variant=None, tip=None):
    btn = AccessibleButton(text)
    if variant:
        btn.setProperty("variant", variant)
    if tip:
        btn.setToolTip(tip)
    return btn


def notice(text, kind="info"):
    w = QWidget()
    w.setProperty("noticeKind", kind)
    lay = QHBoxLayout(w)
    lay.setContentsMargins(12, 10, 12, 10)
    lay.addWidget(label(text))
    return w


def save_bytes(parent, data, default_name, filter_str):
    path, _ = QFileDialog.getSaveFileName(parent, tr('حفظ الملف'), default_name, filter_str)
    if path:
        with open(path, "wb") as f:
            f.write(data)


class AudioBlock(QWidget):
    def __init__(self, mp3_data, default_name="report.mp3", title=None, autoplay=False):
        super().__init__()
        self._mp3_data = mp3_data
        self._default_name = default_name
        self._temp_file = None

        lay = QVBoxLayout(self)
        if title:
            lay.addWidget(label(title, "caption"))

        row = QHBoxLayout()
        self.play_btn = button(tr('تشغيل الصوت (Space)'), "play")
        self.play_btn.setShortcut(Qt.Key_Space)
        self.download_btn = button(tr('⬇️ تنزيل MP3 (Ctrl+S)'), "download")
        self.download_btn.setShortcut("Ctrl+S")

        row.addWidget(self.play_btn)
        row.addWidget(self.download_btn)
        lay.addLayout(row)

        self.player = QMediaPlayer(self)
        self.audio_out = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_out)

        self.play_btn.clicked.connect(self.toggle_play)
        self.download_btn.clicked.connect(self.download_mp3)

        self._setup_source(mp3_data, autoplay)

    def _setup_source(self, data, autoplay):
        import tempfile
        fd, path = tempfile.mkstemp(suffix=".mp3")
        os.write(fd, data)
        os.close(fd)
        self._temp_file = path
        self.player.setSource(path)
        if autoplay:
            self.player.play()
            self.play_btn.setText(tr('إيقاف مؤقت (Space)'))

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
            self.play_btn.setText(tr('تشغيل الصوت (Space)'))
        else:
            self.player.play()
            self.play_btn.setText(tr('إيقاف مؤقت (Space)'))

    def download_mp3(self):
        if self._mp3_data:
            save_bytes(self, self._mp3_data, self._default_name, "Audio Files (*.mp3)")

    def closeEvent(self, event):
        self.player.stop()
        if self._temp_file and os.path.exists(self._temp_file):
            try:
                os.remove(self._temp_file)
            except OSError:
                pass
        super().closeEvent(event)
