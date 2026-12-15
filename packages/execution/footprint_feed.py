"""One distinct cursor for confirmed footprint inputs in a historical run."""

from math import isfinite

from packages.contracts import Diagnostic, OpenPineError
from packages.contracts.calendar import aligned, next_open
from packages.contracts.footprint import PROFILE, REQUEST_KEY, SOURCE_INTERVAL
from .contexts import Group

MINUTE_MS = 60_000
MAX_CHILDREN = 1440


def invalid(message):
    raise OpenPineError(Diagnostic('INPUT_INVALID','FOOTPRINT_DATA',message))


def finite(value):
    return type(value) in (int,float) and isfinite(value)


class FootprintGroup(Group):
    def __init__(self,binding,source,runtime,program,settings,tick,parent_timeframe):
        super().__init__(binding,source,'footprint',(),runtime,program,settings)
        from packages.contracts.market_prints import index
        self.prints = (source.print_windows() if hasattr(source, 'print_windows')
                       else index(getattr(source,'manifest',{}).get('provenance',{})))
        from packages.contracts import intrabar_windows
        self.lower = intrabar_windows.index(getattr(source,'manifest',{}).get('provenance',{}))
        self.tick = tick
        self.bars_seen = 0
        self.parent_timeframe = parent_timeframe
        self.parent_time = None
        self.end_time = None
        self.children = []
        self.complete_data = True
        self.previous_close = None
        self.previous_side = 0

    def begin(self,primary_time):
        if self.parent_time == primary_time:
            return
        self.parent_time = primary_time
        self.bars_seen = 0
        self.end_time = next_open(primary_time,self.parent_timeframe)
        self.children = []
        self.complete_data = True
        if self.end_time-primary_time > MAX_CHILDREN*MINUTE_MS:
            invalid('Footprint supports at most one day of one-minute input per chart bar.')

    def step(self,cancelled):
        bar = self.peek()
        if cancelled and cancelled():
            raise OpenPineError(Diagnostic('EXECUTION_CANCELLED','CANCELLED','Execution cancelled.'))
        if not aligned(bar.time,SOURCE_INTERVAL) or self.last_time is not None and bar.time <= self.last_time:
            invalid('Footprint candles must be aligned and strictly chronological.')
        if self.last_time is None or bar.time-self.last_time != MINUTE_MS:
            self.previous_close = None
            self.previous_side = 0
        lower = self.lower.get(bar.time)
        if lower:
            from packages.contracts.intrabar_windows import checked
            for _, op, high, low, close, volume in checked(bar, lower, SOURCE_INTERVAL):
                self.direction(op, close)
                if self.parent_time <= bar.time < self.end_time:
                    self.children.append((low, high, close, volume, self.previous_side))
            if self.parent_time <= bar.time < self.end_time:
                self.bars_seen += 1
        else:
            self.minute(bar)
        self.cursor += 1
        self.last_time = bar.time
        self.next = None

    def direction(self, opening, close):
        if finite(opening) and finite(close):
            if opening != close:
                self.previous_side = int(close < opening)
            elif self.previous_close is not None and close != self.previous_close:
                self.previous_side = int(close < self.previous_close)
            self.previous_close = close
        else:
            self.previous_close = None
            self.previous_side = 0

    def minute(self, bar):
        opening, close = bar.open, bar.close
        self.direction(opening, close)
        if self.parent_time <= bar.time < self.end_time:
            self.bars_seen += 1
            prices = (bar.low,bar.high,opening,close,bar.volume)
            if not all(map(finite,prices)) or bar.volume < 0 or (
                    bar.low > min(opening,close) or bar.high < max(opening,close)):
                self.complete_data = False
            elif rows := self.prints.get(bar.time):
                from packages.contracts.market_prints import checked
                for _,price,amount,side in checked(bar,rows,SOURCE_INTERVAL):
                    self.children.append((price,price,price,amount,int(side=='sell')))
            else:
                self.children.append((bar.low,bar.high,close,bar.volume,self.previous_side))

    def values(self,before,primary_time):
        expected = (self.end_time-self.parent_time)//MINUTE_MS
        complete = self.complete_data and self.bars_seen == expected
        return {REQUEST_KEY:(self.tick,tuple(self.children) if complete else ())}

    def checkpoint(self,*,streaming=False):
        return {**super().checkpoint(streaming=streaming),'profile':PROFILE,
                'previous_close':self.previous_close,'previous_side':self.previous_side}

    def restore(self,state):
        if (type(state) is not dict or state.get('profile') != PROFILE
                or type(state.get('previous_side')) is not int or state['previous_side'] not in (0,1)
                or 'previous_close' not in state or state['previous_close'] is not None and not finite(state['previous_close'])
                or state['previous_close'] is None and state['previous_side'] != 0
                or not state.get('cursor') and state['previous_close'] is not None):
            raise ValueError('Invalid footprint cursor checkpoint.')
        super().restore({k:v for k,v in state.items() if k not in ('profile','previous_close','previous_side')})
        self.previous_close = state['previous_close']
        self.previous_side = state['previous_side']
