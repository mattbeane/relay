# Troubleshooting without the maintainer

Start with `relay doctor`. It reports configuration, compatible executables and skipped candidates without making model calls. Then inspect the failed job with `relay show ID`. Output is JSON. Exit code 0 means the command succeeded, 1 means an error or a partial live job, and 2 means setup/doctor found missing prerequisites.

| Symptom | What to do |
|---|---|
| CLI missing | Follow its official install URL in doctor, then run setup again. |
| PATH command fails but desktop works | Read `skipped`. Let discovery find the bundled CLI, or set its full executable path. |
| Configured CLI moved | Set `relay config PROVIDER executable auto`, then run setup. |
| Required flag missing | Update the provider CLI from its official guide. Do not remove Relay's restrictions. |
| Login expired or not authorized | Sign in with the exact detected executable. The desktop and CLI may use different sessions. |
| Model unavailable | Select one available to the signed-in account; `relay config PROVIDER model auto` returns to its default. |
| Rate or quota limit | Keep the partial job. Wait or choose an available model; a retry is a new authorized call. |
| Existing relay command or skill | Preserve it. Choose another prefix and/or `--no-skills`; explicitly resolve the skill-name conflict with the user. |
| Skill installed but invisible | Start a fresh chat, inspect the provider's skill settings, or read the installed SKILL.md by its exact path. |
| Corporate network errors | Check inherited proxy and certificate settings. Do not disable TLS verification. |
| `Possible credential found` | Remove the credential from the selected input. The filter has no bypass flag. |
| Input too large | Choose shorter relevant excerpts or split the question. The total byte limit includes attachments. |

## Interrupted jobs

Normal timeouts kill the provider process group and mark the reply as timed out. A kill or crash of the Relay parent can leave a job marked running. Inspect the old Relay and child processes; stop them before recovery. Do not start another paid call merely because the terminal lost its output.

After confirming the old processes have stopped, put the recovery reason in a local file:

```sh
relay abandon ID --process-stopped < reason.txt
relay show ID
```

This marks unfinished responses as failed and makes no model calls. You can then file a manual desktop reply with `relay reply ID --as PROVIDER < reply.txt`, or close the partial job with `relay finish ID < decision.txt`.

## Ask for useful help

Record Relay version, OS, Python version, provider CLI version, exit code and the short error. Review any diagnostic text before sharing it. Job files contain your questions and source material; do not attach the whole state directory. The fictional demo is a reproducible example that avoids exposing your work.
