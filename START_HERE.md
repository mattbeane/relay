# Set up Relay for this user

Your job is to get Claude Code, Codex and Antigravity responding through Relay, then show the user one useful consultation. Continue through verification. A successful offline demo alone does not complete setup.

## 1. Inspect the environment

Read README.md and docs/BOUNDARIES.md. Use Python 3.10+ on macOS or Linux. Work from this repository. Do not copy another person's configuration, credentials, chat archives or job records into it.

```sh
python3 relay.py doctor
python3 install.py --dry-run
```

Doctor makes no model calls. Exit code 2 means setup is incomplete. Inspect every provider's result, including skipped binaries. A command found on PATH can still be broken. Relay also checks common user installations and Codex's macOS app bundles.

## 2. Install the missing CLIs and sign in

Use the official instructions in docs/PROVIDERS.md. Install only what is missing or incompatible. An explicit configured executable that fails must be repaired or replaced explicitly; Relay will not silently substitute a different provider.

For a normal personal-account setup, the provider login commands are `claude auth login`, `codex login` and `agy login`. Use the actual executable paths returned by doctor when PATH is missing or broken. The user completes sign-in in the provider's terminal/browser flow. Never ask them to paste credentials into chat or store credentials in Relay's config. A desktop login may not authenticate its CLI.

An organization's policy or unavailable provider account is a real blocker. State the exact missing access and leave working providers configured. Do not report three-agent success, buy a plan, change billing, bypass managed policy, or silently replace Antigravity with Gemini CLI. The latter is a different program and protocol.

## 3. Install Relay and the shared skill

```sh
python3 install.py
"$HOME/.local/bin/relay" setup
"$HOME/.local/bin/relay" demo
"$HOME/.local/bin/relay" doctor
```

Use the absolute launcher path printed by the installer. It is recorded in the installed skill, so PATH editing is unnecessary. If a target belongs to another installation, preserve it and follow docs/TROUBLESHOOTING.md. Do not overwrite it to make the check green.

The installer places the same skill in Claude's `.claude/skills`, Codex's `.agents/skills`, and Antigravity's `.gemini/config/skills`. Existing global instructions and settings are not edited. Use each provider's configured home if it differs from the default: see docs/CONFIGURATION.md before proceeding.

`setup` preserves model choices and existing configuration. By default, each provider selects its default model. If an account cannot use that model, list/select an available model using the provider's current tools and set it with `relay config PROVIDER model MODEL`. Do not copy a maintainer's model slug merely because it worked on their account.

## 4. Verify all three accounts and a real exchange

Explain that live tests use provider quota or billing. If the user's setup request already authorized the live tests, proceed without asking again. Otherwise get that authorization once. Run each test once, inspect the result, and diagnose a failure before any paid retry.

```sh
"$HOME/.local/bin/relay" smoke --live
"$HOME/.local/bin/relay" demo --live
```

Each command makes three provider calls. Check `responses` for an `answered` entry for every provider and read the actual answers. Exit code 1 means at least one failed. Keep successful replies and the exact failure; do not call a partial result complete. `--provider` on the smoke command can test only the repaired provider, after authorization for that retry.

Then open a fresh chat in each assistant, or reload its skills where supported. Ask it to locate the installed Relay skill and run `relay doctor`. Skill files on disk do not prove discovery by the app. If the skill is not discovered, give that chat the exact SKILL.md path printed by the installer and inspect the provider's skill configuration. These discovery checks need no additional model dispatch through Relay.

## 5. Finish with a usable handoff

Tell the user the installation path, the three live test outcomes, any remaining blocker, and the next prompt they can use:

> Use Relay. Have the other two challenge this proposal. Return the strongest objection and your recommendation.

Show them the fictional live replies and explain one concrete difference. Keep evidence-backed differences separate from your interpretation. When the user supplies a real task, include the relevant approved source material, run one consultation, and record the disposition. Do not claim the demo establishes improved decisions or independent research.

Setup is complete when all three live responses pass and the user has a verified path to invoke the skill in each app. If sign-in or app interaction is pending, identify that precise step and preserve progress for the next session.
