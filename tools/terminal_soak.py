"""Reproducible headless terminal exercise. Run as a module with a local Chromium binary."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import urllib.request

from websockets.sync.client import connect

from apps.ui.server import Server
from packages.execution.resources import resident_bytes
from packages.contracts.wire import atomic_json


class Page:
    def __init__(self, socket):
        self.socket = socket
        self.seq = 0

    def send(self, command, **params):
        self.seq += 1
        self.socket.send(json.dumps(dict(id=self.seq,method=command,params=params)))
        while True:
            msg = json.loads(self.socket.recv(timeout=180))
            if msg.get('method') == 'Runtime.exceptionThrown':
                raise RuntimeError(msg['params']['exceptionDetails'])
            if msg.get('id') == self.seq:
                if 'error' in msg:
                    raise RuntimeError(msg['error'])
                return msg['result']

    def js(self, script):
        data = self.send('Runtime.evaluate',expression=script,returnByValue=True,awaitPromise=True)
        if 'exceptionDetails' in data:
            raise RuntimeError(data['exceptionDetails'])
        return data['result'].get('value')

    def wait(self, script):
        for _ in range(720):
            if self.js(script):
                return
            time.sleep(.25)
        raise TimeoutError(self.js('document.body.innerText.slice(-600)'))


def check_workbench(page):
    """Use only the disposable local server and the built-in offline snapshot."""
    page.js('opShell.action("mode-code")')
    page.wait('!$("op-editor").hidden && !$("input-panel").hidden')
    page.js('opScripts.save(true)')
    page.js('''{
        const dialog=$("op-script-dialog");
        dialog.querySelector("input").value="Smoke EMA";
        dialog.querySelector("form").requestSubmit();
    }''')
    page.wait('!$("op-script-dialog").open && opShell.current().script?.revision===1')
    page.js('opShell.action("saved")')
    page.wait('!$("op-saved").hidden && $("op-saved").innerText.includes("Smoke EMA")')
    page.js('opShell.action("symbols")')
    page.wait('$("op-catalog").open')
    page.js('$("op-catalog").close()')
    page.js('opShell.action("mode-tester")')
    page.wait('!$("op-strategy").hidden && $("op-inspect").contains($("launch-window"))')
    page.js('opShell.action("mode-audit")')
    page.wait('!$("op-differences").hidden && !!$("op-csv")')
    page.js(r'''{
        const file=$("op-csv"), data=new DataTransfer();
        const lines=chartData.data.bars.slice(...view).map((b,i)=>[b.time,b.close+(i===0?1:0)].join(","));
        data.items.add(new File([["time,close",...lines].join("\n")],"check.csv",{type:"text/csv"}));
        file.files=data.files;
        file.dispatchEvent(new Event("change"));
    }''')
    page.wait('$("op-inspect").querySelectorAll("select").length>2')
    page.js('''[...$("op-inspect").querySelectorAll("button")].find(b=>b.textContent==="Сравнить").click()''')
    page.wait('$("op-differences").querySelectorAll("tr.bad").length===1')
    page.js('opShell.action("mode-chart")')
    page.js('opLayers.tree()')
    page.wait('document.querySelector(".layer-tree")?.children.length>0')
    page.js('opLayers.command("hide","studies",true)')
    page.wait('opLayers.state().items[0]?.hidden')
    page.js('opLayers.command("hide","studies",false)')
    page.js('opShell.saveWorkspace("Smoke")')
    page.js('opShell.persist()')
    page.js("opDrafts.flush()")
    page.wait('api("/api/studio/drafts",{action:"list"}).then(rows=>rows.length>0)')
    job = page.js("resultJob")
    page.send("Page.reload")
    page.wait('window.opShell?.current()?.script?.revision===1 && resultJob===' + json.dumps(job)
              + ' && !$("op-run").disabled && !$("op-bound").classList.contains("stale")')
    if not page.js('opScripts.list().then(rows=>rows.length===1 && rows[0].name==="Smoke EMA.pine")'):
        raise AssertionError("Script library lost its saved record.")


def exercise(page, base, args):
    page.send('Runtime.enable')
    page.send('Emulation.setDeviceMetricsOverride',width=args.width,height=args.height,deviceScaleFactor=1,mobile=False)
    page.send('Page.navigate',url=base)
    page.wait('window.opIDE?.editor() && snapshot?.identity.symbol==="DEMO:BTCUSDT" && !$("op-run").disabled')
    page.js('$("op-run").click()')
    page.wait('!busy && resultJob && !$("op-bound").classList.contains("stale")')
    check_workbench(page)
    page.js('opDesk.benchmark([resultJob])')
    page.js('opDesk.step(1)')
    perf = page.js("""(async()=>{
        const frame=()=>new Promise(resolve=>requestAnimationFrame(resolve));
        const first=await frame(), samples=[];
        for(let i=0;i<120;i++){await opDesk.step(i);samples.push(await frame())}
        const fps=1000*samples.length/(samples.at(-1)-first);
        const overlay=document.querySelector("#op-desk .desk-pane canvas:last-child");
        const rect=overlay.getBoundingClientRect(), times=[];
        for(let i=0;i<100;i++){
            const start=performance.now();
            overlay.dispatchEvent(new PointerEvent("pointermove",{bubbles:true,
               clientX:rect.left+50+(i*3)%(rect.width-100),clientY:rect.top+55}));
            times.push(performance.now()-start);
        }
        return {fps,cursor_dispatch_p95_ms:times.sort((a,b)=>a-b)[94]};
    })()""")
    start = time.monotonic()
    samples = []
    iteration = 0
    durations = []
    while True:
        stat = page.js(f'opDesk.step({iteration})')
        if not (stat['charts']==4 and stat['indicators']==40):
            raise ValueError(stat)
        durations.append(stat['ms'])
        elapsed = time.monotonic()-start
        if not samples or elapsed >= samples[-1]['second']+60 or elapsed >= args.seconds:
            page.send('HeapProfiler.collectGarbage')
            samples.append(dict(second=round(elapsed,2),heap=page.send('Runtime.getHeapUsage')['usedSize'],
                                server_rss=resident_bytes(os.getpid())))
            result = dict(status='passed' if elapsed>=args.seconds else 'running', viewport=[args.width,args.height],
                          source=args.source,requested=args.seconds,elapsed=round(elapsed,2),
                          charts=4,layers=40,distinct_runs=1,iterations=iteration+1,
                          warmed_step_p95_ms=sorted(durations)[math.ceil(len(durations)*.95)-1],
                          memory=samples,**perf)
            atomic_json(args.output,result)
            print({k:v for k,v in result.items() if k!='memory'},flush=True)
        if elapsed>=args.seconds:
            break
        iteration+=1
        time.sleep(min(args.interval,args.seconds-elapsed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--seconds',type=int,default=14400)
    parser.add_argument('--interval',type=float,default=3)
    parser.add_argument('--width',type=int,default=1920)
    parser.add_argument('--height',type=int,default=1080)
    args = parser.parse_args()
    if args.seconds<1 or args.interval<=0:
        parser.error('Expected positive duration and interval')
    args.source = subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, Server(('127.0.0.1',0),Path(tmp)/'data') as server:
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        profile = Path(tmp)/'test'
        try:
            browser = subprocess.Popen([args.browser,'--headless=new','--disable-background-networking',
                '--disable-sync','--no-first-run','--disable-extensions','--remote-debugging-port=0',
                '--user-data-dir='+str(profile),'about:blank'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                for _ in range(200):
                    if (profile/'DevToolsActivePort').exists():
                        break
                    time.sleep(.1)
                port = int((profile/'DevToolsActivePort').read_text().splitlines()[0])
                with urllib.request.urlopen(f'http://127.0.0.1:{port}/json',timeout=10) as response:
                    pages=json.load(response)
                with connect(next(p for p in pages if p['type']=='page')['webSocketDebuggerUrl']) as ws:
                    exercise(Page(ws),f'http://127.0.0.1:{server.server_port}/',args)
            finally:
                browser.terminate()
                browser.wait(timeout=15)
        finally:
            server.shutdown()
            thread.join()


if __name__=='__main__':
    main()
