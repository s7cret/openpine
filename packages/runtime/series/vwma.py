"""Modern VWMA as the ratio of two independently sampled SMA windows."""

import copy
import math

from packages.runtime.history import LIMIT
from packages.runtime.series import KernelError
from packages.runtime.sma_checkpoint import export_prefixes, restore_prefixes
from .basic import SMAState
from .dynamic_windows import COUNT_LIMIT, bound


KIND = 'vwma.modern'
OPERATIONS = ('signals.vwma','swindow.vwma')


class VWMAState:
    def __init__(self, budget, horizon):
        budget.preflight(2,'exact')
        self.budget, self.calls = budget, 0
        self.weighted = SMAState(budget,horizon)
        self.volume = SMAState(budget,horizon)

    @property
    def horizon(self):
        return self.weighted.prefixes.capacity-1

    def update(self, volume, weighted, length):
        if self.calls>=COUNT_LIMIT:
            raise KernelError('WINDOW_COUNT','VWMA call count exceeds int64.','rule.dynamic-signals.count')
        demanded = sum(sample is not None and state.prefixes.count<state.prefixes.capacity
                       for state,sample in ((self.weighted,weighted),(self.volume,volume)))
        self.budget.preflight(demanded,'exact')
        numerator = self.weighted.update(weighted,length)
        denominator = self.volume.update(volume,length)
        self.calls += 1
        if numerator is None or not denominator:
            return None
        result = numerator/denominator
        if not math.isfinite(result):
            raise KernelError('SIGNAL_VALUE_RANGE','VWMA ratio exceeds the finite range.','rule.signals.numeric')
        return result


def run(arguments,context,*,changing):
    volume,source,length = arguments
    if not changing and (type(length) is not int or not 1<=length<=LIMIT):
        raise KernelError('SIGNAL_PARAMETER','Signal length is outside its bounded integer range.','rule.signals.parameter')
    bound(length,context.history_capacity)
    if volume is not None and volume<0:
        raise KernelError('SIGNAL_VOLUME','VWMA volume must be nonnegative.','rule.signals.volume')
    weighted = None if source is None or volume is None else source*volume
    if weighted is not None and not math.isfinite(weighted):
        raise KernelError('SIGNAL_VALUE_RANGE','VWMA weighted sample exceeds the finite range.','rule.signals.numeric')
    state = context.state(KIND,lambda:VWMAState(context.budget,context.history_capacity))
    return state.update(volume,weighted,length)


def export_vwma(state):
    def row(mean):
        return dict(count=mean.count,total=mean.total,prefixes=export_prefixes(mean))

    return dict(calls=state.calls,weighted=row(state.weighted),volume=row(state.volume))


def restore_vwma(value,budget,updates,horizon):
    def require(valid):
        if not valid:
            raise ValueError('Invalid modern VWMA checkpoint.')

    require(type(value) is dict and value.keys()=={'calls','weighted','volume'})
    calls = value['calls']
    require(type(calls) is int and 1<=calls<=min(updates,COUNT_LIMIT))
    result = object.__new__(VWMAState)
    result.budget, result.calls = budget,calls
    for name in ('weighted','volume'):
        mean = value[name]
        require(type(mean) is dict and mean.keys()=={'count','total','prefixes'})
        count,total,prefixes = mean['count'],mean['total'],mean['prefixes']
        require(type(count) is int and 0<=count<=calls)
        require(type(total) is int and total.bit_length()<=4096)
        state = object.__new__(SMAState)
        state.count,state.total = count,total
        state.prefixes = restore_prefixes(prefixes,budget,horizon+1,count,total)
        if name=='volume':
            require(prefixes['anchor']>=0 and all(item>=0 for item in prefixes['samples']))
        setattr(result,name,state)
    require(result.weighted.count<=result.volume.count)
    return result


def fork_vwma(state,budget):
    from packages.runtime.rollback import RingOverlay

    result = copy.copy(state)
    result.budget = budget
    result.weighted,result.volume = copy.copy(state.weighted),copy.copy(state.volume)
    result.weighted.prefixes = RingOverlay(state.weighted.prefixes,budget)
    result.volume.prefixes = RingOverlay(state.volume.prefixes,budget)
    return result
