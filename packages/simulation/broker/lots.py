"""Versioned lot broker: shared crossing rules, composed active-lot ledger."""
from dataclasses import asdict,replace
from decimal import Decimal,localcontext,InvalidOperation
from packages.contracts.lots import PROFILE,LotBrokerPolicy,LotTarget,LotCloseOrder,LotProtection
from packages.contracts.pending_entries import EntryIntent,EntryOrder
from packages.contracts.partial_exits import PartialCloseIntent,PartialProtectionIntent
from packages.contracts.protection import ProtectionIntent
from packages.contracts.trading import OrderIntent,decimal_text
from packages.contracts.wire import digest
from packages.contracts.risk import RiskPolicy
from packages.contracts.performance import PerformancePolicy
from packages.simulation.ledger.lots import LotLedger
from . import Broker
from .order_helpers import units,quantity,selected,validate_partial_intent,entry_crossing


class LotBroker(Broker):
    margin = None
    path_enabled = False
    early_global_exits = False
    ordered_trails = frozenset()
    PROFILE_ID=PROFILE
    STATE_SCHEMA='openpine.broker-state.5'
    units=units;quantity=quantity;selected=selected;crossing=entry_crossing
    text=staticmethod(LotLedger.text)

    def __init__(self,policy,identity):
        from packages.contracts.order_groups import OrderGroupPolicy
        from packages.contracts.trailing import TrailingPolicy
        from packages.contracts.economics import EconomicsPolicy
        if type(policy) not in (LotBrokerPolicy,OrderGroupPolicy,TrailingPolicy,EconomicsPolicy,RiskPolicy,PerformancePolicy):raise ValueError('Lot broker requires a complete lot policy.')
        super().__init__(policy,identity)
        self.ledger=LotLedger(policy.settings);self.entries={};self.protections={};self._limit_fill=False;self.closed_positions=0
        # For a partial global exit in early Pine, future close(id) follows
        # the requested entry quantities even when the ledger consumes FIFO.
        self.close_allocations = None
        self.economics=None
        self.groups=None
        self.exits=None
        if type(policy) in (OrderGroupPolicy,TrailingPolicy,EconomicsPolicy,RiskPolicy,PerformancePolicy):
            from .order_groups import OrderGroups
            self.groups=OrderGroups(self);self.STATE_SCHEMA='openpine.broker-state.6';self.PROFILE_ID=policy.profile_id
        if type(policy) in (TrailingPolicy,EconomicsPolicy,RiskPolicy,PerformancePolicy):
            from .trailing import TrailingExits
            self.exits=TrailingExits(self);self.STATE_SCHEMA='openpine.broker-state.7'
        if type(policy) in (EconomicsPolicy,RiskPolicy,PerformancePolicy):
            from .economics import Economics
            self.economics=Economics(self);self.STATE_SCHEMA='openpine.broker-state.8'
        self.risk=None
        if type(policy) is RiskPolicy or type(policy) is PerformancePolicy and policy.limits is not None:
            from .risk import RiskController
            self.risk=RiskController(self);self.STATE_SCHEMA='openpine.broker-state.9'
        self.performance=None
        if type(policy) is PerformancePolicy:
            from packages.simulation.ledger.performance import TradePerformance
            self.performance=TradePerformance(self);self.STATE_SCHEMA='openpine.broker-state.10';self.PROFILE_ID=policy.profile_id

    def price(self,value,direction):return Decimal(decimal_text(value,positive=True)) if self._limit_fill else super().price(value,direction)

    def validate_intent(self,intent):
        if self.exits:
            from packages.contracts.trailing import TrailingExitIntent
            if type(intent) is TrailingExitIntent:self.exits.validate(intent);return
            if type(intent) is PartialProtectionIntent and intent.kind=='exit':self.exits.validate_normalized(intent);return
        if self.groups and self.groups.validate_intent(intent):return
        if type(intent) is EntryIntent:
            Broker.validate_intent(self,OrderIntent(intent.call_site_id,intent.kind,intent.entry_id,intent.direction,intent.quantity))
            if intent.kind!='entry':raise ValueError('Conditional entry requires entry kind.')
            for level in (intent.limit,intent.stop):
                if level is not None and (type(level) is not str or decimal_text(level,positive=True)!=level or self.policy.settings.tick_size and Decimal(level)%Decimal(self.policy.settings.tick_size)):
                    raise ValueError('Entry level is not a positive tick-aligned price.')
        else:validate_partial_intent(self,intent)

    def describe_entry(self,order):
        return {**asdict(order),'order_kind':order.order_kind,'status':'limit_active' if order.order_kind=='stop_limit' and order.activated_bar is not None else 'pending',
            **(self.groups.describe(order) if self.groups else {})}

    def activate(self,order,index,time,basis):
        order=replace(order,activated_bar=index,activated_time=time,activation_basis=basis);self.entries[order.intent.entry_id]=order
        self.event('entry_activated',{**self.describe_entry(order),'limit_eligible_bar':index if basis=='open_crossing' or order.intent.call_site_id in getattr(self,'stop_path_sites',()) else index+1},index,time)
        return order

    def cancel_exit(self,name,index,time,reason):
        order=self.protections.pop(name,None)
        if order:
            self.event('cancelled',{'order_id':order.order_id,'exit_id':name,'reason':reason,**(self.groups.describe(order) if self.groups else {})},index,time)
            if self.groups:self.groups.removed(order)
            if self.exits:self.exits.removed(order)

    def cancel_entry(self,name,index,time,reason):
        order=self.entries.pop(name,None)
        if not order:return
        for key,exit in list(self.protections.items()):
            if any(t.kind=='pending' and t.target_id==order.order_id for t in exit.targets):self.cancel_exit(key,index,time,'target_removed')
        self.event('cancelled',{**self.describe_entry(order),'reason':reason},index,time)
        if self.groups:self.groups.removed(order)

    def reserved(self,exclude=None):
        values={}
        for name,order in self.protections.items():
            if name==exclude:continue
            for t in order.targets:values[t.target_id]=values.get(t.target_id,0)+self.units(t.quantity)
        return values

    def bind_lots(self,entry_id,wanted,*,reserve=False,used=None):
        rows=self.ledger.ordered(None if not entry_id or self.policy.close_entries_rule=='FIFO' else entry_id)
        used=self.reserved() if reserve else used or {};targets=[]
        for lot in rows:
            n=min(wanted,max(0,self.units(lot['quantity'])-used.get(lot['fill_id'],0)))
            if n:targets.append(LotTarget('lot',lot['fill_id'],self.quantity(n)));wanted-=n
            if not wanted:break
        return tuple(targets)

    def protection_targets(self, intent, used):
        if self.early_global_exits and not intent.entry_id and intent.quantity is not None:
            # One quantity cap per entry fill. Reserve against that fill before
            # applying the broker's close order at execution time.
            targets = []
            for lot in self.ledger.ordered():
                free = self.units(lot['quantity']) - used.get(lot['fill_id'], 0)
                units = min(free, self.selected(intent, lot['quantity']))
                if units > 0:
                    targets.append(LotTarget('lot',lot['fill_id'],self.quantity(units)))
            return tuple(targets)
        total = self.ledger.quantity(intent.entry_id or None)
        return self.bind_lots(intent.entry_id,self.selected(intent,self.text(total)),used=used)

    def shrink(self,index,time):
        used={};pending={o.order_id:o for o in self.entries.values()}
        for name,order in sorted(list(self.protections.items()),key=lambda x:x[1].sequence):
            targets=[]
            for t in order.targets:
                target=self.ledger.lots.get(t.target_id) if t.kind=='lot' else pending.get(t.target_id)
                available=target['quantity'] if t.kind=='lot' and target else target.intent.quantity if target else '0'
                n=min(self.units(t.quantity),max(0,self.units(available)-used.get(t.target_id,0)))
                if n:targets.append(replace(t,quantity=self.quantity(n)));used[t.target_id]=used.get(t.target_id,0)+n
            if not targets:self.cancel_exit(name,index,time,'reservation_exhausted_or_target_closed')
            elif tuple(targets)!=order.targets:
                self.protections[name]=replace(order,targets=tuple(targets))
                if self.exits:self.exits.retarget(order,self.protections[name])
                self.event('reservation_reduced',{'order_id':order.order_id,'exit_id':name,'targets':[asdict(t) for t in targets]},index,time)

    def close_targets(self,order,targets,price,index,time,*,role=None):
        if (self.early_global_exits and isinstance(order,LotProtection)
                and not order.intent.entry_id and order.intent.quantity is not None):
            if self.policy.close_entries_rule == 'FIFO' and self.close_allocations is None:
                self.close_allocations = {row['entry_id']: self.ledger.quantity(row['entry_id'])
                                          for row in self.ledger.ordered()}
            parts = [(self.ledger.lots[t.target_id]['entry_id'], t)
                     for t in targets if t.target_id in self.ledger.lots]
            closed = False
            for entry_id, target in parts:
                selected = (self.bind_lots(None,self.units(target.quantity))
                            if self.policy.close_entries_rule=='FIFO' else (target,))
                if self.close_slice(order,selected,price,index,time,role=role,requested=entry_id):
                    closed = True
            if self.close_allocations and all(self.ledger.quantity(k)==v for k,v in self.close_allocations.items()):
                self.close_allocations = None
            return closed
        closed = self.close_slice(order,targets,price,index,time,role=role,requested=order.intent.entry_id)
        if self.close_allocations and all(self.ledger.quantity(k)==v for k,v in self.close_allocations.items()):
            self.close_allocations = None
        return closed

    def close_slice(self,order,targets,price,index,time,*,role=None,requested=None):
        rows=self.ledger.clip(targets)
        if not rows:return False
        original_total=self.ledger.quantity();qty=sum((q for _,q in rows),Decimal(0));fill=Broker.fill(self,order,-rows[0][0]['direction'],qty,price,index,time,role=role)
        entry_times={p['fill_id']:p['time'] for p,_ in rows}
        identities={}
        if self.performance and self.performance.identity_enabled:
            comments=self.performance.comments.get(order.order_id,{})
            role_key={'limit':'comment_profit','stop':'comment_loss','trailing_stop':'comment_trailing'}.get(role)
            exit_id=getattr(order.intent,'exit_id',None) or order.intent.entry_id or None
            for lot,_ in rows:
                identities[lot['fill_id']]={'exit_id':exit_id,'exit_comment':comments.get(role_key,comments.get('comment')),
                    'entry_comment':self.performance.comments.get(lot['order_id'],{}).get('comment')}
        if self.performance and self.performance.track_extremes:
            for lot,quantity in rows:
                self.performance.observe(lot,Decimal(fill.price))
                identities.setdefault(lot['fill_id'],{}).update(self.performance.excursion_amounts(lot,quantity))
        slices=self.ledger.consume(fill,targets)
        if self.close_allocations is not None:
            remaining = qty
            for key in sorted(self.close_allocations, key=lambda k: (k != requested, k)):
                take = min(remaining, self.close_allocations[key])
                self.close_allocations[key] -= take
                remaining -= take
                if not self.close_allocations[key]:
                    del self.close_allocations[key]
                if not remaining:
                    break
            if not self.close_allocations:
                self.close_allocations = None
        if self.performance and self.performance.track_extremes:
            for lot,_ in rows:
                if lot['fill_id'] not in self.ledger.lots:self.performance.extremes.pop(lot['fill_id'],None)
        for value in slices:
            self.realized+=Decimal(value['gross_profit'])
            original_total-=Decimal(value['quantity'])
            if self.performance:value=self.performance.closed({**value,**identities.get(value['lot_id'],{}),'entry_time':entry_times[value['lot_id']]},index,time)
            self.event('trade',{**value,'trade_id':self.identifier('trade',self.trade_count),'requested_entry_id':order.intent.entry_id,
                'position_remaining_quantity':self.text(original_total),'position_closed':original_total==0},index,time);self.trade_count+=1
        self.position=self.ledger.position()
        if not self.position:self.closed_positions+=1
        self.shrink(index,time)
        if self.risk:self.risk.observe(Decimal(price),'fill',index,time)
        return True

    def open_entry(self,order,index,time,price,limit,basis):
        if self.risk:
            order,close_only=self.risk.before_entry(order,index,time)
            if order is None:return False
            if close_only:
                targets=tuple(LotTarget('lot',p['fill_id'],p['quantity']) for p in self.ledger.ordered());total=self.ledger.quantity()
                self._limit_fill=limit
                try:self.close_targets(order,targets,self.text(price),index,time)
                finally:self._limit_fill=False
                self.groups.filled(order,total,index,time);self.cancel_entry(order.intent.entry_id,index,time,'risk_close_only')
                return True
        if self.economics and not self.economics.before_entry(order,index,time,price,limit):return False
        if self.margin and not self.economics:
            actual=Decimal(price) if limit else self.price(self.text(Decimal(price)), order.intent.direction)
            if not self.margin.admit(order,actual,index,time):return False
        if self.groups and self.groups.is_net(order):return self.groups.execute_net(order,index,time,price,limit,basis)
        same=self.position and self.position['direction']==order.intent.direction
        if same and len(self.ledger.lots)>=max(1,self.policy.pyramiding):
            self.entries.pop(order.intent.entry_id)
            for name,p in list(self.protections.items()):
                if any(t.kind=='pending' and t.target_id==order.order_id for t in p.targets):self.cancel_exit(name,index,time,'entry_not_filled')
            self.event('ignored',{'order_id':order.order_id,'reason':'pyramiding_limit'},index,time)
            if self.groups:self.groups.removed(order)
            return False
        self.event('entry_trigger',{**self.describe_entry(order),'basis':basis,'reference_price':self.text(price),
            'protection_eligible_bar':index if basis=='open_crossing' or order.intent.call_site_id in getattr(self,'stop_path_sites',()) else index+1},index,time)
        turnover=Decimal(order.intent.quantity)+(self.ledger.quantity() if self.position and not same else Decimal(0))
        self._limit_fill=limit
        try:
            if self.position and not same:
                targets=tuple(LotTarget('lot',p['fill_id'],p['quantity']) for p in self.ledger.ordered())
                self.close_targets(order,targets,self.text(price),index,time)
                if self.risk and self.risk.blocked:
                    self.cancel_entry(order.intent.entry_id,index,time,'risk_halt');return True
            fill=Broker.fill(self,order,order.intent.direction,Decimal(order.intent.quantity),self.text(price),index,time)
            self.ledger.add(fill,self.fill_count-1,order.sequence);self.position=self.ledger.position()
            if self.close_allocations is not None:
                key = order.intent.entry_id
                self.close_allocations[key] = self.close_allocations.get(key, Decimal(0)) + Decimal(fill.quantity)
                if len(self.close_allocations) > 16:
                    raise ValueError('At most 16 active entry allocations.')
            if self.risk:self.risk.observe(price,'fill',index,time)
        finally:self._limit_fill=False
        self.entries.pop(order.intent.entry_id)
        self.activate_entry_protections(order,fill,index,time,basis)
        if self.groups:self.groups.filled(order,turnover,index,time)
        return True

    def activate_entry_protections(self,order,fill,index,time,basis):
        for name,p in list(self.protections.items()):
            if (not p.intent.entry_id and p.direction==order.intent.direction and
                    all(t.kind=='lot' for t in p.targets)):
                # A global bracket follows additional entries until it is
                # cancelled, executed or the position becomes flat.
                used=self.reserved(exclude=name)
                targets=self.protection_targets(p.intent,used)
                if targets and targets!=p.targets:
                    updated=replace(p,targets=targets)
                    self.protections[name]=updated
                    if self.groups:
                        record=self.groups.records[p.order_id]
                        record['original_quantity']=self.text(max(Decimal(record['original_quantity']),
                                                                  self.groups.available(updated)))
                    if self.exits:
                        old=self.exits.records[p.order_id]
                        self.exits.attach(updated,old['configuration'],old)
                continue
            pending_all = (not p.intent.entry_id and (self.path_enabled or p.direction == order.intent.direction)
                           and all(t.kind=='pending' for t in p.targets))
            if pending_all:
                # The first order submitted may still be waiting at a distant price.
                # A position-wide exit belongs to the first actual same-side fill.
                wanted=self.selected(p.intent,self.text(self.ledger.quantity()))
            elif any(t.kind=='pending' and t.target_id==order.order_id for t in p.targets):
                wanted=sum(self.units(t.quantity) for t in p.targets)
            else:
                continue
            self.protections.pop(name)
            targets=self.bind_lots(p.intent.entry_id,wanted,reserve=True)
            if not targets:
                self.event('cancelled',{'order_id':p.order_id,'exit_id':name,'reason':'no_unreserved_quantity'},index,time)
                if self.groups:self.groups.removed(p)
                if self.exits:self.exits.removed(p)
                continue
            path_trail = self.exits and self.exits.records[p.order_id]['configuration']['call_site_id'] in self.ordered_trails
            self.protections[name]=replace(p,direction=order.intent.direction,targets=targets,
                                           eligible_bar=index if basis=='open_crossing' or path_trail else index+1)
            if pending_all and self.groups:
                record=self.groups.records[p.order_id]
                record['original_quantity']=self.text(max(Decimal(record['original_quantity']),
                                                          self.groups.available(self.protections[name])))
            if self.exits:self.exits.bound(p,self.protections[name])
            self.event('protection_activated',{'order_id':p.order_id,'exit_id':name,'entry_fill_id':fill.fill_id,
                'targets':[asdict(t) for t in targets],'eligible_bar':self.protections[name].eligible_bar},index,time)

    def execute_protections(self,index,time,opening,highest,lowest):
        if self.exits:return self.exits.execute(index,time,opening,highest,lowest)
        candidates=[]
        for p in self.protections.values():
            if p.eligible_bar>index+bool(getattr(self,'sampled_commands',False)) or any(t.kind!='lot' for t in p.targets):continue
            stop=Decimal(p.intent.stop) if p.intent.stop is not None else None;limit=Decimal(p.intent.limit) if p.intent.limit is not None else None;long=p.direction==1
            sg=stop is not None and (opening<=stop if long else opening>=stop);lg=self.limit_crossed(limit,long,opening,opening)
            st=stop is not None and (lowest<=stop if long else highest>=stop);lt=self.limit_crossed(limit,long,highest,lowest)
            role='stop' if sg else 'limit' if lg else 'stop' if st else 'limit' if lt else None
            if role:candidates.append((0 if sg or lg else 1 if role=='stop' else 2,p.sequence,p.intent.exit_id,role,sg or lg,st and lt))
        for _,_,name,role,gap,ambiguous in sorted(candidates):
            p=self.protections.pop(name,None)
            if p is None:continue
            level=getattr(p.intent,role)
            self.event('protection_trigger',{'order_id':p.order_id,'exit_id':name,'entry_id':p.intent.entry_id,'role':role,'level':level,
                'basis':'open_crossing' if gap else 'ohlc_touch','ambiguous':bool(not gap and ambiguous),'stop':p.intent.stop,'limit':p.intent.limit,
                'policy':self.policy.profile_id,'targets':[asdict(t) for t in p.targets]},index,time)
            self._limit_fill=role=='limit'
            quantity=sum((q for _,q in self.ledger.clip(p.targets)),Decimal(0))
            try:closed=self.close_targets(p,p.targets,self.text(opening) if self.use_open(gap,role) else level,index,time,role=role)
            finally:self._limit_fill=False
            if self.groups:
                if closed:self.groups.filled(p,quantity,index,time)
                else:self.groups.removed(p)
            self.event('cancelled',{'order_id':p.order_id,'exit_id':name,'reason':'bracket_peer_filled'},index,time)

    def begin(self,index,time,open_price,close_price,high=None,low=None,*,continuing=False):
        try:
            with localcontext() as c:
                c.prec=80
                if (self.phase not in (('executing',) if continuing else ('ready','committed')) or continuing and self.events
                        or type(index) is not int or index!=self.count or type(time) is not int or self.last_time is not None and time<=self.last_time):raise ValueError('Invalid lot broker boundary.')
                opening,highest,lowest,closing=[Decimal(decimal_text(x,positive=True)) for x in (open_price,high,low,close_price)]
                if highest<max(opening,closing) or lowest>min(opening,closing) or lowest>highest:raise ValueError('Lot broker requires consistent positive OHLC.')
                self.events=[];self.phase='executing';self.mark=closing;actions=[]
                excursions=self.performance if self.performance and self.performance.track_extremes else None
                if excursions:
                    for lot in self.ledger.lots.values():excursions.observe(lot,opening)
                if self.risk:
                    self.mark=opening;self.risk.start(index,time,opening)
                if self.margin:self.margin.check(opening,index,time,'open')
                for order in sorted(self.entries.values(),key=lambda o:o.sequence):
                    match=self.crossing(order,index,time,opening,highest,lowest,at_open=True)
                    if match:actions.append((order.sequence,'entry',self.entries[order.intent.entry_id],match))
                actions.extend((o.sequence,'close',o,None) for o in self.pending)
                for _,kind,order,match in sorted(actions,key=lambda row:row[0]):
                    if self.risk and self.risk.blocked:continue
                    if kind=='entry':
                        if self.groups:
                            current=self.entries.get(order.intent.entry_id)
                            if current is None or current.order_id!=order.order_id:continue
                            order=current
                        self.open_entry(order,index,time,*match,'open_crossing')
                    elif not self.close_targets(order,order.targets,open_price,index,time):self.event('ignored',{'order_id':order.order_id,'reason':'no_matching_lots'},index,time)
                    if self.risk:self.risk.drain(self.risk.last_price or opening,index,time,basis='fill')
                if excursions:
                    held_at_open=set(self.ledger.lots)
                    for lot in self.ledger.lots.values():excursions.observe(lot,opening)
                self.pending=[];self.shrink(index,time)
                # Fixed brackets compete with entries and collateral along the same path.
                # Legacy exit sites retain the deferred activation profile.
                ordered = self.limit_verification or self.path_enabled or self.margin is not None
                moving = [r['configuration']['call_site_id'] for r in self.exits.records.values()
                          if r['configuration'].get('trail_offset') is not None] if self.exits else []
                follow = bool(moving) and all(site in self.ordered_trails for site in moving)
                path = self.path_enabled and self.protections and (follow or not moving and (self.entries or self.margin and not self.margin.implicit))
                if not path:
                    self.execute_protections(index,time,opening,highest,lowest)
                cursor = opening
                def protect_to(extreme):
                    nonlocal cursor
                    if path and self.protections:
                        start = cursor if follow else opening
                        self.execute_protections(index,time,start,max(start,extreme),min(start,extreme))
                    cursor = extreme
                protect_to(opening)
                filled=False
                high_first=highest-opening < opening-lowest
                if highest-opening == opening-lowest and self.path_enabled:
                    # Equal distances carry no chronology. Preserve submission
                    # priority for competing OCA orders on opposite legs.
                    pair = min((o for o in self.entries.values()
                                if self.groups and self.groups.records[o.order_id]['type'] in ('cancel','reduce')),
                               key=lambda o:o.sequence,default=None)
                    if pair is not None:
                        high_first=Decimal(pair.intent.stop or pair.intent.limit or opening)>opening
                def priority(order):
                    if not ordered:
                        return order.sequence
                    item=order.intent
                    level=Decimal(item.stop if order.order_kind=='stop_limit' and order.activated_bar is None
                                  else item.limit or item.stop or opening)
                    if item.limit is not None and (order.order_kind!='stop_limit' or order.activated_bar is not None):
                        level-=self.limit_verification*item.direction
                    return ((level>opening)!=high_first,abs(level-opening),order.sequence)
                turn = highest if high_first else lowest
                end = lowest if high_first else highest
                turned = False
                for candidate in sorted(self.entries.values(),key=priority):
                    if ordered and (path or self.margin):
                        second,distance,_ = priority(candidate)
                        if second and not turned:
                            protect_to(turn)
                            if self.margin:self.margin.check(turn,index,time,'first_extreme')
                            turned=True
                        extreme = end if second else turn
                        if distance <= abs(extreme-opening):
                            protect_to(opening+distance if extreme>opening else opening-distance)
                    order=self.entries.get(candidate.intent.entry_id)
                    if order is None or order.order_id!=candidate.order_id:continue
                    if self.risk and self.risk.blocked:break
                    match=self.crossing(order,index,time,opening,highest,lowest,at_open=False,closing=closing,high_first=high_first)
                    if match:
                        if filled and not ordered:
                            self.event('entry_deferred',{'order_id':order.order_id,'entry_id':order.intent.entry_id,
                                       'reason':'unknown_intrabar_entry_order'},index,time)
                        else:
                            filled=self.open_entry(self.entries[order.intent.entry_id],index,time,*match,'ohlc_touch')
                        if self.risk:self.risk.drain(self.risk.last_price or opening,index,time,basis='fill')
                if excursions:
                    for key,lot in self.ledger.lots.items():
                        if key in held_at_open:excursions.observe(lot,highest,lowest)
                        else:excursions.observe(lot,closing)
                if not turned:
                    protect_to(turn)
                    if self.margin:self.margin.check(turn,index,time,'first_extreme')
                protect_to(end)
                if self.margin:self.margin.check(end,index,time,'second_extreme')
                if follow:protect_to(closing)
                if self.margin:self.margin.check(closing,index,time,'close')
                if self.risk:
                    self.mark=closing;self.risk.observe(closing,'close',index,time);self.risk.drain(closing,index,time,basis='close',defer=True)
                return self.views()
        except BaseException:self.phase='failed';raise

    def reserve_exit(self,intent,index,time,*,group=None,configuration=None):
        old=self.protections.get(intent.exit_id)
        previous=self.exits.records.get(old.order_id) if self.exits and old else None
        self.cancel_exit(intent.exit_id,index,time,'modified')
        matching=self.ledger.quantity(intent.entry_id or None)
        entry=(self.entries.get(intent.entry_id) if intent.entry_id else
               min(self.entries.values(),key=lambda o:o.sequence,default=None))
        if matching:
            targets=self.protection_targets(intent,self.reserved());direction=self.position['direction']
        elif entry:
            available=entry.intent.quantity;reserved=self.reserved().get(entry.order_id,0)
            wanted=min(self.selected(intent,available),max(0,self.units(available)-reserved))
            targets=(LotTarget('pending',entry.order_id,self.quantity(wanted)),) if wanted else ();direction=entry.intent.direction
        else:self.event('ignored',{'exit_id':intent.exit_id,'reason':'no_matching_entry'},index,time);return
        if configuration is None and intent.stop is not None and intent.limit is not None and not (Decimal(intent.stop)<Decimal(intent.limit) if direction==1 else Decimal(intent.stop)>Decimal(intent.limit)):
            raise ValueError('Invalid long/short protective lot bracket.')
        if not targets:self.event('ignored',{'exit_id':intent.exit_id,'reason':'no_unreserved_quantity'},index,time);return
        if len(self.protections)>=16:raise ValueError('At most 16 protective brackets.')
        order=LotProtection(self.identifier('order',self.order_count),self.order_count,index,time,intent,direction,targets,index+1)
        self.order_count+=1;self.protections[intent.exit_id]=order
        if self.exits:self.exits.attach(order,configuration,previous,oca_name=(group or ('exit','','none'))[1])
        if self.groups:self.groups.attach(order,*(group or ('exit','','none')))
        self.event('order',self.describe_protection(order),index,time)

    def submit_entry(self,intent,index,time,*,group=None):
        self.cancel_entry(intent.entry_id,index,time,'modified_entry')
        if len(self.entries)>=16:raise ValueError('At most 16 pending entry IDs.')
        order=EntryOrder(self.identifier('order',self.order_count),self.order_count,index,time,intent);self.order_count+=1
        self.entries[intent.entry_id]=order
        if self.groups:self.groups.attach(order,*(group or ('entry','','none')))
        self.event('order',self.describe_entry(order),index,time)

    def commit(self,intents,index,time,*,confirmed=True,preserve_pending=False,comments=None,immediate=()):
        try:
            if self.phase!='executing' or index!=self.count or len(intents)>16:raise ValueError('Invalid lot command boundary.')
            with localcontext() as c:
                c.prec=80;pending={o.intent.entry_id if o.intent.kind!='close_all' else None:o for o in self.pending} if preserve_pending else {}
                due=set()
                for command_index,original in enumerate(intents):
                    if comments:
                        key=self.identifier('order',self.order_count)
                        self.performance.comments.pop(key,None)
                        if command_index in comments:self.performance.comments[key]=comments[command_index]
                    if self.risk and not self.risk.accept_command(original,index,time):continue
                    if self.economics:
                        original=self.economics.prepare(original,index,time)
                        if original is None:continue
                    self.validate_intent(original);intent=PartialProtectionIntent(**asdict(original)) if type(original) is ProtectionIntent else original
                    if self.exits and self.exits.command(intent,index,time):continue
                    prior_count=self.order_count
                    if self.groups and self.groups.command(intent,index,time,pending):
                        if command_index in immediate and self.order_count>prior_count:
                            due.add(pending[None].order_id)
                        continue
                    if intent.kind=='entry':
                        if type(intent) is OrderIntent:intent=EntryIntent(**asdict(intent))
                        self.submit_entry(intent,index,time)
                    elif intent.kind=='close':
                        total=(self.ledger.quantity(intent.entry_id) if self.close_allocations is None
                               else self.close_allocations.get(intent.entry_id, Decimal(0)))
                        if not total:self.event('ignored',{'entry_id':intent.entry_id,'reason':'no_matching_lots'},index,time);continue
                        used={}
                        for key,previous in pending.items():
                            if key==intent.entry_id:continue
                            for t in previous.targets:used[t.target_id]=used.get(t.target_id,0)+self.units(t.quantity)
                        targets=self.bind_lots(intent.entry_id,self.selected(intent,self.text(total)),used=used)
                        if not targets:self.event('ignored',{'entry_id':intent.entry_id,'reason':'zero_after_rounding'},index,time);continue
                        key=intent.entry_id
                        if key in pending:self.event('replaced',{'order_id':pending[key].order_id},index,time)
                        frozen=PartialCloseIntent(intent.call_site_id,'close',intent.entry_id,0,self.text(sum(Decimal(t.quantity) for t in targets)),None)
                        order=LotCloseOrder(self.identifier('order',self.order_count),self.order_count,index,time,frozen,targets);self.order_count+=1
                        pending[key]=order;self.event('order',self.order_payload(order),index,time)
                        if command_index in immediate:due.add(order.order_id)
                    elif intent.kind in ('cancel','cancel_all'):
                        for name in list(self.entries):
                            if intent.kind=='cancel_all' or name==intent.exit_id:self.cancel_entry(name,index,time,intent.kind)
                        for name in list(pending):
                            if intent.kind=='cancel_all' or name==intent.exit_id:self.event('cancelled',{'order_id':pending.pop(name).order_id,'reason':intent.kind},index,time)
                        for name in list(self.protections):
                            if intent.kind=='cancel_all' or name==intent.exit_id:self.cancel_exit(name,index,time,intent.kind)
                        self.event('cancel_command',{'id':intent.exit_id,'all':intent.kind=='cancel_all'},index,time)
                    else:self.reserve_exit(intent,index,time)
                self.pending=sorted(pending.values(),key=lambda o:o.sequence)
                # Settle surviving immediate closes after replacement/cancel resolution.
                # Leave unrelated entries and next-price closes untouched.
                for order in tuple(self.pending) if due else ():
                    if order.order_id not in due or order not in self.pending:continue
                    self.pending.remove(order)
                    self.close_targets(order,order.targets,self.text(self.mark),index,time)
                    if self.risk:self.risk.drain(self.mark,index,time,basis='fill')
                if self.performance and self.performance.comments:
                    live={o.order_id for o in (*self.pending,*self.entries.values(),*self.protections.values())}
                    live.update(lot['order_id'] for lot in self.ledger.lots.values())
                    self.performance.comments={k:v for k,v in self.performance.comments.items() if k in live}
                if self.economics:self.economics.commissions.prune()
                if self.risk:self.risk.prune()
                self.event('mark',self.statistics(),index,time)
                if confirmed:self.count+=1;self.last_time=time;self.phase='committed'
                events=self.events;self.events=[];return events
        except BaseException:self.phase='failed';raise

    def describe_protection(self,o):
        return {**self.order_payload(o),'exit_id':o.intent.exit_id,'from_entry':o.intent.entry_id,'stop':o.intent.stop,'limit':o.intent.limit,
            'quantity':self.text(sum(Decimal(t.quantity) for t in o.targets)),**(self.groups.describe(o) if self.groups else {})}

    @staticmethod
    def order_payload(order):return {**asdict(order),'targets':[asdict(t) for t in order.targets]}

    def views(self):
        with localcontext() as c:
            c.prec=80;p=self.ledger.position();q=Decimal(p['quantity'])*p['direction'] if p else Decimal(0)
            return {'position_size':float(q),'position_avg_price':float(p['price']) if p else None,'equity':float(self.money(self.cash+q*(self.mark or Decimal(0))*self.pointvalue)),**(self.performance.values() if self.performance else {})}

    def statistics(self):
        with localcontext() as c:
            c.prec=80;p=self.ledger.position();q=Decimal(p['quantity'])*p['direction'] if p else Decimal(0);equity=self.cash+q*(self.mark or Decimal(0))*self.pointvalue
            principal=Decimal(p['cost_basis'])*p['direction']*self.pointvalue if p else Decimal(0);unrealized=equity-self.cash-principal
            value={'cash':self.text(self.money(self.cash)),'equity':self.text(self.money(equity)),'position_size':self.text(q),'position_avg_price':p['price'] if p else None,
                'gross_realized':self.text(self.money(self.realized)),'unrealized':self.text(self.money(unrealized)),'commission':self.text(self.fees),
                'orders':self.order_count,'fills':self.fill_count,'trades':self.trade_count,'cash_exact':self.text(self.cash),'equity_exact':self.text(equity),
                'gross_realized_exact':self.text(self.realized),'unrealized_exact':self.text(unrealized),
                'entry_commission':self.text(self.ledger.entry_fees),'exit_commission':self.text(self.ledger.exit_fees),'allocated_entry_commission':self.text(self.ledger.allocated_entry_fees),
                'entries': [self.describe_entry(o) for o in sorted(self.entries.values(),key=lambda o:o.sequence)],
                'protections':[self.describe_protection(o) for o in sorted(self.protections.values(),key=lambda o:o.sequence)],
                'lots':[dict(p) for p in self.ledger.ordered()],'open_lots':len(self.ledger.lots),'closed_lots':self.ledger.closed_lots,'closed_positions':self.closed_positions}
            if self.groups:value['order_groups']=self.groups.statistics()
            if self.exits:value['exit_states']=self.exits.statistics()
            if self.economics:value['economics']={'quantity_mode':self.policy.quantity_mode,'quantity_basis':'confirmed_creation_close','commission':asdict(self.policy.commission),**self.economics.commissions.checkpoint()}
            if self.risk:value['risk']=self.risk.statistics()
            if self.performance:value['performance']={**self.performance.snapshot(),'observations':self.performance.values()}
            return value

    def checkpoint(self):
        if self.phase!='committed' or self.events:raise ValueError('Lot checkpoint requires committed state.')
        return self.snapshot()

    def snapshot(self):
        if self.phase not in ('executing','committed') or self.events:raise ValueError('Lot snapshot requires a published observation or committed bar.')
        value={'schema_version':self.STATE_SCHEMA,'policy':asdict(self.policy),'identity':self.identity,'count':self.count,'last_time':self.last_time,
            'cash':self.text(self.cash),'fees':self.text(self.fees),'realized':self.text(self.realized),'mark':self.text(self.mark),'position':self.ledger.position(),
            'ledger':self.ledger.checkpoint(),'entry_orders':[asdict(o) for o in sorted(self.entries.values(),key=lambda o:o.sequence)],
            'pending':[self.order_payload(o) for o in self.pending],'protections':[self.order_payload(o) for o in sorted(self.protections.values(),key=lambda o:o.sequence)],
            'order_count':self.order_count,'fill_count':self.fill_count,'trade_count':self.trade_count,'event_count':self.event_count,'closed_positions':self.closed_positions}
        if self.close_allocations is not None:
            value['close_allocations']={k:self.text(v) for k,v in self.close_allocations.items()}
        if self.groups:value['groups']=self.groups.checkpoint()
        if self.exits:value['exits']=self.exits.checkpoint()
        if self.economics:value['economics']=self.economics.checkpoint()
        if self.risk:value['risk']=self.risk.checkpoint()
        if self.performance:
            value['performance']=self.performance.snapshot()
            if self.performance.track_extremes:
                value['lot_extremes']={k:[self.text(n) for n in bounds] if bounds else None for k,bounds in self.performance.extremes.items()}
            if self.performance.comments:value['order_comments']={k:dict(v) for k,v in self.performance.comments.items()}
        return value

    def restore(self,state,*,count,last_time,sites,observation=None):
        from .lot_state import restore
        return restore(self,state,count=count,last_time=last_time,sites=sites,observation=observation)
