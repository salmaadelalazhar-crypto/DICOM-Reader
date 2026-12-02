import unittest
from pathlib import Path
from unittest.mock import patch

import helpers  # noqa: F401  (sets up import path)
import main

ROOT = Path(__file__).resolve().parents[1]


class StartupErrorTests(unittest.TestCase):
    def test_missing_library_gets_the_clear_message_and_exact_error(self):
        details = "Traceback (most recent call last):\n  File \"main.py\"\nModuleNotFoundError: No module named 'pydicom'\n"
        head, exact = main.explain_startup_error(details)
        self.assertTrue(head.startswith("PACKAGE INCOMPLETE"))
        self.assertEqual(exact, "ModuleNotFoundError: No module named 'pydicom'")

    def test_other_errors_are_not_reported_as_missing_python(self):
        head, exact = main.explain_startup_error("Traceback\nValueError: bad value\n")
        self.assertTrue(head.startswith("PROGRAM ERROR"))
        self.assertEqual(exact, "ValueError: bad value")

class NoInternalVerificationTests(unittest.TestCase):
    def test_only_regular_startup_opens_the_real_window(self):
        self.assertFalse((ROOT / 'desktop' / 'verification.py').exists())
        for path in [ROOT / 'main.py', * (ROOT / 'gui').glob('*.py')]:
            text = path.read_text(encoding='utf-8')
            for forbidden in ('--basic-check', '--smoke-test', 'verify_basic', 'verify_app', 'synthetic_dicom'):
                self.assertNotIn(forbidden, text, str(path))

class CleanMachineWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / ".github" / "workflows" / "test-windows-app-basic.yml").read_text(encoding="utf-8")

    def test_never_installs_python_or_libraries(self):
        for forbidden in ("setup-python", "pip install", "python -m", "requirements"):
            self.assertNotIn(forbidden, self.text)

    def test_hides_python_and_confirms_the_machine_is_clean(self):
        self.assertIn("Make the machine clean (hide Python and all libraries)", self.text)
        self.assertIn("Get-Command python, python3, py, pip, pip3, conda", self.text)
        self.assertIn("Python or a library is missing from the app folder", self.text)


if __name__ == "__main__":
    unittest.main()
