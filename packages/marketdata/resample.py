"""Aggregate immutable bars using declared exchange sessions or local civil boundaries."""
from datetime import timedelta
from math import fsum
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from packages.contracts.calendar import timeframe, utc_milliseconds, utc_datetime, floor_open
from packages.contracts.model import HistoricalBar
from packages.contracts.market_schedule import MarketSchedule


def calendar_window(t,period,zone):
    d=utc_datetime(t).astimezone(zone).replace(hour=0,minute=0,second=0,microsecond=0,fold=0)
    if period=='W':d-=timedelta(days=d.weekday())
    if period=='M':
        d=d.replace(day=1)
        end=(d+timedelta(days=32)).replace(day=1)
    else:end=d+timedelta(days=7 if period=='W' else 1)
    return utc_milliseconds(d),utc_milliseconds(end)


def build(source,target,zone='UTC',sessions=None,*,allow_partial=False):
    """Emit complete buckets only by default. Never fill gaps with synthetic prices."""
    lower=timeframe(source.identity.timeframe)
    timeframe(target)
    if not lower.isdigit() or target.isdigit() and (int(target)<=int(lower) or int(target)%int(lower)):
        raise ValueError('Use a smaller minute source dividing the target.')
    if type(allow_partial)!=bool or type(zone)!=str:raise ValueError('Invalid bucket options.')
    try:tz=ZoneInfo(zone)
    except (ValueError,ZoneInfoNotFoundError) as exc:raise ValueError('Invalid timezone.') from exc
    step=int(lower)*60000
    if sessions is None:sessions=source.manifest['provenance'].get('market_schedule')
    intervals=None
    if sessions is not None:
        schedule=MarketSchedule.from_payload(sessions,lower)
        intervals=tuple(zip(schedule.boundaries[::2],schedule.boundaries[1::2]))
    width=int(target)*60000 if target.isdigit() else None
    index=0
    def windows():
        nonlocal index
        for row in source.rows():
            t=row.time
            if t%step:raise ValueError('Lower bar off grid.')
            if intervals is not None:
                while index<len(intervals) and t>=intervals[index][1]:index+=1
                if index==len(intervals) or t<intervals[index][0]:raise ValueError('Bar outside schedule.')
                opening,close=intervals[index]
                if width:
                    a=opening+((t-opening)//width)*width
                    b=min(a+width,close)
                    yield a,(b-a)//step,row
                else:
                    # Overnight sessions belong to the civil date of their close.
                    a,_=calendar_window(close-1,target,tz)
                    yield a,None,row
            elif width:
                yield floor_open(t,target),width//step,row
            else:
                a,b=calendar_window(t,target,tz)
                if a%step or b%step:raise ValueError('Source grid crosses civil boundary.')
                yield a,(b-a)//step,row
    grouped={}
    if intervals is not None and not width:
        for a,b in intervals:
            label,_=calendar_window(b-1,target,tz)
            if label not in grouped:grouped[label]=[a,0]
            grouped[label][1]+=(b-a)//step
    from itertools import groupby
    for label,items in groupby(windows(),key=lambda x:x[0]):
        bars=[]
        for _,expected,row in items:
            if None in (row.open,row.high,row.low,row.close):raise ValueError('Expected OHLC bars.')
            bars.append(row)
        if label in grouped:label,expected=grouped[label]
        if len(bars)!=expected and not allow_partial:continue
        volume=None if any(r.volume is None for r in bars) else fsum(r.volume for r in bars)
        yield HistoricalBar(label,bars[-1].close,bars[0].open,max(r.high for r in bars),min(r.low for r in bars),volume)
