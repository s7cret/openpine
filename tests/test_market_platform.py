import tempfile
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

from apps.openpine.bootstrap import local_services
from apps.openpine.data_center import get,post
from apps.openpine.history_service import HistoryJobs
from packages.contracts.market import InstrumentKey
from packages.contracts.model import HistoricalBar
from packages.marketdata.quality import audit,compare
from packages.marketdata.resample import build
from tools.market_soak import Coordinator


def bars(start,n,step=60000):
    return [HistoricalBar(start+i*step,10.,9.,12.,8.,1.) for i in range(n)]


def source(series,tf='1'):
    return SimpleNamespace(rows=lambda:iter(series),manifest={'provenance':{}},identity=SimpleNamespace(timeframe=tf))


class PlatformTests(unittest.TestCase):
    def setUp(self):
        self.root=self.enterContext(tempfile.TemporaryDirectory())
        self.manager=self.enterContext(local_services(self.root))
        self.h=self.enterContext(Coordinator(self.manager,start=False))
        self.config=dict(name='day',symbols=['BYBIT:BTCUSDT'],interval=60,bars=10,timeframe='1',tail=2)

    def test_schedule_restart_priority_dedup_and_tail(self):
        now=6000000
        for n in ('alpha','beta'):
            self.h.scheduler.configure(dict(self.config,name=n))
        self.h.scheduler.tick(now)
        task,=self.h.repository.tasks()
        restored=self.enterContext(Coordinator(self.manager,start=False))
        result=restored.process(task['task_id'])
        self.assertEqual(result['bars'],10,result)
        restored.scheduler.tick(now+100)
        self.assertTrue(all(x['cycles']==1 for x in restored.scheduler.list()))
        restored.scheduler.tick(now+60000)
        task,=restored.repository.tasks('queued')
        result=restored.process(task['task_id'])
        self.assertEqual(result['bars'],2,result)
        self.assertEqual(result['coverage']['bars'],10)
        for name in ('alpha','beta'):
            restored.scheduler.change(name,'pause')
        restored.scheduler.tick(now+120000)
        self.assertFalse(restored.repository.tasks('queued'))
        self.assertTrue(restored.scheduler.change('alpha','delete'))

    def test_schedule_scale_and_backpressure(self):
        for i in range(5):
            self.h.scheduler.configure(dict(self.config,name=f'g{i}',priority=i,
                symbols=[f'BYBIT:T{i}X{j}' for j in range(2000)]))
        self.h.scheduler.tick(6000000)
        self.assertEqual(len(self.h.repository.tasks('queued')),24)
        self.assertEqual(self.h.scheduler.list()[0]['cursor'],0)
        self.assertEqual(len(get(self.h,'members',dict(name='g1',page=7))),208)

    def test_network_loss_retries_then_reopens_without_refetching_old_rows(self):
        self.h.scheduler.configure(dict(self.config,symbols=['BYBIT:TEST0']))
        self.h.scheduler.tick(6000000)
        task,=self.h.repository.tasks('queued')
        self.assertEqual(self.h.process(task['task_id'])['status'],'failed')
        self.h.scheduler.tick(6000100)
        self.assertFalse(self.h.repository.tasks('queued'))
        self.h.scheduler.tick(6005200)
        task,=self.h.repository.tasks('queued')
        self.assertEqual(self.h.process(task['task_id'])['status'],'succeeded')
        self.h.scheduler.tick(6005300)
        self.assertEqual(self.h.scheduler.list()[0]['completed'],1)

    def test_spring_and_fall_dst_and_short_session(self):
        for start,count in [('2024-03-10T05:00:00+00:00',23),('2024-11-03T04:00:00+00:00',25)]:
            ms=int(datetime.fromisoformat(start).timestamp()*1000)
            daily,=build(source(bars(ms,count,3600000),'60'),'D','America/New_York')
            self.assertEqual(daily.volume,count)
            self.assertEqual(daily.time,ms)
        cal=dict(schema_version='openpine.market-schedule.1',start_ms=0,end_ms=900000,open_intervals=[[60000,480000]])
        rows=list(build(source(bars(60000,7)),'5',sessions=cal))
        self.assertEqual([x.volume for x in rows],[5,2])
        self.assertEqual(list(build(source(bars(0,4)),'5')),[])
        self.assertEqual(len(list(build(source(bars(0,14)),'7'))),2)
        for period,count in [('M',31),('W',7)]:
            start=0 if period=='M' else 4*86400000
            combined,=build(source(bars(start,count*24,3600000),'60'),period)
            self.assertEqual(combined.volume,24*count)

    def test_snapshot_quality_and_calendar_lineage(self):
        meta=dict(context_id='demo',symbol='BYBIT:BTCUSDT',timeframe='1',bar_schema='openpine.historical-bars.2')
        ref=self.manager.market.ingest(meta,bars(0,10),dict(provider='test'))
        value=post(self.h,'derive',dict(snapshot_id=ref,target='5',mode='derived',follow=True))
        self.assertEqual(self.manager.market.source(value['snapshot_id']).identity.count,2)
        self.assertEqual(post(self.h,'audit',dict(snapshot_id=ref))['score'],100)
        self.assertEqual(len(get(self.h,'derived',{})),1)
        self.assertEqual(len(get(self.h,'quality',{})),1)
        broken=self.manager.market.ingest(meta,bars(0,2)+bars(180000,1),dict(provider='test'))
        with self.assertRaisesRegex(ValueError,'quarantine'):
            post(self.h,'backtest',dict(request=dict(schema_version='openpine.job-request.2',snapshot_id=broken)))
        with patch.object(type(self.manager),'submit',create=True,return_value=dict(job_id='a'*32)):
            result=post(self.h,'backtest',dict(policy='warn',request=dict(schema_version='openpine.job-request.2',snapshot_id=broken)))
        self.assertEqual(result['warnings']['gap'],1)

    def test_auto_repair_refetches_only_missing_slot(self):
        from packages.marketdata.history import HistoryPage
        from tools.market_soak import Feed
        ranges=[]
        def pages(feed,request,*,start,stop,as_of,control):
            ranges.append([start,stop])
            data=bars(start,(stop-start)//60000)
            if len(ranges)==1:del data[4]
            yield HistoryPage(start,stop,tuple(data),'9'*64)
        with patch.object(Feed,'pages',pages):
            self.h.scheduler.configure(dict(self.config,tail=0,kind='repair'))
            self.h.scheduler.tick(6000000)
            first=self.h.process(self.h.repository.tasks('queued')[0]['task_id'])
            self.assertEqual(first['status'],'failed')
            self.h.scheduler.tick(6000010)
            self.h.scheduler.tick(6005020)
            repaired=self.h.process(self.h.repository.tasks('queued')[0]['task_id'])
            self.assertEqual(repaired['status'],'succeeded',repaired)
            self.assertEqual(repaired['coverage']['bars'],10)
            self.assertEqual(ranges,[[5400000,6000000],[5640000,5700000]])
            self.assertEqual(self.manager.market.source(first['snapshot_id']).identity.count,9)

    def test_correction_rebuilds_parent_without_changing_original(self):
        from packages.marketdata.history import HistoryPage
        from tools.market_soak import Feed
        self.h.scheduler.configure(self.config)
        self.h.scheduler.tick(6000000)
        first=self.h.process(self.h.repository.tasks('queued')[0]['task_id'])
        result=post(self.h,'derive',dict(snapshot_id=first['snapshot_id'],target='5',mode='derived',follow=True))
        def pages(feed,request,*,start,stop,as_of,control):
            yield HistoryPage(start,stop,(HistoricalBar(start,11.,10.,11.,8.,5.),),'1'*64)
        with patch.object(Feed,'pages',pages):
            task=post(self.h,'repair',dict(symbol='BYBIT:BTCUSDT',timeframe='1',start=5400000,stop=5460000))
            changed=self.h.process(task['task_id'])
            self.assertEqual(changed['status'],'succeeded',changed)
            latest=get(self.h,'derived',{})[0]['latest']
            self.assertNotEqual(latest,result['snapshot_id'])
            self.assertEqual(next(iter(self.manager.market.source(latest))).volume,9)
            self.assertEqual(next(iter(self.manager.market.source(result['snapshot_id']))).volume,5)

    def test_unavailable_disk_keeps_last_version_and_allows_resume(self):
        from errno import ENOSPC
        self.h.scheduler.configure(self.config)
        self.h.scheduler.tick(6000000)
        task,=self.h.repository.tasks('queued')
        with patch.object(self.manager.market,'ingest',side_effect=OSError(ENOSPC,'No space')):
            failed=self.h.process(task['task_id'])
        self.assertEqual(failed['status'],'failed')
        self.assertIsNone(failed['snapshot_id'])
        self.h.resume(task['task_id'])
        done=self.h.process(task['task_id'])
        self.assertEqual(done['coverage']['bars'],10)
        self.assertEqual(done['attempts'],2)

    def test_quality_and_seconds(self):
        data=bars(0,6)+[HistoricalBar(480000,50.,50.,50.,50.,1000.)]
        report=audit(data,'1')
        self.assertEqual(report['missing'],2)
        self.assertEqual(set(report['counts']),{'price_jump','volume_spike','gap'})
        self.assertEqual(compare(data,data[1:])['differences'],1)
        key=InstrumentKey.from_pine('BINANCE:BTCUSDT')
        rows=[dict(time_ms=i,trade_id=str(i),price=10,quantity=2,side='buy') for i in (0,10,2000)]
        self.h.event_store().save(key,'trades',tuple(rows),4000)
        result=post(self.h,'seconds',dict(symbol=key.pine_symbol,timeframe='1S',start=0,stop=4000,as_of=4000))
        self.assertEqual([x.volume for x in self.manager.market.source(result['snapshot_id']).rows()],[4.,2.])
