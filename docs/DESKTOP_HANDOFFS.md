# Use a tool where it already works

Suppose you are working in Codex and ElevenLabs is connected in Claude Desktop. Keep the audio setup there. Relay can prepare a bounded task for that native session, record its returned files, check that the files are unchanged, and bring the result back into your current work.

This is a separate route from CLI consultation. A fresh CLI respondent does not inherit a desktop connector. Relay records the handoff; it does not secretly control the UI, transfer logins, install plugins or grant tool permissions. Your current agent can carry the brief through already-authorized computer-use tools. Otherwise you paste the brief into the named native session. Both routes use the same file-return checks.

## 1. Find the working native session

Ask the receiving assistant, in its actual desktop session, to list/check its available tools. Confirm the named connector is present there. Being signed in to a CLI or seeing a tool in another chat is insufficient. Some apps expose connectors only in particular modes or sessions.

Record the route after inspecting it. This example assumes ElevenLabs already works in a Claude Desktop session that can read the shared local folder:

```sh
relay desktop register elevenlabs --provider claude --app "Claude Desktop Code session" --tool "ElevenLabs" --notes "Use the native session where ElevenLabs is connected."
relay desktop list
```

An alias is a description, not an authentication token or proof of access. Do not put credentials, signed download links or private conversations in the registry. `--replace` explicitly changes a route and resets its verification record. Routes remain private local state, outside the source repository.

## 2. Make one bounded request

The request should name the desired output, allowed native tool, output folder, generation budget, and prohibited side effects. Reuse an already-authorized real task as the verification task. If no real task is authorized, propose one tiny native-tool probe and obtain its generation budget once. Do not add paid tests to an existing request without authorization.

For an authorized short audio probe, put this in `audio-request.txt`:

> Use the existing ElevenLabs connector to speak exactly: "Relay brought the sound from the other studio." Save intro.mp3. Use an existing library voice and at most 100 reported generation credits. Check the estimate first; stop if the tool cannot confirm that bound. Do not clone voices, change access or billing, publish, or contact anyone. Also write receipt.json with the native tool name, model, voice, reported credits, duration and verification performed. Exclude credentials and signed URLs. Finish both files before delivery.

Create the job with a fresh output folder:

```sh
relay desktop handoff elevenlabs --lead codex --output-dir "$HOME/relay-audio-check" --expect intro.mp3 --expect receipt.json < audio-request.txt
```

The result gives a job ID and `pickup_file`. No provider calls have happened yet. Existing expected files are refused, so a stale artifact cannot masquerade as a new generation. Use a new folder for another attempt.

## 3. Carry the brief to the right app

Read the generated `pickup.md`. It contains the source material, exact output paths and a return command with the correct Relay executable and state directory. Give the whole brief to the named native session. The agent may use its authorized computer-use tool to do this. Otherwise the user pastes it. Never replace an unsent draft in another conversation.

To regenerate the brief, replace JOB_ID below with the actual ID:

```sh
relay desktop pickup JOB_ID
```

The receiving assistant checks its real tool inventory again, performs only the authorized request, and follows its own app's approval requirements. If the connector is absent, stop. Do not fall back to a headless CLI, loosen its tool restrictions, borrow credentials, or silently install an alternative. Record the exact blocker:

```sh
relay desktop fail JOB_ID --as claude < blocker.txt
```

There is no background pickup or notification daemon. A queued job waits until someone carries the brief. If computer use is unavailable, identify the one paste required instead of reporting the setup complete.

## 4. Return finished artifacts

The receiving assistant finishes every file, including its tool receipt, then pipes its completion note into the `desktop deliver` command printed in `pickup.md`. It must not edit files after delivery. Relay requires every expected file, rejects empty files and symlinks, and records SHA-256 hashes and byte counts. Individual returned files are limited to 512 MiB, with at most 100 per job.

If the native app cannot access the filesystem or execute a shell, it can return downloads and a completion note in its UI. The leading assistant downloads only the authorized outputs into the declared folder and runs the printed delivery command with the receiving app's actual note. Record that the lead transported the files. Do not claim the app itself ran a local command.

The delivery record is a local attestation, not cryptographic proof of which service ran. Binary media is not scanned for private data. Inspect the output and the provider receipt before sharing anything.

## 5. Verify and accept

```sh
relay show JOB_ID
relay desktop verify JOB_ID
```

`verify` checks that all delivered bytes still match their receipt. It updates the route's `last_file_verification`; it does not listen to audio, judge quality or prove future connector access. Separately inspect the actual result: play the audio, check duration/format, and compare spoken words with the request. Automatic transcription is useful but is not a human listening review. Inspect reported generation cost too.

Only after those checks, write the acceptance or remaining limitations into `decision.txt` and close the job:

```sh
relay finish JOB_ID < decision.txt
```

Relay refuses to close queued/running jobs, desktop replies without a delivery, unchecked deliveries, or files changed after delivery. A failed native handoff can be closed with its blocker recorded. To cancel a queued job, use the explicit `abandon --process-stopped` workflow after ensuring no recipient is still working.

## 6. What counts as working

The handoff works when the actual receiving native app has used the intended tool, returned the expected files and its completion note, and the lead has verified and inspected those files. A registration, a CLI smoke test or an offline fixture does not establish this.

Show the user the route, job ID, artifact path, native-tool receipt, verification and any manual step. Then let the user start the next task from whichever assistant they choose. Re-check native availability when the app, account, connector or session changes. This release does not automatically discover a universal best model or migrate connectors.

## Free rehearsal

```sh
relay desktop demo
```

This creates a synthetic tone with Python and exercises the complete lifecycle without opening an app or making a provider call. Its receipt explicitly says it is fictional. It is useful for checking Relay's file transport before attempting the real connector probe.
