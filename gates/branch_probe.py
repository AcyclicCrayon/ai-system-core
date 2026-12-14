"""Find code that no test enters.

A branch nothing exercises has never been shown to work. This parses the source files for
every `if` body, `else` body, `except` handler and loop body, runs the unit tests under a
line tracer, and reports the branches whose first statement never ran.

    branch_probe.py --src DIR --tests DIR [--baseline FILE]
    branch_probe.py --src DIR --tests DIR --accept --reason "why these are acceptable"
    branch_probe.py --src DIR --tests DIR --prune      # drop entries that are now covered

Known unentered branches can be accepted into a baseline, and every accepted entry carries
its own written reason: an entry without a reason is how known debt becomes invisible, so a
baseline holding one is refused. `--accept` adds the newly unentered branches with the given
reason and never removes an entry, so baselines made on different platforms combine (code
that only runs on one operating system is covered on one and not the other). `--prune`
removes entries that are now covered on this machine - run it only where that is true
everywhere. After that, only NEW unentered branches fail the run.

Exit codes: 0 no new unentered branches · 1 new ones found · 2 instrument failure (no source
files or no branches found, the suite ran zero tests or failed, an unreadable or reasonless
baseline, --accept without --reason, or any crash). An empty or red run is never a pass.

Limits: only `.py` files directly in --src are read (not sub-folders); only code run in-process
is traced (not subprocesses); `match` cases, `except*`, `finally`, the `else` of loops and of
`try`, and conditional expressions (`a if x else b`) are not detected; a line that never
executes as its own event (a `global` statement, a bare annotation `x: int`) as a branch's first
statement reads as unentered even when the branch ran - put a real statement first; a branch is
"entered" if its first statement ran, not if every path through it did. A body on the same line
as its header (`if x: return y`) cannot be told apart from the header by a line tracer, so such
branches are listed as UNMEASURABLE rather than counted - put the body on its own line to
measure it. Branch ids hash the file, function and source text, so they survive line moves but
change when the code itself changes.
"""
import argparse
import ast
import hashlib
import io
import json
import os
import sys
import threading
import unittest


def find_branches(path, rel):
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    lines = src.split("\n")
    found, seen = [], {}

    class V(ast.NodeVisitor):
        fn = ["<module>"]

        def _func(self, n):
            self.fn.append(n.name)
            self.generic_visit(n)
            self.fn.pop()

        visit_FunctionDef = visit_AsyncFunctionDef = _func

        def add(self, kind, header_node, first):
            header = lines[header_node.lineno - 1].strip()
            key = f"{rel}|{self.fn[-1]}|{kind}|{header}|{lines[first.lineno - 1].strip()}"
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > 1:
                key += f"#{seen[key]}"
            found.append({
                "id": hashlib.sha1(key.encode()).hexdigest()[:12],
                "line": first.lineno,
                "same_line": first.lineno == header_node.lineno,
                "where": f"{rel}:{first.lineno} {self.fn[-1]}() [{kind}] {header[:70]}",
            })

        def visit_If(self, n):
            self.add("if", n, n.body[0])
            if n.orelse and not (len(n.orelse) == 1 and isinstance(n.orelse[0], ast.If)):
                self.add("else", n, n.orelse[0])
            self.generic_visit(n)

        def _loop(self, n):
            self.add("loop", n, n.body[0])
            self.generic_visit(n)

        visit_For = visit_AsyncFor = visit_While = _loop

        def visit_Try(self, n):
            for h in n.handlers:
                self.add("except", h, h.body[0])
            self.generic_visit(n)

    V().visit(ast.parse(src))
    return found


def run_traced(tests_dir, targets):
    """(executed {(realpath, line)}, unittest result) for the suite under tests_dir."""
    targets = {os.path.realpath(t) for t in targets}
    executed, cache = set(), {}

    def tracer(frame, event, arg):
        fn = frame.f_code.co_filename
        if fn not in cache:
            cache[fn] = os.path.realpath(fn) if fn and not fn.startswith("<") else None
        real = cache[fn]
        if real not in targets:
            return None

        def local(f, ev, a):
            if ev == "line":
                executed.add((real, f.f_lineno))
            return local
        return local

    # Re-import fresh: a module cached from an earlier run in this process would hide new or
    # changed tests (found by this file's own test suite).
    roots = {os.path.realpath(tests_dir)} | {os.path.dirname(t) for t in targets}
    for name, m in list(sys.modules.items()):
        f = getattr(m, "__file__", None)
        if name != "__main__" and f and os.path.dirname(os.path.realpath(f)) in roots:
            del sys.modules[name]
    import importlib
    importlib.invalidate_caches()
    loader = unittest.TestLoader()
    suite = loader.discover(tests_dir, top_level_dir=tests_dir)
    # Restore whatever tracer was active before, rather than switching tracing off: a probe
    # run inside a traced process (this file's own tests, a coverage tool) must not silently
    # blind the outer tracer. Found when the probe was first run on its own gates.
    prev = sys.gettrace()
    sys.settrace(tracer)
    threading.settrace(tracer)
    try:
        result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    finally:
        sys.settrace(prev)
        threading.settrace(prev)
    return executed, result


