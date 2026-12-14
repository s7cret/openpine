"""Bounded output sink and range readers; exact JSON scalars inside Parquet."""

import csv
import math
import os
import shutil
from dataclasses import asdict
from pathlib import Path

from packages.contracts import gradient_fill, markers, visual_ohlc
from packages.contracts.colors import valid as valid_color
from packages.contracts.visual_panes import WINDOW
from packages.contracts.visual_display import FIELD as DISPLAY_FIELD, split_metadata
from packages.contracts.wire import canonical, loads
from .columnar import connection, quoted
from .trade_index import TradeIndex


MIXED_OUTPUT_PREFIX = 'openpine.output-prefix.8'


def _validate_fill_endpoints(meta, endpoints):
    kinds = [endpoint.get('kind') for endpoint in endpoints]
    if meta.get('schema_version')==gradient_fill.SCHEMA:
        if kinds != [meta['mask']]*2:
            raise ValueError('Gradient fill references differ from its mask.')
        return
    if kinds!=['plot','plot'] and (WINDOW in meta or kinds!=['hline','hline']):
        raise ValueError('Fill references unavailable, mixed or incompatible with its window.')

class ResultSink:
    def trade_history_factory(self):return TradeIndex(self.directory)
    def __init__(self, objects, directory, *, threads=1, memory_mb=128):
        self.objects, self.directory = objects, Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.threads, self.memory_mb = threads, memory_mb
        self.files, self.outputs = [], {}
        self.rows = 0
        self.stream = None
        self.trade_sink=None
        self.label_journal=None
        self.line_journal=None
        self.box_journal=None
        self.polyline_journal=None
        self.cleanups=[]
        self.observed_simulation=False

    def enable_labels(self):
        from .label_journal import LabelJournal
        self.label_journal = LabelJournal(self.objects)

    def emit_labels(self, index, time, events):
        self.label_journal.emit(index, time, events)

    def validate_labels(self, labels):
        if self.label_journal is None or self.label_journal.records != labels.event_count:
            raise ValueError('Label checkpoint and journal counts differ.')

    def enable_lines(self):
        from .line_journal import LineJournal
        self.line_journal = LineJournal(self.objects)

    def emit_lines(self, index, time, events):
        self.line_journal.emit(index, time, events)

    def validate_lines(self, lines):
        if self.line_journal is None or self.line_journal.records != lines.event_count:
            raise ValueError('Line checkpoint and journal counts differ.')

    def enable_boxes(self):
        from .box_journal import BoxJournal
        self.box_journal = BoxJournal(self.objects)

    def emit_boxes(self, index, time, events):
        self.box_journal.emit(index, time, events)

    def validate_boxes(self, boxes):
        if self.box_journal is None or self.box_journal.records != boxes.event_count:
            raise ValueError('Box checkpoint and journal counts differ.')

    def enable_polylines(self):
        from .polyline_journal import PolylineJournal
        self.polyline_journal = PolylineJournal(self.objects)

    def emit_polylines(self, index, time, events):
        self.polyline_journal.emit(index, time, events)

    def validate_polylines(self, polylines):
        if self.polyline_journal is None or self.polyline_journal.records != polylines.event_count:
            raise ValueError('Polyline checkpoint and journal counts differ.')

    def drawing_journals(self):
        return [(kind, journal, schema) for kind, journal, schema in (
            ('label_journal', self.label_journal, 'openpine.output-prefix.4'),
            ('line_journal', self.line_journal, 'openpine.output-prefix.5'),
            ('box_journal', self.box_journal, 'openpine.output-prefix.6'),
            ('polyline_journal', self.polyline_journal, 'openpine.output-prefix.7')) if journal is not None]

    def enable_simulation(self,*,indexed=False,observed=False):
        from .trades import TradeSink
        if self.trade_sink is not None:raise ValueError('Simulation sink is already enabled.')
        self.trade_sink=TradeSink(self.objects,self.directory/'trades',threads=self.threads,memory_mb=self.memory_mb,indexed=indexed)
        self.observed_simulation=observed

    def simulation_emit(self,events):self.trade_sink.emit(events)

    def simulation_prefix_events(self):
        from .trades import prefix_events
        return prefix_events(self.trade_sink)

    def simulation_marks(self):
        from .trades import prefix_events
        return prefix_events(self.trade_sink, marks=True)

    def validate_simulation(self,broker,*,observation=None):
        if getattr(broker,'performance',None) and self.trade_sink.closed_records!=broker.performance.history.count:raise ValueError('Closed trade index differs from the broker history.')
        if (self.trade_sink is None or self.trade_sink.records!=broker.event_count or self.trade_sink.last is None
                or self.trade_sink.last['bar_index']!=broker.count-1+bool(observation) or self.trade_sink.last['time']!=(observation['time'] if observation else broker.last_time)
                or self.trade_sink.last['value']!=broker.statistics()):raise ValueError('Broker state differs from its committed journal boundary.')

    def emit(self, output_id, title, value_type, value, index, timestamp, *, presentation=None):
        presentation, display = split_metadata(presentation)
        ohlc = presentation is not None and 'bar' in presentation
        gradient = presentation is not None and 'gradient' in presentation
        if gradient:
            if value is not None:
                raise ValueError('Gradient fill requires a null scalar slot.')
            gradient_meta=gradient_fill.event(presentation,'bands.gradient_'+str(presentation.get('mask')),6)
        if ohlc:
            if value is not None:
                raise ValueError('Visual OHLC output requires a null scalar slot.')
            visual_ohlc.validate_event(presentation, 'ohlc.' + presentation['kind'], 6)
        if self.stream is None:
            self.stream = (self.directory / "output.csv").open("w", newline="", encoding="utf-8")
            self.writer = csv.writer(self.stream)
            self.start, self.end = index, index
        info = self.outputs.setdefault(output_id, {"output_id": output_id, "title": title,
            "value_type": asdict(value_type), "count": 0, "null_count": 0, "last": None})
        info["count"] += 1
        info["null_count"] += value is None
        info["last"] = value
        if presentation is not None:
            from packages.contracts.colors import validate_presentation,stored_plot_version,PRESENTATION_SCHEMA
            # Runtime has already checked the version-specific width boundary.
            if gradient:
                meta={'schema_version':gradient_fill.SCHEMA,**gradient_meta,'references':list(gradient_meta['references'])}
            elif ohlc:
                meta = {'schema_version': visual_ohlc.SCHEMA, **{k:v for k,v in presentation.items() if k!='bar'}}
            elif presentation.get('kind') in markers.KINDS:
                markers.presentation(presentation,6)
                meta={'schema_version':markers.SCHEMA,
                      **{k:v for k,v in presentation.items() if k not in ('color','textcolor')}}
                if meta['kind']==markers.ARROW:
                    info['max_abs']=max(info.get('max_abs',0.0),abs(value) if value is not None else 0.0)
            elif 'kind' in presentation:
                from packages.contracts.bands import presentation as validate_layer,SCHEMA
                validate_layer(presentation,stored_plot_version(presentation))
                meta={'schema_version':SCHEMA,**{k:v for k,v in presentation.items() if k!='color'}}
                meta['references']=list(meta['references'])
            else:
                validate_presentation(presentation,stored_plot_version(presentation))
                meta={'schema_version':PRESENTATION_SCHEMA,**{k:v for k,v in presentation.items() if k!='color'}}
            if display is not None:
                meta[DISPLAY_FIELD] = display
            if meta.get('kind')=='fill':
                endpoints=[self.outputs.get(ref,{}).get('presentation',{}) for ref in meta['references']]
                _validate_fill_endpoints(meta,endpoints)
            previous = info.get('presentation')
            if previous is not None and previous != meta:
                # The engine accepts a variable shift only for v5. It is metadata,
                # so the latest shift applies to the whole stored range.
                if 'offset' not in previous or 'offset' not in meta or dict(previous, offset=meta['offset']) != meta:
                    raise ValueError('Plot presentation changed.')
            info['presentation']=meta
            if meta.get('trackprice'):
                info['last_color']=presentation['color']
        if gradient:
            payload = canonical({'value':None,'gradient':presentation['gradient']})
        elif ohlc:
            payload = canonical({'value': None, 'bar': presentation['bar']})
        else:
            payload=canonical(value if presentation is None else {'value':value,'color':presentation['color'],**({'textcolor':presentation['textcolor']} if 'textcolor' in presentation else {})})
        if self.rows%1000==0 or len(payload)>65536:
            from .disk import guard
            guard(self.directory,max(1024**2,2*len(payload)))
        self.writer.writerow((index, timestamp, output_id, payload.decode("utf-8")))
        self.end = index
        self.rows += 1
        if self.rows >= 100_000:
            self.flush()

    def flush(self):
        if self.stream is None:
            return
        self.stream.close(); self.stream = None
        parquet = self.directory / "output.parquet"
        with connection(threads=self.threads, memory_mb=self.memory_mb, temporary=self.directory) as db:
            db.execute(f"COPY (SELECT * FROM read_csv({quoted(self.directory/'output.csv')}, header=false, "
                "columns={'bar_index':'BIGINT','time':'BIGINT','output_id':'VARCHAR','value_json':'VARCHAR'}, nullstr='')) "
                f"TO {quoted(parquet)} (FORMAT PARQUET,COMPRESSION ZSTD)")
        sha = self.objects.publish(parquet)
        self.files.append({"object_id": sha, "start": self.start, "end": self.end + 1, "rows": self.rows})
        parquet.unlink(); (self.directory / "output.csv").unlink()
        self.rows = 0

    def finish(self, summary):
        self.flush()
        if self.trade_sink is not None:summary={**summary,'simulation':{**summary['simulation'],'journal':self.trade_sink.finish()}}
        if journals := self.drawing_journals():
            summary = {**summary, **{kind: journal.publication() for kind, journal, _ in journals}}
        summary = dict(summary)
        editable = summary.pop('editable', {})
        outputs = [{**row, 'editable': editable[site]} if site in editable else row
                   for site, row in self.outputs.items()]
        return {**summary, "outputs": outputs, "series": self.files}

    def close(self):
        for cleanup in self.cleanups:cleanup()
        self.cleanups=[]
        if self.stream:
            self.stream.close(); self.stream = None
        if self.trade_sink is not None:self.trade_sink.close()

    def checkpoint(self,completed,*,simulation_completed=None,observations=None):
        pending=None
        if self.stream:
            # The scratch tail is not a recovery root; copy_file fsyncs CAS.
            self.stream.flush()
            pending={"object_id":self.objects.copy_file(self.directory/"output.csv"),
                "rows":self.rows,"start":self.start,"end":self.end+1}
        value={"schema_version":"openpine.output-prefix.1","completed":completed,
            "files":list(self.files),"outputs":[dict(v) for v in self.outputs.values()],"pending":pending}
        if self.trade_sink is not None:
            value.update(schema_version='openpine.output-prefix.2',simulation=self.trade_sink.checkpoint(completed if simulation_completed is None else simulation_completed))
            if self.observed_simulation:
                if type(simulation_completed) is not int or not completed<=simulation_completed<=completed+1 or type(observations) is not int or observations<simulation_completed:raise ValueError('Invalid observed simulation output boundary.')
                value.update(schema_version='openpine.output-prefix.3',simulation_completed=simulation_completed,observations=observations)
        if journals := self.drawing_journals():
            value['schema_version'] = MIXED_OUTPUT_PREFIX if self.trade_sink is not None else journals[-1][2]
            for kind, journal, _ in journals:
                value[kind] = journal.checkpoint()
        return value

    def restore(self,state,completed):
        if journals := self.drawing_journals():
            keys = {kind for kind, _, _ in journals}
            schema = MIXED_OUTPUT_PREFIX if self.trade_sink is not None else journals[-1][2]
            if type(state) is not dict or state.get('schema_version') != schema or not keys <= state.keys():
                raise ValueError('Missing drawing output prefix.')
            for kind, journal, _ in journals:
                journal.restore(state[kind], completed)
            state = {k: v for k, v in state.items() if k not in keys}
            if self.trade_sink is None:
                state['schema_version'] = 'openpine.output-prefix.1'
            elif self.observed_simulation:
                state['schema_version'] = 'openpine.output-prefix.3'
            else:
                state['schema_version'] = 'openpine.output-prefix.2'
        if self.trade_sink is not None:
            if self.observed_simulation:
                if (type(state) is not dict or state.keys()!={'schema_version','completed','files','outputs','pending','simulation','simulation_completed','observations'} or state.get('schema_version')!='openpine.output-prefix.3'
                        or type(state.get('simulation_completed')) is not int or not completed<=state['simulation_completed']<=completed+1
                        or type(state.get('observations')) is not int or state['observations']<state['simulation_completed']):raise ValueError('Invalid observed simulation prefix.')
                self.trade_sink.restore(state['simulation'],state['simulation_completed'],observations=state['observations'])
                state={k:v for k,v in state.items() if k not in ('simulation_completed','observations')};state['schema_version']='openpine.output-prefix.2'
            else:
                if type(state) is not dict or 'simulation' not in state:raise ValueError('Missing strategy output prefix.')
                self.trade_sink.restore(state['simulation'],completed)
            if type(state) is not dict or state.keys()!={'schema_version','completed','files','outputs','pending','simulation'} or state['schema_version']!='openpine.output-prefix.2':
                raise ValueError('Missing strategy output prefix.')
            state={k:v for k,v in state.items() if k!='simulation'};state['schema_version']='openpine.output-prefix.1'
        if (self.stream is not None or self.files or self.outputs or type(state) is not dict
                or state.keys()!={"schema_version","completed","files","outputs","pending"}
                or state["schema_version"]!="openpine.output-prefix.1" or state["completed"]!=completed
                or type(state["files"]) is not list or type(state["outputs"]) is not list):
            raise ValueError("Invalid output checkpoint prefix.")
        outputs={}
        for info in state["outputs"]:
            if (type(info) is not dict or info.keys()-{'max_abs','last_color'}!={"output_id","title","value_type","count","null_count","last",*(['presentation'] if 'presentation' in info else [])}
                    or type(info["output_id"]) is not str or info["output_id"] in outputs
                    or type(info["count"]) is not int or info["count"]!=completed
                    or type(info["null_count"]) is not int or not 0<=info["null_count"]<=completed):
                raise ValueError("Invalid output prefix metadata.")
            outputs[info["output_id"]]=dict(info)
            if 'presentation' in info:
                from packages.contracts.colors import presentation_metadata
                presentation_metadata(info['presentation'])
                if (info['presentation']['schema_version'] in (visual_ohlc.SCHEMA,gradient_fill.SCHEMA)
                        and (info['last'] is not None or info['null_count'] != info['count'])):
                    raise ValueError('Invalid structured visual scalar descriptor.')
        for info in outputs.values():
            meta=info.get('presentation',{})
            if (bool(meta.get('trackprice'))!=('last_color' in info)
                    or 'last_color' in info and not valid_color(info['last_color'])):
                raise ValueError('Invalid tracked plot color in output prefix.')
            arrow=meta.get('schema_version')==markers.SCHEMA and meta.get('kind')==markers.ARROW
            if arrow != ('max_abs' in info):
                raise ValueError('Invalid arrow output prefix.')
            if arrow:
                maximum,last=info['max_abs'],info['last']
                if (type(maximum) is not float or not math.isfinite(maximum) or maximum<0
                        or last is not None and (type(last) is not float or not abs(last)<=maximum)
                        or info['null_count']==completed and maximum!=0):
                    raise ValueError('Invalid arrow magnitude in output prefix.')
            if meta.get('kind')=='fill':
                endpoints=[outputs.get(ref,{}).get('presentation',{}) for ref in meta['references']]
                _validate_fill_endpoints(meta,endpoints)
        total=0
        for part in [*state["files"],*([state["pending"]] if state["pending"] is not None else [])]:
            if (type(part) is not dict or part.keys()!={"object_id","start","end","rows"}
                    or any(type(part[k]) is not int for k in ("start","end","rows"))
                    or not 0<=part["start"]<part["end"]<=completed or not 1<=part["rows"]<=100000):
                raise ValueError("Invalid output checkpoint part.")
            self.objects.verify(part["object_id"]);total+=part["rows"]
        if total!=sum(info["count"] for info in outputs.values()):
            raise ValueError("Output prefix contains a different number of values.")
        self.files=list(state["files"]);self.outputs=outputs
        if state["pending"] is not None:
            pending=state["pending"]
            if pending["rows"]>=100000:raise ValueError("Output tail should have been sealed.")
            shutil.copyfile(self.objects.verify(pending["object_id"]),self.directory/"output.csv")
            self.rows,self.start,self.end=pending["rows"],pending["start"],pending["end"]-1
            self.stream=(self.directory/"output.csv").open("a",newline="",encoding="utf-8")
            self.writer=csv.writer(self.stream)


