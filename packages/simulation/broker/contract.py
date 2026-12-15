"""Opt-in next-open, fixed contract sizing in settlement currency.

Settlement ownership precedes tied opening fills. A delayed receipt cannot
change a previous Pine evaluation, even if the position has since closed.
"""
from decimal import Decimal, localcontext

from packages.contracts.calendar import aligned, next_open
from packages.contracts.market import InstrumentKey, timestamp
from packages.contracts.trading import BrokerPolicy, decimal_text
from packages.contracts.wire import digest
from . import Broker

PROFILE = 'openpine.fixed-contract.1'


def validate_contract(c, identity):
    fields = {'profile', 'symbol', 'inverse', 'multiplier', 'settlements', 'as_of', 'start', 'stop'}
    if (type(c) is not dict or c.keys() != fields or c['profile'] != PROFILE
            or c['symbol'] != identity.symbol or type(c['inverse']) is not bool
            or not all(timestamp(c[k]) for k in ('as_of', 'start', 'stop'))
            or c['start'] > identity.first_ms or c['stop'] < next_open(identity.last_ms, identity.timeframe)
            or c['as_of'] < c['stop'] or type(c['settlements']) is not list or len(c['settlements']) > 256):
        raise ValueError('Expected a closed contract window and at most 256 funding settlements.')
    key = InstrumentKey.from_pine(c['symbol'])
    if key.price_kind != 'trade' or key.market not in ('linear', 'inverse', 'swap', 'usdm', 'coinm'):
        raise ValueError('Select native perpetual contract candles.')
    if key.market != 'swap' and c['inverse'] != (key.market in ('inverse', 'coinm')):
        raise ValueError('Settlement mode disagrees with the instrument.')
    decimal_text(c['multiplier'], positive=True)
    previous = c['start']-1
    for row in c['settlements']:
        if (type(row) is not dict or not {'time_ms','received_at','rate'} <= row.keys()
                <= {'time_ms','received_at','rate','price'} or not timestamp(row['time_ms'])
                or not previous < row['time_ms'] < c['stop'] or not timestamp(row['received_at'])
                or row['received_at'] > c['as_of']):
            raise ValueError('Invalid or ambiguous funding settlement.')
        decimal_text(row['rate'])
        if 'price' in row:
            decimal_text(row['price'], positive=True)
        previous = row['time_ms']


class ContractBroker(Broker):
    """Use a signed unit value for P&L, and its magnitude for fees and funding."""
    def __init__(self, policy, identity, contract, chart):
        if type(policy) is not BrokerPolicy or policy.profile_id != 'openpine.market-broker.1':
            raise ValueError('Contract execution supports only basic, fixed-size market orders.')
        validate_contract(contract, chart)
        self.profile_hash = digest(contract)
        super().__init__(policy, digest([identity, self.profile_hash, chart.timeframe]))
        self.timeframe = chart.timeframe
        self.scale = Decimal(str(contract['multiplier']))
        self.inverse = contract['inverse']
        self.settlements = [r for r in contract['settlements'] if chart.first_ms <= r['time_ms']
                            < next_open(chart.last_ms, chart.timeframe)]
        self.schedule = []
        for i, row in enumerate(self.settlements):
            self.schedule.append((row['time_ms'], 0, i))
            self.schedule.append((max(row['time_ms'], row['received_at']), 1, i))
        self.schedule.sort()
        self.cursor = 0
        self.pending_rates = {}
        self.funding = Decimal(0)

    def contract_model(self):
        return dict(profile=PROFILE, contract_sha256=self.profile_hash, multiplier=self.text(self.scale),
                    inverse=self.inverse, settlement_unit='base' if self.inverse else 'quote',
                    margin='not_modeled', settlement='before_tied_open_fills', visibility='receipt_before_bar_end')

    def unit_value(self, price):
        return (-self.scale/price if self.inverse else self.scale*price).quantize(Decimal('1e-24'))

    def quantity(self):
        return Decimal(self.position['quantity'])*self.position['direction'] if self.position else Decimal(0)

    def begin(self, index, time, open_price, close_price):
        if not aligned(time, self.timeframe):
            raise ValueError('Contract bars require aligned UTC opens.')
        with localcontext() as context:
            context.prec = 80
            prior = self.quantity()
            super().begin(index, time, open_price, close_price)
            end = next_open(time, self.timeframe)
            payments = []
            while self.cursor < len(self.schedule) and self.schedule[self.cursor][0] < end:
                _, posting, i = self.schedule[self.cursor]
                row = self.settlements[i]
                if not posting:
                    held = prior if row['time_ms'] <= time else self.quantity()
                    price = decimal_text(row.get('price', open_price), positive=True)
                    self.pending_rates[str(i)] = [self.text(held), price]
                else:
                    position, price = self.pending_rates.pop(str(i))
                    if Decimal(position):
                        amount = self.money(-Decimal(position)*abs(self.unit_value(Decimal(price)))*Decimal(str(row['rate'])))
                        self.funding += amount
                        payments.append(dict(**row, position=position, valuation_price=price,
                                             source='provided' if 'price' in row else 'bar_open', amount=self.text(amount)))
                self.cursor += 1
            if payments:
                self.event('funding', dict(payments=payments), index, time)
            return self.views()

    def views(self):
        stats = self.statistics()
        return dict(position_size=float(stats['position_size']), equity=float(stats['equity']),
                    position_avg_price=float(self.position['price']) if self.position else None)

    def statistics(self):
        with localcontext() as context:
            context.prec = 80
            stats = super().statistics()
            qty = self.quantity()
            pnl = qty*(self.unit_value(self.mark)-self.unit_value(Decimal(self.position['price']))) if qty else Decimal(0)
            balance = Decimal(self.policy.initial_capital)+self.realized-self.fees+self.funding
            stats.update(cash=self.text(self.money(balance)), equity=self.text(self.money(balance+pnl)),
                         unrealized=self.text(self.money(pnl)), funding=self.text(self.funding),
                         contract_sha256=self.profile_hash, pending_funding_sha256=digest(self.pending_rates))
            return stats

    def checkpoint(self):
        with localcontext() as context:
            context.prec = 80
            state = super().checkpoint()
            return dict(state, funding=self.text(self.funding), pending_rates=self.pending_rates.copy())

    def restore(self, state, *, count, last_time, sites):
        state = dict(state)
        funding = state.pop('funding', None)
        pending = state.pop('pending_rates', None)
        if type(funding) is not str or decimal_text(funding) != funding or type(pending) is not dict:
            raise ValueError('Invalid funding checkpoint.')
        end = next_open(last_time, self.timeframe)
        self.cursor = sum(t < end for t, _, _ in self.schedule)
        expected = {str(i) for i, r in enumerate(self.settlements) if r['time_ms'] < end <= r['received_at']}
        if pending.keys() != expected:
            raise ValueError('Funding receipt cursor mismatch.')
        for name, pair in pending.items():
            row = self.settlements[int(name)]
            if (type(pair) is not list or len(pair) != 2 or decimal_text(pair[0]) != pair[0]
                    or decimal_text(row.get('price', pair[1]), positive=True) != pair[1]):
                raise ValueError('Invalid pending funding exposure.')
        self.pending_rates = pending.copy()
        self.funding = Decimal(funding)
        super().restore(state, count=count, last_time=last_time, sites=sites)
