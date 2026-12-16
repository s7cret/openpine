"""Bounded diagnostics, independent of persistence or correction decisions."""
from collections import Counter,deque
from math import isfinite
from statistics import median
from packages.contracts.calendar import next_open
from packages.contracts.market_schedule import MarketSchedule


def audit(rows,timeframe,*,schedule=None,price_jump=.25,volume_multiple=20,as_of=None,derived=False):
    if not 0<price_jump<=100 or not 1<volume_multiple<=100000:raise ValueError('Invalid anomaly thresholds.')
    cal=MarketSchedule.from_payload(schedule,timeframe) if schedule else None
    counts=Counter()
    examples=[]
    volumes=deque(maxlen=31)
    prev=None
    total=bad=missing=0
    for row in rows:
        total+=1
        issues=[]
        if prev:
            if row.time<=prev.time:issues.append('duplicate' if row.time==prev.time else 'order')
            else:
                start=next_open(prev.time,timeframe)
                if start<row.time and not derived:
                    from .coverage import count_slots
                    gaps=sum(count_slots(a,b,timeframe) for a,b,o in cal.segments(start,row.time) if o) if cal else count_slots(start,row.time,timeframe)
                    if gaps:
                        missing+=gaps
                        issues.append('gap')
            if prev.close and row.close is not None and abs(row.close/prev.close-1)>price_jump:issues.append('price_jump')
        values=(row.open,row.high,row.low,row.close)
        if not all(v is not None and isfinite(v) for v in values) or not row.low<=min(row.open,row.close)<=max(row.open,row.close)<=row.high:
            issues.append('ohlc')
        if row.volume is not None:
            if not isfinite(row.volume) or row.volume<0:issues.append('volume')
            elif row.volume:
                if len(volumes)>=5 and row.volume>median(volumes)*volume_multiple:issues.append('volume_spike')
                volumes.append(row.volume)
        if issues:
            counts.update(issues)
            bad+=1
            if len(examples)<100:examples.append(dict(time_ms=row.time,flags=issues))
        prev=row
    if not total:counts['empty']=1
    if as_of is not None and prev and next_open(next_open(prev.time,timeframe),timeframe)<as_of:counts['stale']=1
    score=round(100*max(0,total-bad-counts['stale'])/max(1,total+missing),4)
    return dict(rows=total,affected=bad,missing=missing,score=score,counts=dict(counts),examples=examples)


def compare(left,right,tolerance=1e-8):
    if not 0<=tolerance<=1:raise ValueError('Expected a relative tolerance.')
    a,b=iter(left),iter(right)
    x,y=next(a,None),next(b,None)
    total=diff=0
    examples=[]
    while x or y:
        total+=1
        if not y or x and x.time<y.time:
            t,fields=x.time,['missing_right']
            x=next(a,None)
        elif not x or y.time<x.time:
            t,fields=y.time,['missing_left']
            y=next(b,None)
        else:
            t=x.time
            fields=[]
            for field in ('open','high','low','close','volume'):
                u,v=getattr(x,field),getattr(y,field)
                if u!=v and (u is None or v is None or abs(u-v)>tolerance*max(1e-12,abs(u),abs(v))):fields.append(field)
            x,y=next(a,None),next(b,None)
        if fields:
            diff+=1
            if len(examples)<100:examples.append(dict(time_ms=t,fields=fields))
    return dict(total=total,differences=diff,examples=examples)
