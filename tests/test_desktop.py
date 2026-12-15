import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout, redirect_stderr

from relay_app import desktop, jobs
from relay_app.cli import main
from relay_app.common import RelayError


class DesktopTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.base = Path(temp.name); self.root = self.base / "state"
        desktop.register(self.root, "audio", "claude", "Native app", "Existing audio connector")

    def job(self, expected=None):
        result = desktop.handoff(self.root, "audio", "codex", {"request.md": "Make a short sound. No publishing."},
                                 self.base / "out", expected or ["chime.wav"])
        return jobs.locate(self.root, result["id"])

    def write(self, value=b"audio fixture"):
        p = self.base / "out/chime.wav"; p.write_bytes(value); return p

    def test_lifecycle_requires_complete_delivery_verification_and_review(self):
        folder = self.job()
        with self.assertRaises(RelayError): jobs.finish(folder, "premature")
        self.write()
        with self.assertRaises(RelayError): jobs.finish(folder, "files appeared, but no receipt")
        with self.assertRaises(RelayError): desktop.deliver(folder, "antigravity", ["chime.wav"], "Wrong recipient")
        desktop.deliver(folder, "claude", ["chime.wav"], "Existing native audio connector ran. Fixture only.")
        with self.assertRaises(RelayError): jobs.finish(folder, "not verified")
        checked = desktop.verify(self.root, folder)
        self.assertEqual(checked["files_verified"], 1)
        jobs.finish(folder, "Inspected and accepted.")
        self.assertTrue(jobs.snapshot(folder)["closed"])
        self.assertIsNotNone(desktop.registry(self.root)["tools"]["audio"]["last_file_verification"])

    def test_existing_outputs_are_not_overwritten_or_misreported_as_new(self):
        (self.base / "out").mkdir(); self.write()
        with self.assertRaises(RelayError): self.job()
        self.assertFalse((self.root / "jobs").exists())

    def test_missing_empty_duplicate_and_escaping_artifacts_rejected(self):
        folder = self.job()
        for names in [["missing.wav"], ["chime.wav"], ["chime.wav", "chime.wav"], ["../outside"]]:
            with self.assertRaises(RelayError): desktop.deliver(folder, "claude", names, "Incomplete")
        self.write(b"")
        with self.assertRaises(RelayError): desktop.deliver(folder, "claude", ["chime.wav"], "Empty")
        self.write()
        for name in ["../outside", "/absolute", "dir/../chime.wav", "a//b", "a\\b"]:
            with self.assertRaises(RelayError): desktop.inspect_artifact(self.base / "out", name)

    def test_symlinks_and_git_output_are_rejected(self):
        folder = self.job(); p = self.write(); p.unlink()
        outside = self.base / "other"; outside.write_bytes(b"secret fixture")
        p.symlink_to(outside)
        with self.assertRaises(RelayError): desktop.deliver(folder, "claude", ["chime.wav"], "Symlink")
        repo = self.base / "repo"; repo.mkdir(); (repo / ".git").mkdir()
        with self.assertRaises(RelayError): desktop.output_root(repo / "generated")

    def test_changed_bytes_block_verify_and_finish(self):
        folder = self.job(); self.write()
        desktop.deliver(folder, "claude", ["chime.wav"], "Done")
        desktop.verify(self.root, folder)
        self.write(b"replaced after delivery")
        with self.assertRaises(RelayError): desktop.verify(self.root, folder)
        with self.assertRaises(RelayError): jobs.finish(folder, "unsafe acceptance")
        with self.assertRaises(RelayError): desktop.deliver(folder, "claude", ["chime.wav"], "Overwrite")

    def test_generic_reply_cannot_bypass_artifact_return(self):
        folder = self.job(); self.write()
        jobs.reply(folder, "claude", "I am done.")
        with self.assertRaises(RelayError): desktop.verify(self.root, folder)
        with self.assertRaises(RelayError): jobs.finish(folder, "missing receipt")

    def test_blocked_native_connector_is_a_visible_failure(self):
        folder = self.job()
        desktop.fail(folder, "claude", "This native session has no audio tool.")
        jobs.finish(folder, "Blocked; no connector success claimed.")
        self.assertEqual(jobs.snapshot(folder)["responses"]["claude"]["status"], "failed")
        self.assertIsNone(desktop.registry(self.root)["tools"]["audio"]["last_file_verification"])

    def test_route_and_receipt_tampering_detected(self):
        folder = self.job()
        p = folder / "desktop.json"; r = json.loads(p.read_text()); r["output_dir"] = "/elsewhere"; p.write_text(json.dumps(r))
        with self.assertRaises(RelayError): desktop.pickup_text(self.root, folder)

    def test_new_registration_resets_verification_and_old_job_cannot_verify_new_route(self):
        folder = self.job(); self.write(); desktop.deliver(folder, "claude", ["chime.wav"], "Done")
        with self.assertRaises(RelayError): desktop.register(self.root, "audio", "claude", "Other app", "Other tool")
        desktop.register(self.root, "audio", "claude", "Other app", "Other tool", replace=True)
        desktop.verify(self.root, folder)
        self.assertIsNone(desktop.registry(self.root)["tools"]["audio"]["last_file_verification"])

    def test_pickup_quotes_paths_and_uses_actual_checkout(self):
        folder = self.job()
        text = desktop.pickup_text(self.root, folder)
        self.assertIn("does not inherit a desktop connector", text)
        self.assertIn("desktop deliver " + folder.name, text)
        self.assertIn("--artifact=chime.wav", text)
        self.assertIn(str(self.root), text)

    def test_offline_demo_never_contacts_native_apps_or_providers(self):
        out, err = io.StringIO(), io.StringIO()
        with patch("relay_app.providers.invoke", side_effect=AssertionError("paid call")), \
             patch("relay_app.providers.inspect", side_effect=AssertionError("provider access")), \
             redirect_stdout(out), redirect_stderr(err):
            result = main(["--home", str(self.root), "desktop", "demo"])
        self.assertEqual(result, 0, err.getvalue())
        data = json.loads(out.getvalue())
        self.assertTrue(data["fictional"]); self.assertTrue(data["closed"])
        self.assertEqual(data["model_calls"], 0)


if __name__ == "__main__":
    unittest.main()
