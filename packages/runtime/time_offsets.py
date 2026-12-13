"""Observed timestamps and bounded schedule or continuous projections for time calls."""

from dataclasses import replace
from packages.contracts.calendar import canonical_timeframe, utc_datetime
from packages.contracts.computed_targets import evaluate as frozen_target
from packages.contracts.context_ir import ir_nodes
from packages.contracts.model import CallIR
from packages.contracts.trading_sessions import (
    CALENDAR_ABI, FUTURE_LIMIT, PAST_LIMIT, period_choices,
)
from packages.runtime.history import Ring
from packages.runtime.pine_period import period_unit
from packages.runtime.trading_sessions import error, evaluate as evaluate_session, forecast, scheduled_bounds


CHART = '@chart'


def plan(program, settings, environment):
    """Resolve the periods before observing the first candle or restoring a run."""
    primary = {'timeframe': environment.timeframe, 'symbol': environment.symbol}
    capacities = {CHART: PAST_LIMIT}
    for node in ir_nodes(program.statements):
        if not isinstance(node, CallIR):
            continue
        for target in period_choices(program,node):
            requested, _ = frozen_target(program, target, settings, allow_primary=True, primary=primary)
            period = interval(primary['timeframe'], requested)
            # Both offsets may independently traverse 5000 observed entries.
            key = CHART if period == primary['timeframe'] else period
            capacities[key] = 2 * PAST_LIMIT
    return capacities


def interval(chart, requested):
    try:
        period = requested or chart
        period_unit(period)
        return period[1:] if period in ('1D','1W','1M') else period
    except ValueError as cause:
        raise error('SESSION_TIMEFRAME', 'Use a valid Pine period.') from cause


def new_history(program, settings, environment, budget, owner):
    return {key: Ring(budget, capacity, 'value', f'{owner} / time offsets / {key}')
            for key, capacity in plan(program, settings, environment).items()}


def bucket_open(stamp, period, schedule):
    bounds = scheduled_bounds(stamp, period, schedule)
    if bounds is None:
        raise ValueError('Timestamp outside pinned opening intervals.')
    return bounds[0]


def commit(rings, stamp, schedule=None):
    rings[CHART].append(stamp)
    for period, ring in rings.items():
        if period != CHART:
            opening = bucket_open(stamp, period, schedule)
            if opening != ring.ago(0):
                ring.append(opening)


def past(ring, anchor, distance):
    """Find the nth observed opening strictly before the anchor."""
    lo, hi = 0, min(ring.count, ring.capacity)
    while lo < hi:
        middle = (lo + hi) // 2
        if ring.ago(middle) < anchor:
            hi = middle
        else:
            lo = middle + 1
    return ring.ago(lo + distance - 1)


def calendar_distance(start, end, period):
    unit, width = period_unit(period)
    if unit == 'M':
        left, right = utc_datetime(start), utc_datetime(end)
        return ((right.year - left.year) * 12 + right.month - left.month) // int(period[:-1] or '1')
    return (end - start) // width


def evaluate(arguments, context, *, closing):
    stamp, chart, requested, session, zone, chart_offset, *target_offsets = arguments
    target_offset = target_offsets[0] if target_offsets else 0
    if chart_offset is None or target_offset is None:
        return None
    if any(type(offset) is not int or not -FUTURE_LIMIT <= offset <= PAST_LIMIT
           for offset in (chart_offset, target_offset)):
        raise error('TIME_OFFSET_RANGE', 'Time offsets must be integers in -500..5000.')

    chart = canonical_timeframe(chart)
    timestamp = stamp
    if chart_offset > 0:
        timestamp = context.time_offsets[CHART].ago(chart_offset - 1)
        if timestamp is None:
            return None
    schedule = context.market_schedule
    if chart_offset < 0:
        timestamp = forecast(stamp, chart, -chart_offset, schedule)
        if timestamp is None:
            return None

    def observed(value):
        return evaluate_session((value, chart, requested, session, zone),
                                replace(context, overload_id=context.overload_id + CALENDAR_ABI), closing=closing)

    if not target_offset:
        return observed(timestamp)

    period = interval(chart, requested)
    anchor = bucket_open(timestamp, period, schedule)
    if target_offset < 0:
        anchor = forecast(timestamp, period, -target_offset, schedule)
        if anchor is None:
            return None
    else:
        current = bucket_open(stamp, period, schedule)
        if anchor > current:
            if schedule is None:
                projected = calendar_distance(current, anchor, period)
                if target_offset < projected:
                    return observed(forecast(current, period, projected-target_offset, schedule))
            else:
                # The chart forecast is bounded by 500 bars. Avoid materializing
                # every second between them; traverse at most the offset count.
                from bisect import bisect_left
                edges = schedule.boundaries
                while anchor > current and target_offset:
                    edge = bisect_left(edges, anchor)
                    prior = (edges[edge-1] if edge % 2 == 0 else anchor) - 1
                    anchor = bucket_open(prior, period, schedule)
                    target_offset -= 1
                if not target_offset:
                    return observed(anchor)
                projected = 0
            if target_offset == projected:
                return observed(current)
            target_offset -= projected
            anchor = current
        key = CHART if period == chart else period
        if key not in context.time_offsets:
            raise error('TIME_OFFSET_TARGET', 'The selected interval is outside the frozen schedule.')
        anchor = past(context.time_offsets[key], anchor, target_offset)
        if anchor is None:
            return None
    if anchor < 0:
        return anchor + period_unit(period)[1] if closing else anchor
    return observed(anchor)
