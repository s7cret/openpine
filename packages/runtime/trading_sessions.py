"""Translate a physical bar to a session or exchange-calendar bucket."""

from bisect import bisect_left, bisect_right
from datetime import UTC, datetime, time, timedelta
from functools import lru_cache

from packages.contracts.calendar import UTC_DAY_MS, UTC_EPOCH, utc_datetime, utc_milliseconds
from packages.contracts.trading_sessions import DAY, parse_session
from packages.runtime.series import KernelError
from packages.runtime.pine_period import period_bounds, period_unit
from packages.runtime.time_format import TimeFormatError, load_zone, wall_instants


def error(code, message):
    return KernelError(code, message, 'rule.environment')


@lru_cache(maxsize=1024)
def local_boundary(day, minute, zone, closing=False):
    """Cover both copies of a repeated hour, carry missing wall times forward."""
    wall = datetime.combine(day, time()) + timedelta(minutes=minute)
    matches = wall_instants(wall, zone)
    if matches:
        return utc_milliseconds((max if closing else min)(matches))
    return utc_milliseconds(wall.replace(tzinfo=zone, fold=0).astimezone(UTC))


def _calendar_edge(edges, boundary):
    """An uninterrupted overnight window of at most 24 h belongs to its closing day."""
    i = bisect_left(edges, boundary)
    if i % 2 and edges[i] > boundary and edges[i] - edges[i-1] <= UTC_DAY_MS:
        return edges[i-1]
    return boundary


def scheduled_bounds(stamp, period, schedule):
    """Half-open physical interval. Closed days never generate phantom buckets."""
    if schedule is None:
        return period_bounds(stamp, period)
    edges = schedule.boundaries
    i = bisect_right(edges, stamp)
    if not i % 2:
        return None
    start, stop = edges[i-1:i+1]
    unit, width = period_unit(period)
    if unit not in ('D','W','M'):
        opening = start + (stamp - start) // width * width
        return opening, min(stop, opening + width)
    first, last = period_bounds(stop-1 if stop-start <= UTC_DAY_MS else stamp, period)
    first = _calendar_edge(edges, first)
    last = _calendar_edge(edges, last)
    left = bisect_right(edges, first)
    right = bisect_left(edges, last)
    return (first if left % 2 else edges[left], last if right % 2 else edges[right-1])


def forecast(stamp, period, distance, schedule):
    """Move forward over open exchange buckets. The finite schedule is authoritative."""
    if schedule is None:
        from .pine_period import shift_period
        return shift_period(stamp, period, distance)
    edges = schedule.boundaries
    for _ in range(distance):
        bounds = scheduled_bounds(stamp, period, schedule)
        if bounds is None:
            return None
        stamp = bounds[1]
        i = bisect_right(edges, stamp)
        if i == len(edges):
            return None
        if not i % 2:
            stamp = edges[i]
    return stamp


def evaluate(arguments, context, *, closing):
    stamp, chart_period, requested, session, *timezone = arguments
    period = requested or chart_period
    try:
        unit, width = period_unit(period)
    except ValueError as cause:
        raise error('SESSION_TIMEFRAME', 'Use a valid Pine period.') from cause
    name = timezone[0] if timezone else 'UTC'
    if type(name) is not str or not 1 <= len(name) <= 128:
        raise error('SESSION_ZONE', 'A time zone of 1 to 128 characters is required.')
    try:
        zone = load_zone(name)
    except TimeFormatError as cause:
        raise error('SESSION_ZONE', str(cause)) from cause
    if session in ('', '24x7'):
        # The timezone argument describes session hours. Default sessions use
        # the pinned exchange calendar. Explicit 24x7 uses continuous time.
        schedule = context.market_schedule if not session else None
        try:
            bounds = scheduled_bounds(stamp, period, schedule)
            return bounds[int(closing)] if bounds else None
        except ValueError as cause:
            raise error('SESSION_TIMEFRAME', 'Calendar bucket outside the UTC range.') from cause
    try:
        windows, days = parse_session(session, weekdays_only=context.language_version < 5)
    except ValueError as cause:
        raise error('SESSION_STRING', str(cause)) from cause
    day = utc_datetime(stamp).astimezone(zone).date()
    # Membership uses actual instants, not wall-clock minutes. The second copy
    # of 01:15 therefore remains inside a 00:30-01:30 autumn window.
    for start, end in windows:
        overnight = start > 0 and end >= DAY
        for anchor in ((day - timedelta(days=1), day) if overnight else (day,)):
            trading_day = anchor + timedelta(days=overnight)
            if (trading_day.weekday()+1) % 7 + 1 not in days:
                continue
            first = local_boundary(anchor, start, zone)
            last = local_boundary(anchor, end, zone, True)
            if not first <= stamp < last:
                continue
            if unit == 'D' and width == UTC_DAY_MS:
                return last if closing else first
            if unit in ('D', 'W', 'M'):
                # Use the first and last eligible local session in the bucket.
                left, right = period_bounds(utc_milliseconds(datetime.combine(trading_day, time(), UTC)),period)
                edge = (UTC_EPOCH + timedelta(milliseconds=right - 1 if closing else left)).date()
                for _ in range(7):
                    if (edge.weekday()+1)%7 + 1 in days:
                        break
                    edge += timedelta(days=-1 if closing else 1)
                borders = [local_boundary(edge-timedelta(days=(a>0 and b>=DAY)), b if closing else a, zone, closing)
                           for a,b in windows]
                return (max if closing else min)(borders)
            opening = first + (stamp - first) // width * width
            return min(opening + width, last) if closing else opening
    return None
