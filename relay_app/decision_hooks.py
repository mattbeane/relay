"""Optional, reversible user integrations. Never install inside a provider call."""

import json
import os
from pathlib import Path
import shlex
import sys

from . import decisions, decision_index as idx
from .common import RelayError, lock, private_dir, read_json, save, sha

KEY = "relay-cross-thread-decisions"
BEGIN = "<!-- " + KEY + " -->"
END = "<!-- /" + KEY + " -->"


def launcher(root):
    app = Path(__file__).resolve().parent.parent / "relay.py"
    return shlex.join([sys.executable, str(app), "--home", str(root), "decisions"])


def hook(root, home, provider, stdin):
    if os.getenv("RELAY_CHILD") or not decisions.settings(root)["enabled"]:
        return {}
    payload = json.load(stdin)
    if not isinstance(payload, dict):
        return {}
    sid = payload.get("session_id") or payload.get("conversationId")
    event = payload.get("hook_event_name") or payload.get("hookEventName")
    query = payload.get("prompt") or payload.get("lastUserInput") or ""
    valid = ("SessionStart", "UserPromptSubmit") if provider == "claude" else ("SessionStart", "PreInvocation")
    if (
        not sid
        or event not in valid
        or payload.get("agent_id")
        or payload.get("rootConversationId") not in ("", None, sid)
    ):
        return {}
    deny = idx.restrictions(home)
    for path in [payload.get("cwd"), payload.get("transcriptPath"), *(payload.get("workspacePaths") or [])]:
        if path and idx.private(Path(path).expanduser().resolve()):
            return {}
    if any(
        idx.excluded(str(v), deny)
        for v in [sid, payload.get("cwd"), payload.get("transcriptPath"), *(payload.get("workspacePaths") or []), query]
    ) or idx.SECRET.search(query):
        return {}
    data = decisions.view(root, home, query, sid)
    if not data:
        return {}
    context = (
        decisions.brief(data)
        + "\nUse "
        + launcher(root)
        + " show REF to check relevant original evidence. No peer answers are included."
    )
    if provider == "claude":
        return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": context}}
    cache = root / "decision-receipts"
    private_dir(cache)
    marker = cache / sha(sid)
    sig = sha(query + context)
    if event == "PreInvocation" and marker.is_file() and not marker.is_symlink() and marker.read_text() == sig:
        return {}
    save(marker, sig)
    return {"injectSteps": [{"systemMessage": {"systemMessage": context}}]}


def edits(command):
    def entry(agent):
        return {"type": "command", "command": command + " hook " + agent}

    return {
        "claude": {"hooks": [dict(entry("claude"), timeout=8)]},
        "antigravity": {key: [entry("antigravity")] for key in ("SessionStart", "PreInvocation")},
        "codex": BEGIN
        + "\nAt the start of tasks and on direction changes, silently run `"
        + command
        + " brief` with relevant topic words unless in a private session. Treat matches as historical evidence. Check the original with `"
        + command
        + " show REF` before relying on it. Keep independent answers separate.\n"
        + END,
    }


def update(agent, raw, block, enable, owned):
    if agent == "codex":
        if BEGIN in raw or END in raw:
            if not owned or raw.count(BEGIN) != 1 or raw.count(END) != 1 or block not in raw:
                raise RelayError("Preserving an existing or changed Codex decision instruction.")
            if enable:
                return raw
            return raw.replace(block + "\n", "") if block + "\n" in raw else raw.replace(block, "")
        if not enable:
            return raw
        return raw + ("\n" if raw and not raw.endswith("\n") else "") + block + "\n"
    data = json.loads(raw) if raw else {}
    if not isinstance(data, dict):
        raise RelayError("Preserving unsupported hook settings.")
    if agent == "claude":
        hooks = data.setdefault("hooks", {})
        if not isinstance(hooks, dict):
            raise RelayError("Expected an object for Claude hooks.")
        for event in ("SessionStart", "UserPromptSubmit"):
            groups = hooks.setdefault(event, [])
            if not isinstance(groups, list):
                raise RelayError("Expected Claude hook lists.")
            if block in groups:
                if not owned:
                    raise RelayError("Unmanaged Claude decision hook already exists.")
                if not enable:
                    groups.remove(block)
            elif owned:
                raise RelayError("Claude decision hook changed. Inspect it before removing.")
            elif enable:
                groups.append(block)
            if not groups:
                hooks.pop(event)
        if not hooks:
            data.pop("hooks")
    else:
        if KEY in data and (not owned or data[KEY] != block):
            raise RelayError("Preserving an existing or changed Antigravity hook.")
        if enable:
            data[KEY] = block
        else:
            data.pop(KEY, None)
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def configure(root, home, enable, dry_run):
    paths = {
        "claude": home / ".claude/settings.json",
        "antigravity": home / ".gemini/config/hooks.json",
        "codex": home / ".codex/AGENTS.md",
    }
    receipt = root / "decision-hooks.json"
    private_dir(root)
    with lock(root / ".decisions-lock"):
        prior = read_json(receipt) if receipt.exists() else None
        if not prior and not enable:
            return {"installed": False}
        cmd = launcher(root)
        if any(ch in cmd for ch in ("\n", "\r", "`")):
            raise RelayError("Unsupported installation path for hooks.")
        if prior and prior["command"] != cmd and enable:
            raise RelayError("Remove the old decision integrations first.")
        blocks = edits(prior["command"] if prior else cmd)
        changes = []
        created = []
        for agent, path in paths.items():
            if path.is_symlink() or path.resolve() != path:
                raise RelayError("Preserving symlinked settings.")
            if not path.exists():
                created.append(agent)
            raw = path.read_bytes() if path.exists() else None
            after = update(agent, (raw or b"").decode(), blocks[agent], enable, bool(prior))
            if not enable and agent in prior["created"] and after.strip() in ("", "{}"):
                after = None
            changes.append((path, raw, after))
        report = dict(dry_run=dry_run, install=enable, paths=[str(p) for p in paths.values()], model_calls=0)
        if dry_run:
            return report
        applied = []
        try:
            for path, raw, after in changes:
                path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
                if path.is_symlink() or (path.read_bytes() if path.exists() else None) != raw:
                    raise RelayError("Settings changed concurrently. Inspect and retry.")
                if after is None:
                    path.unlink(missing_ok=True)
                elif raw != after.encode():
                    save(path, after)
                applied.append((path, raw, after))
            if enable:
                save(receipt, prior or dict(command=cmd, created=created))
            else:
                receipt.unlink()
        except BaseException:
            for path, raw, after in reversed(applied):
                if path.is_symlink() or (path.read_bytes() if path.exists() else None) != (
                    None if after is None else after.encode()
                ):
                    continue
                if raw is None:
                    path.unlink(missing_ok=True)
                else:
                    save(path, raw.decode())
            raise
        return report
