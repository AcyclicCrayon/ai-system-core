"""One definition of "what time and day is it" for every script.

Scripts that each ask the host clock disagree with each other as soon as the host runs in a
different time zone from the person (a cloud machine on UTC, a laptop on local time). The
symptom is a log stamped with the wrong date near midnight.

So every script asks this module instead. The zone comes from the VAULT_TZ environment
variable (an IANA name such as "Europe/London"), defaulting to UTC.

If the zone is not UTC and no time zone database is available, this module REFUSES
(TimeZoneUnavailable) rather than guessing an offset. A guessed offset is right for half the
year and silently wrong for the other half. Install the `tzdata` package to fix it.

Elapsed time (now minus a timestamp) does not need this module; only wall-clock questions do.
"""
import datetime as _dt
import os

ENV_VAR = "VAULT_TZ"
DEFAULT_TZ = "UTC"


class TimeZoneUnavailable(RuntimeError):
    """The configured zone cannot be resolved on this machine."""


def tz_name():
    return os.environ.get(ENV_VAR) or DEFAULT_TZ


def zone(name=None):
    name = name or tz_name()
    if name.upper() in ("UTC", "ETC/UTC"):
        return _dt.timezone.utc
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception as e:  # ImportError, ZoneInfoNotFoundError, missing tzdata
        raise TimeZoneUnavailable(
            f"cannot resolve time zone {name!r} ({e.__class__.__name__}). "
            f"Install the 'tzdata' package or set {ENV_VAR}=UTC. Refusing to guess an offset."
        ) from e


def now(utc=None, tz=None):
    """Aware wall-clock time in the configured zone. `utc` must be aware if given."""
    if utc is None:
        utc = _dt.datetime.now(_dt.timezone.utc)
    elif utc.tzinfo is None:
        raise ValueError("now() needs an aware datetime; a naive one has no instant")
    return utc.astimezone(zone(tz))


def today(utc=None, tz=None):
    """The calendar day in the configured zone."""
    return now(utc, tz).date()


def stamp(fmt="%Y-%m-%d %H:%M:%S", utc=None, tz=None):
    """e.g. '2026-01-15 21:40:00 GMT' - with the zone name the database gives (some zones
    have only a numeric one, such as '-03')."""
    t = now(utc, tz)
    return t.strftime(fmt) + " " + (t.tzname() or "")
