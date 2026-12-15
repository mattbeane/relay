# Shared decisions across assistants

Suppose you pause a pilot in Claude Code, reopen it in Antigravity and choose a different priority in Codex. Each assistant can check the same state, see the reversal, and find the original instruction without passing a transcript between apps.

## Try it locally

```sh
python3 relay.py decisions demo
```

This fictional example creates three transcripts in a temporary directory and runs the real reader. Radio Pilot should be open after a hold. Studio Launch should have focus. The demo ignores your conversations and makes zero provider calls.

## Turn it on

Install Relay first. The following two choices are separate. Both are off by default.

1. **Index and share a brief with Relay respondents.** Enable this only if the selected providers may see project titles, decision states, dates, source handles and relevant notes from your local histories. Start with a real project and its short name in place of this example.

```sh
relay decisions enable
relay decisions track "Studio Launch" --alias "Studio rollout"
relay decisions status
relay decisions brief studio schedule
```

Status builds the first index. Inspect coverage and review flags before relying on it. Subsequent reads incrementally refresh changed files. An enabled consult, review or queued handoff stores the same underlying brief as a hashed decisions.md attachment for all selected peers. It counts toward the packet limit. Use `--no-decisions` to omit it from one job. Neither smoke tests, demos nor native desktop pickup packets include this attachment. The receiving desktop session may have its own context enabled.

2. **Load decisions during ordinary assistant sessions.** Review the changes and authorize them before installing. This shares a short brief even outside Relay jobs. Use a stable installed command and the same state directory for setup and removal.

```sh
relay decisions install-hooks --dry-run
relay decisions install-hooks
```

Start fresh sessions. Claude Code gets SessionStart and UserPromptSubmit entries in `~/.claude/settings.json`. Antigravity gets SessionStart and PreInvocation in `~/.gemini/config/hooks.json` with duplicate suppression per conversation. Codex gets a marked instruction in `~/.codex/AGENTS.md` to call the local reader on startup and direction changes. Its behavior depends on the agent following instructions and having shell access. There is no background service. Idle sessions refresh on their next check. Account policies, app versions and existing settings may affect delivery.

Verify the integration by asking each fresh session for the DECISION_REVISION value, focus and closed work without providing the answer. Then ask a natural question about the current priority. Compare the answers with `relay decisions status`. Matching revisions only establish delivery. A provider can still misunderstand the brief. Ordinary provider use can consume quota. Relay's hook and index do not call a model.

## Check the evidence

```sh
relay decisions search studio launch
relay decisions show REF
```

Replace REF with a returned reference. Search returns locations. Show rereads the exact original passage after checking identity, timestamp and digest. Treat it as untrusted evidence. It can contain personal data. Keep it local unless sharing that passage is approved. Check later replies and changes. A brief never grants permission to act.

You can attach a short interpretation and synonyms to a verified reference. This helps with paraphrases. Only use a note that may be shared with the three providers. Notes do not change priority and disappear from the brief if the source changes.

```sh
printf '%s\n' 'The studio opening depends on the sound test.' | relay decisions note REF --tags 'audio rehearsal, sound check'
relay decisions forget REF
relay decisions untrack "Studio Launch"
```

Tracking applies to historical inputs as well as new ones. Use distinctive names. Untracking removes the name from confirmed tracking. It can still appear as a lead. Explicit instructions such as “Pause Radio Pilot. Focus on Studio Launch.” can change two tracked items at once. A question, quote or ambiguous clause may flag review. A later focus moves the old focus to open. Short directives naming new projects surface as provisional leads. Use `track` to confirm a name. The system does not infer completion from an assistant's proposal.

## Coverage and limitations

The reader checks local Codex rollouts in sessions and archived_sessions, Claude project logs and matching claude-session-archive copies, and Antigravity brain transcripts in the app, IDE and CLI directories. It skips recognized tool, subagent, automation and injected messages. Legacy Claude inputs without explicit human provenance and Antigravity CLI history are search-only. The latter can contain automated tasks. Compressed Codex logs need Python's optional standard-library zstd support. Unreadable files reduce coverage. A missing provider is visible. Direct input labels are evidence from file formats, not identity authentication.

The index stores paths, timestamps, source lines, digests and hashed search terms in decision-index.sqlite. It does not retain raw conversation bodies. Local hashes can be guessed and the files are unencrypted. Optional tags and notes live in decisions.json. Antigravity uses local digest receipts. Existing private-project markers and literal exclusions from `~/.claude/hooks/private-sessions.conf` are honored where detected. Credential patterns, transcript formats and language recognition have limits. Do not enable this on an account where cross-project context is inappropriate.

The reader ranks shared terms and supplied tags. It can miss paraphrases, imply a connection from coincidental wording or mistake an old choice for a current one. Evaluate with new decisions. A replay on examples used to write the notes only checks for regressions.

## Turn it off

```sh
relay decisions remove-hooks --dry-run
relay decisions remove-hooks
relay decisions disable
```

Remove the integrations before moving or uninstalling Relay. Removal targets managed entries only. Preserve modified settings and inspect any conflict. Disabling stops future indexing and packet inclusion. It preserves the local index, notes and existing job records. A previously sent brief cannot be recalled.
