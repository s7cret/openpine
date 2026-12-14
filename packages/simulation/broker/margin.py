"""Collateral checks at known historical prices. All amounts use quote units."""
from decimal import Decimal
from packages.contracts.lots import LotCloseOrder
from packages.contracts.partial_exits import PartialCloseIntent


class Margin:
    def __init__(self, broker, percentages, site, *, implicit=False):
        self.implicit = implicit
        self.broker = broker
        self.rates = {side: Decimal(str(rate)) / 100 for side, rate in zip((1, -1), percentages, strict=True)}
        self.site = site

    def description(self):
        return {'long': self.broker.text(100*self.rates[1]), 'short': self.broker.text(100*self.rates[-1]),
                'intrabar': 'nearer_extreme_first', 'observations': 'open_extremes_close', 'cover_multiple': 4}

    def exposure(self, price):
        b = self.broker
        held = b.ledger.quantity()*b.position['direction'] if b.position else Decimal(0)
        return held, b.cash + held*price*b.pointvalue

    def admit(self, order, price, index, time):
        b = self.broker
        held, equity = self.exposure(price)
        direction = order.intent.direction
        change = direction*Decimal(order.intent.quantity)
        target = held+change if b.groups and b.groups.is_net(order) or held*direction >= 0 else change
        if not target or target*held > 0 and abs(target) <= abs(held):
            return True
        required = abs(target)*price*b.pointvalue*self.rates[1 if target > 0 else -1]
        if not required or equity >= required:
            return True
        b.cancel_entry(order.intent.entry_id,index,time,'insufficient_margin')
        b.event('ignored',{'order_id':order.order_id,'reason':'insufficient_margin',
                           'required':b.text(required),'equity':b.text(equity)},index,time)
        return False

    def check(self, price, index, time, basis):
        b = self.broker
        held, equity = self.exposure(price)
        if not held:
            return
        per_unit = price*b.pointvalue*self.rates[1 if held>0 else -1]
        deficit = abs(held)*per_unit - equity
        if not per_unit or deficit <= 0:
            return
        step = Decimal(b.policy.settings.quantity_step)
        # A transient shortfall smaller than one tradable step does not
        # initiate a partial sale. Boundary checks retain the minimum step.
        if basis.endswith('_extreme') and deficit < per_unit*step:
            return
        cover = max(1, int(deficit / (per_unit*step)))
        quantity = min(abs(held), 4*cover*step)
        targets = b.bind_lots(None,b.units(b.text(quantity)))
        intent = PartialCloseIntent(self.site,'close_all','',0,b.text(quantity),None)
        order = LotCloseOrder(b.identifier('order',b.order_count),b.order_count,index,time,intent,targets)
        b.order_count += 1
        b.event('margin_call',{'order_id':order.order_id,'basis':basis,'price':b.text(price),
                               'deficit':b.text(deficit),'quantity':b.text(quantity)},index,time)
        b.close_targets(order,targets,b.text(price),index,time)
        if b.risk:
            b.risk.drain(price,index,time,basis='fill')
