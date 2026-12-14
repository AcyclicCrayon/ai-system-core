"""Save as you go: a task list that knows when a save is owed.

A save at the end of a session only works if the end arrives. This keeps a per-session
list of finished tasks and the files each touched, and treats a save as the WRITES
themselves - not a claim that a save happened.

    save_point.py [--config FILE] open   <session>     # start the session's task list
    save_point.py [--config FILE] done   <session> "<task>" [file ...]
    save_point.py [--config FILE] status <session>     # exit 0 nothing owed, 1 SAVE OWED
    save_point.py [--config FILE] saved  <session>     # refuses unless every surface was
                                                       # written after the newest unsaved task
    save_point.py [--config FILE] files  <session>     # every file this session listed

Session ids look like `<lane>-YYYY-MM-DD` with an optional suffix (`-b`, `-c` ...). A lane
name is lower-case letters, digits and underscores, starting with a letter (no hyphens).

Config (JSON, default `save_point.json` beside this script; every key optional):
    {"root": ".",                                    # paths below are relative to this
     "manifest_dir": "session-manifests",
     "surfaces": ["logs/{date}.md",
                  "lanes/{lane}/handoff.md",
                  "lanes/{lane}/session-log.md"]}

Exit codes: 0 ok · 1 save owed / refused · 2 instrument failure (bad session id, no task
list for that session, unreadable manifest, no or bad config). An instrument failure is
never "nothing owed": a misspelt session id or the wrong working folder finds no task list
and REFUSES, rather than reporting a clean slate. Start each session with `open`; a `done` with a
new session id also starts its list, so a typo there starts a new list rather than refusing.

Honest limits: `saved` sees that a surface CHANGED, not WHAT changed - touching a file just to
pass the check defeats it. It compares file modification times with this machine's clock, so a
synced or network drive with a skewed clock, or a coarse-timestamp filesystem (FAT, exFAT), can
cause false refusals. Two `done` calls at the same instant can number the same task twice. A
surface shared between lanes (the daily log) counts as written if ANY lane wrote it after the
task.
"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SID_RE = re.compile(r"\A([a-z][a-z0-9_]*)-(\d{4}-\d{2}-\d{2})(-[a-z0-9]+)?\Z", re.ASCII)
DEFAULTS = {
    "root": ".",
    "manifest_dir": "session-manifests",
    "surfaces": ["logs/{date}.md", "lanes/{lane}/handoff.md", "lanes/{lane}/session-log.md"],
}


class InstrumentError(Exception):
    pass


def load_config(path=None):
    cfg = dict(DEFAULTS)
    path = path or os.path.join(HERE, "save_point.json")
    if not os.path.isfile(path):
        raise InstrumentError(f"no config: {path} (pass --config, or place save_point.json "
                              f"beside this script) - refusing to guess where the notes live")
    try:
        with open(path, encoding="utf-8") as fh:
            cfg.update(json.load(fh))
    except (OSError, ValueError) as e:
        raise InstrumentError(f"config unreadable: {path} ({e})")
    base = os.path.dirname(os.path.abspath(path))
    cfg["root"] = os.path.normpath(os.path.join(base, cfg["root"]))
    if not cfg.get("surfaces"):
        raise InstrumentError("config lists no surfaces - a save with nothing to check proves nothing")
    return cfg


def parse_session(sid):
    m = SID_RE.match(sid)
    if not m:
        raise InstrumentError(f"session id {sid!r} is not <lane>-YYYY-MM-DD[suffix]")
    try:
        time.strptime(m.group(2), "%Y-%m-%d")
    except ValueError:
        raise InstrumentError(f"session id {sid!r} carries an impossible date")
    return m.group(1), m.group(2)


def manifest_path(cfg, sid):
    return os.path.join(cfg["root"], cfg["manifest_dir"], sid + ".jsonl")


def read_manifest(cfg, sid, must_exist=True):
    p = manifest_path(cfg, sid)
    if not os.path.exists(p):
        if must_exist:
            raise InstrumentError(f"no task list for {sid} at {p} - check the session id and "
                                  f"config, or start one with `open`")
        return []
    rows = []
    try:
        with open(p, encoding="utf-8") as fh:
            for n, ln in enumerate(fh, 1):
                if ln.strip():
                    rows.append(json.loads(ln))
    except (OSError, ValueError) as e:
        raise InstrumentError(f"manifest unreadable: {p} ({e})")
    return rows


def append(cfg, sid, row):
    p = manifest_path(cfg, sid)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")


def unsaved(rows):
    through = max((r["through"] for r in rows if r.get("type") == "saved"), default=0)
    return [r for r in rows if r.get("type") == "task" and r["n"] > through]


def surfaces(cfg, sid):
    lane, date = parse_session(sid)
    try:
        return [os.path.join(cfg["root"], s.format(lane=lane, date=date)) for s in cfg["surfaces"]]
    except (KeyError, IndexError, ValueError) as e:
        raise InstrumentError(f"surface template invalid ({e}); use {{lane}} and {{date}} only")


def cmd_open(cfg, sid):
    parse_session(sid)
    if not os.path.exists(manifest_path(cfg, sid)):
        append(cfg, sid, {"type": "open", "ts": time.time()})
    print(f"save_point: task list open for {sid}.")
    return 0


def cmd_done(cfg, sid, task, files):
    parse_session(sid)
    rows = read_manifest(cfg, sid, must_exist=False)
    n = 1 + max((r["n"] for r in rows if r.get("type") == "task"), default=0)
    append(cfg, sid, {"type": "task", "n": n, "ts": time.time(), "task": task, "files": files})
    owed = len(unsaved(read_manifest(cfg, sid)))
    print(f"save_point: listed task #{n}. {owed} unsaved -> SAVE OWED.")
    return 0


def cmd_status(cfg, sid):
    parse_session(sid)
    rows = read_manifest(cfg, sid)
    todo = unsaved(rows)
    if todo:
        print(f"save_point: SAVE OWED - {len(todo)} unsaved task(s), newest #{todo[-1]['n']}.")
        return 1
    print(f"save_point: nothing owed - {sum(r.get('type') == 'task' for r in rows)} task(s) listed.")
    return 0


def cmd_saved(cfg, sid):
    paths = surfaces(cfg, sid)          # validates the session id and templates first
    rows = read_manifest(cfg, sid)
    todo = unsaved(rows)
    if not todo:
        print("save_point: nothing to save.")
        return 0
    newest = max(r["ts"] for r in todo)
    stale = []
    for p in paths:
        try:
            if os.stat(p).st_mtime <= newest:
                stale.append(p)
        except OSError:
            stale.append(p + " (missing)")
    if stale:
        print("save_point: REFUSED - a save is the writes, not the word. Not yet written:")
        for p in stale:
            print("  -", os.path.relpath(p, cfg["root"]) if not p.endswith("(missing)") else p)
        return 1
    append(cfg, sid, {"type": "saved", "through": todo[-1]["n"], "ts": time.time()})
    print(f"save_point: saved through task #{todo[-1]['n']}.")
    return 0


def cmd_files(cfg, sid):
    parse_session(sid)
    seen = []
    for r in read_manifest(cfg, sid):
        for f in r.get("files", []):
            if f not in seen:
                seen.append(f)
    print("\n".join(seen))
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    cfg_path = None
    if len(argv) >= 2 and argv[0] == "--config":
        cfg_path, argv = argv[1], argv[2:]
    try:
        cfg = load_config(cfg_path)
        if len(argv) >= 3 and argv[0] == "done":
            return cmd_done(cfg, argv[1], argv[2], argv[3:])
        if len(argv) == 2 and argv[0] in ("open", "status", "saved", "files"):
            return {"open": cmd_open, "status": cmd_status, "saved": cmd_saved,
                    "files": cmd_files}[argv[0]](cfg, argv[1])
    except InstrumentError as e:
        print(f"save_point: INSTRUMENT FAILURE - {e}")
        return 2
    except Exception as e:  # a crash must never read as "save owed" (exit 1) or a pass
        print(f"save_point: INSTRUMENT FAILURE - {e.__class__.__name__}: {e}")
        return 2
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
