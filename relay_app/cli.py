"""Terminal interface and agent-readable diagnostics."""
import argparse
import json
import os
from pathlib import Path
import sys
import sqlite3

from . import __version__, desktop, jobs, providers, decisions
from .common import (PROVIDERS, RelayError, config_at, guard, lock, private_dir,
                     read_input, redacted, save, state_home, validate)

SOURCE = Path(__file__).resolve().parent.parent


def emit(data):
    print(json.dumps(data, indent=2, ensure_ascii=False))


def diagnostics(config):
    return {p: providers.inspect(p, config["providers"][p]["executable"]) for p in PROVIDERS}


def setup(root):
    private_dir(root)
    with lock(root / ".config-lock"):
        config = config_at(root, required=False)
        info = diagnostics(config)
        for p, record in info.items():
            if record["status"] == "ready" and not config["providers"][p]["executable"]:
                config["providers"][p]["executable"] = record["executable"]
        save(root / "config.json", config)
    emit({"config": str(root / "config.json"), "providers": info,
          "next": "Complete provider sign-in if needed, then run `relay smoke --live`. No model calls were made."})
    return 0 if all(x["status"] == "ready" for x in info.values()) else 2


def preflight(config, recipients):
    info = {p: providers.inspect(p, config["providers"][p]["executable"]) for p in recipients}
    bad = [v for v in info.values() if v["status"] != "ready"]
    if bad:
        raise RelayError("No calls made. Repair these providers first: " + json.dumps(bad))
    return info


def doctor(root):
    config = config_at(root, required=False)
    info = diagnostics(config)
    checks = {}
    for p, row in info.items():
        checks[p] = {**row, "model": config["providers"][p]["model"] or "provider default",
                     "auth": "unverified; `relay smoke --live` verifies an actual response"}
    emit({"relay_version": __version__, "platform": sys.platform, "python": sys.version.split()[0],
          "configured": (root / "config.json").exists(), "state": str(root), "providers": checks,
          "model_calls": 0,
          "next": "Run `relay setup` if unconfigured; sign in through the provider CLI; then `relay smoke --live`."})
    return 0 if (root / "config.json").exists() and all(x["status"] == "ready" for x in info.values()) else 2


def display(folder, full=True):
    r = jobs.snapshot(folder)
    emit(r if full else {"id": r["id"], "path": str(folder), "responses": r["responses"], "closed": r["closed"]})


def perform(root, config, operation, lead, recipients, files, queued=False, demo=False):
    info = {} if queued else preflight(config, recipients)
    folder = jobs.create(root, operation, lead, recipients, files, queued, demo)
    if queued:
        display(folder, full=False)
        return 0
    print(f"Relay job {folder.name}; {len(recipients)} signed-in provider call(s).", file=sys.stderr, flush=True)
    try:
        ok = jobs.dispatch(folder, config, info)
    except KeyboardInterrupt:
        raise RelayError(f"Interrupted. Check `relay show {folder.name}`. Never automatically retry paid calls.")
    display(folder, full=False)
    return 0 if ok else 1


def demo(root, live):
    case = json.loads((SOURCE / "examples/community-radio.json").read_text())
    config = config_at(root, required=live)
    files = jobs.packet(case["question"], [], config["limits"]["input_bytes"])
    files["context-1.txt"] = case["evidence"]
    if sum(len(text.encode()) for text in files.values()) > config["limits"]["input_bytes"]:
        raise RelayError("The demo exceeds your configured input limit. No calls made.")
    if live:
        return perform(root, config, "demo", "local", list(PROVIDERS), files, demo=True)
    folder = jobs.create(root, "demo", "local", list(PROVIDERS), files, queued=True, demo=True)
    for p in PROVIDERS:
        jobs.reply(folder, p, case["scripted_replies"][p], method="fictional_fixture")
    jobs.finish(folder, case["decision"])
    print("OFFLINE DEMO: fictional scenario and scripted replies. No model calls.", file=sys.stderr)
    display(folder)
    return 0


