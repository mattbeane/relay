from copy import deepcopy
import io
from pathlib import Path
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

from relay_app.common import DEFAULT, RelayError, config_at, guard, read_input, state_home, validate
from relay_app import jobs


class CoreTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.root = Path(t.name) / "state"

    def test_state_outside_source_and_git(self):
        (Path(self.root.parent) / ".git").mkdir()
        with self.assertRaises(RelayError): state_home(str(self.root))
        with self.assertRaises(RelayError): state_home("relative")

    def test_config_rejects_bad_values(self):
        for key, value in [("timeout_seconds", True), ("input_bytes", -1), ("claude_budget_usd", 100), ("input_bytes", 2.5)]:
            c = deepcopy(DEFAULT); c["limits"][key] = value
            with self.assertRaises(RelayError): validate(c)
        c = deepcopy(DEFAULT); c["providers"]["claude"]["model"] = "one\ntwo"
        with self.assertRaises(RelayError): validate(c)
        for key, value in [("providers", ["claude", "codex", "antigravity"]), ("limits", True)]:
            c = deepcopy(DEFAULT); c[key] = value
            with self.assertRaises(RelayError): validate(c)

    def test_input_is_bounded_by_bytes(self):
        with self.assertRaises(RelayError): read_input(io.StringIO("é" * 20), 25)
        with self.assertRaises(RelayError): read_input(io.StringIO(" "), 25)

    def test_credentials_and_attachment_validation(self):
        with self.assertRaises(RelayError): guard("ghp_" + "x" * 30)
        p = self.root.parent / "letter.md"; p.write_text("é" * 20)
        with self.assertRaises(RelayError): jobs.packet("question", [p], 25)
        p.write_bytes(b"\xff")
        with self.assertRaises(RelayError): jobs.packet("q", [p], 100)

    def job(self, recipients=None):
        return jobs.create(self.root, "handoff", "codex", recipients or ["claude"], {"request.md": "Question"}, queued=True)

    def test_queued_lifecycle_and_permissions(self):
        d = self.job()
        self.assertEqual(d.stat().st_mode & 0o777, 0o700)
        self.assertEqual((d / "request.md").stat().st_mode & 0o777, 0o600)
        self.assertEqual(len(jobs.listing(self.root, "claude")), 1)
        with self.assertRaises(RelayError): jobs.reply(d, "antigravity", "wrong")
        jobs.reply(d, "claude", "answer")
        self.assertEqual(jobs.listing(self.root, "claude"), [])
        jobs.finish(d, "accepted")
        self.assertTrue(jobs.snapshot(d)["closed"])
        with self.assertRaises(RelayError): jobs.finish(d, "replace")
        with self.assertRaises(RelayError): jobs.reply(d, "claude", "replace")

    def test_tampered_input_and_answer(self):
        d = self.job(); (d / "request.md").write_text("changed")
        with self.assertRaises(RelayError): jobs.snapshot(d)
        d = self.job(); jobs.reply(d, "claude", "answer")
        (d / "claude.md").write_text("changed")
        with self.assertRaises(RelayError): jobs.snapshot(d)

    def test_symlink_and_path_traversal(self):
        d = self.job()
        with self.assertRaises(RelayError): jobs.locate(self.root, "../file")
        (d / "request.md").unlink()
        (d / "request.md").symlink_to(self.root.parent / "unrelated")
        with self.assertRaises(RelayError): jobs.snapshot(d)

    def test_concurrent_reply_does_not_overwrite(self):
        d = self.job()
        def send(answer):
            try:
                jobs.reply(d, "claude", answer); return True
            except RelayError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(send, ["first", "second"]))
        self.assertEqual(sum(results), 1)
        self.assertIn(jobs.snapshot(d)["responses"]["claude"]["answer"].strip(), ["first", "second"])

    def test_corrupt_job_does_not_hide_other_jobs(self):
        d = self.job(); (d / "job.json").write_text("bad json")
        self.job()
        rows = jobs.listing(self.root)
        self.assertEqual(len(rows), 2)
        self.assertEqual(sum("error" in r for r in rows), 1)

    def test_valid_json_with_invalid_schema_is_visible(self):
        d = self.job(); (d / "job.json").write_text('{}')
        with self.assertRaises(RelayError): jobs.snapshot(d)
        self.assertIn("error", jobs.listing(self.root)[0])

    def test_no_evidence_leak_between_respondents(self):
        d = jobs.create(self.root, "consult", "local", ["claude", "codex"], {"request.md": "Q"}, queued=True)
        jobs.reply(d, "claude", "SECRET ANSWER MARKER")
        self.assertNotIn("SECRET ANSWER MARKER", jobs.prompt_for("codex", "consult", jobs.snapshot(d)["files"]))

    def test_queued_creation_rejects_wrong_recipients(self):
        for recipients in [["codex"], ["claude", "claude"], ["bogus"]]:
            with self.assertRaises(RelayError): self.job(recipients)

    def test_recovery_is_explicit_and_free(self):
        d = jobs.create(self.root, "consult", "codex", ["claude"], {"request.md": "Q"})
        with self.assertRaises(RelayError): jobs.finish(d, "done")
        jobs.abandon(d, "old process is stopped")
        self.assertEqual(jobs.snapshot(d)["responses"]["claude"]["status"], "failed")
        jobs.reply(d, "claude", "manual recovery")
        jobs.finish(d, "done")

    def test_missing_config_is_explicit(self):
        with self.assertRaises(RelayError): config_at(self.root)
        self.assertEqual(config_at(self.root, required=False), DEFAULT)


if __name__ == "__main__":
    unittest.main()
