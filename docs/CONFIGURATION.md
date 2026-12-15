# Configuration

`relay setup` creates a private JSON config and preserves it on repeat runs. `relay config` prints it. Defaults use the provider's model choice, a 180-second timeout, a 90,000-byte input limit, a 2,000,000-byte output limit, and a USD 1 Claude call ceiling. The other providers have no guaranteed dollar ceiling.

## Models and executables

```sh
relay config claude model auto
relay config codex executable /absolute/path/to/codex
relay config antigravity model auto
relay doctor
```

Use `auto` to return to discovery/default selection. Explicit paths can include spaces. They are passed as process arguments, not shell commands. Shell fragments and extra CLI flags do not belong in these fields. A model slug is also one argument. Account-specific model choices must be verified with a live call.

The config has `version`, `providers` and `limits` objects. Each provider has `executable` and `model`, each a string or null. You may edit numeric limits in the config with your agent. Accepted ranges are 10–600 seconds, 1–90,000 input bytes, 1,024–4,000,000 output bytes, and USD 0.01–10 for Claude. Integer fields require integers.

## Storage and installation paths

`RELAY_HOME` selects the private state directory; `relay --home /absolute/private/path COMMAND` overrides it for that call. The default is `$XDG_DATA_HOME/relay-state`, or `~/.local/share/relay-state`. State cannot live inside a Git repository or Relay's source tree. Use the same home in all three apps.

`python3 install.py --prefix /absolute/prefix` installs the launcher at `PREFIX/bin/relay` and app at `PREFIX/share/relay`. Skills include that absolute launcher path. `--no-skills` installs only the command. A dry run checks conflicts without writing.

The default skill paths are `~/.claude/skills/relay/SKILL.md`, `~/.agents/skills/relay/SKILL.md` and `~/.gemini/config/skills/relay/SKILL.md`. If you use a nonstandard Claude configuration directory or another skill-discovery override, install the command with `--no-skills`, copy the bundled skill into the provider's actual skill directory, and append the absolute launcher path. Check discovery in a fresh chat. Custom copies are not managed by the uninstaller.

Relay passes through provider-home settings (`CODEX_HOME`, `CLAUDE_CONFIG_DIR`, and XDG paths), normal shell/locale settings and proxy/certificate settings. It does not pass API keys or arbitrary environment variables. This release targets signed-in personal CLI accounts. Enterprise and API-key authentication schemes may need a separate reviewed adapter.

## Updates and removal

Run the new checkout's installer using the same prefix. It updates only files identified by the existing install receipt. Resolve user edits explicitly rather than overwriting them.

```sh
python3 install.py --uninstall --dry-run
python3 install.py --uninstall
```

If you installed [decision hooks](DECISIONS.md), run `relay decisions remove-hooks` before uninstalling or moving Relay.

Use the original `--prefix` if customized. Removal preserves job data, config and provider accounts. Modified managed files cause a visible conflict. The receipt lives inside the installed app, so retain the checkout or run its installed `install.py` to remove it later.
