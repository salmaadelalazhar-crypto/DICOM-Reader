import io
import os
import unittest
import zipfile
from unittest.mock import Mock, patch

from helpers import qt_app, synthetic_dicom, synthetic_multiframe_dicom, wait_until


class SpeechCleaningTests(unittest.TestCase):
    def test_markdown_noise_is_removed_without_losing_medical_values(self):
        from core.processing import speech_text, tts_bytes
        source = '## **الكثافة**\n- -12.5 HU، 25%، 3 × 4 mm، ≤ 5، ± 0.2\n[نتيجة](https://example.com) # 🩺'
        with patch.dict(os.environ, {'DICOM_DEVICE_LANGUAGE': 'ar'}):
            spoken = speech_text(source)
            self.assertEqual(spoken, 'الكثافة سالب 12.5 HU، 25 بالمئة ، 3 في 4 mm، أقل من أو يساوي 5، زائد أو ناقص 0.2 نتيجة')
            with patch('core.processing.gTTS') as voice:
                voice.return_value.write_to_fp.side_effect = lambda fp: fp.write(b'mp3')
                self.assertEqual(tts_bytes(source), b'mp3')
                self.assertEqual(voice.call_args.kwargs['text'], spoken)

    def test_english_comparisons_ranges_and_decimals_keep_their_meaning(self):
        from core.processing import speech_text
        with patch.dict(os.environ, {'DICOM_DEVICE_LANGUAGE': 'en'}):
            self.assertEqual(speech_text('<b>Density</b>: -12.5 HU; 3-5 mm; < 5 and > 2; 25%'),
                             'Density : minus 12.5 HU; 3 to 5 mm; less than 5 and greater than 2; 25 percent')

    def test_offline_reader_uses_the_same_cleaning(self):
        from gui.widgets import DeviceVoiceReader
        app = qt_app()
        with patch.dict(os.environ, {'DICOM_DEVICE_LANGUAGE': 'en'}):
            reader = DeviceVoiceReader('## **Density**: -12.5 HU')
            reader.engine = Mock()
            reader.read()
            reader.engine.say.assert_called_once_with('Density : minus 12.5 HU')
            reader.close()
            app.processEvents()


class SuggestionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = qt_app()

    def exercise(self, name, data, expected_count, language='ar'):
        from gui.main_window import MainWindow
        with patch.dict(os.environ, {'DICOM_DEVICE_LANGUAGE': language, 'GEMINI_API_KEY': 'unit-test-only'}), \
                patch('gui.gemini_panel.GeminiPanel.service_factory') as factory, \
                patch('gui.gemini_panel.gtts_mp3', return_value=b'mp3'):
            service = factory.return_value
            service.available_models.return_value = {'gemini-4-hydrogen'}
            service.resolve_model.return_value = 'gemini-4-hydrogen'
            service.analyze.return_value = 'Descriptive assistance, not a diagnosis'
            window = MainWindow()
            window.load_bytes(name, data)
            wait_until(lambda: hasattr(window.gemini, 'suggestion_buttons') and not window.gemini.busy)
            panel = window.gemini
            self.assertEqual(len(panel.suggestion_buttons), expected_count)
            panel.model_box.setCurrentIndex(2)
            panel.suggestion_buttons[-1].click()
            wait_until(lambda: not panel.busy)
            expected_question = ('قدّم لي تقريراً أكثر تفصيلياً يساعدني على التشخيص' if language == 'ar' else
                                 'Provide a more detailed report to help me with diagnosis')
            self.assertEqual(service.analyze.call_args.args[2], expected_question)
            if expected_count == 2:
                self.assertIn('الشريحة النشطة' if language == 'ar' else 'Focus the answer on active slice',
                              service.analyze.call_args.args[0])
                panel.suggestion_buttons[0].click()
                wait_until(lambda: not panel.busy)
                self.assertEqual(service.analyze.call_args.args[2], 'اكتب لي تقريراً تفصيلياً يلخص الفحص بأكمله' if language == 'ar'
                                 else 'Write a detailed report summarizing the entire examination')
                context = service.analyze.call_args.args[0]
                self.assertNotIn('ركز الإجابة على الشريحة النشطة' if language == 'ar' else 'Focus the answer on active slice', context)
                for report in panel.conversation.study_reports:
                    self.assertIn(report, context)
            window.close()

    def test_single_file_has_only_the_always_available_direct_question(self):
        self.exercise('single.dcm', synthetic_dicom(), 1)

    def test_multiframe_has_both_questions_and_full_examination_context(self):
        self.exercise('multi.dcm', synthetic_multiframe_dicom(frames=2), 2)

    def test_zip_even_with_one_dicom_has_both_questions(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            archive.writestr('single.dcm', synthetic_dicom())
        self.exercise('exam.zip', buffer.getvalue(), 2)

    def test_english_questions_are_sent_directly(self):
        self.exercise('multi.dcm', synthetic_multiframe_dicom(frames=2), 2, 'en')


if __name__ == '__main__':
    unittest.main()
