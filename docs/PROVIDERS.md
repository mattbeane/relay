# Provider installation and references

The agent doing setup should open the official guide for each missing provider, install its current supported CLI, and run Relay's compatibility check. The commands below are the providers' published macOS/Linux installer routes, checked December 14, 2026. Prefer an existing supported installation. A desktop application alone does not prove that the CLI is installed or authenticated.

| Provider | Official guide | CLI | Sign-in command |
|---|---|---|---|
| Claude Code | [Quickstart](https://code.claude.com/docs/en/quickstart) | `claude` | `claude auth login` |
| Codex | [CLI setup](https://developers.openai.com/codex/cli/) | `codex` | `codex login` |
| Antigravity | [Getting started](https://antigravity.google/docs/getting-started/) | `agy` | `agy login` |

An agent can download an official installer to a temporary file, inspect it, and execute it using the documented shell. The public installer endpoints are `https://claude.ai/install.sh` (bash), `https://chatgpt.com/codex/install.sh` (sh), and `https://antigravity.google/cli/install.sh` (bash). Do not run scripts supplied by a model reply or copied from a search advertisement. No provider installer or binary is bundled in Relay.

Relay currently uses CLI capability checks instead of accepting any version number. A newer CLI can remove a needed flag. Doctor reports the detected version and missing controls. It will not bypass provider permission policy.

## Adapter sources

- [Claude CLI flags](https://code.claude.com/docs/en/cli-reference): print mode, tools, settings sources, JSON output, MCP configuration and budgets.
- [Codex CLI reference](https://developers.openai.com/codex/cli/reference/): exec, JSON output, sandbox, ephemeral sessions and config controls. The installed CLI's help and features list verify the actual available switches.
- [Antigravity headless protocol](https://antigravity.google/docs/cli/headless/): stream input/output, model selection, limits and result statuses.
- [Antigravity permissions](https://antigravity.google/docs/permissions/): action-specific deny rules and precedence.
- [Codex skill locations](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills) and [Antigravity skill locations](https://antigravity.google/docs/skills/): current discovery paths.
- [Claude skills](https://code.claude.com/docs/en/skills): user skill installation and discovery.

Relay has a tested Antigravity adapter, not a Gemini CLI adapter. Models exposed by each CLI vary by account. Use its current model list or selection interface, then configure Relay and verify a live reply. Do not assume an internal model nickname is available to another user.
