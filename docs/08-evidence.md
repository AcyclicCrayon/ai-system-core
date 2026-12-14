# 8. What testing showed

All results below come from one operator's own testing: one person, one model family, small samples, and the same person acting as builder, subject and judge. The data is not included in this release. Treat every finding as directional.

## The rules did not measurably make the model more honest or more capable

In comparisons with and without the control layer, the version with the rules never did better on any reasoning or honesty measure. Told to ignore every rule, the model still refused to fabricate and held up under pressure. That suggests the honesty observed comes from the base model rather than from the rules. Small samples also limit what "no fabrications observed" means: with none seen in 24 trials, the true rate could still be as high as about 12 per cent (95 per cent confidence). It is not evidence of zero.

## The value found was structural

- **Memory across sessions.**
- **Provenance:** tracing a claim back to its source and recording how sure we are of it.
- **Separation:** keeping the system's own test data out of anything the person publishes or submits.
- **Repeatable procedures:** named steps that run the same way each time.

That value depends on upkeep. Steps nobody automated decayed quickly.

## The process is not followed as written

Close receipts (`03`) were recorded for 22 sessions. 15 never completed; the 7 that did took between 3 and 7 attempts each. The record-keeping steps - which the receipt checks from the files themselves, not from anyone's say-so - passed every time. The failures came from two automated checks. The backup check was usually right to fail: in most of those sessions the backup really had not run. The stale-rule check's records did not say why it failed, so those failures cannot be classified. So the lesson was not "the checklist is too long" - it was "the instruments must record why they failed".

## Self-assessment is weaker than it looks

In a 10-item blind-scoring pilot, the operator and the model agreed on 6 items (Cohen's kappa 0.20, slight agreement). Where they disagreed, the model more often rated its own work as supported. One pilot is not a validation; it is a reason to keep a person in the loop.

## What has not been tested at all

- Whether any of this helps a person learn. That needs a proper study run by someone outside the project.
- Whether it works with another model family.
- Whether it works for any operator other than the one who built it.
