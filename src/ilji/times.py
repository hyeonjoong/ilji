"""Days in a time zone, and time sums that count parallel work once. All sums are in seconds since 1970, so a clock change cannot bend them."""

from __future__ import annotations

from datetime import date, datetime, timedelta, tzinfo


def epoch(stamp: object) -> float | None:
    """A transcript time such as 2026-03-01T09:00:00.000Z in seconds, or None."""
    if not isinstance(stamp, str):
        return None
    try:
        t = datetime.fromisoformat(stamp)
    except ValueError:
        return None
    return t.timestamp() if t.tzinfo else None


def midnight(day: date, tz: tzinfo | None) -> float:
    """The start of a day. tz None means the time zone of this computer."""
    t = datetime(day.year, day.month, day.day)
    return (t.replace(tzinfo=tz) if tz else t.astimezone()).timestamp()


def bounds(first: date, last: date, tz: tzinfo | None) -> tuple[float, float]:
    """From the start of the first day to the start of the day after the last one. A day can have 23 or 25 hours."""
    return midnight(first, tz), midnight(last + timedelta(days=1), tz)


def local(t: float, tz: tzinfo | None) -> datetime:
    return datetime.fromtimestamp(t, tz) if tz else datetime.fromtimestamp(t).astimezone()


def spans(events: list[tuple[float, bool]], gap: float, lo: float, hi: float) -> tuple[list, list]:
    """Turn the records of one session into (person, agent) stretches of time.

    The time before a message of the person is theirs: reading and typing. All other time is the agent's.
    A pause longer than gap is left out as a whole. Stretches are cut at lo and hi.
    """
    person, agent = [], []
    events = sorted(events)
    for (a, _), (b, typed) in zip(events, events[1:], strict=False):
        if b - a > gap:
            continue
        a, b = max(a, lo), min(b, hi)
        if b > a:
            (person if typed else agent).append((a, b))
    return person, agent


def total(stretches: list[tuple[float, float]]) -> float:
    """Length of the union: a minute covered by three sessions is one minute."""
    out, end = 0.0, float("-inf")
    for a, b in sorted(stretches):
        if b > end:
            out += b - max(a, end)
            end = b
    return out
