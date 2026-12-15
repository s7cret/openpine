"""Explicit Binance monthly archive source; SHA256 and bounded ZIP/CSV parsing."""

import csv
import hashlib
import io
import re
import urllib.error
import urllib.request
from urllib.parse import quote
import zipfile
from datetime import UTC, datetime

from .history import HistoryPage, normalize_rows
from .timeframes import INTERVALS, floor_open, next_open

BASE='https://data.binance.vision/data/spot/monthly/klines'


ARCHIVES = {'spot':BASE, **{market:f'https://data.binance.vision/data/futures/{path}/monthly/klines'
                            for market,path in [('usdm','um'),('coinm','cm')]}}


def _range_retry(url, control, size):
    """Retry a stalled monthly download over small ranges. Caller still verifies SHA256."""
    block=16384
    if not block<size<=256*block:
        raise ValueError('Unsupported archive range budget.')
    parts=[]
    for start in range(0,size,block):
        control.check()
        end=min(size,start+block)-1
        request=urllib.request.Request(url,headers={'Range':f'bytes={start}-{end}'})
        try:
            with urllib.request.urlopen(request,timeout=min(10,max(.1,control.deadline-control.clock()))) as response:
                if response.status!=206 or response.headers.get('Content-Range')!=f'bytes {start}-{end}/{size}':
                    raise ValueError('Invalid archive range response.')
                piece=response.read(end-start+2)
                if len(piece)!=end-start+1:
                    raise ValueError('Incomplete archive range response.')
                parts.append(piece)
        except urllib.error.HTTPError as error:
            error.close()
            raise OSError('Interrupted range retry, no archive published.') from error
    control.check()
    return b''.join(parts)


def download(url, control, max_bytes):
    if not any(url.startswith(base+'/') for base in ARCHIVES.values()): raise ValueError('Unsupported archive endpoint.')
    for attempt in range(4):
        control.check()
        declared=0
        try:
            with urllib.request.urlopen(url,timeout=min(10,max(.1,control.deadline-control.clock()))) as response:
                declared=int(response.headers.get('Content-Length',0))
                if not 0<=declared<=max_bytes:raise ValueError('Invalid archive response size.')
                parts=[];size=0
                while True:
                    control.check();part=response.read(min(65536,max_bytes+1-size))
                    if not part:break
                    parts.append(part);size+=len(part)
                    if size>max_bytes:raise ValueError('Archive response exceeds its byte budget.')
                return b''.join(parts)
        except urllib.error.HTTPError as error:
            status=error.code;error.close()
            if status==404: raise FileNotFoundError('Monthly archive is not available; select the REST source.') from error
            if status not in (429,500,502,503,504) or attempt==3: raise OSError('Archive HTTP request failed.') from error
        except TimeoutError:
            if 16384<declared<=256*16384:
                return _range_retry(url,control,declared)
            if attempt==3: raise
        except (urllib.error.URLError,ConnectionError):
            if attempt==3: raise
        control.wait(.25*2**attempt)
    raise RuntimeError('Unreachable archive retry state.')


class ArchiveHistory:
    def __init__(self, rest_provider, *, downloader=download):self.rest,self.downloader=rest_provider,downloader

    def pages(self,request,*,start,stop,as_of,control):
        key=request.instrument
        if key.exchange!='binance' or key.market not in ARCHIVES or key.price_kind!='trade':
            raise ValueError('Monthly archives require Binance spot or futures trade candles.')
        month=floor_open(start,'M');confirmed=min(stop,floor_open(as_of,request.timeframe));cursor=start
        while cursor<confirmed:
            control.check()
            date=datetime.fromtimestamp(month/1000,UTC);month_end=next_open(month,'M')
            if month_end>as_of:raise FileNotFoundError('The current monthly archive is not final; select REST.')
            interval='1mo' if request.timeframe=='M' else INTERVALS[request.timeframe]
            name=f'{request.instrument.symbol}-{interval}-{date:%Y-%m}.zip'
            url=f'{ARCHIVES[request.instrument.market]}/{quote(request.instrument.symbol,safe="")}/{interval}/{quote(name,safe="")}'
            checksum=self.downloader(url+'.CHECKSUM',control,512).decode('utf-8').strip()
            match=re.fullmatch(r'([0-9a-fA-F]{64})\s+\*?'+re.escape(name),checksum)
            if match is None:raise ValueError('Invalid archive checksum document.')
            raw=self.downloader(url,control,32*1024*1024)
            sha=hashlib.sha256(raw).hexdigest()
            if sha!=match[1].lower():raise ValueError('Archive SHA256 mismatch.')
            end=min(confirmed,month_end);rows=[];unit=None
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                entries=archive.infolist()
                if (len(entries)!=1 or entries[0].filename!=name[:-4]+'.csv'
                        or entries[0].file_size>128*1024*1024 or entries[0].flag_bits&1):
                    raise ValueError('Unexpected or oversized archive contents.')
                with archive.open(entries[0]) as stream,io.TextIOWrapper(stream,encoding='utf-8',newline='') as text:
                    for number,row in enumerate(csv.reader(text)):
                        if number>100000:raise ValueError('Archive exceeds the bounded monthly row count.')
                        if number%1000==0:control.check()
                        if len(row)!=12:raise ValueError('Malformed archive CSV row.')
                        if not number and row[0] in ('open_time','Open time'):continue
                        timestamp=int(row[0]);close=int(row[6])
                        # January/February 2025 Spot weekly files still use milliseconds.
                        # Infer once from the named month, rejecting mixed-unit archives.
                        if unit is None:
                            unit=1000 if key.market=='spot' and date.year>=2025 and month*1000<=timestamp<month_end*1000 else 1
                        if unit==1000:
                            if timestamp%1000 or close%1000!=999:
                                raise ValueError('Invalid microsecond archive candle boundaries.')
                            timestamp//=1000;close//=1000
                        if not month<=timestamp<month_end:raise ValueError('Archive row lies outside its named month.')
                        if cursor<=timestamp<end:rows.append([timestamp,*row[1:6],close,*row[7:]])
            bars=normalize_rows(rows,request,cursor,end,as_of,100000)
            yield HistoryPage(cursor,end,bars,sha)
            cursor=end;month=month_end


class AutoHistory(ArchiveHistory):
    """Use complete monthly archives when published, with REST for sparse edges."""
    def pages(self,request,*,start,stop,as_of,control):
        from dataclasses import replace
        rest=replace(request,source='rest')
        cursor=start
        stop=min(stop,floor_open(as_of,request.timeframe))
        if request.instrument.exchange!='binance' or request.instrument.market not in ARCHIVES or request.instrument.price_kind!='trade':
            yield from self.rest.pages(rest,start=start,stop=stop,as_of=as_of,control=control)
            return
        while cursor<stop:
            month=floor_open(cursor,'M')
            end=min(stop,next_open(month,'M'))
            if cursor==month and end==next_open(month,'M'):
                try:
                    page,=super().pages(request,start=cursor,stop=end,as_of=as_of,control=control)
                except FileNotFoundError:
                    pass  # Missing archive only. Never mask a corrupt download.
                else:
                    # Some weekly archives omit the week spanning two months.
                    # Never claim this last opening as covered before its REST page.
                    tail=floor_open(end-1,'W') if request.timeframe=='W' else end
                    if tail<end and next_open(tail,'W')>end and (not page.bars or page.bars[-1].time<tail):
                        yield replace(page,stop_ms=tail)
                        cursor=tail
                    else:
                        yield page
                        cursor=end
                        continue
            yield from self.rest.pages(rest,start=cursor,stop=end,as_of=as_of,control=control)
            cursor=end