def main(argv=None):
    try:
        return _main(argv)
    except SystemExit:
        raise
    except Exception as e:  # a crash is never a finding (exit 1) or a pass (exit 0)
        print(f"branch_probe: INSTRUMENT FAILURE - {e.__class__.__name__}: {e}")
        return 2


def _main(argv=None):
    ap = argparse.ArgumentParser(description="Report branches no test enters.")
    ap.add_argument("--src", required=True)
    ap.add_argument("--tests", required=True)
    ap.add_argument("--baseline")
    ap.add_argument("--accept", action="store_true")
    ap.add_argument("--reason", default="")
    ap.add_argument("--prune", action="store_true")
    a = ap.parse_args(argv)
    if a.accept and not a.reason.strip():
        print("branch_probe: REFUSED - --accept needs --reason. A baseline with no reason "
              "is how known debt becomes invisible.")
        return 2
    src = os.path.abspath(a.src)
    baseline = a.baseline or os.path.join(src, "branch-baseline.json")
    files = sorted(os.path.join(src, f) for f in os.listdir(src)
                   if f.endswith(".py") and not f.startswith("test_"))
    branches, unmeasurable = [], []
    for f in files:
        for b in find_branches(f, os.path.basename(f)):
            b["real"] = os.path.realpath(f)
            (unmeasurable if b["same_line"] else branches).append(b)
    if not files or not branches:
        print(f"branch_probe: INSTRUMENT FAILURE - found {len(files)} source file(s) and "
              f"{len(branches)} measurable branch(es) under {src}; nothing to probe is not a pass.")
        return 2
    sys.path.insert(0, src)
    executed, result = run_traced(os.path.abspath(a.tests), files)
    if result.testsRun - len(result.skipped) == 0:
        print("branch_probe: INSTRUMENT FAILURE - the suite ran zero tests (skipped tests do not count).")
        return 2
    if not result.wasSuccessful():
        print(f"branch_probe: INSTRUMENT FAILURE - the suite is red "
              f"({len(result.failures)} failure(s), {len(result.errors)} error(s)); "
              f"coverage of a failing suite means nothing.")
        return 2
    unentered = [b for b in branches if (b["real"], b["line"]) not in executed]
    accepted = {}
    if os.path.isfile(baseline):
        with open(baseline, encoding="utf-8") as fh:
            accepted = json.load(fh).get("accepted", {})
        reasonless = [i for i, e in accepted.items()
                      if not isinstance(e, dict) or not str(e.get("reason", "")).strip()]
        if reasonless:
            print(f"branch_probe: INSTRUMENT FAILURE - {len(reasonless)} baseline entr(y/ies) "
                  f"carry no reason ({', '.join(reasonless[:5])}). Every accepted branch needs one.")
            return 2
    entered_ids = {b["id"] for b in branches} - {b["id"] for b in unentered}
    cured = sorted(i for i in accepted if i in entered_ids)
    new = [b for b in unentered if b["id"] not in accepted]
    print(f"branch_probe: {len(branches)} branches in {len(files)} file(s); "
          f"{len(branches) - len(unentered)} entered by {result.testsRun - len(result.skipped)} test(s), "
          f"{len(unentered)} never entered.")
    if unmeasurable:
        print(f"  UNMEASURABLE: {len(unmeasurable)} branch(es) share a line with their header:")
        for b in unmeasurable:
            print(f"    {b['where']}")
    if cured:
        print(f"  CURED: {len(cured)} baselined branch(es) are now entered here. If they are covered on "
              f"every platform you run on, --prune removes them.")
    if a.accept or a.prune:
        keep = dict(accepted)
        if a.prune:
            for i in cured:
                keep.pop(i, None)
        added = 0
        if a.accept:
            for b in unentered:
                if b["id"] not in keep:
                    keep[b["id"]] = {"where": b["where"], "reason": a.reason}
                    added += 1
        for b in branches:                 # refresh every kept label, entered here or not
            if b["id"] in keep:
                keep[b["id"]]["where"] = b["where"]
        with open(baseline, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"accepted": keep}, fh, indent=1)
            fh.write("\n")
        print(f"Baseline written: {len(keep)} entr(y/ies); {added} added"
              f"{f', reason: {a.reason}' if added else ''}; "
              f"{len(accepted) + added - len(keep)} pruned.")
        return 0
    if new:
        print(f"BRANCH_PROBE: FAIL - {len(new)} new branch(es) nothing enters:")
        for b in new:
            print(f"    {b['id']}  {b['where']}")
        return 1
    print("BRANCH_PROBE: PASS - no new unentered branches.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
