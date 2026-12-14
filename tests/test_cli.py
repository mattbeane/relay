from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from relay_app.cli import main
from relay_app.common import DEFAULT, save


class CLITests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.root = Path(t.name)

    def call(self, args, text=""):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), patch("sys.stdin", io.StringIO(text)):
            code = main(["--home", str(self.root), *args])
        return code, out.getvalue(), err.getvalue()

    def test_demo_never_calls_provider(self):
        with patch("relay_app.providers.invoke", side_effect=AssertionError("paid call")), \
             patch("relay_app.providers.inspect", side_effect=AssertionError("provider access")):
            code, text, err = self.call(["demo"])
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(text)["demo"])
        self.assertIn("scripted", err)

    def test_queue_never_calls_provider(self):
        save(self.root / "config.json", DEFAULT)
        with patch("relay_app.providers.invoke", side_effect=AssertionError("paid call")), \
             patch("relay_app.providers.inspect", side_effect=AssertionError("provider access")):
            code, text, err = self.call(["handoff", "--lead", "claude", "--to", "codex", "--queue"], "Question")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(text)["responses"]["codex"]["status"], "queued")

    def test_demo_respects_total_input_limit(self):
        c = deepcopy(DEFAULT); c["limits"]["input_bytes"] = 300
        save(self.root / "config.json", c)
        with patch("relay_app.providers.invoke", side_effect=AssertionError("paid call")):
            code, _, err = self.call(["demo", "--live"])
        self.assertEqual(code, 1)
        self.assertIn("input limit", err)
        self.assertFalse((self.root / "jobs").exists())

    def test_recursion_is_blocked(self):
        with patch.dict(os.environ, RELAY_CHILD="1"):
            code, _, err = self.call(["demo"])
        self.assertEqual(code, 1)
        self.assertIn("Recursive", err)

    def test_setup_preserves_model_choice(self):
        c = deepcopy(DEFAULT); c["providers"]["claude"]["model"] = "chosen-model"
        save(self.root / "config.json", c)
        def inspect(provider, override):
            return {"status": "ready", "executable": "/fixture/" + provider}
        with patch("relay_app.providers.inspect", side_effect=inspect):
            code, _, err = self.call(["setup"])
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads((self.root / "config.json").read_text())["providers"]["claude"]["model"], "chosen-model")

    def test_missing_provider_stops_before_any_paid_call(self):
        save(self.root / "config.json", DEFAULT)
        with patch("relay_app.providers.inspect", return_value={"status": "missing_or_incompatible"}), \
             patch("relay_app.providers.invoke", side_effect=AssertionError("paid call")):
            code, _, err = self.call(["consult", "--lead", "codex", "--to", "claude", "antigravity"], "Question")
        self.assertEqual(code, 1)
        self.assertIn("No calls made", err)
        self.assertFalse((self.root / "jobs").exists())

    def test_configuration_reset(self):
        save(self.root / "config.json", DEFAULT)
        self.assertEqual(self.call(["config", "codex", "model", "example-model"])[0], 0)
        self.assertEqual(self.call(["config", "codex", "model", "auto"])[0], 0)
        self.assertIsNone(json.loads((self.root / "config.json").read_text())["providers"]["codex"]["model"])


if __name__ == "__main__":
    unittest.main()
