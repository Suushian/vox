import os
import threading
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QWidget

from app import dialogs, motion


class ModelDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        motion.set_enabled(False)

    def test_actions_fit_narrow_dialog(self):
        parent = QWidget()
        with patch("app.models.is_ready", return_value=False):
            dialog = dialogs.ModelDialog(parent, language="fa")
            dialog.resize(360, 420)
            dialog.show()
            self.app.processEvents()
            for row in dialog._rows.values():
                self.assertTrue(row.action.isVisible())
                right = row.action.mapTo(row, row.action.rect().bottomRight()).x()
                self.assertLess(right, row.width())
            dialog.reject()
            parent.close()

    def test_close_waits_for_cancelled_download(self):
        release = threading.Event()

        def download(*args, **kwargs):
            release.wait(2)
            return False

        parent = QWidget()
        with patch("app.models.is_ready", return_value=False), \
             patch("app.models.download", side_effect=download):
            dialog = dialogs.ModelDialog(parent)
            dialog.show()
            dialog.start_download("tinyasr")
            task = dialog._task
            dialog.reject()
            self.assertTrue(dialog.isVisible())
            self.assertIs(dialog._task, task)
            release.set()
            deadline = time.monotonic() + 3
            while dialog.isVisible() and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertFalse(dialog.isVisible())
            self.assertIsNone(dialog._task)
        parent.close()
