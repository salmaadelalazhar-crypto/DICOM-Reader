# -*- coding: utf-8 -*-
"""
Accessible Qt UI components: high contrast, keyboard-driven navigation, Enter-key activation.
"""
import atexit
import os
import tempfile

import numpy as np
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QImage, QKeySequence, QPixmap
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


# gui/style.py styles labels by objectName (#title, #h2, #h3, #caption, #report)
_LABEL_NAMES = {"h1": "title", "title": "title", "h2": "h2", "h3": "h3",
                "caption": "caption", "report": "report"}
# gui/style.py styles buttons by the "kind" property (download, solid, quiet, section)
_BUTTON_KINDS = {"download": "download", "solid": "solid", "primary": "solid",
                 "play": "solid", "quiet": "quiet", "section": "section"}


def label(text, role=None, rich=False):
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setTextFormat(Qt.RichText if rich else Qt.PlainText)
    if role:
        lbl.setObjectName(_LABEL_NAMES.get(role, role))
    return lbl


def button(text, variant=None, tip=None):
    btn = AccessibleButton(text)
    btn.setAccessibleName(text)
    kind = _BUTTON_KINDS.get(variant) if variant else None
    if kind:
        btn.setProperty("kind", kind)
    if tip:
        btn.setToolTip(tip)
        btn.setAccessibleDescription(tip)
    return btn


def notice(text, kind="info"):
    """Coloured message box; kind = info / warning / error / success (see gui/style.py)."""
    lbl = label(text)
    lbl.setProperty("tone", kind if kind in ("info", "warning", "error", "success") else "info")
    lbl.setAccessibleName(text)
    return lbl


class ImageView(QWidget):
    """Grayscale preview of a normalised (0..1) slice with an accessible caption."""

    MAX_SIDE = 420

    def __init__(self, norm, caption=""):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setAccessibleName(caption or tr('صورة الأشعة'))
        pixels = np.clip(np.nan_to_num(np.asarray(norm, dtype=np.float32)), 0.0, 1.0)
        if pixels.ndim != 2:
            pixels = pixels.reshape(pixels.shape[-2], pixels.shape[-1])
        gray = np.ascontiguousarray((pixels * 255).astype(np.uint8))
        height, width = gray.shape
        image = QImage(gray.data, width, height, width, QImage.Format_Grayscale8).copy()
        pixmap = QPixmap.fromImage(image)
        if max(width, height) > self.MAX_SIDE:
            pixmap = pixmap.scaled(self.MAX_SIDE, self.MAX_SIDE, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.image_label.setPixmap(pixmap)
        lay.addWidget(self.image_label)
        if caption:
            lay.addWidget(label(caption, "caption"))


def clear_layout(layout):
    """Remove and delete every widget and sub-layout inside a layout."""
    if layout is None:
        return
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            stop = getattr(widget, "stop_audio", None)
            if callable(stop):
                stop()
            # hide() (not setParent(None)): a parentless widget whose queued show
            # has not run yet would pop up as a separate top-level window
            widget.hide()
            widget.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


class Collapsible(QWidget):
    """Keyboard-accessible section: Enter/Space on the header shows or hides its content."""

    def __init__(self, title, content_factory, expanded=False):
        super().__init__()
        self._factory = content_factory
        self._content = None
        self._title = title
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.header = button(self._header_text(expanded), "solid")
        self.header.setCheckable(True)
        self.header.setChecked(expanded)
        self.header.setAccessibleName(title)
        self.header.toggled.connect(self._toggle)
        lay.addWidget(self.header)
        self._body = QVBoxLayout()
        lay.addLayout(self._body)
        if expanded:
            self._toggle(True)

    def _header_text(self, expanded):
        return ("▼ " if expanded else "▶ ") + self._title

    def _toggle(self, checked):
        self.header.setText(self._header_text(checked))
        if checked and self._content is None:
            self._content = self._factory()
            self._body.addWidget(self._content)
        if self._content is not None:
            self._content.setVisible(checked)


def save_bytes(parent, data, default_name, filter_str):
    path, _ = QFileDialog.getSaveFileName(parent, tr('حفظ الملف'), default_name, filter_str)
    if path:
        with open(path, "wb") as f:
            f.write(data)


_TEMP_FILES = set()


def _remove_quietly(path):
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            return
    _TEMP_FILES.discard(path)


@atexit.register
def _remove_all_temp_files():
    """Last chance on exit for MP3s Windows kept locked while they were playing."""
    for path in list(_TEMP_FILES):
        _remove_quietly(path)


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
        self.play_btn.setShortcut(QKeySequence(Qt.Key_Space))
        self.download_btn = button(tr('⬇️ تنزيل MP3 (Ctrl+S)'), "download")
        self.download_btn.setShortcut(QKeySequence("Ctrl+S"))

        row.addWidget(self.play_btn)
        row.addWidget(self.download_btn)
        lay.addLayout(row)

        self.player = QMediaPlayer(self)
        self.audio_out = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_out)

        self.player.playbackStateChanged.connect(self._update_play_text)
        self.play_btn.clicked.connect(self.toggle_play)
        self.download_btn.clicked.connect(self.download_mp3)

        self._setup_source(mp3_data, autoplay)

    def _setup_source(self, data, autoplay):
        fd, path = tempfile.mkstemp(suffix=".mp3")
        os.write(fd, data)
        os.close(fd)
        self._temp_file = path
        _TEMP_FILES.add(path)
        # delete the temporary MP3 when this widget is destroyed
        self.destroyed.connect(lambda *_, p=path: _remove_quietly(p))
        self.player.setSource(QUrl.fromLocalFile(path))
        if autoplay:
            self.player.play()
            self.play_btn.setText(tr('إيقاف مؤقت (Space)'))

    def _update_play_text(self, state):
        # keeps the button right when playback ends by itself or is stopped
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.play_btn.setText(tr('إيقاف مؤقت (Space)') if playing else tr('تشغيل الصوت (Space)'))

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
            self.play_btn.setText(tr('تشغيل الصوت (Space)'))
        else:
            self.player.play()
            self.play_btn.setText(tr('إيقاف مؤقت (Space)'))

    def download_mp3(self):
        if self._mp3_data:
            save_bytes(self, self._mp3_data, self._default_name, "Audio Files (*.mp3)")

    def stop_audio(self):
        """Stop playback (the audio can be played again later)."""
        self.player.stop()
        self.play_btn.setText(tr('تشغيل الصوت (Space)'))

    def _remove_temp_file(self):
        self.player.stop()
        self.player.setSource(QUrl())
        _remove_quietly(self._temp_file)
        self._temp_file = None

    def closeEvent(self, event):
        self._remove_temp_file()
        super().closeEvent(event)
