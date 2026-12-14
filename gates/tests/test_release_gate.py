import contextlib
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import release_gate as rg  # noqa: E402


class ReleaseGate(unittest.TestCase):
    def test_selftest_passes(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = rg.selftest()
        self.assertEqual(rc, 0, buf.getvalue())
        self.assertNotIn("DEAD", buf.getvalue())

    def test_usage_on_bad_arguments(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(rg.main(["build"]), 2)

    def test_is_inside_with_a_missing_root_is_false_not_a_crash(self):
        self.assertFalse(rg._is_inside(__file__, "/no/such/root/anywhere"))

    def test_normalise_does_not_glue_words_together(self):
        flat = rg.normalise("loader.discover(top_level_dir=x)  **Jane** Doe  Ja\u200bne")
        self.assertNotIn("top" + "level" + "dir", flat)   # built from parts: the glued word is itself a scan hit
        self.assertIn("Jane Doe", flat)
        self.assertIn("Jane", flat.split()[-1])

    def test_arcname_strips_prefix(self):
        self.assertEqual(rg.arcname({"strip_prefix": "core/"}, "core/a.md"), "a.md")
        self.assertEqual(rg.arcname({"strip_prefix": ""}, "a.md"), "a.md")


class Cli(unittest.TestCase):
    def setUp(self):
        import json, shutil, tempfile
        self.root = tempfile.mkdtemp(prefix="rgc_")
        self.addCleanup(shutil.rmtree, self.root, True)
        os.makedirs(os.path.join(self.root, "pkg"))
        for f, t in (("pkg/README.md", "hello\n"), ("pkg/LICENSE", "terms\n"), ("markers.txt", "zzsecret\n")):
            with open(os.path.join(self.root, f), "w") as fh:
                fh.write(t)
        self.cfg = os.path.join(self.root, "release.json")
        with open(self.cfg, "w") as fh:
            json.dump({"root": "pkg", "allow": ["README.md", "LICENSE"],
                       "required": ["README.md", "LICENSE"], "markers_file": "markers.txt"}, fh)

    def quiet(self, argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = rg.main(argv)
        return rc, buf.getvalue()

    def test_list_clean(self):
        rc, out = self.quiet(["list", "--config", self.cfg])
        self.assertEqual(rc, 0)
        self.assertIn("WOULD SHIP: 2", out)

    def test_list_reports_problems(self):
        with open(os.path.join(self.root, "pkg/README.md"), "w") as fh:
            fh.write("zzsecret\n")
        rc, out = self.quiet(["list", "--config", self.cfg])
        self.assertEqual(rc, 2)
        self.assertIn("README.md:1", out)

    def test_build_via_cli(self):
        out = os.path.join(self.root, "o.zip")
        self.assertEqual(self.quiet(["build", "--config", self.cfg, out])[0], 0)
        self.assertTrue(os.path.exists(out))

    def test_the_scanned_bytes_are_the_shipped_bytes(self):
        # an edit after the scan must not reach the archive
        out = os.path.join(self.root, "o.zip")
        orig = rg.problems
        def scan_then_edit(cfg, files):
            res = orig(cfg, files)
            with open(os.path.join(self.root, "pkg/README.md"), "w") as fh:
                fh.write("zzsecret leaked\n")
            return res
        rg.problems = scan_then_edit
        self.addCleanup(setattr, rg, "problems", orig)
        self.assertEqual(self.quiet(["build", "--config", self.cfg, out])[0], 0)
        import zipfile
        with zipfile.ZipFile(out) as z:
            self.assertNotIn(b"zzsecret", z.read("README.md"))

    def test_config_without_allow_refuses(self):
        import json
        with open(self.cfg, "w") as fh:
            json.dump({"root": "pkg", "allow": [], "markers_file": "markers.txt"}, fh)
        self.assertEqual(self.quiet(["build", "--config", self.cfg, os.path.join(self.root, "o.zip")])[0], 2)

    def test_markers_file_not_utf8_is_a_clean_refusal(self):
        with open(os.path.join(self.root, "markers.txt"), "wb") as fh:
            fh.write("zzsecret\n".encode("utf-16"))
        rc, out = self.quiet(["list", "--config", self.cfg])
        self.assertEqual(rc, 2)
        self.assertIn("not UTF-8", out)

    def test_entries_are_regular_files_rw_r_r(self):
        import zipfile
        out = os.path.join(self.root, "o.zip")
        self.assertEqual(self.quiet(["build", "--config", self.cfg, out])[0], 0)
        with zipfile.ZipFile(out) as z:
            for zi in z.infolist():
                self.assertEqual(zi.external_attr >> 16, 0o100644, zi.filename)

    def test_config_with_a_byte_order_mark_loads(self):
        with open(self.cfg, encoding="utf-8") as fh:
            body = fh.read()
        with open(self.cfg, "w", encoding="utf-8-sig") as fh:
            fh.write(body)
        self.assertEqual(self.quiet(["list", "--config", self.cfg])[0], 0)

    def test_unsafe_file_names_refuse(self):
        cfg = rg.load(self.cfg)
        for name in ("docs/x\\..\\evil.md", "docs/a\u0007b.md", "docs/a\u0000b.md", "docs/\u202edm.txt"):
            out = rg.problems(cfg, {"README.md": b"hi", "LICENSE": b"t", name: b"ok"})
            self.assertTrue(any("NAME contains" in o for o in out), (name, out))

    def _patched(self, name, fn):
        orig = getattr(rg, name)
        setattr(rg, name, fn)
        self.addCleanup(setattr, rg, name, orig)

    def test_crash_mid_write_leaves_nothing(self):
        out = os.path.join(self.root, "o.zip")
        self._patched("arcname", lambda cfg, rel: 1 / 0)
        self.assertEqual(self.quiet(["build", "--config", self.cfg, out])[0], 2)
        self.assertFalse(os.path.exists(out) or os.path.exists(out + ".part"))

    def test_failed_integrity_test_leaves_nothing(self):
        import zipfile
        out = os.path.join(self.root, "o.zip")
        orig = zipfile.ZipFile.testzip
        zipfile.ZipFile.testzip = lambda self_: "README.md"
        self.addCleanup(setattr, zipfile.ZipFile, "testzip", orig)
        self.assertEqual(self.quiet(["build", "--config", self.cfg, out])[0], 2)
        self.assertFalse(os.path.exists(out) or os.path.exists(out + ".part"))

    def test_unexpected_crash_is_an_instrument_failure(self):
        self._patched("manifest", lambda cfg: 1 / 0)
        rc, out = self.quiet(["list", "--config", self.cfg])
        self.assertEqual(rc, 2)
        self.assertIn("INSTRUMENT FAILURE", out)

    def test_system_byte_is_set_even_where_the_default_differs(self):
        import zipfile
        class WinInfo(zipfile.ZipInfo):
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                self.create_system = 0          # what ZipInfo defaults to on Windows
        self._patched_zip = zipfile.ZipInfo
        rg.zipfile.ZipInfo = WinInfo
        self.addCleanup(setattr, rg.zipfile, "ZipInfo", zipfile.ZipInfo if zipfile.ZipInfo is not WinInfo else self._patched_zip)
        out = os.path.join(self.root, "o.zip")
        self.assertEqual(self.quiet(["build", "--config", self.cfg, out])[0], 0)
        rg.zipfile.ZipInfo = self._patched_zip
        with zipfile.ZipFile(out) as z:
            self.assertTrue(all(i.create_system == rg.FIXED_SYSTEM for i in z.infolist()))

    def test_selftest_via_cli(self):
        self.assertEqual(self.quiet(["selftest"])[0], 0)


if __name__ == "__main__":
    unittest.main()
