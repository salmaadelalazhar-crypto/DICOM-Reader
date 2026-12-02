import os
import unittest
from unittest.mock import patch

from helpers import qt_app, synthetic_dicom, synthetic_multiframe_dicom, wait_until


class DesktopWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = qt_app()

    def setUp(self):
        p = patch.dict(os.environ, {'DICOM_DEVICE_LANGUAGE': 'en-US', 'GEMINI_API_KEY': 'unit-test-only'})
        p.start()
        self.addCleanup(p.stop)

    def service(self, factory, replies):
        service = factory.return_value
        service.available_models.return_value = {'gemini-3.5-flash-lite'}
        service.resolve_model.return_value = 'gemini-3.5-flash-lite'
        service.analyze.side_effect = replies
        return service

    def test_upload_report_auto_ai_question_and_audio(self):
        from gui.main_window import MainWindow
        from gui.result_view import ResultView
        from gui.widgets import AudioPlayer
        with patch('gui.gemini_panel.GeminiPanel.service_factory') as factory, \
                patch('gtts.gTTS.write_to_fp', side_effect=lambda fp: fp.write(b'mp3')):
            service = self.service(factory, ['English report', 'English reply'])
            w = MainWindow()
            w.load_bytes('case.dcm', synthetic_dicom())
            wait_until(lambda: w.gemini.conversation and w.gemini.conversation.analysis and not w.gemini.busy)
            # One automatic request with the default prompt, no notes.
            self.assertEqual(service.analyze.call_count, 1)
            self.assertEqual(service.analyze.call_args.args[2], '')
            self.assertEqual(w.gemini.conversation.ai_audio, b'mp3')
            view = w.findChild(ResultView)
            view.play_btn.click()
            wait_until(lambda: len(w.findChildren(AudioPlayer)) == 2)
            w.gemini.notes.setPlainText('Explain 12 mm')
            w.gemini.send_btn.click()
            wait_until(lambda: len(w.gemini.conversation.messages) == 2 and not w.gemini.busy)
            self.assertEqual(service.analyze.call_args.args[2], 'Explain 12 mm')
            self.assertIn('[Previous artificial intelligence report]', service.analyze.call_args.args[0])
            self.assertEqual(w.gemini.conversation.messages[1].audio, b'mp3')
            self.assertEqual(w.gemini.notes.toPlainText(), '')
            w.close()

    def test_multiframe_navigation_audio_excel_and_ai_use_the_active_slice(self):
        import io
        from openpyxl import load_workbook
        from gui.main_window import MainWindow
        from gui.result_view import _audio_cache
        with patch('gui.gemini_panel.GeminiPanel.service_factory') as factory, \
                patch('gtts.gTTS.write_to_fp', side_effect=lambda fp: fp.write(b'mp3')):
            service = self.service(factory, ['Slice two AI report'])
            w = MainWindow()
            w.load_bytes('multi.dcm', synthetic_multiframe_dicom(frames=3))
            wait_until(lambda: w.slice_view is not None and hasattr(w.gemini, 'send_btn'))
            self.assertEqual(w.slice_view.current, 0)
            self.assertEqual(w.slice_view.view.slice_number, 1)
            service.analyze.assert_not_called()

            w.slice_view.next_btn.click()
            wait_until(lambda: w.slice_view.current == 1 and hasattr(w.gemini, 'send_btn'))
            self.assertEqual(w.slice_view.view.slice_number, 2)
            self.assertIn('"Slice number": "2"', w.gemini.report)
            self.assertNotIn('"Slice number": "1"', w.gemini.report)
            w.slice_view.view.play_btn.click()
            wait_until(lambda: w.slice_view.view.audio_key in _audio_cache)

            with patch('gui.result_view.save_bytes', return_value=True) as save:
                w.slice_view.all_excel_btn.click()
                book = load_workbook(io.BytesIO(save.call_args.args[1]))
                self.assertEqual(book.sheetnames, ['Slice summary', 'Slice reports'])
                self.assertEqual(book['Slice summary'].max_row, 4)

            w.slice_view.ai_btn.click()
            wait_until(lambda: w.gemini.conversation.analysis and not w.gemini.busy)
            self.assertEqual(service.analyze.call_count, 1)
            self.assertIn('"Slice number": "2"', service.analyze.call_args.args[0])
            self.assertIn('"Slice number": "1"', service.analyze.call_args.args[0])
            active = service.analyze.call_args.args[0].split('[Active slice report]:')[1].split('[Full examination context]:')[0]
            self.assertIn('"Slice number": "2"', active)
            self.assertNotIn('"Slice number": "1"', active)
            w.slice_view.slice_box.setCurrentIndex(0)
            self.assertEqual(w.slice_view.view.slice_number, 1)
            self.assertIn('"Slice number": "1"', w.gemini.report)
            w.close()

    def test_multiframe_controls_are_translated_to_arabic(self):
        from gui.main_window import MainWindow
        with patch.dict(os.environ, {'DICOM_DEVICE_LANGUAGE': 'ar', 'GEMINI_API_KEY': ''}), \
                patch('desktop.api_key.load_api_key', return_value=None):
            w = MainWindow()
            w.load_bytes('multi.dcm', synthetic_multiframe_dicom(frames=2))
            wait_until(lambda: w.slice_view is not None)
            self.assertEqual(w.slice_view.slice_box.itemText(0), 'الشريحة 1 من 2')
            self.assertEqual(w.slice_view.next_btn.text(), 'الشريحة التالية')
            self.assertEqual(w.slice_view.view.excel_btn.text(), '⬇️ تنزيل تقرير هذه الشريحة (Excel)')
            self.assertIn('جميع الشرائح', w.slice_view.all_excel_btn.text())
            w.close()

    def test_zip_navigation_keeps_one_session_and_all_slice_actions(self):
        import io, zipfile
        from openpyxl import load_workbook
        from gui.main_window import MainWindow
        from gui.result_view import ResultView
        from gui.widgets import AudioPlayer
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as z:
            z.writestr('first.dcm', synthetic_dicom())
            z.writestr('second.dcm', synthetic_dicom(rows=12, cols=10))
        with patch('gui.gemini_panel.GeminiPanel.service_factory') as factory, \
                patch('gtts.gTTS.write_to_fp', side_effect=lambda fp: fp.write(b'mp3')):
            service = self.service(factory, ['first analysis', 'second analysis', 'third answer'])
            w = MainWindow()
            w.show()
            w.load_bytes('batch.zip', buffer.getvalue())
            wait_until(lambda: w.slice_view is not None and hasattr(w.gemini, 'send_btn'))
            view = w.slice_view
            session = w.gemini.conversation
            self.assertEqual(view.current, 0)
            self.assertFalse(view.previous_btn.isEnabled())
            view.ai_btn.click()
            wait_until(lambda: session.analysis and not w.gemini.busy)
            self.assertEqual(session.ai_audio, b'mp3')
            first_view = view.view
            first_view.play_btn.click()
            wait_until(lambda: first_view.player is not None)
            with patch('gui.widgets.save_bytes', return_value=True) as save:
                first_view.player.save_btn.click()
                self.assertEqual(save.call_args.args[1], b'mp3')
            view.next_btn.click()
            self.assertIs(w.gemini.conversation, session)
            self.assertEqual(view.current, 1)
            self.assertFalse(view.next_btn.isEnabled())
            self.assertTrue(first_view.isHidden())
            self.assertFalse(view.view.isHidden())
            self.assertEqual(sum(not v.isHidden() for v in w.findChildren(ResultView)), 1)
            w.gemini.notes.setPlainText('Compare the current slice')
            w.gemini.send_btn.click()
            wait_until(lambda: len(session.messages) == 2 and not w.gemini.busy)
            context = service.analyze.call_args.args[0]
            active = context.split('[Active slice report]:')[1].split('[Full examination context]:')[0]
            self.assertIn('second.dcm', active)
            self.assertNotIn('first.dcm', active)
            self.assertIn('first.dcm', context)
            self.assertIn('first analysis', context)
            self.assertEqual(session.messages[1].slice_index, 1)
            self.assertEqual(session.messages[1].audio, b'mp3')
            with patch('gui.result_view.save_bytes', return_value=True) as save:
                view.view.excel_btn.click()
                single = load_workbook(io.BytesIO(save.call_args.args[1]))
                self.assertEqual(single.worksheets[0]['B2'].value, 'second.dcm')
                view.all_excel_btn.click()
                book = load_workbook(io.BytesIO(save.call_args.args[1]))
                self.assertEqual(book['Slice summary'].max_row, 3)
            view.previous_btn.click()
            self.assertIs(view.view, first_view)
            self.assertIsNotNone(view.view.player)
            view.slice_box.setCurrentIndex(1)
            view.ai_btn.click()
            wait_until(lambda: len(session.messages) == 4 and not w.gemini.busy)
            self.assertIn('Compare the current slice', service.analyze.call_args.args[0])
            self.assertIn('second analysis', service.analyze.call_args.args[0])
            self.assertEqual(session.analysis, 'first analysis')
            w.load_bytes('new.dcm', synthetic_dicom())
            wait_until(lambda: w.gemini.conversation is not session and not w.loading)
            self.assertFalse(w.gemini.conversation.study_reports)
            w.close()

    def test_switching_slice_during_request_does_not_retarget_or_start_another(self):
        import threading
        from gui.main_window import MainWindow
        from helpers import wait_until
        started, release = threading.Event(), threading.Event()
        with patch('gui.gemini_panel.GeminiPanel.service_factory') as factory, \
                patch('gtts.gTTS.write_to_fp', side_effect=lambda fp: fp.write(b'mp3')):
            service = self.service(factory, [])
            def reply(context, model, notes, files):
                started.set()
                release.wait(10)
                return 'slice one answer'
            service.analyze.side_effect = reply
            w = MainWindow()
            w.load_bytes('multi.dcm', synthetic_multiframe_dicom(frames=2))
            wait_until(lambda: w.slice_view is not None and hasattr(w.gemini, 'send_btn'))
            w.slice_view.ai_btn.click()
            wait_until(started.is_set)
            try:
                session = w.gemini.conversation
                w.slice_view.next_btn.click()
                self.assertIs(w.gemini.conversation, session)
                self.assertTrue(w.gemini.busy)
                self.assertFalse(w.gemini.send_btn.isEnabled())
                w.slice_view.ai_btn.click()
                self.assertEqual(service.analyze.call_count, 1)
                active = service.analyze.call_args.args[0].split('[Active slice report]:')[1].split('[Full examination context]:')[0]
                self.assertIn('"Slice number": "1"', active)
                self.assertNotIn('"Slice number": "2"', active)
            finally:
                release.set()
            wait_until(lambda: session.analysis and not w.gemini.busy)
            self.assertEqual(session.active_index, 1)
            self.assertEqual(session.analysis, 'slice one answer')
            w.close()

    def test_audio_speed_default_keyboard_and_mouse_keep_mp3_download(self):
        from PySide6.QtCore import Qt, QPoint
        from PySide6.QtTest import QTest
        from gui.widgets import AudioPlayer
        player = AudioPlayer(b'mp3', 'Download MP3', 'report.mp3')
        player.resize(600, 160)
        player.show()
        self.app.processEvents()
        self.assertIsNotNone(player.player)
        self.assertEqual(player.speed_slider.value(), 100)
        self.assertEqual(player.player.playbackRate(), 1.0)
        player.speed_slider.setFocus()
        QTest.keyClick(player.speed_slider, Qt.Key.Key_Right)
        self.assertEqual(player.speed_slider.value(), 105)
        self.assertAlmostEqual(player.player.playbackRate(), 1.05)
        slider = player.speed_slider
        QTest.mousePress(slider, Qt.MouseButton.LeftButton, pos=QPoint(int(slider.width() * 55 / 150), slider.height() // 2))
        QTest.mouseMove(slider, QPoint(slider.width() - 5, slider.height() // 2))
        QTest.mouseRelease(slider, Qt.MouseButton.LeftButton, pos=QPoint(slider.width() - 5, slider.height() // 2))
        self.assertGreater(slider.value(), 105)
        self.assertAlmostEqual(player.player.playbackRate(), slider.value() / 100)
        QTest.keyClick(slider, Qt.Key.Key_Home)
        self.assertEqual(player.player.playbackRate(), 0.5)
        QTest.keyClick(slider, Qt.Key.Key_End)
        self.assertEqual(player.player.playbackRate(), 2.0)
        with patch('gui.widgets.save_bytes', return_value=True) as save:
            player.save_btn.click()
            self.assertEqual(save.call_args.args[1:3], (b'mp3', 'report.mp3'))
        player.stop()
        player.close()

    def test_without_key_the_setup_screen_is_shown(self):
        from gui.api_key_setup import ApiKeySetup
        from gui.main_window import MainWindow
        with patch.dict(os.environ, {'GEMINI_API_KEY': ''}), patch('desktop.api_key.load_api_key', return_value=None):
            w = MainWindow()
            self.assertIsNotNone(w.findChild(ApiKeySetup))
            w.close()

    def test_model_list_failure_offers_retry(self):
        from gui.main_window import MainWindow
        from monai_gemini.service import ServiceError
        with patch('gui.gemini_panel.GeminiPanel.service_factory') as factory:
            factory.return_value.available_models.side_effect = ServiceError('models failed')
            w = MainWindow()
            w.load_bytes('case.dcm', synthetic_dicom())
            from PySide6.QtWidgets import QLabel
            wait_until(lambda: any(l.text() == 'models failed' for l in w.findChildren(QLabel)))
            w.close()


if __name__ == '__main__':
    unittest.main()