def desktop_command(root, args):
    op = args.desktop_op
    if op == "register":
        emit(desktop.register(root, args.name, args.provider, args.app, args.tool, args.notes, args.replace)); return 0
    if op == "list":
        emit(desktop.registry(root)); return 0
    if op == "demo":
        import math
        import secrets
        import struct
        import wave
        name = "fixture-audio-" + secrets.token_hex(4)
        desktop.register(root, name, "claude", "Fictional offline app", "Scripted audio fixture", "No native app or provider is called.")
        result = desktop.handoff(root, name, "codex", {"request.md": "OFFLINE FIXTURE: make a short synthetic tone."},
                                 root / "demo-artifacts" / name, ["tone.wav"])
        dest = Path(result["output_dir"]) / "tone.wav"
        with wave.open(str(dest), "wb") as stream:
            stream.setnchannels(1); stream.setsampwidth(2); stream.setframerate(16000)
            stream.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * 440 * n / 16000))) for n in range(4000)))
        folder = jobs.locate(root, result["id"])
        desktop.deliver(folder, "claude", ["tone.wav"], "FICTIONAL FIXTURE. Generated by Python's wave module, not ElevenLabs or a desktop app. No provider calls or credits.")
        checked = desktop.verify(root, folder)
        jobs.finish(folder, "Accepted only as an offline lifecycle fixture. It does not verify any native connector.")
        emit({"fictional": True, "model_calls": 0, "handoff": result, "verification": checked, "closed": True}); return 0
    if op == "handoff":
        config = config_at(root, required=False)
        text = read_input(sys.stdin, config["limits"]["input_bytes"])
        files = jobs.packet(text, args.file, config["limits"]["input_bytes"])
        emit(desktop.handoff(root, args.name, args.lead, files, args.output_dir, args.expect)); return 0
    folder = jobs.locate(root, args.id)
    if op == "pickup":
        print(desktop.pickup_text(root, folder)); return 0
    if op == "verify":
        emit(desktop.verify(root, folder)); return 0
    config = config_at(root, required=False)
    note = read_input(sys.stdin, config["limits"]["input_bytes"])
    if op == "deliver":
        emit(desktop.deliver(folder, args.provider, args.artifact, note)); return 0
    if op == "fail":
        emit(desktop.fail(folder, args.provider, note)); return 0
    raise RelayError("Unknown desktop operation.")


def parser():
    p = argparse.ArgumentParser(description="Relay: compare three assistants and hand work to existing native tools.")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--home", help="Absolute private state path, outside Git; otherwise RELAY_HOME or the user data folder")
    sub = p.add_subparsers(dest="op", required=True)
    context = sub.add_parser("decisions", help="Optional local cross-thread decision context")
    actions = context.add_subparsers(dest="action", required=True)
    for action in ("enable", "disable", "status", "demo"):
        actions.add_parser(action)
    for action in ("install-hooks", "remove-hooks"):
        actions.add_parser(action).add_argument("--dry-run", action="store_true")
    t = actions.add_parser("track")
    t.add_argument("title")
    t.add_argument("--alias", action="append", default=[])
    actions.add_parser("untrack").add_argument("title")
    for action in ("brief", "search"):
        actions.add_parser(action).add_argument("terms", nargs="*" if action == "brief" else "+")
    for action in ("show", "note", "forget"):
        a = actions.add_parser(action)
        a.add_argument("ref")
        if action == "note":
            a.add_argument("--tags", required=True)
    actions.add_parser("hook").add_argument("provider", choices=["claude", "antigravity"])
    desktop_parser = sub.add_parser("desktop", help="Reuse an existing tool in a native app; local pickup and verified file return")
    ds = desktop_parser.add_subparsers(dest="desktop_op", required=True)
    r = ds.add_parser("register", help="Record where a tool is already set up; does not install or verify it")
    r.add_argument("name")
    r.add_argument("--provider", choices=PROVIDERS, required=True)
    r.add_argument("--app", required=True)
    r.add_argument("--tool", required=True)
    r.add_argument("--notes", default="")
    r.add_argument("--replace", action="store_true")
    ds.add_parser("list", help="Show desktop routes and last artifact verification")
    ds.add_parser("demo", help="Exercise the complete file-return lifecycle with a fictional offline tone")
    h = ds.add_parser("handoff", help="Create a bounded pickup brief; makes zero provider calls")
    h.add_argument("name")
    h.add_argument("--lead", choices=PROVIDERS, required=True)
    h.add_argument("--file", action="append", default=[])
    h.add_argument("--output-dir", required=True)
    h.add_argument("--expect", action="append", required=True)
    for op in ("pickup", "deliver", "verify", "fail"):
        d = ds.add_parser(op)
        d.add_argument("id")
        if op in ("deliver", "fail"):
            d.add_argument("--as", dest="provider", choices=PROVIDERS, required=True)
        if op == "deliver":
            d.add_argument("--artifact", action="append", required=True)
    sub.add_parser("setup", help="Discover CLIs and create config; no model calls")
    sub.add_parser("doctor", help="Check CLI compatibility; no model calls")
    c = sub.add_parser("config", help="Show config, or set a provider executable/model")
    c.add_argument("provider", choices=PROVIDERS, nargs="?")
    c.add_argument("field", choices=("executable", "model"), nargs="?")
    c.add_argument("value", nargs="?", help="Use auto for discovery/default model")
    for op in ("consult", "review", "handoff"):
        s = sub.add_parser(op, help="Read a question on stdin and dispatch to peers")
        s.add_argument("--lead", required=True, choices=PROVIDERS)
        s.add_argument("--to", required=True, nargs="+", choices=PROVIDERS)
        s.add_argument("--file", action="append", default=[], help="Repeat for short UTF-8 .md/.txt/.json/.csv/.diff/.py/.rst attachments")
        s.add_argument("--no-decisions", action="store_true", help="Omit decision history for this job")
        s.add_argument("--queue", action="store_true", help="Local handoff only; zero provider calls")
    d = sub.add_parser("demo", help="Fictional end-to-end demo; offline unless --live")
    d.add_argument("--live", action="store_true", help="Make THREE provider calls using account quota")
    s = sub.add_parser("smoke", help="Check real account access with harmless provider calls")
    s.add_argument("--live", action="store_true", required=True, help="Required acknowledgment of provider calls")
    s.add_argument("--provider", choices=PROVIDERS, help="Test only this provider; otherwise all three")
    sub.add_parser("list", help="List job metadata").add_argument("--for", dest="recipient", choices=PROVIDERS)
    for op in ("show", "reply", "finish", "abandon"):
        s = sub.add_parser(op)
        s.add_argument("id")
        if op == "reply":
            s.add_argument("--as", dest="provider", choices=PROVIDERS, required=True)
        if op == "abandon":
            s.add_argument("--process-stopped", required=True, action="store_true",
                           help="Confirm the old Relay/provider processes have stopped; reason on stdin")
    return p


