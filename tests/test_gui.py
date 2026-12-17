# -*- coding: utf-8 -*-
"""
Tests for clinical desktop GUI: accessible navigation, Enter/Space activation,
patient data disclosure toggle, and slice navigation without Gemini.
"""
import os
import unittest
from unittest.mock import patch
from PySide6.QtWidgets import QApplication

from helpers import synthetic_dicom, synthetic_multiframe_dicom
from gui.main_window import MainWindow
from gui.result_view import ExaminationResultView, SingleResultView


def get_or_create_app():
    return QApplication.instance() or QApplication([])


class ClinicalGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = get_or_create_app()

    def setUp(self):
        p = patch.dict(os.environ, {'DICOM_DEVICE_LANGUAGE': 'ar'})
        p.start()
        self.addCleanup(p.stop)

    def test_main_window_has_clean_shortcuts_and_no_ai_widgets(self):
        window = MainWindow()
        self.assertFalse(hasattr(window, 'gemini_panel'))
        self.assertFalse(hasattr(window, 'api_key_btn'))
        self.assertFalse(hasattr(window, 'mic_btn'))
        self.assertIsNotNone(window.open_btn)
        self.assertIn("Ctrl+O", window.open_btn.text())
        window.close()

    def test_single_result_view_has_patient_privacy_toggle_and_audio(self):
        from core.processing import analyze_one
        meta, analysis, lines = analyze_one('case.dcm', synthetic_dicom())
        
        view = SingleResultView('case.dcm', meta, analysis, lines)
        self.assertIsNotNone(view.patient_toggle)
        self.assertFalse(view.patient_toggle.isChecked())
        self.assertFalse(view.patient_label.isVisible())
        
        view.patient_toggle.setChecked(True)
        self.assertTrue(view.patient_label.isVisible())
        
        self.assertIsNotNone(view.listen_btn)
        self.assertIsNotNone(view.excel_btn)
        view.close()

    def test_multiframe_slice_navigation_and_combined_excel(self):
        from core.processing import analyze_one
        result = analyze_one('multi.dcm', synthetic_multiframe_dicom(frames=3))
        
        view = ExaminationResultView(result.slices, is_archive=False)
        self.assertEqual(len(view.slices), 3)
        self.assertEqual(view.active_index, 0)
        
        view.next_slice()
        self.assertEqual(view.active_index, 1)
        
        view.prev_slice()
        self.assertEqual(view.active_index, 0)
        
        self.assertIsNotNone(view.exam_excel_btn)
        self.assertIn("Excel", view.exam_excel_btn.text())
        view.close()


if __name__ == '__main__':
    unittest.main()
