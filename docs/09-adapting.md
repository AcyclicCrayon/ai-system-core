# 9. Adapting it to another use

The control layer is split into a general core and a specialisation. The core rules are meant to hold for any use; a specialisation (for example, a study assistant) adds the domain knowledge and one profile describing whom it serves.

## The instance profile

Where a core rule needs to know something about the person being served, it reads a named field instead of assuming. A new use fills in six fields:

| Field | What it answers | Which rule reads it |
|---|---|---|
| `protected-prose` | Whose words must the model never write? | The writing rule (`02`): such work is never handed to an agent or written by the model |
| `prose-source-of-record` | What is a quotation checked against? | Quote checking: a critic compares each quotation with this source |
| `operator-slip-profile` | What kind of overreach does this person tend towards? | Overreach checking: the model flags claims stronger than their evidence, watching hardest for this kind |
| `contested-frame` | Which assumption must answers be tested against, rather than take for granted? | Frame checking: a critic asks whether an answer quietly assumes what the person disputes |
| `operator-trait` | What working style does the idea-intake process serve? | Idea intake: how new ideas are recorded word for word and sorted by when to act on them |
| `enforcement-tier` | Flag and let them proceed, or block? | Enforcement (`02`, "What varies by audience") |

A blank field is an error, not a default: an incomplete profile should not be put into use.

## Honest limit

Removing the operator's name from the core rules does not prove the core is free of their assumptions. A rule can carry one person's habits without naming them. Only a real second use would test that, and none exists yet.
