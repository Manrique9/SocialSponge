from datetime import datetime, timedelta, timezone

_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
               "October", "November", "December"]


def parse_dt(iso: str) -> datetime:
    """Backend sends UTC with a trailing Z; return it in the device's local time zone."""
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone()


def to_utc_iso(dt: datetime) -> str:
    """Local (naive or aware) datetime -> ISO string in UTC with Z, for the API."""
    if dt.tzinfo is None:
        dt = dt.astimezone()  # naive values are interpreted as local time
    return dt.astimezone(timezone.utc).replace(tzinfo=None).isoformat() + "Z"


def local_day_start_utc(d) -> str:
    """UTC ISO string for local midnight at the start of date `d` (for day-range API queries)."""
    return to_utc_iso(datetime(d.year, d.month, d.day))


def _time(dt: datetime) -> str:
    hour = dt.hour % 12 or 12
    period = "AM"
    if dt.hour >= 12:
        period = "PM"
    return f"{hour}:{dt.minute:02d} {period}"


def fmt_time(dt: datetime) -> str:
    return _time(dt)


def fmt_date(dt) -> str:
    return f"{_MONTHS[dt.month - 1]} {dt.day}, {dt.year}"


def when_short(iso: str) -> str:
    """'Sat, Sep 20 • 2:00 PM'"""
    d = parse_dt(iso)
    return f"{_DAYS[d.weekday()]}, {_MONTHS[d.month - 1]} {d.day} • {_time(d)}"


def when_long(start_iso: str, end_iso: str | None) -> str:
    """'Sat, Sep 20, 2026 • 2:00 – 4:00 PM'"""
    s = parse_dt(start_iso)
    out = f"{_DAYS[s.weekday()]}, {_MONTHS[s.month - 1]} {s.day}, {s.year} • "
    if not end_iso:
        return out + _time(s)
    e = parse_dt(end_iso)
    if s.date() == e.date() and (s.hour < 12) == (e.hour < 12):
        return out + f"{s.hour % 12 or 12}:{s.minute:02d} – {_time(e)}"
    return out + f"{_time(s)} – {_time(e)}"


def day_short(iso: str) -> str:
    d = parse_dt(iso)
    return f"{_DAYS[d.weekday()]}, {_MONTHS[d.month - 1]} {d.day}"


def relative_time(iso: str) -> str:
    secs = (datetime.now(timezone.utc) - datetime.fromisoformat(iso.replace("Z", "+00:00"))).total_seconds()
    if secs < 60:
        return "now"
    if secs < 3600:
        return f"{int(secs // 60)}m"
    if secs < 86400:
        return f"{int(secs // 3600)}h"
    return f"{int(secs // 86400)}d"


def is_happening_now(ev: dict) -> bool:
    now = datetime.now(timezone.utc)
    start = datetime.fromisoformat(ev["starts_at"].replace("Z", "+00:00"))
    if ev.get("ends_at"):
        end = datetime.fromisoformat(ev["ends_at"].replace("Z", "+00:00"))
    else:
        end = start + timedelta(hours=2)  # no end time: assume 2h
    return start <= now <= end


def initials(name: str) -> str:
    parts = [p for p in name.replace("_", " ").replace(".", " ").split() if p]
    letters = ""
    for part in parts[:2]:
        letters += part[0]
    if not letters:
        letters = "?"
    return letters.upper()


def money(cents: int) -> str:
    if cents == 0:
        return "Free"
    return f"${cents / 100:,.2f}"


def distance_label(km: float | None) -> str:
    if km is None:
        return ""
    miles = km / 1.609344
    if miles >= 0.1:
        return f"{miles:.1f} mi away"
    return "Right here"
