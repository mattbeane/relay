# What Relay does and what it trusts

Relay sends an approved question and attached text to selected signed-in provider CLIs. It records replies locally. A human or leading assistant decides what to do next. Nothing is automatically sent to another person, published or applied to a work artifact.

## Context and independence

Each respondent starts fresh and receives the same evidence packet. It cannot see the other replies through Relay. The lead chooses that packet. This gives independent answers to supplied evidence, not independent investigations. No connected Gmail, Slack, Drive or chat-history access is transferred. A later source-search adapter would need its own access and evidence checks.

With [shared decisions](DECISIONS.md) enabled, a normal CLI job also includes a snapshot of derived decision context from local histories. Use `--no-decisions` when comparing a packet in isolation. A user may separately enable automatic context in ordinary sessions. Project names and notes may be sensitive. Check authorization before enabling either setting.

## Native tools and local trust

The following restrictions apply to CLI critiques. The separate `desktop` workflow prepares a bounded request for an existing native app/session. That session keeps its own tools, permissions and approvals. Relay does not enforce the desktop generation budget, sandbox the native app, transfer connector access or control the UI. The lead or user carries the pickup brief, and the recipient reports actual tool use and cost. Read docs/DESKTOP_HANDOFFS.md before using this route.

Claude runs with no tools, empty ordinary settings sources, empty MCP config, disabled skills and no session persistence. Codex ignores user config, disables available tool-related features, runs read-only, disables web search and uses an ephemeral session. Antigravity receives deny rules for the documented command, file, URL and MCP action types and disabled skill expansion. Replies with reported tool activity or permission denials are rejected.

These are CLI controls, not a hostile-code sandbox or a guarantee against future provider changes. Relay trusts the installed CLIs, the operating-system account, and any organization-enforced provider configuration. A reply rejected after unexpected tool use does not undo that tool use. Compatibility checks fail visibly when required controls are missing; they never remove a control to obtain an answer.

Desktop deliveries record expected local artifacts and their hashes. Verification catches missing, empty, replaced and symlinked files; it does not prove their service provenance, contents, safety or quality. The recipient's note is an attestation. Inspect the actual output and provider receipt before accepting it. Binary artifacts are not scanned for credentials or personal data. The output directory itself cannot be a symlink; parent system aliases are resolved and the canonical directory is fixed in the handoff.

## Records and credentials

Requests, attachment snapshots, replies, hashes and dispositions live outside the source repo. Files use OS-account permissions. They are not encrypted by Relay. Hashes catch accidental changes; anyone with write access can replace both content and hashes. Caller-supplied lead and recipient labels are not authenticated identities.

The credential filter catches common formats in inputs and replies. It cannot recognize every secret or decide whether personal/business material should be shared. Follow the user's existing authorization for each provider. Providers can retain their own sessions or telemetry; Antigravity CLI history is not disabled by this tool.

## Costs, failures and limits

The three offline demos, setup, doctor, local queues, desktop registration/pickup/file checks and manual replies make no model calls. Consultations call one or two peers. A live smoke test or live demo calls all three, unless the smoke command selects one provider. The receiving native app's work uses its own service/account quota; get a task-specific budget and report actual usage. Account quota or provider billing applies.

Every call has a runtime and output limit. The Claude CLI receives a dollar limit. Codex and Antigravity have no guaranteed spending cap in this release. Token reports are not invoices. There are no automatic retries, recursive consultations, polling daemons or automatic notifications.

Failed and timed-out providers remain visible. The lead must not turn missing evidence into agreement. A forcibly terminated parent can leave a running status; inspect the old processes before using the explicit recovery command. This release assumes one trusted operator on a local filesystem.
