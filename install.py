#!/usr/bin/env python3
"""Install Relay and its three agent skills without replacing unrelated files."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import sys
import tempfile

from relay_app.common import RelayError, lock, private_dir, read_json, save

SOURCE = Path(__file__).resolve().parent
MARKER = "relay-managed-launcher-v1"
APP_FILES = ["relay.py", "install.py", "LICENSE", "README.md", "START_HERE.md",
             "relay_app/__init__.py", "relay_app/common.py", "relay_app/providers.py",
             "relay_app/decision_index.py", "relay_app/decision_hooks.py", "relay_app/decisions.py",
             "docs/DECISIONS.md", "relay_app/jobs.py", "relay_app/cli.py", "relay_app/desktop.py", "examples/community-radio.json",
             "skills/relay/SKILL.md", "docs/CONFIGURATION.md", "docs/TROUBLESHOOTING.md",
             "docs/BOUNDARIES.md", "docs/PROVIDERS.md", "docs/TESTING.md", "docs/DESKTOP_HANDOFFS.md"]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def targets(home):
    # Antigravity's App and CLI share config/skills. Codex uses .agents/skills.
    return [home / ".claude/skills/relay/SKILL.md", home / ".agents/skills/relay/SKILL.md",
            home / ".gemini/config/skills/relay/SKILL.md"]


def owned(path, manifest):
    return (not path.is_symlink() and path.is_file() and
            manifest.get("files", {}).get(str(path)) == digest(path))


def run(prefix, home, skills=True, dry_run=False, uninstall=False):
    prefix, home = prefix.expanduser().absolute(), home.expanduser().absolute()
    app = prefix / "share/relay"
    launcher = prefix / "bin/relay"
    receipt = app / "installation.json"
    if app.is_symlink():
        raise RelayError("Preserving a symlink at the application directory.")
    manifest = read_json(receipt) if receipt.exists() else {}
    if manifest and (manifest.get("marker") != MARKER or manifest.get("prefix") != str(prefix)):
        raise RelayError("This installation directory belongs to another application.")
    external = [launcher] + (targets(home) if skills else [])
    if manifest:
        expected = manifest.get("app_files", {})
        actual = {str(p.relative_to(app)) for p in app.rglob("*") if p.is_file()
                  and "__pycache__" not in p.parts and p.name != "installation.json"}
        if actual != set(expected) or any(not (app / p).is_file() or (app / p).is_symlink()
                                         or digest(app / p) != h for p, h in expected.items()):
            raise RelayError("Preserving modified or additional application files. Resolve them before update/removal.")
    if uninstall:
        if not manifest:
            raise RelayError("No managed installation at this prefix.")
        # Never trust arbitrary paths placed in an edited receipt.
        allowed = {str(launcher), *(str(p) for p in targets(home))}
        if not set(manifest["files"]) <= allowed:
            raise RelayError("Installation receipt contains unexpected paths.")
        modified = [p for p in manifest["files"] if Path(p).exists() and not owned(Path(p), manifest)]
        if modified:
            raise RelayError("Preserving modified installed files: " + ", ".join(modified))
        report = {"remove": list(manifest["files"]), "application": str(app),
                  "keep": "All Relay configuration, jobs and provider accounts"}
        if dry_run:
            return report
        for p in manifest["files"]:
            Path(p).unlink(missing_ok=True)
        shutil.rmtree(app)
        return report
    if app.exists() and not manifest:
        raise RelayError("Application directory exists and is not a Relay installation.")
    for p in external:
        if (p.exists() or p.is_symlink()) and not owned(p, manifest):
            raise RelayError(f"Preserving existing file: {p}. Choose another --prefix, use --no-skills, or resolve the conflict explicitly.")
    for relative in APP_FILES:
        if not (SOURCE / relative).is_file() or (SOURCE / relative).is_symlink():
            raise RelayError("Source distribution is incomplete: " + relative)
    report = {"launcher": str(launcher), "application": str(app), "skills": [str(p) for p in external[1:]],
              "next": [str(launcher) + " setup", str(launcher) + " demo", str(launcher) + " doctor"],
              "model_calls": 0}
    if dry_run:
        return report
    app.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    launcher.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with lock(app.parent / ".relay-install-lock"):
        # Recheck after taking the lock, including concurrent first installs.
        current = read_json(receipt) if receipt.exists() else {}
        if current != manifest:
            raise RelayError("Installation changed concurrently. Run the installer again.")
        for p in external:
            if (p.exists() or p.is_symlink()) and not owned(p, manifest):
                raise RelayError("Installation target changed concurrently.")
        backups = {p: (p.read_bytes(), p.stat().st_mode & 0o777) if p.exists() else None for p in external}
        stage = Path(tempfile.mkdtemp(prefix=".relay-stage-", dir=app.parent))
        previous = None
        try:
            for relative in APP_FILES:
                dest = stage / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(SOURCE / relative, dest)
            if app.exists():
                previous = Path(tempfile.mkdtemp(prefix=".relay-previous-", dir=app.parent))
                previous.rmdir()
                app.rename(previous)
            stage.rename(app)
            launcher_text = ("#!/bin/sh\n# " + MARKER + "\nexec " + shlex.quote(sys.executable) + " "
                             + shlex.quote(str(app / "relay.py")) + ' "$@"\n')
            save(launcher, launcher_text); launcher.chmod(0o700)
            skill = (SOURCE / "skills/relay/SKILL.md").read_text()
            skill += "\nInstalled command: `" + str(launcher) + "`. Use this absolute path if PATH omits it.\n"
            for path in external[1:]:
                private_dir(path.parent)
                save(path, skill)
            saved_files = {p: h for p, h in manifest.get("files", {}).items() if p not in {str(x) for x in external}}
            saved_files.update({str(p): digest(p) for p in external})
            save(receipt, {"marker": MARKER, "prefix": str(prefix), "files": saved_files,
                           "app_files": {p: digest(app / p) for p in APP_FILES}})
        except BaseException:
            for p, prior in backups.items():
                if prior is None:
                    p.unlink(missing_ok=True)
                else:
                    p.write_bytes(prior[0]); p.chmod(prior[1])
            if app.exists() and previous:
                shutil.rmtree(app)
            if previous and previous.exists():
                previous.rename(app)
            elif app.exists() and not manifest:
                shutil.rmtree(app)
            raise
        finally:
            if stage.exists():
                shutil.rmtree(stage)
            if previous and previous.exists():
                shutil.rmtree(previous)
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--prefix", type=Path, default=Path.home() / ".local")
    ap.add_argument("--no-skills", action="store_true", help="Install only the command")
    ap.add_argument("--dry-run", action="store_true", help="Report paths without writing")
    ap.add_argument("--uninstall", action="store_true", help="Remove only unmodified managed files; keep all job data")
    args = ap.parse_args(argv)
    try:
        if os.name != "posix" or sys.version_info < (3, 10):
            raise RelayError("Use Python 3.10+ on macOS or Linux.")
        os.umask(0o077)
        result = run(args.prefix, Path.home(), not args.no_skills, args.dry_run, args.uninstall)
        print(json.dumps(result, indent=2))
        return 0
    except (RelayError, OSError) as exc:
        print("Relay installer: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
