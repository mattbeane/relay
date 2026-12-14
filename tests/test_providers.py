from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from helpers import fake_cli
from relay_app import providers, jobs
from relay_app.common import DEFAULT, RelayError


class ProviderTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.config = deepcopy(DEFAULT)
        self.info = {}
        for provider, name in [("claude", "claude"), ("codex", "codex"), ("antigravity", "agy")]:
            executable = fake_cli(self.root, name)
            self.config["providers"][provider]["executable"] = str(executable)
            self.info[provider] = providers.inspect(provider, str(executable))

    def test_real_process_protocol_for_all_three(self):
        for provider in self.info:
            with self.subTest(provider=provider), patch.dict(os.environ, SECRET_TEST_ENV="do not inherit"):
                answer, stats = providers.invoke(provider, self.info[provider], self.config["providers"][provider],
                                                 self.config["limits"], "Return readiness")
                self.assertEqual(answer, "RELAY_READY\n")

    def test_prompt_not_on_command_line(self):
        for provider in self.info:
            argv, body = providers.command(provider, self.info[provider], self.config["providers"][provider],
                                            self.config["limits"], "PRIVATE SENTINEL")
            self.assertNotIn("PRIVATE SENTINEL", " ".join(argv))
            self.assertIn("PRIVATE SENTINEL", body)
            self.assertNotIn("--dangerously-skip-permissions", argv)

    def test_partial_failure_preserves_other_answer(self):
        fake_cli(self.root, "agy", mode="fail")
        d = jobs.create(self.root / "state", "consult", "codex", ["claude", "antigravity"], {"request.md": "Q"})
        self.assertFalse(jobs.dispatch(d, self.config, self.info))
        r = jobs.snapshot(d)
        self.assertEqual(r["responses"]["claude"]["status"], "answered")
        self.assertEqual(r["responses"]["antigravity"]["status"], "failed")

    def test_timeout_and_output_limit(self):
        for mode in ("timeout", "overflow"):
            fake_cli(self.root, "claude", mode=mode)
            limits = dict(self.config["limits"], timeout_seconds=0.15, output_bytes=1024)
            with self.assertRaises(RelayError):
                providers.invoke("claude", self.info["claude"], self.config["providers"]["claude"], limits, "Q")

    def test_cancellation_stops_provider(self):
        fake_cli(self.root, "claude", mode="timeout")
        cancelled = threading.Event(); cancelled.set()
        with self.assertRaisesRegex(RelayError, "Cancelled"):
            providers.invoke("claude", self.info["claude"], self.config["providers"]["claude"],
                             self.config["limits"], "Q", cancelled)

    def test_empty_malformed_and_failed_replies(self):
        for provider, text in [("claude", "not json"), ("claude", '[]'), ("codex", 'null'),
                               ("antigravity", '[]'), ("claude", '{"subtype":"success","result":""}'),
                               ("codex", '{"type":"turn.failed"}'),
                               ("antigravity", '{"event":"result","result":{"status":"ERROR"}}')]:
            with self.subTest(provider=provider), self.assertRaises(RelayError): providers.decode(provider, text)

    def test_tool_attempts_are_rejected(self):
        texts = {
            "codex": '\n'.join(json.dumps(x) for x in [
                {"type": "item.started", "item": {"type": "command_execution"}}, {"type": "turn.completed"}]),
            "antigravity": '\n'.join(json.dumps(x) for x in [
                {"event": "step_update", "step_update": {"step_type": "run_command"}},
                {"event": "result", "result": {"status": "SUCCESS", "response": "ok"}}]),
            "claude": json.dumps({"subtype": "success", "result": "ok", "permission_denials": ["tool"]}),
        }
        for p, text in texts.items():
            with self.subTest(provider=p), self.assertRaises(RelayError): providers.decode(p, text)

    def test_reply_credentials_are_rejected(self):
        text = json.dumps({"subtype": "success", "result": "ghp_" + "x" * 30})
        with self.assertRaises(RelayError): providers.decode("claude", text)

    def test_broken_path_binary_falls_back(self):
        broken = self.root / "broken"; broken.write_text("#!/bin/sh\nexit 1\n"); broken.chmod(0o700)
        with patch.object(providers, "candidates", return_value=[str(broken), str(self.root / "codex")]):
            r = providers.inspect("codex")
        self.assertEqual(r["status"], "ready")
        self.assertEqual(len(r["skipped"]), 1)

    def test_explicit_override_does_not_fall_back(self):
        self.assertEqual(providers.candidates("codex", str(self.root / "missing")), [str(self.root / "missing")])
        self.assertEqual(providers.inspect("codex", str(self.root / "missing"))["status"], "missing_or_incompatible")

    def test_incompatible_cli_is_visible(self):
        p = self.root / "old"; p.write_text("#!/bin/sh\necho old\n"); p.chmod(0o700)
        r = providers.inspect("claude", str(p))
        self.assertEqual(r["status"], "missing_or_incompatible")
        self.assertIn("--tools", r["skipped"][0]["problem"])
