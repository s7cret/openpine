"""Streaming historical strategy reports, in the native broker denomination."""
from contextlib import closing
from decimal import Decimal as D, localcontext

from packages.contracts.calendar import utc_datetime
from packages.simulation.broker.returns import monthly_ratios


def percent(value, base):
    return str(value * 100 / base) if base > 0 else None


class Totals:
    def __init__(self):
        self.trades = self.wins = self.losses = self.bars = 0
        self.gain = self.loss = self.fees = D(0)

    def add(self, trade):
        net = D(trade['net_profit'])
        self.trades += 1
        self.wins += net > 0
        self.losses += net < 0
        self.gain += max(net, 0)
        self.loss += max(-net, 0)
        self.fees += D(trade['commission'])
        self.bars += trade['bars']

    def values(self):
        return dict(trades=self.trades, wins=self.wins, losses=self.losses,
                    gain=str(self.gain), loss=str(self.loss), fees=str(self.fees),
                    closed=str(self.gain-self.loss), win_rate=percent(D(self.wins), self.trades),
                    profit_factor=str(self.gain/self.loss) if self.loss else None,
                    average=str((self.gain-self.loss)/self.trades) if self.trades else None,
                    mean_bars=self.bars/self.trades if self.trades else None)


class Report:
    """One forward scan. Keep only open lots and a bounded curve in memory."""

    def __init__(self, jobs, job_id):
        response = jobs.summary(job_id)
        result = response.get('result') or {}
        self.simulation = result.get('simulation') or {}
        if response['status'] != 'executed' or not self.simulation.get('journal'):
            raise ValueError('This result has no committed simulation ledger.')
        self.reader = jobs.queries
        self.snapshot = response['snapshot_sha256']
        self.job_id = job_id
        self.data = result['data']
        self.count = result['observation_count']
        policy = self.simulation['policy']
        self.initial = D(policy['initial_capital'])
        self.calculation = self.simulation.get('calculation', {})
        self.rate = self.calculation.get('risk_free_rate', 2)
        self.first = self.calculation.get('first_chart_bar', 0)
        model = self.simulation.get('execution_model', {})
        self.multiplier = D(model.get('multiplier', model.get('pointvalue', 1)))
        self.inverse = model.get('inverse', False)
        self.slip = D(policy.get('settings', {}).get('tick_size') or 0) * policy.get('slippage_ticks', 0)
        self.max_lots = self.entries = self.exits = self.partials = self.fills = 0
        self.cancelled = self.orders = 0
        self.slippage = self.max_dd = self.max_dd_pct = D(0)
        self.peak = self.initial
        self.base = self.last = self.start_time = None
        self.open = {}
        self.totals = {name: Totals() for name in ('all','long','short')}

    def unit(self, price):
        return -self.multiplier / price if self.inverse else self.multiplier * price

    def trade(self, e):
        v = e['value']
        lot = self.open[v['entry_fill_id']]
        direction = v['direction']
        qty = D(v['quantity'])
        delta = (self.unit(D(v['exit_price'])) - lot['price']) * direction
        native = 'max_runup' in v and 'max_drawdown' in v
        row = dict(v, sequence=e['sequence'], entry_time=lot['time'], exit_time=e['time'],
                   duration_ms=e['time']-lot['time'], bars=v['exit_bar']-v['entry_bar'],
                   mae=v['max_drawdown'] if native else str(-min(lot['low'],delta)*qty),
                   mfe=v['max_runup'] if native else str(max(lot['high'],delta)*qty),
                   extremes='broker' if native else 'close',
                   depth=lot['depth'], exit_order=lot.get('exit_order'))
        if not D(v.get('remaining_quantity', 0)):
            del self.open[v['entry_fill_id']]
        for name in ('all', 'long' if direction == 1 else 'short'):
            self.totals[name].add(row)
        return row

    def mark(self, e, close):
        v = e['value']
        price = self.unit(close)
        for lot in self.open.values():
            delta = (price-lot['price']) * lot['direction']
            lot['low'] = min(delta, lot['low'])
            lot['high'] = max(delta, lot['high'])
        if self.start_time is None:
            self.start_time = e['time']
            self.base = close
        equity = D(v['equity'])
        self.peak = max(self.peak, equity)
        dd = self.peak-equity
        self.max_dd = max(self.max_dd, dd)
        if self.peak > 0:
            self.max_dd_pct = max(self.max_dd_pct, dd/self.peak*100)
        self.last = dict(time=e['time'], bar=e['bar_index'], equity=str(equity),
                         balance=str(equity-D(v['unrealized'])), drawdown=str(-dd),
                         hold=str(self.initial*close/self.base) if self.base > 0 else None,
                         commission=v['commission'], position=v['position_size'])
        return self.last

    def fill(self, e, limit, trades):
        v = e['value']
        self.fills += 1
        price = D(v['price'])
        reference = price if limit else price - v['direction']*self.slip
        cost = abs(self.unit(price)-self.unit(reference))*D(v['quantity'])
        self.slippage += cost
        if trades:
            self.exits += 1
            last = trades[-1]['value']
            partial = D(last.get('position_remaining_quantity', last.get('remaining_quantity', 0))) > 0
            self.partials += partial
            role = 'partial' if partial else 'exit'
        else:
            self.entries += 1
            depth = len(self.open)+1
            self.max_lots = max(self.max_lots, depth)
            role = 'add' if depth > 1 else 'entry'
            self.open[v['fill_id']] = dict(price=self.unit(price), time=e['time'], depth=depth,
                                           low=D(0), high=D(0), direction=v['direction'])
        return dict(v, role=role, reference=str(reference), slippage=str(cost), depth=len(self.open))

    def events(self):
        reader = self.reader
        source = reader.market.source(self.snapshot)
        stream = reader.read_events(reader.objects, self.simulation['journal'])
        with closing(stream), closing(source.rows()) as bars, localcontext() as precision:
            precision.prec = 80
            # A fill can close several lots. Keep that fill and its immediate
            # journal tail until all corresponding slices have been observed.
            pending = None
            tail = []
            trigger = None
            index = -1
            for event in stream:
                kind, v = event['kind'], event['value']
                if pending and kind not in ('fill','mark','entry_trigger','protection_trigger'):
                    tail.append(event)
                    continue
                if pending:
                    trades = [r for r in tail if r['kind']=='trade']
                    fill = self.fill(pending, bool(trigger and trigger['limit']), trades)
                    if trigger:
                        fill['parent_order'] = trigger['id']
                    yield 'fill', pending, fill
                    if trigger and trigger['protection']:
                        trigger = None
                    for item in tail:
                        if item['kind'] == 'trade':
                            self.open[item['value']['entry_fill_id']]['exit_order'] = fill.get('parent_order',fill['order_id'])
                            yield 'trade', item, self.trade(item)
                        else:
                            yield item['kind'], item, item['value']
                    pending, tail = None, []
                if kind == 'mark':
                    while index < event['bar_index']:
                        bar = next(bars)
                        index += 1
                    if index >= self.first:
                        yield kind, event, self.mark(event, D(str(bar.close)))
                    trigger = None
                    continue
                if kind in ('entry_trigger','protection_trigger'):
                    protective = kind == 'protection_trigger'
                    trigger = dict(id=v['order_id'], protection=protective,
                                   limit=v.get('role') == 'limit' if protective else v['intent'].get('limit') is not None)
                if kind == 'fill':
                    if trigger and not trigger['protection'] and trigger['id'] != v['order_id']:
                        trigger = None
                    pending = event
                    continue
                yield kind, event, v

    def summary(self):
        curve = []
        step = max(1, (self.count+719)//720)

        def marks():
            for kind, event, row in self.events():
                self.cancelled += kind == 'cancelled'
                self.orders += kind == 'order'
                if kind == 'mark':
                    if not curve or event['bar_index'] % step == 0:
                        curve.append(row)
                    yield event

        ratios = monthly_ratios(marks(), str(self.initial), self.rate, self.first)
        if not curve:
            raise ValueError('No confirmed broker marks.')
        if curve[-1] != self.last:
            curve.append(self.last)
        profit = D(self.last['equity']) - self.initial
        return dict(schema_version='openpine.strategy-report.1', job_id=self.job_id,
                    symbol=self.data['symbol'], timeframe=self.data['timeframe'], snapshot=self.snapshot,
                    start=self.start_time, end=self.last['time'], initial=str(self.initial),
                    final=self.last, profit=str(profit), return_pct=percent(profit,self.initial),
                    max_dd=str(self.max_dd), max_dd_pct=str(self.max_dd_pct), rate=self.rate,
                    ratios=ratios, curve=curve, max_lots=self.max_lots, orders=self.orders,
                    cancelled=self.cancelled, fills=self.fills, entries=self.entries, exits=self.exits,
                    partials=self.partials, slippage=str(self.slippage),
                    sides={key:value.values() for key,value in self.totals.items()})

    def periods(self, group):
        key = None
        base = self.initial
        for kind, event, row in self.events():
            if kind not in ('trade', 'mark') or event['bar_index'] < self.first:
                continue
            date = utc_datetime(event['time']).date().isoformat()[:{'day':10,'month':7,'year':4}[group]]
            if key != date:
                if key is not None:
                    yield self.period(key, base, total)
                    base = D(self.period_end['equity'])
                key, total = date, Totals()
            if kind == 'trade':
                total.add(row)
            else:
                self.period_end = row
        if key is not None:
            yield self.period(key, base, total)

    def period(self, key, base, total):
        equity = D(self.period_end['equity'])
        return dict(period=key, start=str(base), equity=str(equity), profit=str(equity-base),
                    return_pct=percent(equity-base, base), **total.values())

    def rows(self, tab):
        if tab in ('day','month','year'):
            yield from self.periods(tab)
            return
        for kind, event, v in self.events():
            if kind == 'mark':
                if tab == 'curve':
                    yield v
            elif tab == 'trade' and kind == 'trade':
                yield v
            elif tab == 'journal' and kind != 'trade':
                intent = v.get('intent') or {}
                yield dict(sequence=event['sequence'], bar=event['bar_index'], time=event['time'],
                           kind=kind, role=v.get('role') or intent.get('kind'),
                           order_id=v.get('order_id'), parent_order=v.get('parent_order'),
                           entry_id=v.get('entry_id',intent.get('entry_id')),
                           exit_id=v.get('exit_id',intent.get('exit_id')), fill_id=v.get('fill_id'),
                           quantity=v.get('quantity',intent.get('quantity')),
                           direction=v.get('direction',intent.get('direction')),
                           price=v.get('price',v.get('level')), limit=v.get('limit',intent.get('limit')),
                           stop=v.get('stop',intent.get('stop')), commission=v.get('commission',v.get('amount')),
                           reference=v.get('reference'), slippage=v.get('slippage'), depth=v.get('depth'),
                           reason=v.get('reason') or v.get('basis'))
