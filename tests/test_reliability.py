import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from app import engine, models


class EngineTests(unittest.TestCase):
    def make_engine(self):
        return engine.Engine("unused", "en", lambda *args: None, lambda *args: None)

    def test_stop_flushes_current_utterance(self):
        worker = self.make_engine()
        segmenter = engine.Segmenter(worker)
        segmenter.feed(np.full(engine.SR, 0.1, dtype=np.float32))
        segmenter.flush()
        job = worker._next_job()
        self.assertEqual(job.kind, "final")
        self.assertGreater(job.audio.size, 0)
        segmenter.flush()
        self.assertFalse(worker._finals)

    def test_finish_drains_every_final_in_order(self):
        worker = self.make_engine()
        for i in range(10):
            worker.submit_final(i, np.ones(10), float(i), "")
        worker.finish()
        self.assertEqual([worker._next_job().seg_id for _ in range(10)], list(range(10)))
        self.assertIsNone(worker._next_job())

    def test_decode_failure_is_reported(self):
        statuses = []
        worker = engine.Engine("unused", "en", lambda *args: None,
                               lambda *args: statuses.append(args))
        worker.submit_final(1, np.ones(3000), 0, "")
        with patch.object(worker, "_load", return_value=object()), \
             patch.object(worker, "_transcribe", side_effect=RuntimeError("decode failed")), \
             patch("app.engine.log"):
            worker.run()
        self.assertIn(("error", "decode failed"), statuses)


class Response:
    def __init__(self, status, body=b"", headers=None):
        self.status_code = status
        self.body = body
        self.headers = headers or {}

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def iter_content(self, **kwargs):
        yield self.body


class DownloadTests(unittest.TestCase):
    def test_rejected_range_restarts_without_promoting_partial(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "model.bin.part").write_bytes(b"bad")
            plan = ("repo", "main", [("model.bin", "model.bin", 4, False)], 4)
            responses = [Response(416), Response(200, b"good", {"Content-Length": "4"})]
            with patch.object(models, "model_dir", return_value=folder), \
                 patch.object(models, "_plan", return_value=plan), \
                 patch.object(models, "is_ready", return_value=True), \
                 patch("requests.get", side_effect=responses) as get:
                self.assertTrue(models.download("small"))
            self.assertEqual((folder / "model.bin").read_bytes(), b"good")
            self.assertNotIn("Range", get.call_args_list[1].kwargs["headers"])

    def test_truncated_response_is_not_installed(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            plan = ("repo", "main", [("model.bin", "model.bin", 4, False)], 4)
            with patch.object(models, "model_dir", return_value=folder), \
                 patch.object(models, "_plan", return_value=plan), \
                 patch("requests.get", return_value=Response(200, b"ab", {"Content-Length": "4"})):
                with self.assertRaisesRegex(RuntimeError, "Incomplete"):
                    models.download("small")
            self.assertFalse((folder / "model.bin").exists())
            self.assertEqual((folder / "model.bin.part").read_bytes(), b"ab")


if __name__ == "__main__":
    unittest.main()
