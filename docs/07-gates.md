# 7. Gates

A gate is a script that checks, after the fact, whether a rule was followed. The private system has several dozen. This release includes three gates and a clock module, all rewritten for outside use (see `gates/`).

## Principles

- **A rule nothing checks is a wish.** Where a rule matters, something should try to catch it being broken.
- **A gate that cannot fail is not a gate.** Every gate is tested against known-bad input and must be seen to refuse it. A gate that has never been seen to fail has not been shown to work.
- **Test the tests.** Deliberately break a gate (a *mutant*) and confirm the tests notice. If a mutant survives, the tests were not checking what they claimed.
- **Find code nothing exercises.** A branch no test enters has never been shown to work. Track them, and require a stated reason before accepting one as unreachable.
- **An empty result is not a clean result.** A check that finds zero files, or runs zero tests, reports an instrument failure, not a pass.
- **Refuse rather than guess.** When a gate lacks what it needs (a configuration file, a time zone database), it stops with a clear message instead of falling back to a guess.
- **Report the exit code honestly.** Scheduled checks read only the exit code; a gate that prints problems but exits 0 is silent where it matters.
- **Check what ships, not what is on disk.** A packaging gate scans the bytes going into the archive, after every transformation, not the source files - and it sets the archive's own metadata, such as file timestamps, rather than inheriting it.
- **Close the class, not the instance.** When a defect is found, ask what would stop the next one like it - a rule, a test or a gate - and add that, not only the fix.

## The gates in this release

| Gate | What it checks |
|---|---|
| `gates/vault_time.py` | Not a gate: a clock module for scripts you write, so that all of them agree on "what time and day is it". The included gates do not need it. Works in the time zone set by `VAULT_TZ`. Refuses rather than guessing an offset. |
| `gates/save_point.py` | The save-as-you-go task list (`03`): lists finished tasks and refuses to mark a save done unless the working notes were written afterwards. |
| `gates/branch_probe.py` | Runs a test suite under tracing and reports every `if`, `elif`, `else`, `except` or loop body that nothing entered (not `match` cases, `except*`, `finally`, conditional expressions, or the `else` of a loop or `try`; a body on the same line as its header is listed as unmeasurable), against a baseline in which every accepted entry carries its own reason. A run with no source, no branches or a red suite is refused, never passed. |
| `gates/release_gate.py` | Builds a release archive from an allowlist, or refuses. It refuses links outright (symlinks, junctions, broken links), files with control characters (C0 or C1), bidirectional overrides in names or content, file names with a backslash, verbatim copies of its own marker list (ignoring case; a reworded copy is not recognised), files that are not UTF-8, archive paths that clash when case is ignored, unparseable Python, a missing required file (such as the licence), an empty manifest, and a marker list that is missing, empty, invalid or inside the release. It scans every file name and every file's content for the private markers - once as written, and again in three normalised views - line-wraps joined, HTML entities undone, every invisible (default-ignorable) character removed, assigned or not, and Markdown emphasis, code marks and Obsidian highlights and comments undone: as spaces with comment text kept, deleted inside a word (with thin spaces), and with whole comments removed. Text inside a comment is still scanned. HTML tags, link syntax, escapes, underscores inside a word, wider spaces (U+00A0 no-break, en) inside a word, and a name split across table cells in one row, across list items or across joined Python strings are not undone, and lookalike letters or added accents are not folded. Because marks become spaces or are deleted, a short marker can also match inside a snake_case identifier or across a code operator (`a==b` reads as `ab`): write markers that are specific enough. It scans and ships the same bytes, and writes every entry uncompressed with a fixed date, system and mode, so the same inputs give the same archive on any machine and it does not record when or on what it was built. What it cannot do: prove a text is anonymous. It proves only that listed patterns are absent. |

Each has tests under `gates/tests/`; `release_gate.py` also has a built-in `selftest`. Run them from the release root with `python3 -m unittest discover -s gates/tests` (`python` on Windows).

## What the private system's gates found

These patterns came up repeatedly and shaped the principles above:
- **Gates that could not fail** - checks whose condition was true by construction, or that compared a value against itself.
- **Alarms tested only while something was broken** - a check that fired correctly on a broken state, but had no test, so nobody knew whether it still worked once the state was fixed.
- **Clock bugs** - scripts that asked the host machine for the date, which is wrong when the host runs in a different time zone from the user.
- **Self-reference** - a packaging gate that refused its own source code because it contained the very phrase it was scanning for.
