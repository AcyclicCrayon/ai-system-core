import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import save_point as sp  # noqa: E402

SID = "research-2026-01-15"


class SavePoint(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="sp_")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.cfg_path = os.path.join(self.root, "save_point.json")
        with open(self.cfg_path, "w") as fh:
            json.dump({"root": "."}, fh)

    def run_cli(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = sp.main(["--config", self.cfg_path, *args])
        return rc, buf.getvalue()

    def write_surfaces(self):
        for s in sp.surfaces(sp.load_config(self.cfg_path), SID):
            os.makedirs(os.path.dirname(s), exist_ok=True)
            with open(s, "a") as fh:
                fh.write("x\n")

    def test_nothing_owed_on_an_opened_session(self):
        self.assertEqual(self.run_cli("open", SID)[0], 0)
        self.assertEqual(self.run_cli("open", SID)[0], 0)      # idempotent
        self.assertEqual(self.run_cli("status", SID)[0], 0)

    def test_unknown_session_refuses_instead_of_nothing_owed(self):
        self.assertEqual(self.run_cli("status", "reserch-2026-01-15")[0], 2)

    def test_surface_written_at_the_same_instant_is_not_a_save(self):
        self.run_cli("done", SID, "task")
        ts = sp.read_manifest(sp.load_config(self.cfg_path), SID)[-1]["ts"]
        self.write_surfaces()
        for p in sp.surfaces(sp.load_config(self.cfg_path), SID):
            os.utime(p, (ts, ts))
        self.assertEqual(self.run_cli("saved", SID)[0], 1)

    def test_loose_session_ids_refuse(self):
        for bad in ("research-2026-01-15zzz", "research-2026-01-15\n", "Research-2026-01-15"):
            self.assertEqual(self.run_cli("status", bad)[0], 2, bad)

    def test_done_makes_a_save_owed(self):
        self.run_cli("done", SID, "wrote the intro", "a.md")
        self.assertEqual(self.run_cli("status", SID)[0], 1)

    def test_saved_refuses_until_every_surface_is_written(self):
        self.write_surfaces()
        time.sleep(0.02)
        self.run_cli("done", SID, "task", "a.md")
        rc, out = self.run_cli("saved", SID)
        self.assertEqual(rc, 1)
        self.assertIn("REFUSED", out)

    def test_saved_passes_after_the_writes_and_clears_the_debt(self):
        self.run_cli("done", SID, "task", "a.md")
        time.sleep(0.02)
        self.write_surfaces()
        self.assertEqual(self.run_cli("saved", SID)[0], 0)
        self.assertEqual(self.run_cli("status", SID)[0], 0)

    def test_saved_with_nothing_owed_is_a_no_op(self):
        self.run_cli("open", SID)
        self.assertEqual(self.run_cli("saved", SID)[0], 0)

    def test_missing_surface_is_reported(self):
        self.run_cli("done", SID, "task")
        rc, out = self.run_cli("saved", SID)
        self.assertEqual(rc, 1)
        self.assertIn("(missing)", out)

    def test_surface_under_a_file_is_reported_not_a_crash(self):
        with open(os.path.join(self.root, "logs"), "w") as fh:     # "logs" is a file, not a folder
            fh.write("x")
        self.run_cli("done", SID, "task")
        rc, out = self.run_cli("saved", SID)
        self.assertEqual(rc, 1)
        self.assertIn("(missing)", out)

    def test_files_lists_each_file_once(self):
        self.run_cli("done", SID, "one", "a.md", "b.md")
        self.run_cli("done", SID, "two", "a.md")
        self.assertEqual(self.run_cli("files", SID)[1].split(), ["a.md", "b.md"])

    def test_bad_session_id_is_an_instrument_failure(self):
        self.assertEqual(self.run_cli("status", "no date here")[0], 2)

    def test_corrupt_manifest_is_an_instrument_failure(self):
        p = sp.manifest_path(sp.load_config(self.cfg_path), SID)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as fh:
            fh.write("{not json\n")
        self.assertEqual(self.run_cli("status", SID)[0], 2)

    def test_bad_config_is_an_instrument_failure(self):
        with open(self.cfg_path, "w") as fh:
            fh.write("{bad")
        self.assertEqual(self.run_cli("status", SID)[0], 2)

    def test_no_config_at_all_refuses(self):
        with self.assertRaises(sp.InstrumentError):
            sp.load_config()        # nothing beside the script: refuse, never guess a folder

    def test_explicit_missing_config_refuses(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = sp.main(["--config", os.path.join(self.root, "typo.json"), "done", SID, "t"])
        self.assertEqual(rc, 2)

    def test_saved_and_files_validate_the_session(self):
        self.assertEqual(self.run_cli("saved", "no date here")[0], 2)
        self.assertEqual(self.run_cli("files", "../../x")[0], 2)

    def test_impossible_date_refuses(self):
        self.assertEqual(self.run_cli("status", "x-2026-13-45")[0], 2)
        self.assertEqual(self.run_cli("open", "x-2026-13-45")[0], 2)      # refused at the date, not the list
        self.assertEqual(self.run_cli("status", "x-2026-01-15-b")[0], 2)   # valid form, no list yet

    def test_empty_surfaces_refuses(self):
        with open(self.cfg_path, "w") as fh:
            json.dump({"root": ".", "surfaces": []}, fh)
        self.assertEqual(self.run_cli("status", SID)[0], 2)

    def test_bad_surface_template_refuses(self):
        with open(self.cfg_path, "w") as fh:
            json.dump({"root": ".", "surfaces": ["logs/{day}.md"]}, fh)
        self.run_cli("done", SID, "t")
        self.assertEqual(self.run_cli("saved", SID)[0], 2)

    def test_unexpected_crash_is_an_instrument_failure(self):
        orig = sp.read_manifest
        sp.read_manifest = lambda *a: 1 / 0
        self.addCleanup(setattr, sp, "read_manifest", orig)
        self.assertEqual(self.run_cli("status", SID)[0], 2)

    def test_unknown_command_prints_usage(self):
        self.assertEqual(self.run_cli("bogus")[0], 2)


if __name__ == "__main__":
    unittest.main()
