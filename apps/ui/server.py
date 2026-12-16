"""Loopback HTTP adapter. Calculation belongs to execution and isolated workers."""

import argparse
import errno
from contextlib import nullcontext
from dataclasses import asdict
import hmac
import platform
import re
import secrets
import threading
import apsw
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from packages.contracts import Diagnostic, OpenPineError
from packages.contracts.application import CompileRequest
from packages.contracts.marketdata import DataQuery
from packages.contracts.wire import canonical, loads
from apps.openpine.bootstrap import local_manager as JobManager
from packages.execution.service import Application, rejection
from packages.marketdata.binance import BinanceProvider
from packages.marketdata.providers import FileProvider, input_snapshot, snapshot_from_payload
from packages.execution.limits import CoordinatorBusy

ROOT = Path(__file__).resolve().parents[2]
STATIC = Path(__file__).resolve().parent / "static"


def fields(payload, names, optional=()):
    if type(payload) is not dict or not set(names) <= payload.keys() <= set(names).union(optional):
        raise OpenPineError(Diagnostic("INPUT_INVALID", "REQUEST_INVALID", "Missing or extra request fields."))


class Server(ThreadingHTTPServer):
    daemon_threads = False
    allow_reuse_address = True

    def __init__(self, address, directory, *, policy=None, coordinator_policy=None, market_provider=None, socket_factory=None):
        if address[0] not in ("127.0.0.1", "localhost"):
            raise ValueError("The local application must bind to loopback.")
        super().__init__(address, Handler)
        self.token = secrets.token_urlsafe(32)
        self.app = Application()
        self.compile_lock = threading.Lock()
        try:
            self.jobs = JobManager(Path(directory) / "jobs", policy=policy, coordinator_policy=coordinator_policy)
            from .editor import attach
            attach(self.jobs)
            self.connections = threading.BoundedSemaphore(self.jobs.limiter.policy.connections)
            self.heavy_connections = threading.BoundedSemaphore(max(1,self.jobs.limiter.policy.connections-2))
            self.store = self.jobs.market
            from apps.openpine.replay import Replays
            self.replays = Replays(self.jobs)
            from apps.openpine.traces import Traces
            self.traces=Traces(self.jobs)
            from apps.openpine.comparisons import Comparisons
            from apps.openpine.diagnostic_retention import DiagnosticRetention
            self.comparisons=Comparisons(self.jobs)
            self.diagnostic_retention=DiagnosticRetention(self.jobs,self.traces,self.comparisons)
            from apps.openpine.corpus import Runs
            self.corpus = Runs(self.jobs)
            from apps.openpine.experiments import Experiments
            self.experiments=Experiments(self.jobs)
            from apps.openpine.optimization import Searches
            self.searches=Searches(self.jobs,self.experiments)
            from apps.openpine.walkforward import WalkForwards
            self.walkforwards=WalkForwards(self.jobs,self.searches)
            from apps.openpine.history_service import HistoryJobs
            from apps.openpine.live_service import LiveSessions
            self.history=HistoryJobs(self.jobs,provider=market_provider)
            self.history.events_live.restore()
            from apps.openpine.launches import Launches
            self.launches=Launches(self.jobs,self.history)
            self.live=LiveSessions(self.jobs,self.history,socket_factory=socket_factory)
            # Import the old standalone snapshot directory once; keep all sources.
            if not self.jobs.repository.scanned("__snapshots_v1__"):
                from packages.contracts.wire import read_json
                for path in (Path(directory) / "snapshots").glob("*.json"):
                    try:
                        self.store.save(snapshot_from_payload(read_json(path)))
                        self.jobs.repository.record_import(str(path))
                    except (OSError, ValueError) as error:
                        self.jobs.repository.record_import(str(path), error=str(error))
                self.jobs.repository.record_import("__snapshots_v1__")
        except Exception:
            if hasattr(self,'comparisons'):self.comparisons.close()
            if hasattr(self,'corpus'):self.corpus.close()
            if hasattr(self,'walkforwards'):self.walkforwards.close()
            if hasattr(self,'searches'):self.searches.close()
            if hasattr(self,'experiments'):self.experiments.close()
            if hasattr(self,'live'):self.live.close()
            if hasattr(self,'history'):self.history.close()
            if hasattr(self, "jobs"):
                self.jobs.close()
            super().server_close()
            raise

    def server_close(self):
        super().server_close()  # Drain bounded handlers before closing their services.
        if hasattr(self,'debug_replay'):self.debug_replay.close()
        if hasattr(self,'comparisons'):self.comparisons.close()
        if hasattr(self,'traces'):self.traces.close()
        if hasattr(self,'corpus'):self.corpus.close()
        if hasattr(self,'walkforwards'):self.walkforwards.close()
        if hasattr(self,'searches'):self.searches.close()
        if hasattr(self,'experiments'):self.experiments.close()
        if hasattr(self,'live'):self.live.close()
        if hasattr(self,'history'):self.history.close()
        if hasattr(self, "jobs"):
            self.jobs.close()

    def process_request(self, request, client_address):
        if not self.connections.acquire(blocking=False):
            try:
                error=CoordinatorBusy('connections','http',{},0);value={**rejection(error),'admission':{**error.admission, 'not_started':True}}
                raw=canonical(value)
                request.sendall(f'HTTP/1.1 503 Service Unavailable\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: {len(raw)}\r\nRetry-After: 1\r\nConnection: close\r\n\r\n'.encode()+raw)
            except ConnectionError:
                pass
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request,client_address)
        except BaseException:
            self.connections.release()
            raise

    def process_request_thread(self,request,client_address):
        try:
            super().process_request_thread(request,client_address)
        finally:
            self.connections.release()


