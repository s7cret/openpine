"""Public venue routing. Only application-owned adapters choose HTTP paths."""
from functools import lru_cache
from importlib import import_module
from threading import Lock
import time
import re
from .transport import HTTPTransport, RateGovernor
from .timeframes import EXECUTION
from packages.contracts.market import MARKETS


@lru_cache(maxsize=32)
def module(exchange):
    if exchange not in MARKETS:
        raise ValueError('Unknown venue.')
    venue=import_module('.'+exchange+'_venue',__package__)
    if set(venue.MARKETS)!=set(MARKETS[exchange])-({'spot'} if exchange=='binance' else set()):
        raise ValueError('Adapter markets disagree with canonical instrument contracts: '+exchange)
    return venue


_health={}
_lock=Lock()


def health():
    with _lock:return {host:dict(row) for host,row in _health.items()}


def _observe(host,started,error=None):
    with _lock:
        item=_health.setdefault(host,dict(requests=0,errors=0))
        item['requests']+=1
        item['errors']+=int(error is not None)
        item.update(latency_ms=round((time.monotonic()-started)*1000),time_ms=time.time_ns()//1000000,
                    status='failed' if error else 'ok',error=type(error).__name__ if error else None)


def endpoint(host):
    domain=host.removeprefix('https://').rstrip('/')
    budget=next((v for suffix,v in [('moex.com',120),('kraken.com',120),('upbit.com',180),
        ('coinbase.com',240),('kucoin.com',180),('bybit.com',300),('gateio.ws',240),
        ('bitget.com',240),('htx.com',180),('hbdm.com',180),('okx.com',240),('deribit.com',180)]
        if domain.endswith(suffix)),600)
    return 'https://'+domain,budget


class PublicHTTP(HTTPTransport):
    def __init__(self, host):
        self.base,budget=endpoint(host)
        super().__init__(governor=RateGovernor(limit=budget))
        if host=='iss.moex.com':
            from .moex_venue import iss_opener
            self.opener=iss_opener


    def __call__(self,path,params,*,control=None):
        if not re.fullmatch(r'/[\w/.-]+',path) or '..' in path:
            raise ValueError('Invalid public API path.')
        from copy import copy
        client=copy(self)
        client.weights={path: 80 if path=='/api/v3/ticker/24hr' else 10 if any(s in path.lower() for s in ('depth','instruments','products')) else 2}
        started=time.monotonic()
        try:
            result=HTTPTransport.__call__(client,path,params,control=control)
        except Exception as error:
            _observe(self.base,started,error)
            raise
        _observe(self.base,started)
        return result


@lru_cache(maxsize=64)
def transport(host):
    return PublicHTTP(host)


def adapter(key):
    venue=module(key.exchange)
    host=venue.HOST[key.market] if isinstance(venue.HOST,dict) else venue.HOST
    return venue.Adapter(key,transport(host))


def prices(exchange,market):
    if hasattr(module(exchange),'KINDS'):return module(exchange).KINDS[market]
    if exchange=='moex' or market=='spot':return ('trade',)
    if market=='option':
        return ('trade',)
    return ('trade','mark','index')


def frames(exchange,market):
    if (exchange,market)==('binance','spot'):return EXECUTION
    values=module(exchange).TIMEFRAMES
    return values[market] if isinstance(values,dict) else values


def live_market(exchange,market):
    return market in getattr(module(exchange),'LIVE_MARKETS',())


def live_frames(exchange,market):
    if not live_market(exchange,market):return ()
    return getattr(module(exchange),'LIVE_TIMEFRAMES',{}).get(market,frames(exchange,market))


def validate(key,tf,source='rest',*,live=False):
    if source=='archive' and key.profile not in ('binance.spot','binance.usdm','binance.coinm'):
        raise ValueError('Archives require Binance Spot or futures trade candles.')
    if key.price_kind not in prices(key.exchange,key.market) or tf not in frames(key.exchange,key.market):
        raise ValueError('Unsupported market timeframe or price kind.')
    if live and (tf not in live_frames(key.exchange,key.market) or key.price_kind!='trade'):
        raise ValueError('No supported live candle channel.')


def channels(exchange,market):
    values=getattr(module(exchange),'CHANNELS',())
    return values.get(market,()) if isinstance(values,dict) else values


def manifest(exchange,market):
    from packages.contracts.wire import digest
    from .event_stream import channels as streams
    from .pool import supported
    from packages.contracts.market import InstrumentKey
    venue=module(exchange)
    if market not in MARKETS[exchange]:raise ValueError('Unknown market.')
    host=venue.HOST[market] if isinstance(venue.HOST,dict) else venue.HOST
    base,budget=endpoint(host)
    row=dict(schema_version='openpine.market-profile.1',exchange=exchange,market=market,
             price_kinds=list(prices(exchange,market)),timeframes=list(frames(exchange,market)),
             archive=exchange=='binance' and market in ('spot','usdm','coinm'),live_trade=live_market(exchange,market),
             streams=list(streams(InstrumentKey(exchange,market,'SAMPLE'))),
             restricted=list(getattr(venue,'RESTRICTED',{}).get(market,())),
             unverified=list(getattr(venue,'UNVERIFIED',{}).get(market,())),
             default_market=MARKETS[exchange][0],sample=venue.SAMPLE[market],live_timeframes=list(live_frames(exchange,market)),
             host=base,weight_per_minute=budget,
             events=list(channels(exchange,market)),access='delayed' if exchange=='moex' else 'public')
    row['pooled']=[ch for ch in row['streams'] if supported(InstrumentKey(exchange,market,'SAMPLE'),ch)]
    return dict(row,manifest_sha256=digest(row),verification='unverified')


def matrix():
    return [manifest(e,m) for e,markets in MARKETS.items() for m in markets]
