import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import install
from helpers import fake_cli
from relay_app.common import RelayError

SOURCE = Path(__file__).resolve().parent.parent


class InstallTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="relay new user "); self.addCleanup(t.cleanup)
        self.home = Path(t.name)
        self.prefix = self.home / "local tools"

    def test_install_update_and_uninstall(self):
        before = self.home / ".claude/settings.json"
        before.parent.mkdir(); before.write_text('{"unchanged":true}')
        report = install.run(self.prefix, self.home)
        self.assertEqual(len(report["skills"]), 3)
        for path in install.targets(self.home):
            self.assertIn(str(self.prefix / "bin/relay"), path.read_text())
        install.run(self.prefix, self.home)
        install.run(self.prefix, self.home, uninstall=True)
        self.assertFalse((self.prefix / "bin/relay").exists())
        self.assertEqual(before.read_text(), '{"unchanged":true}')

    def test_dry_run_writes_nothing(self):
        report = install.run(self.prefix, self.home, dry_run=True)
        self.assertIn("launcher", report)
        self.assertFalse(self.prefix.exists())

    def test_existing_launcher_and_symlink_are_preserved(self):
        p = self.prefix / "bin/relay"; p.parent.mkdir(parents=True)
        p.write_text("existing")
        with self.assertRaises(RelayError): install.run(self.prefix, self.home)
        self.assertEqual(p.read_text(), "existing")
        p.unlink(); p.symlink_to(self.home / "missing")
        with self.assertRaises(RelayError): install.run(self.prefix, self.home)
        self.assertTrue(p.is_symlink())

    def test_existing_skill_is_preserved(self):
        p = install.targets(self.home)[0]; p.parent.mkdir(parents=True)
        p.write_text("custom skill")
        with self.assertRaises(RelayError): install.run(self.prefix, self.home)
        self.assertEqual(p.read_text(), "custom skill")
        self.assertFalse((self.prefix / "bin/relay").exists())

    def test_modified_installed_files_are_preserved(self):
        install.run(self.prefix, self.home)
        p = install.targets(self.home)[1]; p.write_text("user edit")
        with self.assertRaises(RelayError): install.run(self.prefix, self.home)
        with self.assertRaises(RelayError): install.run(self.prefix, self.home, uninstall=True)
        self.assertEqual(p.read_text(), "user edit")

    def test_modified_app_is_preserved(self):
        install.run(self.prefix, self.home)
        p = self.prefix / "share/relay/README.md"; p.write_text("user edit")
        with self.assertRaises(RelayError): install.run(self.prefix, self.home)
        with self.assertRaises(RelayError): install.run(self.prefix, self.home, uninstall=True)

    def test_installer_does_not_change_shared_directory_permissions(self):
        p = self.prefix / "bin"; p.mkdir(parents=True); p.chmod(0o755)
        install.run(self.prefix, self.home)
        self.assertEqual(p.stat().st_mode & 0o777, 0o755)

    def test_documented_onboarding_in_clean_home_with_fake_providers(self):
        binpath = self.home / "providers"; binpath.mkdir()
        for name in ("claude", "codex", "agy"):
            fake_cli(binpath, name)
        env = dict(os.environ, HOME=str(self.home), PATH=str(binpath) + os.pathsep + os.environ["PATH"],
                   PYTHONDONTWRITEBYTECODE="1")
        for key in ("RELAY_HOME", "RELAY_CHILD", "XDG_DATA_HOME", "CODEX_HOME", "CLAUDE_CONFIG_DIR"):
            env.pop(key, None)
        def run(argv, text=""):
            p = subprocess.run(argv, cwd=SOURCE, env=env, input=text, text=True, capture_output=True, timeout=25)
            self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
            return json.loads(p.stdout)
        run([sys.executable, "install.py", "--prefix", str(self.prefix)])
        command = str(self.prefix / "bin/relay")
        run([command, "setup"])
        run([command, "doctor"])
        offline = run([command, "demo"])
        self.assertTrue(offline["closed"])
        self.assertTrue(all(r["method"] == "fictional_fixture" for r in offline["responses"].values()))
        desktop_demo = run([command, "desktop", "demo"])
        self.assertTrue(desktop_demo["fictional"])
        self.assertTrue(desktop_demo["closed"])
        self.assertEqual(desktop_demo["verification"]["files_verified"], 1)
        self.assertTrue((self.prefix / "share/relay/docs/DESKTOP_HANDOFFS.md").is_file())
        for args in (["smoke", "--live"], ["demo", "--live"]):
            r = run([command, *args])
            self.assertEqual(len(r["responses"]), 3)
            self.assertTrue(all(x["status"] == "answered" for x in r["responses"].values()))
        for lead in ("claude", "codex", "antigravity"):
            peers = [p for p in ("claude", "codex", "antigravity") if p != lead]
            r = run([command, "consult", "--lead", lead, "--to", *peers], "Please critique this fictional plan.")
            self.assertEqual(len(r["responses"]), 2)
            run([command, "finish", r["id"]], "Fictional decision recorded.")
        state = self.home / ".local/share/relay-state"
        self.assertTrue((state / "config.json").exists())
        self.assertFalse((self.prefix / "share/relay/jobs").exists())
        run([sys.executable, "install.py", "--prefix", str(self.prefix), "--uninstall"])
        self.assertTrue((state / "config.json").exists())


if __name__ == "__main__":
    unittest.main()
