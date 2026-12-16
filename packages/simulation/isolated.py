"""One isolated derivatives position. Clock is the observed cut, equity in settlement units."""
from decimal import Decimal, localcontext

from packages.contracts.market import timestamp
from .derivatives import _decimal, _depth

PROFILE='openpine.isolated-exchange.1'
DEFAULTS=dict(capital=10000,leverage=5,maintenance=0.005,maker=0.0002,taker=0.0005,
              inverse=False,multiplier=1,execution='journal')
ZERO=Decimal(0)


class Account:
    def __init__(self,options):
        opt={**DEFAULTS,**options}
        if set(opt)!=set(DEFAULTS) or opt['execution'] not in ('journal','depth') or type(opt['inverse'])!=bool:
            raise ValueError('Invalid isolated profile.')
        self.execution=opt['execution']
        self.inverse=opt['inverse']
        self.multiplier=_decimal(opt['multiplier'],positive=True)
        self.initial=self.wallet=_decimal(opt['capital'],positive=True)
        self.leverage=_decimal(opt['leverage'],positive=True)
        self.maintenance=_decimal(opt['maintenance'],positive=True)
        self.fee={k:_decimal(opt[k]) for k in ('maker','taker')}
        if (not 1<=self.leverage<=250 or self.maintenance*self.leverage>=1
                or not 0<=self.fee['taker']<1 or not Decimal('-.01')<=self.fee['maker']<1):
            raise ValueError('Invalid leverage, maintenance or fee rate.')
        self.qty=self.basis=self.margin=self.accrued=ZERO
        self.fees=self.realized=self.funding=self.insurance=ZERO
        self.fills,self.rejections,self.liquidations,self.payments=[],[],[],[]
        self.resting=[]
        self.generation=0
        self.reset()

    def reset(self):
        self.depth=None
        self.mark=self.mid=self.last=None
        self.latest_book=None
        self.latest_mark=-1

    def unit(self,price):
        return -self.multiplier/price if self.inverse else self.multiplier*price

    def reference(self):
        return self.mark or self.mid or self.last

    def pnl(self):
        return self.qty*(self.unit(self.reference())-self.basis) if self.qty else ZERO

    def reject(self,cut,ref,amount,reason):
        self.rejections.append(dict(time_ms=cut,id=ref,quantity=str(amount),reason=reason))

    def fill(self,cut,ref,q,price,role,source):
        if len(self.fills)>=10000:raise ValueError('Too many execution levels.')
        if q*self.qty<0 and abs(q)>abs(self.qty):
            close=-self.qty
            self.fill(cut,ref,close,price,role,source)
            return close+self.fill(cut,ref,q-close,price,role,source)
        unit=self.unit(price)
        notional=abs(q*unit)
        fee=notional*self.fee[role]
        if q*self.qty>=0:
            reserve=notional/self.leverage
            if self.wallet-self.margin-self.accrued<reserve+max(fee,ZERO):
                self.reject(cut,ref,q,'insufficient_collateral')
                return ZERO
            if not self.qty:self.generation+=1
            self.basis=(self.basis*abs(self.qty)+unit*abs(q))/abs(self.qty+q)
            self.margin+=reserve
        else:
            fraction=abs(q/self.qty)
            gain=-q*(unit-self.basis)
            available=(self.margin+self.accrued)*fraction
            deficit=max(ZERO,-(available+gain-fee))
            self.insurance+=deficit
            self.realized+=gain
            self.wallet+=gain+deficit
            self.margin*=1-fraction
            self.accrued*=1-fraction
            if self.qty+q==0:self.basis=ZERO
        self.wallet-=fee
        self.fees+=fee
        self.qty+=q
        self.last=price
        self.fills.append(dict(time_ms=cut,id=ref,quantity=str(q),price=str(price),role=role,
                               fee=str(fee),source=source,position=str(self.qty)))
        return q

    def cancel(self,cut,reason):
        for ref,q,_ in self.resting:self.reject(cut,ref,q,reason)
        self.resting.clear()

    def check(self,cut):
        if not self.qty:return
        mark=self.reference()
        required=abs(self.qty*self.unit(mark))*self.maintenance
        remaining=self.margin+self.accrued+self.pnl()
        if remaining<=required:
            self.liquidations.append(dict(time_ms=cut,position=str(self.qty),mark=str(mark),required=str(required),
                                          remaining=str(remaining),trigger='mark' if self.mark else 'mid' if self.mid else 'fill'))
            self.cancel(cut,'liquidated')
            self.fill(cut,'liquidation',-self.qty,mark,'taker','liquidation')

    def match(self,cut,ref,q,limit,maker=False):
        if self.depth is None:raise ValueError('Missing prior observed depth.')
        sign=1 if q>0 else -1
        for level in self.depth[1 if sign>0 else 0]:
            price,size=level
            if not size:continue
            if limit and sign*(price-limit)>0:break
            wanted=sign*min(size,abs(q))
            filled=self.fill(cut,ref,wanted,limit if maker else price,'maker' if maker else 'taker','depth')
            level[1]-=abs(filled)
            q-=filled
            if not q:return
            if filled!=wanted:
                if q!=wanted-filled:self.reject(cut,ref,q-wanted+filled,'unfilled')
                return
        if limit:self.resting.append((ref,q,limit))
        else:self.reject(cut,ref,q,'insufficient_depth')

    def book(self,cut,row):
        stamp=(row['time_ms'],row.get('arrival',row.get('sequence',row.get('update_id',0))))
        if self.latest_book is not None and stamp<=self.latest_book:
            if stamp==self.latest_book and (row['bids'],row['asks'])!=self.latest_image:
                raise ValueError('Ambiguous duplicate depth snapshot.')
            return
        self.latest_book=stamp
        self.latest_image=row['bids'],row['asks']
        self.depth=_depth(row)
        self.mid=(self.depth[0][0][0]+self.depth[1][0][0])/2
        self.check(cut)
        prior,self.resting=self.resting,[]
        # Same-side orders take price priority, then insertion order.
        liquidated=len(self.liquidations)
        for ref,q,limit in sorted(prior,key=lambda item:(item[1]<0,-item[2] if item[1]>0 else item[2])):
            if len(self.liquidations)>liquidated:
                self.reject(cut,ref,q,'liquidated')
                continue
            self.match(cut,ref,q,limit,True)
            if self.qty:self.check(cut)

    def pay(self,cut,row,held):
        q,reference,generation=held
        if not q:return
        price=_decimal(row['price'],positive=True) if row.get('price') is not None else reference
        amount=-q*abs(self.unit(price))*_decimal(row['rate'])
        self.funding+=amount
        self.wallet+=amount
        if self.qty and self.generation==generation:
            self.accrued+=amount*min(Decimal(1),abs(self.qty/q))
        self.payments.append(dict(time_ms=cut,settlement_ms=row['time_ms'],position=str(q),price=str(price),
                                  amount=str(amount),source='settlement' if row.get('price') is not None else 'reference'))

    def settle(self,cut,row):
        price=_decimal(row['price'],positive=True)
        next_price=_decimal(row['next_price'],positive=True) if 'next_price' in row else None
        self.cancel(cut,'expiry')
        quantity=self.qty
        if quantity:
            self.fill(cut,'expiry',-quantity,price,'taker','settlement')
        self.reset()
        if quantity and 'next_price' in row:
            self.fill(cut,'roll',quantity,next_price,'taker','roll')

    def finish(self):
        open_pnl=self.pnl()
        return dict(profile=PROFILE,settlement_unit='base' if self.inverse else 'quote',execution=self.execution,
                    position=str(self.qty),margin=str(self.margin),isolated_funding=str(self.accrued),
                    wallet=str(self.wallet),equity=str(self.wallet+open_pnl),unrealized=str(open_pnl),
                    realized=str(self.realized),fees=str(self.fees),funding=str(self.funding),
                    insurance=str(self.insurance),liquidations=self.liquidations,payments=self.payments,
                    fills=self.fills,rejections=self.rejections,
                    pending=[dict(id=r,quantity=str(q),limit=str(p)) for r,q,p in self.resting])