def series_rows(objects, summary, start=0, end=None, *, presentation=False):
    end = summary["observation_count"] if end is None else end
    # IDs are opaque: lexical order puts call:106 before call:94. Publications
    # already preserve the declared output order, including checkpoint prefixes.
    descriptors = {o['output_id']: o.get('presentation', {}) for o in summary.get('outputs', ())}
    order = list(descriptors)
    with connection() as db:
        for part in summary["series"]:
            if part["start"] >= end or part["end"] <= start:
                continue
            cursor = db.execute("SELECT bar_index,time,output_id,value_json FROM read_parquet(?) "
                "WHERE bar_index>=? AND bar_index<? ORDER BY bar_index,"+
                ("list_position(?,output_id)," if order else "")+"output_id",
                [str(objects.verify(part["object_id"])), start, end,*([order] if order else [])])
            while batch := cursor.fetchmany(8192):
                for index, timestamp, output_id, value in batch:
                    decoded=loads(value)
                    meta = descriptors.get(output_id, {})
                    if meta.get('schema_version') == gradient_fill.SCHEMA or type(decoded) is dict and 'gradient' in decoded:
                        gradient_fill.validate_row(decoded,meta if order else None)
                        yield index,timestamp,output_id,decoded if presentation else None
                    elif meta.get('schema_version') == visual_ohlc.SCHEMA or type(decoded) is dict and 'bar' in decoded:
                        visual_ohlc.validate_row(decoded, meta if order else None)
                        yield index, timestamp, output_id, decoded if presentation else None
                    elif type(decoded) is dict:
                        from packages.contracts.colors import valid
                        if decoded.keys() not in ({'value','color'},{'value','color','textcolor'}) or not valid(decoded['color']) or ('textcolor' in decoded and not valid(decoded['textcolor'])):raise ValueError('Invalid colored output row.')
                        yield index,timestamp,output_id,decoded if presentation else decoded['value']
                    else:yield index, timestamp, output_id, decoded
