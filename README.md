# Relay

Ask the assistant you are using to get critiques from the other two.

Relay connects Claude Code, Codex and Antigravity through their local CLIs. Your current assistant sends a question and selected source material, reads the replies, and returns a recommendation with the consequential disagreements. Each job keeps its question, evidence snapshots, replies and disposition on your computer.

## Hand this repo to your agent

Open this folder in any of the three assistants and paste:

> Set up Relay from this repository. Read START_HERE.md and follow it through verification. Install the shared skill for all three assistants. Run the offline demo, the three-provider live smoke test, and the fictional live demo using my signed-in accounts. Help me complete any provider sign-in. Preserve my existing files and settings. Stop when all three respond and show me how to use Relay on my next real task.

That instruction authorizes six small provider calls. They use your account quota or billing. You need access to each provider, and you complete their sign-in yourself. Your agent handles installation, configuration and verification.

**Start with Python 3.10+ on macOS.** The same code targets Linux, with offline CI configured for both systems. Windows users need a Linux environment; native Windows is outside this release's support. Relay has no Python package dependencies.

## See the workflow without an account

From the checkout:

```sh
python3 relay.py demo
```

The community-radio case is fictional. Its offline replies are scripted and labeled as such. It creates a complete local job and disposition, with zero provider calls. The JSON result shows the evidence, each reply and the decision.

## Install manually

```sh
python3 install.py --dry-run
python3 install.py
"$HOME/.local/bin/relay" setup
"$HOME/.local/bin/relay" doctor
"$HOME/.local/bin/relay" smoke --live
"$HOME/.local/bin/relay" demo --live
```

If a CLI is missing or incompatible, setup prints its official installation guide and login command. [START_HERE.md](START_HERE.md) gives the complete agent workflow. An offline doctor result verifies CLI compatibility, not account access. The smoke test verifies an actual reply from each account. The live demo asks all three to challenge the same fictional proposal.

The installer copies the app into `~/.local/share/relay`, installs its command at `~/.local/bin/relay`, and installs the skill in each provider's user skill directory. It refuses to replace unrelated or modified files. If another program already owns `relay`, choose a different installation prefix and use the absolute command path. See [configuration](docs/CONFIGURATION.md).

## Use it in ordinary work

In any of the three assistants:

> Use Relay. Have the other two challenge this proposal. Show them the relevant original material. Bring back the objection that changes your recommendation.

The installed skill explains the mechanics. From Codex, the equivalent command is:

```sh
relay consult --lead codex --to claude antigravity --file brief.md < question.txt
```

Use `review` for a critique or `handoff --queue` for a local handoff without model calls. Ask the receiving assistant to pick up its queued handoff. Run `relay --help` for all commands. Commands return JSON so agents can inspect results without guessing from prose. After a consultation, the lead records what changed with `relay finish ID < decision.txt`.

## What this release delivers

- **Consultation:** one or two fresh model respondents, with the same supplied evidence and no access to one another's answers.
- **Handoffs:** local requests, manual desktop replies and recorded dispositions.
- **Onboarding:** CLI discovery, compatibility checks, configurable models, installation and removal of the shared skill.
- **Verification:** an offline demo, opt-in live tests, visible failures and private job records.

Fresh CLI respondents do not inherit your desktop conversation, memory or connectors. This is a packet critique, not independent source research. Your leading assistant retrieves the material and synthesizes the replies. Flight Recorder, automatic cross-thread memory, cloud connectors, background scheduling and public sharing are not included.

## Data and cost

Runtime data belongs outside the source checkout. It defaults to `~/.local/share/relay-state` and can be changed with `RELAY_HOME` or `--home`. Relay sends the selected question and attachments to the selected providers. Local files are private to your OS account, not encrypted by Relay. Providers apply their own storage and billing policies. Antigravity may keep its own CLI history.

Calls have input, output and runtime limits. Claude also gets a per-call dollar ceiling. Codex and Antigravity have no guaranteed dollar ceiling here. No calls retry automatically. Common credential patterns are rejected, but this is not a complete secret or personal-data detector. See [boundaries](docs/BOUNDARIES.md).

## Development and distribution

```sh
python3 -m unittest discover -s tests -v
python3 tools/check_release.py
```

The release checker inspects tracked files for accidental runtime data and obvious secrets. Distribution uses a reviewed Git archive. A ZIP of a working data directory is not a release. See [testing and release](docs/TESTING.md) for the reproducible checks and [provider references](docs/PROVIDERS.md) for the official CLI documentation.

MIT licensed. This is an independent project, not a product of Anthropic, OpenAI or Google.
