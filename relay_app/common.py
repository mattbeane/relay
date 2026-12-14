"""Configuration and private local storage. No provider calls."""
from contextlib import contextmanager
from copy import deepcopy
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

PROVIDERS = ("claude", "codex", "antigravity")
DEFAULT = {
    "version": 1,
    "providers": {name: {"executable": None, "model": None} for name in PROVIDERS},
    "limits": {"timeout_seconds": 180, "input_bytes": 90000,
               "output_bytes": 2000000, "claude_budget_usd": 1.0},
}
SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|"
    r"\b(?:gh[pousr]_|github_pat_|sk-|xox[baprs]-|AIza|ya29\.|AKIA|ASIA)[\w.-]{14,}|"
    r"\bAuthorization\s*:\s*(?:Bearer|Basic)\s+\S+|"
    r"\b(?:access[_-]?token|refresh[_-]?token|client[_-]?secret|api[_-]?key|password)"
    r"\b[\"']?\s*[:=]\s*[\"']?[\w./+=-]{12,}|"
    r"\beyJ[\w-]{12,}\.[\w-]{12,}\.[\w-]{8,}", re.I)


class RelayError(Exception):
    """An actionable problem suitable for terminal output."""


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def guard(text):
    if SECRET.search(text):
        raise RelayError("Possible credential found. Remove it before using Relay.")


def redacted(text):
    return SECRET.sub("[credential removed]", str(text))


def state_home(value=None):
    root = Path(value or os.getenv("RELAY_HOME") or
                Path(os.getenv("XDG_DATA_HOME", str(Path.home() / ".local/share"))) / "relay-state")
    if not root.is_absolute():
        raise RelayError("Use an absolute path for --home or RELAY_HOME.")
    # State never belongs in a Git checkout or the installed source tree.
    resolved = root.resolve()
    source = Path(__file__).resolve().parent.parent
    if resolved == source or source in resolved.parents:
        raise RelayError("Keep Relay state outside its source directory.")
    for parent in [resolved, *resolved.parents]:
        if (parent / ".git").exists():
            raise RelayError("Keep Relay state outside Git repositories.")
    return root


def private_dir(path):
    path = Path(path)
    if path.is_symlink():
        raise RelayError("Refusing a symlink for private storage.")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.stat().st_uid != os.getuid():
        raise RelayError("Private storage must belong to the current user.")
    path.chmod(0o700)


def save(path, value):
    path = Path(path)
    if path.is_symlink():
        raise RelayError("Refusing to overwrite a symlink.")
    text = value if isinstance(value, str) else json.dumps(value, indent=2, ensure_ascii=False) + "\n"
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         delete=False) as f:
            tmp = Path(f.name)
            os.fchmod(f.fileno(), 0o600)
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if tmp and tmp.exists():
            tmp.unlink()


def read_json(path):
    try:
        if Path(path).is_symlink():
            raise RelayError("Refusing a symlink in Relay state.")
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        raise RelayError(f"Cannot read {Path(path).name}: {type(exc).__name__}") from exc


@contextmanager
def lock(path):
    import fcntl
    if Path(path).is_symlink():
        raise RelayError("Refusing a symlink lock.")
    with open(path, "a", encoding="utf-8") as f:
        os.fchmod(f.fileno(), 0o600)
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def validate(config):
    if not isinstance(config, dict) or config.get("version") != 1:
        raise RelayError("Unsupported config version. See docs/CONFIGURATION.md.")
    if (set(config) != set(DEFAULT) or not isinstance(config.get("providers"), dict)
            or set(config["providers"]) != set(PROVIDERS)):
        raise RelayError("Config must contain version, providers and limits, with all three providers.")
    for entry in config["providers"].values():
        if not isinstance(entry, dict) or set(entry) != {"executable", "model"}:
            raise RelayError("Each provider needs executable and model fields.")
        for key, value in entry.items():
            if value is not None and (not isinstance(value, str) or not value.strip() or
                                      "\n" in value or "\0" in value or len(value) > 4096):
                raise RelayError(f"Invalid provider {key}.")
            if value:
                guard(value)
    limits = config.get("limits", {})
    ranges = {"timeout_seconds": (10, 600), "input_bytes": (1, 90000),
              "output_bytes": (1024, 4000000), "claude_budget_usd": (0.01, 10)}
    if not isinstance(limits, dict) or set(limits) != set(ranges):
        raise RelayError("Invalid limits fields.")
    for key, (low, high) in ranges.items():
        value = limits[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            raise RelayError(f"{key} must be between {low} and {high}.")
        if key != "claude_budget_usd" and not isinstance(value, int):
            raise RelayError(f"{key} must be an integer.")
    return config


def config_at(root, required=True):
    p = root / "config.json"
    if not p.exists():
        if required:
            raise RelayError("Run `relay setup` first.")
        return deepcopy(DEFAULT)
    return validate(read_json(p))


def read_input(stream, limit):
    text = stream.read(limit + 1).strip()
    if not text or len(text.encode("utf-8")) > limit:
        raise RelayError(f"Supply between 1 and {limit} UTF-8 bytes on stdin.")
    guard(text)
    return text
