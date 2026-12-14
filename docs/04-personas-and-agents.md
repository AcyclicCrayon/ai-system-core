# 4. Personas and agents

## The bright line

Two different things get called "an agent". They must never be described as if they were the same.

| | **Persona** | **Agent** |
|---|---|---|
| What it is | A role the model reads and works as, in the same conversation | A separate model process actually started to do a job |
| Separate context? | No | Yes, its own |
| Produces | Better work in the current conversation | A returned artefact: a report, a file, a diff |
| How to describe it | "Working as the methodologist (persona - nothing was started)" | "The agent reported back" - only because it actually ran |

**The rule:** never describe a hand-off, a dispatch or a "report back" that did not happen as a real started process with a returned result. Adopting a role is adoption, not delegation. If a sentence implies a process ran, one must have run.

This sounds pedantic. It is not: a model that narrates "I had a reviewer check this" when no reviewer ran has fabricated a verification, and the notes will carry that false assurance forward.

## When each is used

**A persona, when:**
- the work is a live back-and-forth with the person;
- it needs the full context of the conversation;
- the value is the person's sharpened thinking, not a detachable product.

**An agent, when all of these hold:**
- the job is discrete and can be described in a self-contained brief;
- it benefits from its own context (large reading, parallel work);
- it returns something the coordinator will read and check;
- the value justifies the cost - a real agent run costs extra tokens, often far more than doing the job inline.

## Checking agent output

- Read what comes back in full; never pass it on unread.
- Verify it against the plan and the sources before treating it as done.
- An agent's confident report is a claim like any other (`02`): it earns trust by being checked.

## Independent critics

For substantial work, a separate agent is briefed to find what is wrong with it - never the same process that built it. The critic gets the final version only, and any edit after the critic read it means the critic's verdict no longer applies. Critic passes are run in rounds; each round tends to find problems the previous round's fixes created.

Two practical limits. First, when every critic is the same model family, they may share blind spots; this has not been measured, but it is the reason a person stays in the loop. Second, self-assessment may be biased: a small blind-scoring pilot suggested the model rates its own work as supported more often than the operator does (`08`). That is why the builder never judges its own work.
