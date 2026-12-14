import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import branch_probe as bp  # noqa: E402

MOD = '''
def classify(x):
    if x > 0:
        return "pos"
    else:
        return "non-pos"
'''
TEST = '''
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import {mod}
class T(unittest.TestCase):
    def test_pos(self):
        self.assertEqual({mod}.classify(1), "pos")
{extra}
'''


class Probe(unittest.TestCase):
    def make(self, extra="", with_test=True):
        root = tempfile.mkdtemp(prefix="bp_")
        self.addCleanup(shutil.rmtree, root, True)
        mod = "fx_" + uuid.uuid4().hex[:8]
        with open(os.path.join(root, mod + ".py"), "w") as fh:
            fh.write(MOD)
        tests = os.path.join(root, "tests")
        os.makedirs(tests)
        if with_test:
            with open(os.path.join(tests, f"test_{mod}.py"), "w") as fh:
                fh.write(TEST.format(mod=mod, extra=extra))
        return root, tests

    def run_probe(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = bp.main(list(args))
        return rc, buf.getvalue()

    def test_finds_the_branch_no_test_enters(self):
        root, tests = self.make()
        rc, out = self.run_probe("--src", root, "--tests", tests)
        self.assertEqual(rc, 1, out)
        self.assertIn("[else]", out)
        self.assertNotIn("[if]", out)

    def test_passes_when_both_sides_are_entered(self):
        extra = '    def test_neg(self):\n        self.assertEqual({}.classify(0), "non-pos")\n'
        root, tests = self.make()
        mod = [f for f in os.listdir(root) if f.endswith(".py")][0][:-3]
        with open(os.path.join(tests, f"test_{mod}.py"), "a") as fh:
            fh.write(extra.format(mod))
        rc, out = self.run_probe("--src", root, "--tests", tests)
        self.assertEqual(rc, 0, out)

    def test_accept_needs_a_reason(self):
        root, tests = self.make()
        self.assertEqual(self.run_probe("--src", root, "--tests", tests, "--accept")[0], 2)

    def test_accepted_branch_no_longer_fails_and_cure_is_reported(self):
        root, tests = self.make()
        self.assertEqual(self.run_probe("--src", root, "--tests", tests, "--accept",
                                        "--reason", "fixture")[0], 0)
        with open(os.path.join(root, "branch-baseline.json")) as fh:
            entries = json.load(fh)["accepted"]
        self.assertTrue(entries and all(e["reason"] == "fixture" for e in entries.values()))
        self.assertEqual(self.run_probe("--src", root, "--tests", tests)[0], 0)
        mod = [f for f in os.listdir(root) if f.endswith(".py")][0][:-3]
        with open(os.path.join(tests, f"test_{mod}.py"), "a") as fh:
            fh.write('    def test_neg(self):\n        self.assertEqual(%s.classify(0), "non-pos")\n' % mod)
        rc, out = self.run_probe("--src", root, "--tests", tests)
        self.assertEqual(rc, 0)
        self.assertIn("CURED", out)
        # --accept keeps the cured entry (another platform may still need it) and refreshes its
        # stale label while keeping its reason; --prune drops it
        bl = os.path.join(root, "branch-baseline.json")
        with open(bl) as fh:
            d = json.load(fh)
        for e in d["accepted"].values():
            e["where"] = "stale label"
        with open(bl, "w") as fh:
            json.dump(d, fh)
        self.run_probe("--src", root, "--tests", tests, "--accept", "--reason", "again")
        with open(bl) as fh:
            kept = json.load(fh)["accepted"]
        self.assertEqual(len(kept), 1)
        e = list(kept.values())[0]
        self.assertNotEqual(e["where"], "stale label")
        self.assertEqual(e["reason"], "fixture")
        self.run_probe("--src", root, "--tests", tests, "--prune")
        with open(os.path.join(root, "branch-baseline.json")) as fh:
            self.assertEqual(json.load(fh)["accepted"], {})

    def test_zero_tests_is_an_instrument_failure(self):
        root, tests = self.make(with_test=False)
        self.assertEqual(self.run_probe("--src", root, "--tests", tests)[0], 2)

    def test_red_suite_is_an_instrument_failure(self):
        extra = "    def test_broken(self):\n        self.assertTrue(False)\n"
        root, tests = self.make(extra=extra)
        self.assertEqual(self.run_probe("--src", root, "--tests", tests)[0], 2)

    def test_identical_branches_get_distinct_ids(self):
        p = os.path.join(tempfile.mkdtemp(prefix="bpd_"), "m.py")
        self.addCleanup(shutil.rmtree, os.path.dirname(p), True)
        with open(p, "w") as fh:
            fh.write("def f(x):\n    if x:\n        pass\n    if x:\n        pass\n")
        ids = [b["id"] for b in bp.find_branches(p, "m.py")]
        self.assertEqual(len(ids), len(set(ids)))

    def test_empty_source_dir_is_an_instrument_failure(self):
        root = tempfile.mkdtemp(prefix="bpe_"); tests = os.path.join(root, "tests")
        os.makedirs(tests); self.addCleanup(shutil.rmtree, root, True)
        with open(os.path.join(tests, "test_ok_%s.py" % uuid.uuid4().hex[:6]), "w") as fh:
            fh.write("import unittest\nclass T(unittest.TestCase):\n    def test_ok(self):\n        pass\n")
        self.assertEqual(self.run_probe("--src", root, "--tests", tests)[0], 2)

    def test_missing_source_dir_is_an_instrument_failure(self):
        self.assertEqual(self.run_probe("--src", "/no/such/dir", "--tests", "/no/such")[0], 2)

    def test_reasonless_baseline_entry_is_refused(self):
        root, tests = self.make()
        with open(os.path.join(root, "branch-baseline.json"), "w") as fh:
            json.dump({"accepted": {"abc": "no reason here"}}, fh)
        self.assertEqual(self.run_probe("--src", root, "--tests", tests)[0], 2)

    def test_whitespace_reason_in_baseline_is_refused(self):
        root, tests = self.make()
        with open(os.path.join(root, "branch-baseline.json"), "w") as fh:
            json.dump({"accepted": {"abc": {"where": "x", "reason": "   "}}}, fh)
        self.assertEqual(self.run_probe("--src", root, "--tests", tests)[0], 2)

    def test_accept_keeps_earlier_reasons(self):
        root, tests = self.make()
        self.run_probe("--src", root, "--tests", tests, "--accept", "--reason", "first")
        self.run_probe("--src", root, "--tests", tests, "--accept", "--reason", "second")
        with open(os.path.join(root, "branch-baseline.json")) as fh:
            reasons = {e["reason"] for e in json.load(fh)["accepted"].values()}
        self.assertEqual(reasons, {"first"})

    def test_same_line_body_is_unmeasurable_not_entered(self):
        root, tests = self.make()
        mod = [f for f in os.listdir(root) if f.endswith(".py")][0]
        with open(os.path.join(root, mod), "a") as fh:
            fh.write("\ndef tiny(x):\n    if x > 100: return 'big'\n    return 'small'\n")
        rc, out = self.run_probe("--src", root, "--tests", tests)
        self.assertIn("UNMEASURABLE", out)
        self.assertNotIn("tiny() [if]", out.split("UNMEASURABLE")[0])

    def test_bad_arguments_exit_via_argparse(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            bp.main([])

    def test_all_skipped_suite_is_an_instrument_failure(self):
        extra = "    test_pos = unittest.skip('off')(test_pos)\n"
        root, tests = self.make(extra=extra)
        self.assertEqual(self.run_probe("--src", root, "--tests", tests)[0], 2)

    def test_an_outer_tracer_survives_a_probe_run(self):
        import sys as _s
        def outer(frame, event, arg):
            return None
        root, tests = self.make()
        prev = _s.gettrace()
        _s.settrace(outer)
        try:
            self.run_probe("--src", root, "--tests", tests)
            self.assertIs(_s.gettrace(), outer)
        finally:
            _s.settrace(prev)

    def test_finds_loop_and_except_branches(self):
        p = os.path.join(tempfile.mkdtemp(prefix="bpf_"), "m.py")
        self.addCleanup(shutil.rmtree, os.path.dirname(p), True)
        with open(p, "w") as fh:
            fh.write("def f(xs):\n    for x in xs:\n        pass\n    try:\n        g()\n"
                     "    except NameError:\n        pass\n    while False:\n        pass\n"
                     "    if xs:\n        pass\n    elif xs is None:\n        pass\n")
        kinds = sorted(w["where"].split("[")[1].split("]")[0] for w in bp.find_branches(p, "m.py"))
        self.assertEqual(kinds, ["except", "if", "if", "loop", "loop"])


if __name__ == "__main__":
    unittest.main()
