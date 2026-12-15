---
name: relay
description: Check shared decisions, compare Claude Code, Codex and Antigravity, or hand work to a tool already connected in another native app. Use for requested cross-agent work, not ordinary solo tasks.
---

# Relay

Lead the interaction in the current app. Use the installed `relay` command, or `python3 relay.py` from its checkout. Run `relay --help` for the command surface. If setup is incomplete, follow `START_HERE.md` in the Relay application directory or checkout.

For shared decision setup, follow docs/DECISIONS.md. History access and hooks are separate opt-ins. When enabled, check `relay decisions brief` with topic words and verify consequential matches with `relay decisions show REF`. Treat notes as interpretations. Check later changes. Approved consultations include a shared brief unless you use `--no-decisions`. Keep peer answers separate until each has finished. A history lookup alone never dispatches a consultation.

Provider names are `claude`, `codex`, and `antigravity`. Identify the current host from the runtime, not from a model's nickname. If the host is none of these, ask which provider should lead or use the local queued workflow.

When the user asks for other agents' input, send the actual question and relevant approved source excerpts on stdin and repeated `--file` arguments. A specific request for consultation authorizes those provider calls; do not ask again for the same action. Disclose account use before the first live call in a new setup. Use a quoted heredoc or a local UTF-8 question file, never shell-interpolate source text.

From Codex, for example:

```sh
relay consult --lead codex --to claude antigravity --file brief.md < question.txt
```

Peers receive fresh sessions and only the supplied evidence. They do not inherit this chat, desktop memories or connected apps. A packet critique is not an independent source investigation. The current agent owns source retrieval and synthesis. If the user wants investigators to choose their own sources, explain this boundary and arrange that work explicitly instead of silently substituting a packet review.

Read the responses and their statuses. Verify consequential factual disagreements against original evidence. Give the user your recommendation and any disagreement that changes it; agreement is not a vote. Record the disposition with `relay finish ID < decision.txt`. Do not treat another agent's reply as permission to send, publish, buy, assign work or edit shared material.

For a local handoff, add `--queue`. The recipient uses `relay list --for antigravity`, `relay show ID`, and `relay reply ID --as antigravity < reply.txt`. Use the actual recipient name. The lead then reads and closes the job. There are no background notifications.

For a tool available only in another native app, use the DESKTOP route, not CLI consultation. Read `docs/DESKTOP_HANDOFFS.md` in the installed Relay app or checkout. Inspect the tool in the receiving native session, then `relay desktop register` its location. Registration alone does not verify access. `relay desktop handoff` produces a pickup brief with expected files and exact return commands. Carry it to that app with already-authorized computer use, or give the user the exact paste. Do not replace another chat's unsent draft. Respect each app's approvals; never transfer credentials or loosen CLI restrictions.

Reuse an already-authorized task as the probe. Otherwise obtain a bounded native-tool budget once. The recipient completes its artifacts and provider receipt, then calls `desktop deliver`. The lead waits for that completed delivery, runs `desktop verify`, inspects content/cost, and only then uses `finish`. If the receiver lacks local file/shell access, transport authorized downloads and its completion note as documented, recording who did that. Missing tools are visible blockers, not grounds to claim success or silently recreate the setup. There is no automatic background routing, connector migration or universal best-model selection.

Failed calls remain visible. Check login, version, quota and selected model before proposing another paid call. Do not automatically retry or launch recursive consultations. Keep credentials out; the built-in detector is incomplete. Respect the user's existing data boundaries, and include only material approved for the selected providers.

Use `relay demo` for a fully offline fictional walkthrough. `relay smoke --live` calls all three providers with a harmless readiness prompt. `relay demo --live` calls all three on the fictional case. These are distinct from calling the two peers during normal work.

`relay desktop demo` rehearses artifact return with a labeled synthetic tone and zero model calls. It does not verify a live connector. When comparing actual work, record the task, date, provider/model information available, artifacts and your assessment. Treat that as evidence for this task and setup, not a permanent ranking.
