# 3. Sessions: open, save, close

A session is one stretch of work in one conversation. The model carries nothing between sessions, so the beginning and end of each are where the system either holds together or falls apart.

## Opening

- **Read the rules explicitly.** Do not rely on the host software to have loaded them. Whether it does depends on the tool, and from inside a session you cannot tell. Reading a file twice costs a little; assuming it was loaded costs a rule.
- **Read in a fixed order:** the always-loaded rules, the integrity floor (`02`), the workstream's handoff note (`06`), today's log.
- **Read the latest report from any scheduled checks you run.** (In the private system a nightly script runs every gate and writes one summary; it is not included here.) If it says a check failed or did not run, treat every other green result as unverified.
- **Surface time-critical items first.**
- **State back** where things stand and the proposed next step before starting.

## During the session: save as you go

A save at the end only works if the end arrives. Sessions crash, run out of room, or simply stop.

- When a task finishes, add it to a **task list** with the files it touched.
- Before each reply, ask the list whether a save is owed.
- A save means writing the unsaved tasks to the three working surfaces: the day's log, the workstream handoff, the workstream session log. The list refuses to mark a save done unless all three were written after the newest task.
- Never touch a file just to satisfy the check. The check can see that a file changed, not what changed in it, so it relies on that rule being followed.

`gates/save_point.py` implements this.

## Closing

The full close procedure grew to about two dozen actions, and in practice only a fraction were done. So the close was split into a short core that always runs and an optional tier. Shortening it did not, by itself, make closes complete - see `08` for what the records showed next.

**The core:**
1. Append a close marker to the session log, with the time and session id.
2. Refresh the workstream handoff, then regenerate the combined view (`06`).
3. Self-check the work on a small set of fixed questions: did it help rather than take over, protect the person's writing, keep the system's own data out of their formal work, and avoid treating the operator's say-so as proof? Two of these the operator may keep for their own review rather than having the model grade itself.
4. Back up, and confirm from the remote that the work arrived.
5. Check that every correction made this session reached every document that stated the old version.
6. Leave a **receipt**.

## Receipts: derived, not claimed

A receipt records whether the close happened. Most of it is **derived** - read from the files and the git remote - rather than **claimed** by the model. Where a step can only be claimed (a judgment), the receipt says so. A close is complete only if every derived check passes; a partial close is recorded as partial, with which step failed.

Receipts are cheap, and they turn "did we close properly?" into data that can be counted over many sessions (see `08`).

## Interruptions

On any interruption, the next session resumes from the notes, not from memory: read the handoff and the logs, find the last recorded step, verify it actually landed, then continue. Never re-run a step that might already have happened, and never assume one did.
