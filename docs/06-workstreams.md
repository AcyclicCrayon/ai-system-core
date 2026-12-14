# 6. Workstreams and handoffs

## Why workstreams

One person's work can span several unrelated areas. Several sessions may run at the same time. If they all write to the same status note, they overwrite each other.

## The model

- **Each workstream (a *lane*) has its own files:** a handoff note (where things stand, what is next), a session log (what happened, append-only), and an optional live-status note.
- **One writer per file.** A session adopts one lane and writes only that lane's files.
- **Lanes coordinate only through a merged view.** A reconciler script reads every lane's handoff and writes one combined index. It is the only writer of that index. Nobody edits the index by hand.
- **Contradictions are flagged, not merged.** If two lanes state conflicting facts, the combined view says so rather than choosing.
- **Session ids** are `<lane>-<YYYY-MM-DD>`, with a suffix (`-b`, `-c`) for a second session the same day. A lane name is lower-case letters, digits and underscores, starting with a letter. Scripts parse that form, so it is not optional.

## The handoff note

The handoff is the first thing the next session reads, so it is written for a reader with no memory:
- the next actions, ranked, with the first one stated plainly;
- what is waiting on the operator, kept separate from what the model can do;
- open defects, each with an owner and a date (`02`, "a recorded defect is not a fixed defect").

A handoff has a size ceiling. Old material is moved verbatim to an archive file, never deleted, and a pointer is left behind.

## Known gap

The design says lanes share no writable file. That is not quite true: every lane also writes to the day's log and to a few shared dashboards. There is no defined procedure yet for a write that has to touch every lane at once (a bulk rename, for example), and one such write did break another lane's close record. It is recorded here as an open design problem, not a solved one.