class Handler(BaseHTTPRequestHandler):
    server_version = "OpenPine/6"

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, *_):
        pass

    def send(self, status, value, *, content_type="application/json; charset=utf-8"):
        raw = value if type(value) is bytes else canonical(value)
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        if isinstance(value,dict) and value.get('admission',{}).get('retryable'):
            self.send_header('Retry-After',str(max(1,(value['admission']['retry_after_ms']+999)//1000)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        try:
            self.wfile.write(raw)
        except ConnectionError:
            pass

    def validate_host(self):
        port = self.server.server_port
        host = self.headers.get("Host", "")
        if host not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
            self.send(403, {"diagnostics": [{"code": "HOST_INVALID", "message": "Unknown local host."}]})
            return False
        origin = self.headers.get("Origin")
        if origin and origin != "http://" + host:
            self.send(403, {"diagnostics": [{"code": "ORIGIN_INVALID", "message": "Use the application's own origin."}]})
            return False
        return True

    def dispatch(self, write=False):
        entered = False
        if not self.validate_host():
            return
        heavy_slot=False
        try:
            path = urlsplit(self.path).path
            from packages.contracts.transport import read_only_post
            projection=write and read_only_post(path)
            heavy = write and not path.endswith(("/cancel","/pause","/resume","/stop")) and path not in ('/api/experiments','/api/searches','/api/walkforwards','/api/comparisons')
            heavy = heavy or (not write and (path.startswith(("/api/snapshots/","/api/artifacts/","/api/comparisons")) or path.endswith(("/strategy","/strategy-report","/strategy-csv","/lab","/chart","/first-values","/label_events","/line_events","/box_events","/polyline_events","/alert_events","/result","/ledger","/fill","/trades","/explanation")) or "/series/" in path or "/parts/" in path))
            if heavy:
                heavy_slot=self.server.heavy_connections.acquire(blocking=False)
                if not heavy_slot:raise CoordinatorBusy('connections','http',{},self.server.jobs.limiter.reserved_mb)
            heavy=heavy or path=='/api/launches/requirements'
            reservation = self.server.jobs.limiter.slot("prepare" if write and not projection else "read") if heavy else nullcontext()
            with reservation:
                if write:
                    supplied = self.headers.get("X-OpenPine-Token", "")
                    if not hmac.compare_digest(supplied, self.server.token):
                        self.send(403, {"diagnostics": [{"code": "TOKEN_INVALID", "message": "Reload the application before submitting."}]})
                        return
                    if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json" or self.headers.get("Transfer-Encoding"):
                        self.send(415, {"diagnostics": [{"code": "CONTENT_TYPE", "message": "Use finite UTF-8 JSON with Content-Length."}]})
                        return
                    length = int(self.headers.get("Content-Length", "-1"))
                    if not 0 <= length <= 16 * 1024 * 1024:
                        self.send(413, {"diagnostics": [{"code": "REQUEST_LIMIT", "message": "Request must be at most 16 MiB."}]})
                        return
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("Incomplete request body.")
                    payload = loads(raw)
                    entered = True
                    self.post(path, payload)
                else:
                    self.get(path)
        except ConnectionError:
            return
        except OpenPineError as error:
            code = error.diagnostic.code
            status = 404 if code in ("JOB_NOT_FOUND","OPERATION_NOT_FOUND") else 410 if code=='OPERATION_GONE' else 503 if code in ("STORAGE_UNAVAILABLE","COORDINATOR_BUSY") else 409 if code in ("RESULT_UNAVAILABLE", "JOB_STORE_BUSY", "JOB_QUEUE_FULL","IDEMPOTENCY_CONFLICT") else 400
            value=rejection(error)
            if isinstance(error, CoordinatorBusy):
                value['admission'] = dict(error.admission)
                if write and not entered:
                    value['admission']['not_started'] = True
            self.send(status,value)
        except apsw.Error as error:
            self.send(507 if isinstance(error, apsw.FullError) else 503,
                {"status": "rejected", "diagnostics": [{"code": "STORAGE_UNAVAILABLE", "message": str(error)}]})
        except OSError as error:
            self.send(507 if error.errno == errno.ENOSPC else 400,
                {"status":"rejected","diagnostics":[{"code":"STORAGE_FULL" if error.errno == errno.ENOSPC else "INPUT_IO","message":str(error)}],
                 **({"admission":error.admission} if hasattr(error,"admission") else {})})
        except (ValueError, TypeError, KeyError) as error:
            self.send(400, {"status": "rejected", "diagnostics": [{"category": "INPUT_INVALID", "code": "REQUEST_INVALID", "message": str(error)}]})
        except Exception:
            self.send(500, {"status": "rejected", "diagnostics": [{"code": "SERVER_ERROR", "message": "Unexpected application error."}]})
        finally:
            if heavy_slot:self.server.heavy_connections.release()

    def do_GET(self):
        self.dispatch()

    def do_POST(self):
        self.dispatch(True)

    def get(self, path):
        if path == '/api/studio/transfers':
            from .transfers import get as transfer_get
            if transfer_get(self, path):
                return
        if path.startswith('/api/studio/manual/'):
            from .reference import get
            return get(self, path)
        if match := re.fullmatch(r"/api/jobs/([0-9a-f]{32})/pine-log", path):
            from .editor import pine_log
            self.send(200, pine_log(self.server.jobs, match[1]))
            return
        if match := re.fullmatch(r"/api/jobs/([0-9a-f]{32})/strategy-(?:report|csv)", path):
            from .strategy_routes import strategy_report_route
            strategy_report_route(self, match[1], path.endswith('/strategy-csv'))
            return
        if path == '/api/scripts' or path.startswith('/api/scripts/'):
            from .script_routes import get as script_get
            return script_get(self, path)
        if path == '/api/studio/instruments':
            from .instrument_routes import get as instrument_get
            if instrument_get(self, path):
                return
        if path.startswith('/api/studio/'):
            from .studio import get
            return get(self, path)

        if match := re.fullmatch(r"/api/jobs/([0-9a-f]{32})/strategy", path):
            from .strategy_routes import strategy_window
            query = parse_qs(urlsplit(self.path).query, strict_parsing=True, keep_blank_values=True)
            if set(query)-{'start','limit','sequence'} or any(len(v)!=1 for v in query.values()):
                raise ValueError('Provide a single strategy window.')
            args=[int(query.get(k,[default])[0]) for k,default in [('start',0),('limit',500),('sequence',0)]]
            self.send(200,strategy_window(self.server.jobs,match[1],*args))
            return
        if path == '/api/workspaces':
            from .workspaces import catalogue
            self.send(200,catalogue(self.server.jobs.db))
            return
        from apps.ui.comparison_routes import get as comparison_get
        if comparison_get(self,path):return
        from apps.ui.trace_routes import get as trace_get
        if trace_get(self,path):return
        from apps.ui.corpus_routes import get as corpus_get
        if corpus_get(self,path):return
        from apps.ui.maintenance_routes import get as maintenance_get
        if maintenance_get(self,path):return
        from apps.ui.operation_routes import get as operation_get
        if operation_get(self,path):return
        from apps.ui.launch_routes import get as launch_get
        if launch_get(self,path):return
        from apps.ui.walkforward_routes import get as walkforward_get
        if walkforward_get(self,path):return
        from apps.ui.optimization_routes import get as search_get
        if search_get(self,path):return
        from apps.ui.experiment_routes import get as experiment_get
        if experiment_get(self,path):return
        from apps.ui.market_routes import get as market_get
        if market_get(self,path):return
        assets = {"/": ("index.html", "text/html; charset=utf-8"),
                  "/style.css": ("style.css", "text/css; charset=utf-8"),
                  "/market-center.js": ("market-center.js", "text/javascript; charset=utf-8"),
                  "/market.js": ("market.js", "text/javascript; charset=utf-8"),
                  "/codemirror.js": ("codemirror.js", "text/javascript; charset=utf-8"),
                  "/strategy-report.js": ("strategy-report.js", "text/javascript; charset=utf-8"),
                  "/desk.js": ("desk.js", "text/javascript; charset=utf-8"),
                  "/debugger.js": ("debugger.js", "text/javascript; charset=utf-8"),
                  "/ide.js": ("ide.js", "text/javascript; charset=utf-8"),
                  "/lab.js": ("lab.js", "text/javascript; charset=utf-8"),
                  "/workbench.js": ("workbench.js", "text/javascript; charset=utf-8"),
                  "/workbench.css": ("workbench.css", "text/css; charset=utf-8"),
                  "/chart-tools.js": ("chart-tools.js", "text/javascript; charset=utf-8"),
                  "/chart-tools.css": ("chart-tools.css", "text/css; charset=utf-8"),
                  "/instruments.js": ("instruments.js", "text/javascript; charset=utf-8"),
                  "/instruments.css": ("instruments.css", "text/css; charset=utf-8"),
                  "/scripts.js": ("scripts.js", "text/javascript; charset=utf-8"),
                  "/scripts.css": ("scripts.css", "text/css; charset=utf-8"),
                  "/drawing-geometry.js": ("drawing-geometry.js", "text/javascript; charset=utf-8"),
                  "/drawing-editor.js": ("drawing-editor.js", "text/javascript; charset=utf-8"),
                  "/transfers.js": ("transfers.js", "text/javascript; charset=utf-8"),
                  "/layers.js": ("layers.js", "text/javascript; charset=utf-8"),
                  "/drafts.js": ("drafts.js", "text/javascript; charset=utf-8"),
                  "/reference.js": ("reference.js", "text/javascript; charset=utf-8"),
                  "/editor.js": ("editor.js", "text/javascript; charset=utf-8"),
                  "/drawing-editor.css": ("drawing-editor.css", "text/css; charset=utf-8"),
                  "/transfers.css": ("transfers.css", "text/css; charset=utf-8"),
                  "/layers.css": ("layers.css", "text/css; charset=utf-8"),
                  "/reference.css": ("reference.css", "text/css; charset=utf-8"),
                  "/editor.css": ("editor.css", "text/css; charset=utf-8"),
                  "/studio.js": ("studio.js", "text/javascript; charset=utf-8"),
                  "/codemirror.css": ("codemirror.css", "text/css; charset=utf-8"),
                  "/desk.css": ("desk.css", "text/css; charset=utf-8"),
                  "/debugger.css": ("debugger.css", "text/css; charset=utf-8"),
                  "/studio.css": ("studio.css", "text/css; charset=utf-8"),
                  "/terminal.js": ("terminal.js", "text/javascript; charset=utf-8"),
                    "/terminal.css": ("terminal.css", "text/css; charset=utf-8"),
                    "/navigation.js": ("navigation.js", "text/javascript; charset=utf-8"),
                    "/strategy-view.js": ("strategy-view.js", "text/javascript; charset=utf-8"),
                    "/strategy-view.css": ("strategy-view.css", "text/css; charset=utf-8"),
                  "/storage.js": ("storage.js", "text/javascript; charset=utf-8"),
                  "/parameters.js": ("parameters.js", "text/javascript; charset=utf-8"),
                  "/experiments.js": ("experiments.js", "text/javascript; charset=utf-8"),
                  "/optimization.js": ("optimization.js", "text/javascript; charset=utf-8"),
                  "/research.js": ("research.js", "text/javascript; charset=utf-8"),
                  "/walkforward.js": ("walkforward.js", "text/javascript; charset=utf-8"),
                  "/protection.js": ("protection.js", "text/javascript; charset=utf-8"),
                  "/network.js": ("network.js", "text/javascript; charset=utf-8"),
                  "/app.js": ("app.js", "text/javascript; charset=utf-8")}
        assets['/plots.js']=("plots.js","text/javascript; charset=utf-8")
        assets['/alert-journal.js']=("alert-journal.js","text/javascript; charset=utf-8")
        assets['/launches.js']=("launches.js","text/javascript; charset=utf-8")
        assets['/passport.js']=("passport.js","text/javascript; charset=utf-8")
        assets['/trace.js']=("trace.js","text/javascript; charset=utf-8")
        assets['/compare.js']=("compare.js","text/javascript; charset=utf-8")
        assets['/magnifier.js']=("magnifier.js","text/javascript; charset=utf-8")
        assets['/maintenance.js']=("maintenance.js","text/javascript; charset=utf-8")
        assets['/corpus.js']=("corpus.js","text/javascript; charset=utf-8")
        if path in assets:
            name, content_type = assets[path]
            self.send(200, (STATIC / name).read_bytes(), content_type=content_type)
        elif path == "/api/config":
            self.send(200, {"token": self.server.token, "python": platform.python_version(), "versions": list(range(1, 7))})
        elif match := re.fullmatch(r'/api/artifacts/([0-9a-f]{64})',path):
            from packages.execution.artifacts import import_program
            artifact=self.server.jobs.objects.get(match[1]);import_program(artifact)
            self.send(200,canonical(artifact))
        elif match := re.fullmatch(r"/api/examples/([1-6])", path):
            self.send(200, {"source": (ROOT / "examples/pipeline" / ("v" + match[1] + ".pine")).read_text(encoding="utf-8")})
        elif match := re.fullmatch(r"/api/snapshots/([0-9a-f]{64})", path):
            self.send(200, self.server.store.export(match[1]))
        elif match := re.fullmatch(r"/api/datasets/([0-9a-f]{64})/chart", path):
            query = parse_qs(urlsplit(self.path).query, strict_parsing=True, keep_blank_values=True)
            if set(query) - {'start', 'limit'} or any(len(v) != 1 for v in query.values()):
                raise ValueError('Provide a single bar range.')
            start, limit = int(query.get('start', [0])[0]), int(query.get('limit', [200])[0])
            if start < 0 or not 1 <= limit <= 2000:
                raise ValueError('Invalid candle window.')
            source = self.server.store.source(match[1], memory_mb=32, threads=1)
            if start > source.identity.count:
                raise ValueError('Candle window starts outside the snapshot.')
            self.send(200, {'snapshot_id':match[1], 'start':start, 'total':source.identity.count,
                            'bars':[asdict(bar) for bar in source.rows(offset=start, limit=limit)]})
        elif match := re.fullmatch(r"/api/datasets/([0-9a-f]{64})", path):
            self.send(200, self.server.store.manifest(match[1]))
        elif match := re.fullmatch(r"/api/(jobs|datasets)/([0-9a-f]{32}|[0-9a-f]{64})/(series|parts)/([0-9a-f]{64})", path):
            if match[1] == "jobs" and match[3] == "series":
                parts = self.server.jobs.summary(match[2])["result"]["series"]
            elif match[1] == "datasets" and match[3] == "parts":
                parts = self.server.store.manifest(match[2])["parts"]
            else:
                raise ValueError("Unknown object route.")
            if not any(part["object_id"] == match[4] for part in parts):
                raise ValueError("Object does not belong to this manifest.")
            file = self.server.jobs.objects.verify(match[4])
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.apache.parquet")
            self.send_header("Content-Length", str(file.stat().st_size))
            self.send_header("Content-Disposition", 'attachment; filename="' + match[4] + '.parquet"')
            self.send_header("Connection", "close")
            self.end_headers(); self.close_connection = True
            with file.open("rb") as stream:
                while chunk := stream.read(65536):
                    self.wfile.write(chunk)
        elif match := re.fullmatch(r'/api/replays/([0-9a-f]{32})/fill',path):
            query = parse_qs(urlsplit(self.path).query, strict_parsing=True, keep_blank_values=True)
            if set(query) != {'bar_index', 'fill_id'} or any(len(values) != 1 for values in query.values()):
                raise ValueError('Provide one bar_index and fill_id for the replay fill.')
            self.send(200, self.server.replays.fill(match[1], int(query['bar_index'][0]), query['fill_id'][0]))
        elif match := re.fullmatch(r'/api/replays/([0-9a-f]{32})(/(chart|ledger|label_events|line_events|box_events|polyline_events|alert_events))?',path):
            if match[3]:
                query=parse_qs(urlsplit(self.path).query,strict_parsing=True)
                if set(query)-{'start','limit'} or any(len(v)!=1 for v in query.values()): raise ValueError('Invalid replay range fields.')
                value=self.server.replays.view(match[1],match[3],int(query.get('start',[0])[0]),int(query.get('limit',[100 if match[3].endswith('_events') else 2000])[0]))
            else: value=self.server.replays.status(match[1])
            self.send(200,value)
        elif path == "/api/jobs":
            self.send(200, self.server.jobs.list())
        elif match := re.fullmatch(r"/api/jobs/([0-9a-f]{32})/episodes/([0-9]{1,19})", path):
            self.send(200,self.server.jobs.queries.episode(match[1],int(match[2])))
        elif match := re.fullmatch(r"/api/jobs/([0-9a-f]{32})(/(result|request|summary|first-values|chart|plan|ledger|trades|label_events|line_events|box_events|polyline_events))?", path):
            action = match[3]
            if action == "plan":
                value = self.server.jobs.plan(match[1]).payload()
            elif action == "first-values":
                if urlsplit(self.path).query:
                    raise ValueError("First values cover the full job.")
                value = self.server.jobs.first_values(match[1])
            elif action in ("chart",'ledger','trades','label_events','line_events','box_events','polyline_events'):
                query = parse_qs(urlsplit(self.path).query, strict_parsing=True)
                if set(query) - {"start", "limit"} or any(len(v) != 1 for v in query.values()):
                    raise ValueError("Unknown or duplicate chart range parameter.")
                value = getattr(self.server.jobs,action)(match[1], int(query.get("start", [0])[0]), int(query.get("limit", [100 if action == 'trades' or action.endswith('_events') else 2000])[0]))
            else:
                value = {"result": self.server.jobs.result, "request": self.server.jobs.request,
                    "summary": self.server.jobs.summary}.get(action, self.server.jobs.get)(match[1])
            self.send(200, value)
        else:
            self.send(404, {"diagnostics": [{"code": "NOT_FOUND", "message": "Unknown route."}]})

    def post(self, path, payload):
        if path == '/api/studio/transfers' or path.startswith('/api/studio/transfers/'):
            from .transfers import post as transfer_post
            if transfer_post(self, path, payload):
                return
        if path == '/api/studio/drafts':
            from .workspaces import draft
            self.send(200, draft(self.server.jobs.db, payload))
            return
        if path == '/api/scripts':
            from .script_routes import post as script_post
            return script_post(self, payload)
        if path == '/api/studio/instruments':
            from .instrument_routes import post as instrument_post
            if instrument_post(self, path, payload):
                return
        if path == '/api/debug/replay':
            from .debug_routes import post as debug_post
            if debug_post(self,path,payload):return
        if path in ('/api/studio/compare','/api/studio/export'):
            from .laboratory import experiment
            archive=path.endswith('/export')
            data=experiment(self.server,payload,archive)
            self.send(200,data,content_type='application/zip' if archive else 'application/json; charset=utf-8')
            return
        if path == '/api/workspaces':
            from .workspaces import change
            self.send(200,change(self.server.jobs.db,payload))
            return
        from apps.ui.comparison_routes import post as comparison_post
        if comparison_post(self,path,payload):return
        from apps.ui.trace_routes import post as trace_post
        if trace_post(self,path,payload):return
        from apps.ui.corpus_routes import post as corpus_post
        if corpus_post(self,path,payload):return
        from apps.ui.maintenance_routes import post as maintenance_post
        if maintenance_post(self,path,payload):return
        from apps.ui.launch_routes import post as launch_post
        if launch_post(self,path,payload):return
        from apps.ui.walkforward_routes import post as walkforward_post
        if walkforward_post(self,path,payload):return
        from apps.ui.research_routes import post as research_post
        if research_post(self,path,payload):return
        from apps.ui.optimization_routes import post as search_post
        if search_post(self,path,payload):return
        from apps.ui.experiment_routes import post as experiment_post
        if experiment_post(self,path,payload):return
        from apps.ui.market_routes import post as market_post
        if market_post(self,path,payload):return
        if path == '/api/replays':
            self.send(201,self.server.replays.create(payload))
        elif match := re.fullmatch(r'/api/replays/([0-9a-f]{32})/(events|advance)',path):
            if match[2] == 'events':
                fields(payload,('events',))
                value=self.server.replays.append(match[1],payload['events'])
            else:
                fields(payload,('max_events','checkpoint_every'))
                value=self.server.replays.advance(match[1],**payload)
            self.send(200,value)
        elif path == "/api/compile":
            fields(payload, ("source", "source_name"), ("libraries",))
            with self.server.compile_lock:
                source_record = {key: payload[key] for key in ("source", "source_name")}
                response = self.server.app.handle(CompileRequest(**source_record, libraries=payload.get("libraries")))
                if response["status"] == "compiled":
                    response["source_ref"] = self.server.jobs.objects.put(source_record)
                    response["artifact_ref"] = self.server.jobs.objects.put(response["artifact"])
                    response["input_ref"] = self.server.jobs.freeze_input({"artifact_ref": response["artifact_ref"],
                        "source_ref": response["source_ref"]})
                self.send(200, response)
        elif path == "/api/fx-rates":
            self.send(200, {'sha256': self.server.jobs.save_fx_rates(payload)})
        elif path == "/api/corporate-actions":
            self.send(200, {'sha256': self.server.jobs.save_corporate_actions(payload)})
        elif path == "/api/snapshots":
            mode = payload.get("provider") if type(payload) is dict else None
            if mode == "demo":
                fields(payload, ("provider",))
                snapshot = FileProvider(ROOT / "examples/pipeline/bars.json").fetch(DataQuery("TEST:PIPELINE", "1", 0, 240000))
            elif mode == "upload":
                if payload.keys() == {"provider", "raw"}:
                    snapshot = input_snapshot(loads(payload["raw"]))
                else:
                    fields(payload, ("provider", "payload"))
                    snapshot = input_snapshot(payload["payload"])
            elif mode == "binance":
                fields(payload, ("provider", "query"))
                fields(payload["query"], ("symbol", "timeframe", "start_ms", "end_ms"))
                from packages.contracts.market import HistoryRequest,InstrumentKey
                q=payload['query']
                task=self.server.history.submit(HistoryRequest(InstrumentKey.from_pine(q['symbol']),q['timeframe'],
                    q['start_ms'],q['end_ms'],'allow_with_metadata').payload())
                self.send(202,task)
                return
            else:
                raise ValueError("Unknown historical provider.")
            self.server.store.save(snapshot)
            self.send(201, {"sha256": snapshot.sha256, "bars": len(snapshot.data.bars)})
        elif path == "/api/job-batches":
            fields(payload, ('snapshot_id','requests'))
            self.send(202,self.server.jobs.submit_batch(payload['snapshot_id'],payload['requests']))
        elif path == "/api/jobs":
            if type(payload) is dict and payload.get('schema_version') in ('openpine.job-request.6','openpine.job-request.7','openpine.job-request.8'):
                request={k:v for k,v in payload.items() if k not in ('checkpoint_interval_bars','pause_after_bars')}
                self.send(202,self.server.jobs.submit(request,checkpoint_interval_bars=payload.get('checkpoint_interval_bars',100000),pause_after=payload.get('pause_after_bars')))
                return
            if type(payload) is dict and payload.get('schema_version')=='openpine.job-request.5':
                names={'schema_version','input_ref','snapshot_id','timeout_seconds','primary_context','contexts','broker_settings'}
                if 'execution_time_ms' in payload:names.add('execution_time_ms')
                if 'fx_snapshot_id' in payload:names.add('fx_snapshot_id')
                if 'corporate_snapshot_id' in payload:names.add('corporate_snapshot_id')
                if 'visible_range' in payload:names.add('visible_range')
                if payload.keys() not in (names,names|{'checkpoint_interval_bars','pause_after_bars'}):raise ValueError('Invalid strategy submission fields.')
                self.send(202,self.server.jobs.submit({k:payload[k] for k in names},checkpoint_interval_bars=payload.get('checkpoint_interval_bars',100000),pause_after=payload.get('pause_after_bars')))
                return
            if type(payload) is dict and payload.get("schema_version")=="openpine.job-request.3":
                fields(payload,("schema_version","input_ref","snapshot_id","timeout_seconds","checkpoint_interval_bars","pause_after_bars"))
                request={key:payload[key] for key in ("input_ref","snapshot_id","timeout_seconds")}
                request["schema_version"]="openpine.job-request.2"
                self.send(202,self.server.jobs.submit(request,checkpoint_interval_bars=payload["checkpoint_interval_bars"],pause_after=payload["pause_after_bars"]))
                return
            if type(payload) is dict and payload.get("schema_version")=="openpine.job-request.4":
                names={"schema_version","input_ref","snapshot_id","timeout_seconds","primary_context","contexts"}
                if 'execution_time_ms' in payload:names.add('execution_time_ms')
                if 'fx_snapshot_id' in payload:names.add('fx_snapshot_id')
                if 'corporate_snapshot_id' in payload:names.add('corporate_snapshot_id')
                if 'visible_range' in payload:names.add('visible_range')
                if payload.keys() not in (names,names|{"checkpoint_interval_bars","pause_after_bars"}):raise ValueError("Invalid context submission fields.")
                self.send(202,self.server.jobs.submit({k:payload[k] for k in names},
                    checkpoint_interval_bars=payload.get("checkpoint_interval_bars",100000),pause_after=payload.get("pause_after_bars")))
                return
            if type(payload) is dict and payload.get("schema_version") == "openpine.job-request.2":
                self.send(202, self.server.jobs.submit(payload))
                return
            fields(payload, ("schema_version", "input", "snapshot_sha256", "timeout_seconds"))
            if payload["schema_version"] != "openpine.job-submission.1":
                raise ValueError("Unknown job submission schema.")
            from packages.execution.preparation import validate_input
            validate_input(payload["input"])
            request = {"schema_version": "openpine.job-request.2", "input_ref": self.server.jobs.freeze_input(payload["input"]),
                       "snapshot_id": payload["snapshot_sha256"], "timeout_seconds": payload["timeout_seconds"]}
            self.send(202, self.server.jobs.submit(request))
        elif match := re.fullmatch(r"/api/jobs/([0-9a-f]{32})/cancel", path):
            fields(payload, ())
            self.send(200, self.server.jobs.cancel(match[1]))
        elif match := re.fullmatch(r"/api/jobs/([0-9a-f]{32})/(pause|resume)",path):
            fields(payload,())
            self.send(200,getattr(self.server.jobs,match[2])(match[1]))
        else:
            self.send(404, {"diagnostics": [{"code": "NOT_FOUND", "message": "Unknown route."}]})


def main(argv=None):
    from apps.openpine.resources import arguments, policy, coordinator_policy
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0, help="default: choose an available local port")
    parser.add_argument("--state-dir", type=Path, default=Path(".runtime"))
    arguments(parser)
    args = parser.parse_args(argv)
    with Server(("127.0.0.1", args.port), args.state_dir, policy=policy(args), coordinator_policy=coordinator_policy(args)) as server:
        print(f"OpenPine: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever(poll_interval=.1)
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
