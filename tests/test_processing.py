# -*- coding: utf-8 -*-
"""
Tests for clinical processing engine: medical reports generation,
patient data handling, Excel export, and audio text sanitization.
"""
import io
import os
import unittest
from unittest.mock import patch

import openpyxl
from helpers import synthetic_dicom, synthetic_multiframe_dicom
from core.processing import (
    analyze_one,
    build_examination_summary,
    examination_excel_bytes,
    modality_name,
    speech_text,
    to_excel_bytes,
)


class ProcessingClinicalTests(unittest.TestCase):
    def setUp(self):
        # the expected texts below are Arabic, so force Arabic whatever the PC language is
        p = patch.dict(os.environ, {'DICOM_DEVICE_LANGUAGE': 'ar'})
        p.start()
        self.addCleanup(p.stop)

    def test_modality_names_are_clinical(self):
        self.assertIn("CT", modality_name("CT"))
        self.assertIn("MRI", modality_name("MR"))
        self.assertIn("MG", modality_name("MG"))

    def test_speech_text_cleans_noise_and_keeps_medical_symbols(self):
        raw = "## التقرير الطبي\n- الكثافة: 45 HU (متوسط: 30 HU) \U0001F600\nhttp://example.com"
        clean = speech_text(raw)
        self.assertNotIn("##", clean)
        self.assertNotIn("http://example.com", clean)
        self.assertNotIn("\U0001F600", clean)
        self.assertIn("الكثافة", clean)

    def test_analyze_one_generates_clinical_report_without_technical_noise(self):
        dcm = synthetic_dicom()
        meta, analysis, lines = analyze_one("scan.dcm", dcm)
        
        report_text = "\n".join(lines)
        self.assertNotIn("إنتروبيا", report_text)
        self.assertNotIn("محرك التحليل", report_text)
        self.assertNotIn("MONAI", report_text)
        self.assertNotIn("PyTorch", report_text)
        
        self.assertTrue(len(lines) >= 3)
        self.assertIn("scan.dcm", meta["filename"])

    def test_single_slice_excel_contains_medical_data_only(self):
        dcm = synthetic_dicom()
        meta, analysis, lines = analyze_one("scan.dcm", dcm)
        excel_data = to_excel_bytes(meta, analysis, lines)
        
        wb = openpyxl.load_workbook(io.BytesIO(excel_data))
        sheet = wb.active
        values = [str(cell.value) for row in sheet.iter_rows() for cell in row if cell.value is not None]
        all_text = " ".join(values)
        
        self.assertNotIn("إنتروبيا", all_text)
        self.assertNotIn("Entropy", all_text)
        self.assertIn("scan.dcm", all_text)

    def test_multiframe_and_examination_summary_and_excel(self):
        dcm = synthetic_multiframe_dicom(frames=3)
        result = analyze_one("multi.dcm", dcm)
        
        self.assertTrue(result.is_multiframe)
        self.assertEqual(len(result.slices), 3)
        
        summary_lines = build_examination_summary(result.slices)
        summary_text = "\n".join(summary_lines)
        
        self.assertIn("ملخص الفحص بالكامل", summary_text)
        self.assertIn("3", summary_text)
        
        exam_excel = examination_excel_bytes(result.slices)
        wb = openpyxl.load_workbook(io.BytesIO(exam_excel))
        self.assertTrue(len(wb.sheetnames) >= 1)


if __name__ == '__main__':
    unittest.main()
