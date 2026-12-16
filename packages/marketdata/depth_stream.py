"""One bounded public L2 image per feed. Discard the image after any invalid update."""
from decimal import Decimal
import re
import zlib

from ._asian import stamp
from .binance_venue import PREFIX


def amount(value, *, zero=False, signed=False):
    if (type(value) is not str or len(value) > 64 or not re.fullmatch(r'-?[0-9]+(?:\.[0-9]+)?', value)
            or not signed and value.startswith('-') or not zero and not Decimal(value)):
        raise ValueError('Invalid event decimal.')
    return value


def sequence(value):
    if type(value) is not int or not 0 <= value < 2**63:
        raise ValueError('Invalid venue sequence.')
    return value


def _side(image, rows, limit):
    if type(rows) is not list or len(rows) > 5000:
        raise ValueError('Invalid depth batch.')
    levels = image.copy()
    seen = set()
    for row in rows:
        if type(row) is not list or len(row) < 2:
            raise ValueError('Invalid depth level.')
        px, size = amount(row[0]), amount(row[1], zero=True)
        price = Decimal(px)
        if price in seen:
            raise ValueError('Duplicate price in depth batch.')
        seen.add(price)
        if Decimal(size):
            levels[price] = (px, size)
        else:
            levels.pop(price, None)
    if len(levels) > limit:
        raise ValueError('Depth image exceeds budget. Resync required.')
    return levels


def checksum(bids, asks):
    """Legacy signed OKX CRC32. Current books channels use sequence links and zero CRC."""
    parts = []
    for i in range(25):
        for side in (bids, asks):
            if i < len(side):
                parts.extend(side[i])
    value = zlib.crc32(':'.join(parts).encode('ascii'))
    return value - 2**32 if value >= 2**31 else value


class Depth:
    def __init__(self, key):
        self.key = key
        self.last = self.cross = self.anchor = None
        self.bids, self.asks = {}, {}

    def seed(self, transport, control):
        # The socket is already open and buffering while REST obtains the cut.
        data = transport(PREFIX[self.key.market] + 'depth',
                         {'symbol': self.key.symbol, 'limit': 1000}, control=control)
        self.anchor = sequence(data['lastUpdateId'])
        self.bids = _side({}, data['bids'], 1000)
        self.asks = _side({}, data['asks'], 1000)
        self.last = None

    def apply(self, frame):
        try:
            return self._update(frame)
        except (ValueError, KeyError, TypeError, IndexError):
            self.__init__(self.key)
            raise

    def _update(self, frame):
        previous = self.last
        crc = cross = None
        # Binance spot uses a covering ID range. Futures link updates via pu.
        if self.key.exchange == 'binance':
            if frame['e'] != 'depthUpdate' or frame['s'] != self.key.symbol or self.anchor is None:
                raise ValueError('Depth requires the matching Binance REST snapshot.')
            start, end = sequence(frame['U']), sequence(frame['u'])
            if start > end:
                raise ValueError('Inverted sequence range.')
            spot = self.key.market == 'spot'
            if previous is None:
                target = self.anchor + int(spot)
                if end < target:
                    return None
                if start > target:
                    raise ValueError('Binance snapshot gap.')
            elif end <= previous:
                return None
            elif (start > previous + 1 if spot else sequence(frame['pu']) != previous):
                raise ValueError('Binance depth gap.')
            bids, asks, when = frame['b'], frame['a'], stamp(frame['E'])
            limit = 5000
        elif self.key.exchange == 'bybit':
            data = frame['data']
            if data['s'] != self.key.symbol or frame['type'] not in ('snapshot', 'delta'):
                raise ValueError('Invalid Bybit depth.')
            end, cross = sequence(data['u']), sequence(data['seq'])
            if frame['type'] == 'snapshot' or end == 1:
                previous = None
            elif end == previous and cross == self.cross:
                return None
            elif previous is None or end != previous + 1 or cross <= self.cross:
                raise ValueError('Bybit depth gap.')
            bids, asks, when = data['b'], data['a'], stamp(frame['ts'])
            limit = 50
        else:
            data, = frame['data']
            end = sequence(data['seqId'])
            if frame['action'] == 'snapshot' and data['prevSeqId'] == -1:
                previous = None
            elif frame['action'] != 'update' or previous is None or sequence(data['prevSeqId']) != previous:
                raise ValueError('OKX depth gap.')
            elif end == previous:
                if data['asks'] or data['bids']:
                    raise ValueError('OKX update without sequence advance.')
                return None
            # A linked smaller seqId is a documented exchange maintenance reset.
            bids, asks, when = data['bids'], data['asks'], stamp(data['ts'])
            crc, limit = data.get('checksum', 0), 400
            if type(crc) is not int:
                raise ValueError('Invalid OKX checksum.')
        reset = previous is None and self.key.exchange != 'binance'
        buy = _side({} if reset else self.bids, bids, limit)
        sell = _side({} if reset else self.asks, asks, limit)
        if not buy or not sell or max(buy) >= min(sell):
            raise ValueError('Empty or crossed depth image.')
        top = [[list(side[p]) for p in sorted(side, reverse=reverse)[:50]]
               for side, reverse in ((buy, True), (sell, False))]
        if crc and checksum(*top) != crc:
            raise ValueError('Invalid depth checksum.')
        self.bids, self.asks, self.last, self.cross = buy, sell, end, cross
        return dict(time_ms=when, sequence=end, previous=previous, kind='book',
                    action='snapshot' if previous is None else 'update',
                    **(dict(checksum=crc) if crc else {}), bids=top[0], asks=top[1], bid=top[0][0][0], ask=top[1][0][0])
