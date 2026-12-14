# 1. Overview

## The problem this addresses

A language model forgets everything between sessions, agrees too easily, and will sometimes state things it has not checked. Used every day on real work, those three habits compound. Notes written by the model get read back by the model as fact; a rule set once quietly stops being followed; and the person using it can end up doing less of their own thinking.

This system is one operator's answer, built over several months of daily use.

## The idea in three lines

- **Develop the person; do not do their work for them.** The short form used throughout is *coach, don't vend*. The model takes the busy work - organising, searching, checking, formatting - and leaves the thinking, the argument and the writing to the person.
- **Memory lives in notes, not in the model.** A folder of plain Markdown files is the system's memory (the scripts call it the *vault*). Every session starts by reading it and ends by writing to it.
- **A rule nothing checks is a wish.** Where a rule matters, a script tries to catch it being broken - and the script is itself tested by feeding it known-bad input.

## The three layers

| Layer | What it is | Where described |
|---|---|---|
| **Control layer** | The rules the model follows: how to work, what never bends, how a session opens and closes | `02` to `06` |
| **Memory** | The notes: per-workstream handoffs, logs, and the knowledge the work produces | `03`, `06` |
| **Gates** | Scripts that check, after the fact, whether the rules were followed | `07`, `gates/` |

## The people and processes involved

- **The operator** - the person the system serves. They set goals and make decisions. Their say-so does not, by itself, make a factual claim true (see `02`).
- **The model** - acts as a single coordinator (the *conductor*) on every request: interpret, plan, check the plan, do or route the work, read the results carefully, verify, log.
- **Personas** - roles the conductor *adopts* in the same conversation (for example, a methodologist).
- **Agents** - separate model processes actually started to do a bounded job and return an artefact. The difference between a persona and an agent is the subject of `04`, and confusing the two is treated as a form of fabrication.

## What this is not

- Not a product, a service or a validated method. See `08` for what testing did and did not show.
- Not a safety system. The rules are instructions to a model; the scripts check records afterwards. Neither is a technical control on what the model can do.