def main(argv=None):
    try:
        if os.name != "posix":
            raise RelayError("This release supports macOS and Linux. Use a Linux environment on Windows.")
        os.umask(0o077)
        args = parser().parse_args(argv)
        if args.op == "decisions" and args.action == "hook" and os.getenv("RELAY_CHILD"):
            emit({}); return 0
        if os.getenv("RELAY_CHILD"):
            raise RelayError("Recursive Relay dispatch is disabled.")
        root = state_home(args.home)
        if args.op == "decisions":
            result = decisions.command(root, args, sys.stdin)
            if isinstance(result, str):
                print(result)
            else:
                emit(result)
            return 0
        if args.op == "desktop":
            return desktop_command(root, args)
        if args.op == "setup":
            return setup(root)
        if args.op == "doctor":
            return doctor(root)
        if args.op == "demo":
            return demo(root, args.live)
        if args.op == "list":
            emit(jobs.listing(root, args.recipient)); return 0
        if args.op == "show":
            display(jobs.locate(root, args.id)); return 0
        config = config_at(root, required=args.op not in ("reply", "finish", "abandon"))
        if args.op == "config":
            if not args.provider:
                emit(config); return 0
            if not args.field or args.value is None:
                raise RelayError("Use `relay config PROVIDER executable|model VALUE`, or `relay config`.")
            guard(args.value)
            with lock(root / ".config-lock"):
                config = config_at(root)
                config["providers"][args.provider][args.field] = None if args.value == "auto" else args.value
                save(root / "config.json", validate(config))
            emit({"updated": args.provider, "field": args.field, "next": "relay doctor"}); return 0
        if args.op == "smoke":
            recipients = [args.provider] if args.provider else list(PROVIDERS)
            question = "Reply with exactly RELAY_READY. No punctuation, explanations or tools."
            return perform(root, config, "smoke", "local", recipients, {"request.md": question})
        text = read_input(sys.stdin, config["limits"]["input_bytes"])
        if args.op in ("reply", "finish", "abandon"):
            folder = jobs.locate(root, args.id)
            if args.op == "reply":
                jobs.reply(folder, args.provider, text)
            elif args.op == "finish":
                jobs.finish(folder, text)
            else:
                jobs.abandon(folder, text)
            display(folder, full=False); return 0
        if args.lead in args.to or len(set(args.to)) != len(args.to):
            raise RelayError("Choose distinct peers other than the lead.")
        files = jobs.packet(text, args.file, config["limits"]["input_bytes"])
        if not args.no_decisions:
            decisions.attach(root, files, config["limits"]["input_bytes"])
        return perform(root, config, args.op, args.lead, args.to, files, args.queue)
    except (RelayError, OSError, ValueError, sqlite3.Error) as exc:
        print("Relay: " + redacted(str(exc)), file=sys.stderr)
        return 1
