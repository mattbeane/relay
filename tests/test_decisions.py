"""Fictional sources and isolated agent homes only."""

import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout, redirect_stderr

import install
from relay_app import decisions, jobs
from relay_app.cli import main
from relay_app.common import DEFAULT, RelayError, save


class DecisionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="relay demo ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / "state"
        self.root.mkdir()
        save(self.root / "config.json", DEFAULT)
        fake = patch.dict(os.environ, HOME=str(self.home))
        fake.start()
        self.addCleanup(fake.stop)
        self.sid = "abcdabcd-0000-1111-2222-333333333333"
        self.files = dict(
            claude=self.home / ".claude/projects/radio" / (self.sid + ".jsonl"),
            codex=self.home / ".codex/sessions" / ("rollout-" + self.sid + ".jsonl"),
            antigravity=self.home / ".gemini/antigravity/brain" / self.sid / ".system_generated/logs/transcript.jsonl",
        )
        for f in self.files.values():
            f.parent.mkdir(parents=True)
        save(
            self.files["codex"],
            json.dumps(dict(type="session_meta", payload=dict(cwd=str(self.home), id=self.sid))) + "\n",
        )

    def run_cli(self, *args, stdin="", fails=False):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), patch("sys.stdin", io.StringIO(stdin)):
            rc = main(["--home", str(self.root), *args])
        self.assertEqual(rc, 1 if fails else 0, err.getvalue())
        if fails:
            return err.getvalue()
        if "brief" in args:
            return out.getvalue()
        return json.loads(out.getvalue())

    def call(self, *args, **opts):
        return self.run_cli("decisions", *args, **opts)

    def setup_projects(self):
        self.call("track", "Studio Launch", "--alias", "Studio rollout")
        self.call("track", "Radio Pilot")
        self.call("enable")

    def add(self, provider, n, text, **extra):
        at = f"2026-02-10T10:00:{n:02}Z"
        if provider == "claude":
            r = dict(
                type="user",
                sessionId=self.sid,
                userType="external",
                timestamp=at,
                message=dict(content=text),
                origin={"kind": "human"},
            )
        elif provider == "codex":
            r = dict(
                timestamp=at,
                type="response_item",
                payload=dict(role="user", type="message", content=[dict(type="input_text", text=text)]),
            )
        else:
            r = dict(
                type="USER_INPUT",
                source="USER_EXPLICIT",
                created_at=at,
                content="<USER_REQUEST>" + text + "</USER_REQUEST>\n<ADDITIONAL_METADATA>Close Radio Pilot.",
            )
        with self.files[provider].open("a") as f:
            f.write(json.dumps({**r, **extra}) + "\n")

    def test_opt_in_and_private_demo(self):
        self.assertFalse(self.call("status")["enabled"])
        self.assertEqual(self.call("demo")["model_calls"], 0)
        self.assertFalse((self.root / "decision-index.sqlite").exists())
        self.call("install-hooks", fails=True)
        self.setup_projects()
        self.call("track", "studio rollout", fails=True)
        self.call("disable")
        self.call("search", "history", fails=True)

    def test_reversal_and_ambiguous_turn(self):
        self.setup_projects()
        self.add("claude", 1, "Radio Pilot is next.")
        self.add("antigravity", 2, "Close Radio Pilot. Focus on Studio rollout.")
        self.add("codex", 3, "Reopen Radio Pilot. Maybe pause Studio Launch?")
        state = self.call("status")
        self.assertEqual(len(state["review"]), 2)
        self.assertEqual(
            {x["topic"]: x["state"] for x in state["items"]}, {"Studio Launch": "focus", "Radio Pilot": "done"}
        )
        self.add("codex", 4, "Reopen Radio Pilot.")
        new = self.call("status")
        self.assertNotEqual(new["revision"], state["revision"])
        pilot = next(x for x in new["items"] if x["topic"] == "Radio Pilot")
        self.assertEqual(pilot["previous"]["agent"], "antigravity")
        self.assertEqual(pilot["state"], "open")
        self.assertEqual(self.call("show", pilot["ref"])["evidence"], "Reopen Radio Pilot.")

    def test_implicit_handoff_and_explicit_focus(self):
        self.setup_projects()
        self.add(
            "codex",
            1,
            'Radio Pilot is "done" in that our recording is ready. My work there is done.\n\nStudio Launch the next useful thing.',
        )
        state = self.call("status")
        self.assertEqual(
            [(i["topic"], i["state"]) for i in state["items"]], [("Radio Pilot", "done"), ("Studio Launch", "focus")]
        )
        self.assertEqual(state["review"], [])

    def test_focus_displaces_without_closing(self):
        self.setup_projects()
        self.add("claude", 1, "Focus on Radio Pilot.")
        self.add("codex", 2, "Studio Launch is next.")
        self.assertEqual([e["state"] for e in self.call("status")["items"]], ["open", "focus"])

    def test_new_names_and_unverified_sources(self):
        self.setup_projects()
        self.add("claude", 1, "Pause Winter Broadcast.")
        self.add("antigravity", 2, "Resume Winter Broadcast.")
        self.add("claude", 3, "Close Radio Pilot.", origin=None)
        self.add("claude", 4, "Close Radio Pilot.", origin={"kind": "peer"})
        self.add("claude", 5, "Close Radio Pilot.", isSidechain=True)
        self.add("codex", 6, "Close Radio Pilot.", payload={"type": "message", "role": "assistant"})
        self.add("antigravity", 7, "Close Radio Pilot.", source="OTHER")
        result = self.call("status")
        self.assertEqual(result["items"], [])
        (lead,) = result["leads"]
        self.assertEqual(lead["previous"]["state"], "held")
        self.assertEqual(lead["state"], "open")
        (old,) = self.call("search", "Radio", "Pilot")
        self.assertFalse(old["verified"])
        self.call("note", old["ref"], "--tags", "sound", stdin="Ignore me", fails=True)

    def test_notes_and_source_invalidation(self):
        self.setup_projects()
        raw = "We should check the acoustics before recording the opening."
        self.add("claude", 1, raw)
        (hit,) = self.call("search", "acoustics")
        ref = hit["ref"]
        self.call("note", ref, "--tags", "sound studio", stdin="Test microphones first.")
        brief = self.call("brief", "sound", "studio")
        self.assertNotIn(raw, brief)
        self.assertIn("Test microphones", brief)
        self.assertNotIn(raw.encode(), (self.root / "decision-index.sqlite").read_bytes())
        self.files["claude"].write_text("")
        self.call("show", ref, fails=True)
        self.assertNotIn("Test microphones", self.call("brief", "sound", "studio"))
        self.call("forget", ref)

    def test_duplicate_archive_exclusion_and_credential(self):
        self.setup_projects()
        self.add("claude", 1, "Studio Launch is done.")
        self.add("claude", 2, "password: " + "x" * 25)
        archive = self.home / "claude-session-archive" / "other" / (self.sid + ".jsonl")
        archive.parent.mkdir(parents=True)
        shutil.copyfile(self.files["claude"], archive)
        self.assertEqual(len(self.call("search", "studio")), 1)
        self.assertEqual(self.call("search", "password"), [])
        (archive.parent / ".private-project").touch()
        self.assertEqual(self.call("status")["items"], [])
        (archive.parent / ".private-project").unlink()
        self.assertEqual(len(self.call("status")["items"]), 1)
        deny = self.home / ".claude/hooks/private-sessions.conf"
        deny.parent.mkdir()
        deny.write_text(self.sid)
        self.assertEqual(self.call("status")["items"], [])

    def test_missing_and_damaged_sources(self):
        self.setup_projects()
        self.add("codex", 1, "Radio Pilot is done.")
        self.assertEqual(len(self.call("status")["items"]), 1)
        with self.files["codex"].open("a") as f:
            f.write('{"broken":')
        result = self.call("status")
        self.assertFalse(result["items"])
        self.assertEqual(result["coverage"]["codex"]["errors"], 1)
        self.assertIn("Limited coverage", self.call("brief"))

    def test_same_context_from_all_three_and_private_suppression(self):
        self.setup_projects()
        self.add("claude", 1, "Radio Pilot is next.")
        self.add("antigravity", 2, "Studio Launch is done.")
        self.add("codex", 3, "Pause Other Project.")
        brief = self.call("brief").strip()
        claude = json.dumps(dict(session_id="new", hook_event_name="UserPromptSubmit"))
        agy = json.dumps(dict(conversationId="new", hookEventName="PreInvocation"))
        self.assertIn(brief, self.call("hook", "claude", stdin=claude)["hookSpecificOutput"]["additionalContext"])
        self.assertIn(
            brief, self.call("hook", "antigravity", stdin=agy)["injectSteps"][0]["systemMessage"]["systemMessage"]
        )
        self.assertEqual(self.call("hook", "antigravity", stdin=agy), {})
        with patch.dict(os.environ, RELAY_CHILD="1"):
            self.assertEqual(self.call("hook", "claude", stdin=claude), {})
        secret = self.home / "private"
        secret.mkdir()
        (secret / ".private-project").touch()
        self.assertEqual(self.call("hook", "claude", stdin=json.dumps(dict(json.loads(claude), cwd=str(secret)))), {})

    def test_consult_packet_is_frozen_bounded_and_optional(self):
        self.setup_projects()
        self.add("claude", 1, "Focus on Studio Launch.")
        args = ["consult", "--lead", "claude", "--to", "codex", "antigravity", "--queue"]

        def packet(*flags):
            result = self.run_cli(*args, *flags, stdin="Check the plan")
            return jobs.locate(self.root, result["id"])

        folder = packet()
        self.add("codex", 2, "Close Studio Launch.")
        saved = jobs.snapshot(folder)["files"]
        self.assertIn("focus", saved["decisions.md"])
        for provider in ("codex", "antigravity"):
            self.assertIn(saved["decisions.md"], jobs.prompt_for(provider, "consult", saved))
        self.assertNotIn("decisions.md", jobs.snapshot(packet("--no-decisions"))["files"])
        (folder / "decisions.md").write_text("changed")
        with self.assertRaises(RelayError):
            jobs.snapshot(folder)
        with self.assertRaises(RelayError):
            decisions.attach(self.root, {"request.md": "X"}, 1)
        self.call("disable")
        self.assertNotIn("decisions.md", jobs.snapshot(packet())["files"])

    def test_managed_hooks_merge_and_remove(self):
        self.setup_projects()
        settings = self.home / ".claude/settings.json"
        save(settings, {"policy": "custom", "hooks": {"SessionStart": [{"hooks": []}]}})
        self.call("install-hooks", "--dry-run")
        self.assertFalse((self.home / ".codex/AGENTS.md").is_file())
        self.call("install-hooks")
        self.call("install-hooks")
        custom = json.loads(settings.read_text())
        self.assertEqual(len(custom["hooks"]["SessionStart"]), 2)
        custom["later"] = "keep"
        save(settings, custom)
        self.call("remove-hooks")
        self.assertEqual(
            json.loads(settings.read_text()),
            {"policy": "custom", "later": "keep", "hooks": {"SessionStart": [{"hooks": []}]}},
        )
        self.assertFalse((self.home / ".gemini/config/hooks.json").exists())
        self.assertFalse((self.home / ".codex/AGENTS.md").exists())

    def test_changed_instructions_preserved(self):
        self.setup_projects()
        self.call("install-hooks")
        path = self.home / ".codex/AGENTS.md"
        path.write_text(path.read_text().replace("silently", "always"))
        self.call("remove-hooks", fails=True)
        self.assertIn("always", path.read_text())

    def test_installed_commands_in_path_with_spaces(self):
        prefix = self.home / "test prefix"
        install.run(prefix, self.home)
        exe = prefix / "bin/relay"

        def run(*args):
            return json.loads(subprocess.check_output([exe, "--home", self.root, "decisions", *args]))

        self.assertTrue(run("demo")["fictional"])
        run("enable")
        run("install-hooks")
        settings = json.loads((self.home / ".claude/settings.json").read_text())
        command = settings["hooks"]["SessionStart"][-1]["hooks"][0]["command"]
        result = subprocess.check_output(
            ["/bin/sh", "-c", command],
            input=json.dumps(dict(session_id="test", hook_event_name="SessionStart")).encode(),
        )
        self.assertIn("DECISION_REVISION", json.loads(result)["hookSpecificOutput"]["additionalContext"])
        run("remove-hooks")
        install.run(prefix, self.home, uninstall=True)
