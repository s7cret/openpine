"""An unavailable Binance monthly file may use REST. A broken proof may not."""
from dataclasses import replace
import hashlib
from io import BytesIO
from unittest import TestCase
from unittest.mock import Mock
from zipfile import ZipFile

from packages.contracts.market import HistoryRequest, InstrumentKey
from packages.marketdata.archive import ArchiveHistory, AutoHistory
from packages.marketdata.history import HistoryPage
from packages.marketdata.transport import RequestControl

DAY = 86400000
JAN = 1735689600000
FEB = JAN + 31 * DAY


def zip_source(key, interval, times, duration, *, micros=False):
    name = f'{key.symbol}-{interval}-2025-01.zip'
    buf = BytesIO()
    csv = ''
    if key.market != 'spot':
        csv = 'open_time,open,high,low,close,volume,close_time,quote,count,buy,sell,ignore\n'
    for t in times:
        unit = 1000 if micros else 1
        csv += f'{t*unit},9,12,8,10,1,{(t+duration)*unit-1},10,2,1,1,0\n'
    with ZipFile(buf, 'w') as archive:
        archive.writestr(name[:-4] + '.csv', csv)
    payload = buf.getvalue()
    proof = (hashlib.sha256(payload).hexdigest() + '  ' + name).encode()
    return Mock(side_effect=[proof, payload])


class AutoArchiveTests(TestCase):
    def setUp(self):
        self.rest = Mock()
        self.req = HistoryRequest(InstrumentKey.from_pine('BINANCE:BTCUSDT'), 'D', JAN, FEB, source='auto')
        self.rest.pages.side_effect = lambda request, **kw: [HistoryPage(kw['start'], kw['stop'], (), 'rest')]

    def read(self, provider, req=None):
        request = req or self.req
        return list(provider.pages(request, start=request.start_ms, stop=request.end_ms,
                                   as_of=FEB+14*DAY, control=RequestControl()))

    def test_missing_month_and_partial_edges_use_rest(self):
        downloader = Mock(side_effect=FileNotFoundError())
        provider = AutoHistory(self.rest, downloader=downloader)
        pages = self.read(provider, replace(self.req, start_ms=JAN-DAY, end_ms=FEB+DAY))
        self.assertEqual([(p.start_ms, p.stop_ms) for p in pages], [(JAN-DAY,JAN),(JAN,FEB),(FEB,FEB+DAY)])
        self.assertEqual(downloader.call_count, 1)
        self.assertTrue(all(call.args[0].source=='rest' for call in self.rest.pages.call_args_list))

    def test_corrupt_month_never_uses_rest(self):
        name = b'  BTCUSDT-1d-2025-01.zip'
        for proof in (b'invalid', b'0'*64+name, b'0'*64+b'  OTHER.zip'):
            provider = AutoHistory(self.rest, downloader=Mock(side_effect=[proof, b'bad']))
            with self.assertRaises(ValueError):
                self.read(provider)
            self.rest.pages.assert_not_called()

    def test_spot_and_futures_months_route_by_contract(self):
        for symbol, segment in (('BINANCE:BTCUSDT','/spot/'), ('BINANCE:BTCUSDT.USDM','/futures/um/'),
                                ('BINANCE:BTCUSD_PERP.COINM','/futures/cm/')):
            key = InstrumentKey.from_pine(symbol)
            downloader = zip_source(key,'1d',[JAN+i*DAY for i in range(31)],DAY,micros=key.market=='spot')
            page, = self.read(AutoHistory(self.rest, downloader=downloader),replace(self.req,instrument=key))
            self.assertIn(segment, downloader.call_args.args[0])
            self.assertEqual(len(page.bars),31)
            self.assertEqual(page.bars[-1].time,FEB-DAY)
        self.rest.pages.assert_not_called()

    def test_weekly_millisecond_zip_repairs_last_cross_month_week(self):
        # The Jan 2025 Spot weekly file has Jan 6, 13 and 20 only.
        times=[JAN+i*DAY for i in (5,12,19)]
        download=zip_source(self.req.instrument,'1w',times,7*DAY)
        first,last=self.read(AutoHistory(self.rest,downloader=download),replace(self.req,timeframe='W'))
        self.assertEqual([r.time for r in first.bars],times)
        self.assertEqual((first.stop_ms,last.start_ms,last.stop_ms),(JAN+26*DAY,JAN+26*DAY,FEB))
        self.assertEqual(last.sha256,'rest')

    def test_foreign_identity_cannot_leak_into_binance_archive(self):
        req=replace(self.req,instrument=InstrumentKey.from_pine('BYBIT:BTCUSDT'))
        downloader=Mock()
        self.assertEqual(self.read(AutoHistory(self.rest,downloader=downloader),req)[0].sha256,'rest')
        with self.assertRaises(ValueError):
            self.read(ArchiveHistory(self.rest,downloader=downloader),replace(req,source='archive'))
        downloader.assert_not_called()

    def test_timeout_retry_checks_every_range_and_size(self):
        from unittest.mock import patch
        from packages.marketdata.archive import BASE, download

        class Response(BytesIO):
            def __init__(self, value, size, content_range=None):
                super().__init__(value)
                self.status=206 if content_range else 200
                self.headers={'Content-Length':str(size), 'Content-Range':content_range}
            def read(self, size):
                if self.status==200:
                    raise TimeoutError('stalled response')
                return super().read(size)

        with patch('urllib.request.urlopen') as get:
            get.side_effect=[Response(b'',16387), Response(b'a'*16384,16384,'bytes 0-16383/16387'),
                             Response(b'bcd',3,'bytes 16384-16386/16387')]
            result=download(BASE+'/BTCUSDT/example.zip',RequestControl(),32768)
            self.assertEqual(result,b'a'*16384+b'bcd')
            get.side_effect=[Response(b'',16387),Response(b'a'*16384,16384,'bytes 0-16383/17000')]
            with self.assertRaisesRegex(ValueError,'range'):
                download(BASE+'/BTCUSDT/example.zip',RequestControl(),32768)
