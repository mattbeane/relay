"""CLI discovery, version checks and no-tool provider adapters."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time

from .common import RelayError, guard, redacted

INSTALL = {
    "claude": "https://code.claude.com/docs/en/quickstart",
    "codex": "https://developers.openai.com/codex/cli/",
    "antigravity": "https://antigravity.google/docs/getting-started/",
}
LOGIN = {"claude": "claude auth login", "codex": "codex login", "antigravity": "agy login"}
CODEX_OFF = ("apps", "plugins", "browser_use", "browser_use_external", "in_app_browser",
             "hooks", "multi_agent", "multi_agent_v2", "memories", "shell_tool", "unified_exec")
REQUIRED_CODEX_OFF = {"shell_tool", "unified_exec"}


def environment():
    # Keep signed-in CLI accounts; do not pass arbitrary service credentials or
    # execution overrides from the leading assistant into its respondents.
    keys = ("HOME", "USER", "LOGNAME", "PATH", "TMPDIR", "LANG", "LC_ALL", "SHELL",
            "CODEX_HOME", "CLAUDE_CONFIG_DIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
            "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR")
    env = {k: v for k, v in os.environ.items() if k in keys}
    env.update(RELAY_CHILD="1", NO_COLOR="1")
    return env


def candidates(provider, override=None):
    if override:
        # An explicit choice must fail visibly rather than silently change CLI.
        path = str(Path(override).expanduser()) if "/" in override else shutil.which(override)
        return [path] if path else []
    name = "agy" if provider == "antigravity" else provider
    paths = [shutil.which(name)]
    paths += [str(Path.home() / ".local/bin" / name), f"/opt/homebrew/bin/{name}", f"/usr/local/bin/{name}"]
    if provider == "codex":
        for apps in [Path("/Applications"), Path.home() / "Applications"]:
            for app in ["Codex.app", "ChatGPT.app"]:
                paths += [str(apps / app / "Contents/Resources/codex"),
                          str(apps / app / "Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex")]
    return list(dict.fromkeys(p for p in paths if p and Path(p).is_file() and os.access(p, os.X_OK)))


def probe(argv):
    try:
        with tempfile.TemporaryDirectory(prefix="relay-check-") as cwd:
            r = subprocess.run(argv, cwd=cwd, env=environment(), stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=12)
        text = r.stdout + r.stderr
        return r.returncode, text[:100000]
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, type(exc).__name__


def inspect(provider, override=None):
    attempts = []
    for binary in candidates(provider, override):
        code, help_text = probe([binary, "exec", "--help"] if provider == "codex" else [binary, "--help"])
        required = {
            "claude": ("--tools", "--setting-sources", "--strict-mcp-config", "--mcp-config",
                       "--disable-slash-commands", "--no-session-persistence", "--permission-mode",
                       "--output-format", "--max-budget-usd"),
            "codex": ("--ignore-user-config", "--ephemeral", "--sandbox", "--json", "--disable"),
            "antigravity": ("--settings", "--input-format", "--output-format", "--disable-slash-commands",
                            "--print-timeout"),
        }[provider]
        missing = [flag for flag in required if flag not in help_text]
        features = []
        if not code and not missing and provider == "codex":
            fcode, data = probe([binary, "features", "list"])
            available = {line.split()[0] for line in data.splitlines() if line.split()}
            features = [f for f in CODEX_OFF if f in available]
            if fcode or not REQUIRED_CODEX_OFF <= set(features):
                missing.append("compatible Codex tool-disable features")
        if code or missing:
            attempts.append({"path": binary, "problem": "missing: " + ", ".join(missing) if not code else
                             "CLI could not start; repair or reinstall it"})
            continue
        vcode, version = probe([binary, "--version"])
        return {"provider": provider, "status": "ready", "executable": binary,
                "version": redacted(version.strip().splitlines()[0])[:200] if not vcode and version.strip() else "unknown",
                "features": features, "skipped": attempts, "login": LOGIN[provider], "install_url": INSTALL[provider]}
    return {"provider": provider, "status": "missing_or_incompatible", "executable": None,
            "skipped": attempts, "login": LOGIN[provider], "install_url": INSTALL[provider]}


def command(provider, info, settings, limits, prompt):
    binary = info["executable"]
    if provider == "claude":
        argv = [binary, "-p", "--tools", "", "--setting-sources", "", "--strict-mcp-config",
                "--mcp-config", '{"mcpServers":{}}', "--disable-slash-commands", "--no-session-persistence",
                "--permission-mode", "dontAsk", "--output-format", "json", "--max-budget-usd",
                str(limits["claude_budget_usd"])]
        body = prompt
    elif provider == "codex":
        argv = [binary, "exec", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check",
                "--sandbox", "read-only", "-c", 'approval_policy="never"', "-c", 'web_search="disabled"']
        for flag in info["features"]:
            argv += ["--disable", flag]
        argv += ["--json"]
        body = prompt
    else:
        deny = [a + "(*)" for a in ("command", "unsandboxed", "read_file", "write_file", "mcp",
                                    "read_url", "execute_url", "download_url")]
        argv = [binary, "--disable-slash-commands", "--print-timeout", str(limits["timeout_seconds"] - 2) + "s",
                "--settings", json.dumps({"permissions": {"deny": deny}}),
                "--input-format", "stream-json", "--output-format", "stream-json", "-p", ""]
        body = json.dumps({"event": "user", "message": {"content": prompt}}) + "\n"
    if settings["model"]:
        argv += ["--model", settings["model"]]
    if provider == "codex":
        argv += ["-"]
    return argv, body


def decode(provider, output):
    try:
        if provider == "claude":
            r = json.loads(output)
            if r.get("is_error") or r.get("subtype") != "success" or r.get("permission_denials"):
                raise RelayError("Claude did not complete without permission denials.")
            answer = r.get("result", "")
            stats = {"usage": r.get("usage"), "cost_usd": r.get("total_cost_usd"),
                     "reported_models": list(r.get("modelUsage", {}))}
        else:
            events = [json.loads(line) for line in output.splitlines() if line.strip()]
            if provider == "codex":
                if any(e.get("type") in ("error", "turn.failed") for e in events):
                    raise RelayError("Codex reported a failed turn.")
                complete = [e for e in events if e.get("type") == "turn.completed"]
                items = [e["item"] for e in events if e.get("type") in ("item.completed", "item.started")]
                if any(i.get("type") not in ("agent_message", "reasoning", "todo_list") for i in items):
                    raise RelayError("Codex attempted an unexpected tool operation.")
                answers = [e["item"]["text"] for e in events if e.get("type") == "item.completed"
                           and e["item"].get("type") == "agent_message"]
                if len(complete) != 1 or not answers:
                    raise RelayError("Codex did not produce one completed turn.")
                answer, stats = answers[-1], {"usage": complete[0].get("usage")}
            else:
                results = [e["result"] for e in events if e.get("event") == "result"]
                if len(results) != 1:
                    raise RelayError("Antigravity did not produce one completed turn.")
                r = results[0]
                if r.get("status") != "SUCCESS" or r.get("denied_actions"):
                    raise RelayError("Antigravity did not complete without permission denials.")
                for e in events:
                    if e.get("event") in ("tool_call", "tool_use"):
                        raise RelayError("Antigravity attempted a tool operation.")
                    step = e.get("step_update", {})
                    if step.get("step_type") and step["step_type"] not in ("user_input", "agent_response", "thinking"):
                        raise RelayError("Antigravity reported an unexpected step type.")
                answer, stats = r.get("response", ""), {"usage": r.get("usage")}
        if not isinstance(answer, str) or not answer.strip():
            raise RelayError("Provider returned an empty reply.")
        guard(answer)
        return answer.strip() + "\n", stats
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise RelayError("Provider returned an unsupported response format. Check CLI compatibility.") from exc


def stop_process(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait()


def invoke(provider, info, settings, limits, prompt, cancelled=None):
    argv, body = command(provider, info, settings, limits, prompt)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="relay-call-") as cwd:
        # Files bound memory use and are removed with the temporary workspace.
        with tempfile.TemporaryFile() as inp, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            inp.write(body.encode()); inp.seek(0)
            proc = subprocess.Popen(argv, stdin=inp, stdout=out, stderr=err, cwd=cwd,
                                    env=environment(), start_new_session=True)
            try:
                while proc.poll() is None:
                    if cancelled is not None and cancelled.is_set():
                        raise RelayError("Cancelled by the leading operator.")
                    if time.monotonic() - started > limits["timeout_seconds"]:
                        raise RelayError("timeout: provider exceeded the configured time limit")
                    if os.fstat(out.fileno()).st_size + os.fstat(err.fileno()).st_size > limits["output_bytes"]:
                        raise RelayError("Provider exceeded the output limit.")
                    time.sleep(0.05)
                if os.fstat(out.fileno()).st_size + os.fstat(err.fileno()).st_size > limits["output_bytes"]:
                    raise RelayError("Provider exceeded the output limit.")
                out.seek(0); err.seek(0)
                stdout, stderr = out.read().decode("utf-8", "replace"), err.read().decode("utf-8", "replace")
                if proc.returncode:
                    raise RelayError(f"Provider exited {proc.returncode}: {redacted(stderr)[-500:] or 'check login, model and quota'}")
                answer, stats = decode(provider, stdout)
                return answer, {**stats, "seconds": round(time.monotonic() - started, 2),
                                "cli_version": info["version"], "requested_model": settings["model"] or "provider default"}
            finally:
                if proc.poll() is None:
                    stop_process(proc)
