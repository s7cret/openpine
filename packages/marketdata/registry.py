"""Public venue routing. Only application-owned adapters choose HTTP paths."""
from functools import lru_cache
import re
from .transport import HTTPTransport, RateGovernor
from .timeframes import EXECUTION
from packages.contracts.market import MARKETS


def module(exchange):
    if exchange == 'binance':
        from . import binance_venue as venue
    elif exchange == 'bybit':
        from . import bybit_venue as venue
    elif exchange == 'okx':
        from . import okx_venue as venue
    elif exchange == 'deribit':
        from . import deribit_venue as venue
    elif exchange == 'moex':
        from . import moex_venue as venue
    else:
        raise ValueError('Unknown venue.')
    return venue


class PublicHTTP(HTTPTransport):
    def __init__(self, host):
        super().__init__(governor=RateGovernor(limit=600))
        if host=='iss.moex.com':
            from .moex_venue import iss_opener
            self.opener=iss_opener
        self.base='https://'+host.removeprefix('https://').rstrip('/')


    def __call__(self,path,params,*,control=None):
        if not re.fullmatch(r'/[\w/.-]+',path) or '..' in path:
            raise ValueError('Invalid public API path.')
        from copy import copy
        client=copy(self)
        client.weights={path: 2}
        return HTTPTransport.__call__(client,path,params,control=control)


@lru_cache(maxsize=16)
def transport(host):
    return PublicHTTP(host)


def adapter(key):
    venue=module(key.exchange)
    host=venue.HOST[key.market] if isinstance(venue.HOST,dict) else venue.HOST
    return venue.Adapter(key,transport(host))


def prices(exchange,market):
    if exchange in ('bybit','okx','deribit'):return module(exchange).KINDS[market]
    if exchange=='moex' or market=='spot':return ('trade',)
    if market=='option':
        return ('trade',)
    return ('trade','mark','index')


def frames(exchange,market):
    if (exchange,market)==('binance','spot'):return EXECUTION
    return module(exchange).TIMEFRAMES


def validate(key,tf,source='rest',*,live=False):
    if source=='archive' and key.profile not in ('binance.spot','binance.usdm','binance.coinm'):
        raise ValueError('Archives require Binance Spot or futures trade candles.')
    if key.price_kind not in prices(key.exchange,key.market) or tf not in frames(key.exchange,key.market):
        raise ValueError('Unsupported market timeframe or price kind.')
    if live and (key.exchange=='moex' or key.market=='option' or key.price_kind!='trade'):
        raise ValueError('No supported live candle channel.')


def channels(exchange,market):
    values=getattr(module(exchange),'CHANNELS',())
    return values.get(market,()) if isinstance(values,dict) else values


def matrix():
    from .event_stream import channels as streams
    from packages.contracts.market import InstrumentKey
    return [dict(exchange=e,market=m,price_kinds=list(prices(e,m)),timeframes=list(frames(e,m)),
                 archive=e=='binance' and m in ('spot','usdm','coinm'),live_trade=e!='moex' and m!='option',
                 streams=list(streams(InstrumentKey(e,m,'SAMPLE'))),
                 restricted=list(getattr(module(e),'RESTRICTED',{}).get(m,())),
                 unverified=list(getattr(module(e),'UNVERIFIED',{}).get(m,())),
                 verification='sampled',
                 events=list(channels(e,m)),access='delayed' if e=='moex' else 'public')
            for e,markets in MARKETS.items() for m in markets]
