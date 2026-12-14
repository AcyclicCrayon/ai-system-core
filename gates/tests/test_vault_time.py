import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import vault_time as vt  # noqa: E402

UTC = dt.timezone.utc


def u(*a):
    return dt.datetime(*a, tzinfo=UTC)


def _has_tzdata():
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo("Australia/Sydney")
        return True
    except Exception:
        return False


class Defaults(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.pop(vt.ENV_VAR, None)
        self.addCleanup(self._restore)

    def _restore(self):
        if self._old is not None:
            os.environ[vt.ENV_VAR] = self._old
        else:
            os.environ.pop(vt.ENV_VAR, None)

    def test_default_zone_is_utc(self):
        self.assertEqual(vt.now(u(2026, 1, 15, 23, 30)).hour, 23)
        self.assertEqual(vt.tz_name(), "UTC")

    def test_env_var_is_respected(self):
        os.environ[vt.ENV_VAR] = "UTC"
        self.assertEqual(vt.stamp(utc=u(2026, 1, 15, 23, 30)), "2026-01-15 23:30:00 UTC")

    def test_utc_is_accepted_in_any_case(self):
        self.assertEqual(vt.now(u(2026, 1, 15, 23, 30), tz="utc").utcoffset(), dt.timedelta(0))

    def test_etc_utc_needs_no_database(self):
        saved = sys.modules.get("zoneinfo", "absent")
        sys.modules["zoneinfo"] = None
        try:
            self.assertEqual(vt.now(u(2026, 1, 15, 9, 0), tz="Etc/UTC").hour, 9)
        finally:
            if saved == "absent":
                del sys.modules["zoneinfo"]
            else:
                sys.modules["zoneinfo"] = saved

    def test_naive_input_is_refused(self):
        with self.assertRaises(ValueError):
            vt.now(dt.datetime(2026, 1, 15, 23, 30))

    def test_default_now_is_aware(self):
        self.assertIsNotNone(vt.now().utcoffset())


@unittest.skipUnless(_has_tzdata(), "no time zone database on this machine")
class NamedZone(unittest.TestCase):
    def test_summer_and_winter_offsets_differ(self):
        # southern hemisphere: January is daylight time (UTC+11), July standard (UTC+10)
        j = vt.now(u(2026, 1, 15, 12, 0), tz="Australia/Sydney")
        s = vt.now(u(2026, 7, 15, 12, 0), tz="Australia/Sydney")
        self.assertEqual((j.hour, s.hour), (23, 22))

    def test_the_zone_can_already_be_tomorrow(self):
        # 16:30 UTC on the 15th is 01:30 on the 16th in Tokyo
        self.assertEqual(vt.today(u(2026, 1, 15, 16, 30), tz="Asia/Tokyo"),
                         dt.date(2026, 1, 16))


class Refuses(unittest.TestCase):
    def test_missing_database_refuses_instead_of_guessing(self):
        saved = sys.modules.get("zoneinfo", "absent")
        sys.modules["zoneinfo"] = None
        try:
            with self.assertRaises(vt.TimeZoneUnavailable):
                vt.now(u(2026, 1, 15, 12, 0), tz="Australia/Sydney")
        finally:
            if saved == "absent":
                del sys.modules["zoneinfo"]
            else:
                sys.modules["zoneinfo"] = saved

    def test_unknown_zone_refuses(self):
        with self.assertRaises(vt.TimeZoneUnavailable):
            vt.now(u(2026, 1, 15, 12, 0), tz="Not/AZone")


if __name__ == "__main__":
    unittest.main()