def replay(orders,legs,options,as_of):
    """Each leg owns observations until expiry. Late funding follows its original exposure."""
    if not timestamp(as_of) or type(orders)!=list or not 1<=len(orders)<=1000:
        raise ValueError('Expected 1..1000 orders and a valid observation cut.')
    timeline=[]
    active='journal' if options.get('execution','journal')=='journal' else 'depth'
    def add(cut,kind,row,leg):
        if not timestamp(cut):raise ValueError('Invalid replay time.')
        if cut<=as_of:timeline.append((cut,kind,row,leg))
    for i,leg in enumerate(legs):
        for k,kind in [('books',3),('marks',4),('funding',5)]:
            for row in leg[k]:
                if row.get('kind')=='gap':raise ValueError('Recorded gap in venue stream.')
                cut=max(row['time_ms'],row.get('received_at',row['time_ms']))
                if k=='funding':
                    add(row['time_ms'],0,row,i)
                add(cut,kind,row,i)
        if leg.get('expiry'):add(leg['expiry']['time_ms'],2,leg['expiry'],i)
    names=set()
    for i,order in enumerate(orders):
        if type(order)!=dict or 'time_ms' not in order or 'quantity' not in order:
            raise ValueError('Invalid order.')
        ref=order.get('fill_id',str(i))
        if type(ref)!=str or not 1<=len(ref)<=128 or ref in names:raise ValueError('Invalid order identifier.')
        names.add(ref)
        if not timestamp(order['time_ms']) or order['time_ms']>as_of:raise ValueError('Order outside observation cut.')
        add(order['time_ms'],6,order,ref)
    timeline.sort(key=lambda t:(t[0],t[1]))
    with localcontext() as ctx:
        ctx.prec=48
        account=Account(options)
        current=0
        due={}
        for cut,kind,row,leg in timeline:
            if kind==0:
                stamp=(leg,row['time_ms'])
                if stamp in due:raise ValueError('Duplicate funding settlement.')
                due[stamp]=(account.qty,account.reference(),account.generation)
            elif kind==2:
                account.settle(cut,row)
                current=leg+1 if 'next_price' in row else None
            elif kind in (3,4):
                if leg!=current:continue
                if kind==3:account.book(cut,row)
                elif row['time_ms']>=account.latest_mark:
                    account.latest_mark=row['time_ms']
                    account.mark=_decimal(row['mark'],positive=True)
            elif kind==5:
                account.pay(cut,row,due[(leg,row['time_ms'])])
            else:
                q=_decimal(row['quantity'])
                if not q:raise ValueError('Zero quantity.')
                if current is None:raise ValueError('Order follows final expiry.')
                if active=='journal':
                    account.fill(cut,leg,q,_decimal(row['price'],positive=True),'taker','journal')
                else:
                    limit=_decimal(row['limit'],positive=True) if 'limit' in row else None
                    account.match(cut,leg,q,limit)
            account.check(cut)
        return account.finish()
