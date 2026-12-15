# Testing and release

The suite uses fake provider executables that implement the actual process protocols. It tests clean-home installation, all three lead positions, response parsing, missing prerequisites, partial failures, timeouts, output limits, credential rejection, tamper detection, concurrent replies, installation conflicts and removal. It never makes model calls.

Desktop tests cover the full create/deliver/verify/finish lifecycle, wrong recipients, missing and empty artifacts, unsafe paths, symlinks, changed files, premature closure, generic replies that lack a delivery, explicit native-tool failures and route changes. `relay desktop demo` runs an additional labeled offline audio fixture.

```sh
python3 -m unittest discover -s tests -v
python3 tools/check_release.py
```

The clean-home onboarding test follows the documented installation, setup, doctor, offline demo, live smoke and live demo commands. Its provider responses are fixtures. This proves the integration workflow against known protocol examples; it does not prove that another person's provider accounts work.

The decision tests use temporary homes with fictional Claude, Codex and Antigravity histories. They exercise retrieval, opt-in packet inclusion, state changes, private exclusions, managed integration removal and installed commands with spaces in the path. Test the archive with `python3 relay.py decisions demo` as well as the consultation and desktop demos.

## Live verification

Use a dedicated `RELAY_HOME` outside the checkout. Run setup and doctor, then explicitly authorized `smoke --live` and `demo --live` calls. Record CLI versions, configured/default model choices and each result status. Do not publish account identifiers, private paths, token-bearing output or raw work records. A failed provider is a partial test, not success.

Each member should perform the same live verification after signing in. A future CLI or account policy can change behavior even when the version check passes. Confirm skill discovery in each app separately.

For the desktop workflow, follow docs/DESKTOP_HANDOFFS.md using one authorized native-tool task. Keep the native tool's completion note and cost report, verify the returned artifacts, inspect their content, and only then close the job. Record whether the lead used UI automation or the user pasted the brief. Do not treat an offline tone or a registry entry as a native connector test.

## Build a distribution

Inspect the staged diff, run the offline suite and release checker, and make a local commit. Then export only tracked content:

```sh
git archive --format=zip --prefix=relay/ -o ../relay-source.zip HEAD
```

Unpack the archive into a temporary directory outside the working checkout, run its tests and offline demo, and test its installer against a separate temporary home. A release archive must contain no job directory, local config, source excerpts, account material or installation receipt. Local Git commits and archives do not authorize publishing or pushing.

Offline CI is configured for macOS and Linux on Python 3.10 and 3.13. The workflow has no provider credentials and makes no model calls. A local workflow file does not mean those hosted jobs have run.
