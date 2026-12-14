# AI System - core rules and gates

*Working title. The system has not been named.*

**Status:** first public release. Internally checked only - nobody outside the project has verified any of it.

## What this is

The working rules and a few checking scripts from one person's long-running system for working with an AI model every day.

- **The idea:** the AI should develop the person, not do their work for them - *coach, don't vend*.
- **The setup:** the model forgets between sessions, so a folder of plain Markdown notes is the memory.
- **The method:** write the rules down, then check whether they were followed. A rule nothing checks is a wish.

Everything here was written for this release. The private system it describes - its notes, its history and anything built on it - is not included.

## Contents

| Path | What it is |
|---|---|
| `docs/01-overview.md` | The problem, the idea, the three layers |
| `docs/02-integrity-floor.md` | The rules that do not bend, and how rules get added |
| `docs/03-sessions.md` | Opening, saving as you go, closing, receipts |
| `docs/04-personas-and-agents.md` | Adopting a role vs starting a process, and why the difference matters |
| `docs/05-contamination.md` | Seven ways false statements get into notes-as-memory, and the defences |
| `docs/06-workstreams.md` | Running several workstreams without them overwriting each other |
| `docs/07-gates.md` | How the checks are designed, and the three gates included here |
| `docs/08-evidence.md` | What testing showed, and what it did not |
| `docs/09-adapting.md` | How the core is meant to be reused for another purpose |
| `gates/` | Three gates and a clock module, with their tests (Python 3.10 or later, standard library only) |

Start with `docs/01-overview.md`, then `docs/02-integrity-floor.md`.

## Running the gates

From the release root (use `python` instead of `python3` on Windows):

```
python3 -m unittest discover -s gates/tests
python3 gates/release_gate.py selftest
python3 gates/branch_probe.py --src gates --tests gates/tests
```

`gates/vault_time.py` is a clock module for scripts you write (the included gates do not need it). It uses the `VAULT_TZ` environment variable, an IANA zone name such as `Europe/London` (default UTC); for any other zone it needs a time zone database (`pip install tzdata` where the system has none).

## The short version of the evidence

One person's own testing, small samples, one model family. The rules did not measurably make the model more honest or capable; the value was structural - memory, traceability, repeatable procedures - and it decays without upkeep. There is no evidence yet that any of this helps anyone learn. Details and limits: `docs/08-evidence.md`.

## What this is not

- Not a product, a service or a validated method.
- Not a safety system. The rules are instructions to a model; the scripts check records afterwards.
- Not affiliated with or endorsed by Anthropic.

## Licence

Code and data under `gates/` (`.py`, `.json`): Apache License 2.0 (`LICENSE`). Documentation (`.md`): CC BY 4.0 (`LICENSE-docs.txt`), attributed as "AI System contributors". See `NOTICE`.
