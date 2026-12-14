#!/usr/bin/env python3
"""Inspect tracked source for accidental private runtime data before distribution."""
import re
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from relay_app.common import SECRET

ALLOWED_ROOT = {".gitignore", "AGENTS.md", "CLAUDE.md", "GEMINI.md", "LICENSE", "README.md",
                "START_HERE.md", "install.py", "relay.py", "pyproject.toml"}
ALLOWED_DIRS = {"relay_app", "docs", "examples", "skills", "tests", "tools", ".github"}


def check():
    result = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True)
    paths = [Path(p) for p in result.stdout.decode().split("\0") if p]
    if not paths:
        print("No tracked files. Stage the intended source files, then run again.")
        return 1
    errors = []
    for relative in paths:
        path = ROOT / relative
        if path.is_symlink() or (relative.parts[0] not in ALLOWED_DIRS and str(relative) not in ALLOWED_ROOT):
            errors.append(str(relative) + ": unexpected path"); continue
        if any(p in {"jobs", "__pycache__", ".env", "installation.json", "config.json"} for p in relative.parts):
            errors.append(str(relative) + ": runtime data"); continue
        text = path.read_text(encoding="utf-8")
        if SECRET.search(text):
            errors.append(str(relative) + ": possible credential")
        if re.search(r"/" + r"(?:Users|home)/[^/\s]+/", text):
            errors.append(str(relative) + ": personal absolute path")
    for error in errors:
        print(error)
    print(f"Checked {len(paths)} tracked files; {len(errors)} issue(s).")
    return bool(errors)


if __name__ == "__main__":
    sys.exit(check())
