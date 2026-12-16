// node tests/ui/navigation.mjs
// Client paging benchmark. No HTTP, storage, Pine execution or canvas paint.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const total=10_000_000;
const nodes=new Map();
function $(id){
  if(!nodes.has(id))nodes.set(id,{
    id,offsetLeft:0,offsetTop:0,clientWidth:1000,handlers:{},children:[],style:{},
    parentElement:{append(node){$(id).children.push(node);}},
    getBoundingClientRect(){return {left:0,top:0};},
    setPointerCapture(){},
    addEventListener(name,fn){this.handlers[name]=fn;}
  });
  return nodes.get(id);
}
let frame=null, pending=[], painted=0;
const env={
  $,document:{body:{classList:{contains:()=>true}},createElement:()=>({style:{}})},
  AbortController,CustomEvent,dispatchEvent(){},number:String,clearInterval,
  requestAnimationFrame(fn){assert.equal(frame,null);frame=fn;return 1;},
  cancelAnimationFrame(){frame=null;},
  chartLoad:null,result:null,resultJob:null,chartData:null,windowStart:0,windowTotal:0,view:[],visible:[],opChartOptions:{},diagnostic:assert.fail,
  api(path,body,{signal}){
    return new Promise(resolve=>pending.push({path,resolve,signal}));
  },
  showChartPage(summary,page,id,range){
    env.chartData={summary,start:page.start,data:{bars:page.bars}};
    env.windowStart=page.start;
    env.view=range;
    env.draw();
  },
  draw(){
    const {view:[start,end],chartData:{data:{bars}}}=env;
    assert.ok(start>=0&&end<=bars.length&&start<end);
    for(const id of ["price-chart","output-chart"]){
      $(id).opGeometry={start,end,bars,top:10,bottom:400,left:0,right:900,
        invertY:y=>400-y,x:i=>900*(i-start+.5)/(end-start),format:String};
    }
    painted++;
  }
};
env.window=env;
const source=readFileSync(new URL("../../apps/ui/static/navigation.js",import.meta.url),"utf8");
runInNewContext(source,env);
function tick(){
  const fn=frame;
  frame=null;
  fn();
}
const barsAt=start=>Array.from({length:2000},(_,i)=>({
  time:(start+i)*60000,open:12,high:15,low:11,close:14,volume:2
}));
const sample={data:{symbol:"TEST",timeframe:"1",bars:barsAt(0)},start:0,total};
env.opPreview(sample,barsAt);
assert.deepEqual([...env.view],[1840,2000]);
const price=$("price-chart"),pane=$("output-chart");
const event={clientX:225,clientY:100,deltaY:-80,deltaX:0,preventDefault(){},button:0,pointerId:3};
price.handlers.wheel(event);
tick();
assert.deepEqual([...env.view],[1848,1976]); // bar 1880 stays under pointer
pane.handlers.pointermove(event);
assert.match(price.children.find(n=>n.className==="op-ohlc").textContent,/UTC.*O 12.*C 14/);
for(const c of [price,pane])assert.equal(c.children.find(n=>n.className==="op-cross-x").hidden,false);
price.handlers.wheel({...event,clientX:930});
assert.equal(env.opChartOptions.manual.high-env.opChartOptions.manual.low,312);
price.handlers.pointerdown(event);
price.handlers.pointermove({...event,clientX:675});
price.handlers.pointerup(event);
tick();
assert.deepEqual([...env.view],[1784,1912]);
await env.opRestore(1784,1912);
assert.deepEqual([...env.view],[1784,1912]);
env.opNavigate("step");tick();
assert.deepEqual([...env.view],[1784,1786]);
env.opNavigate("stop");tick();
assert.deepEqual([...env.view],[1784,1912]);

// A stale response must neither update the chart nor overwrite a newer target.
env.resultJob="saved";
delete env.chartData.pageProvider;
env.opJump(10000);tick();
env.opJump(50000);tick();
assert.equal(pending.length,1);
const old=painted;
function deliver(){
  const {path,resolve}=pending.shift();
  const start=Number(path.match(/start=(\d+)&limit=2000$/)[1]);
  resolve({total,start,bars:barsAt(start)});
}
deliver();
await new Promise(setImmediate);
assert.equal(painted,old);
tick();
deliver();
await new Promise(setImmediate);
assert.equal(env.windowStart+env.view[0],49936);
env.opJump(0);tick();
env.opCancelNavigation();
assert.equal(pending[0].signal.aborted,true);
deliver();
await new Promise(setImmediate);
assert.equal(painted,old+1);

let requests=0,rows=0;
function provider(start,limit){
  assert.equal(limit,2000);
  assert.equal(start,requests*limit);
  requests++;
  rows+=limit;
  return barsAt(start);
}
env.opPreview({...sample,start:total-2000,data:{...sample.data,bars:barsAt(total-2000)}},provider);
Object.assign(env,{liveId:"session",liveStart:100,liveFollow:true});
const liveBars=barsAt(100).slice(0,500);
assert.deepEqual([...env.opLiveRange(null,liveBars)],[340,500]);
env.liveStart++;
assert.deepEqual([...env.opLiveRange(null,liveBars)],[340,500]);
env.liveFollow=false;
env.liveStart--;
assert.deepEqual([...env.opLiveRange(null,[...liveBars,{}])],[341,501]);
const before=performance.now();
for(let i=1000;i<total;i+=2000){
  env.opJump(i);tick();
  await new Promise(setImmediate);
  const [a,b]=env.view;
  assert.equal(env.chartData.data.bars[(a+b)/2].time,i*60000);
}
const ms=performance.now()-before;
assert.equal(rows,total);
assert.equal(requests,5000);
assert.equal(env.chartData.data.bars.length,2000);
env.opNavigate("last");tick();
assert.equal(env.windowStart+env.view[1],total);
console.log(JSON.stringify({requests,rows,window:2000,ms:Math.round(ms)}));

const reads=[],events=[];
env.dispatchEvent=e=>{if(e.type==="op-prefetch")events.push(e.detail);};
env.opPreview({...sample,start:3000,data:{...sample.data,bars:barsAt(3000)}},
  (start,limit,signal,priority)=>{
    reads.push({start,limit,signal,priority});
    return barsAt(start).slice(0,limit);
  },{anchorMs:3010*60000,width:160});
assert.deepEqual([...env.view],[10,170]);
env.opNavigate("left");tick();
await new Promise(setImmediate);
assert.equal(env.windowStart+env.view[0],2956);
const beforeWarm=reads.length;
for(let i=0;i<18;i++){
  env.opNavigate("right");tick();
  await new Promise(setImmediate);
  assert.equal(env.windowStart+env.view[0],2956+(i+1)*54);
}
// Prior page was cached when navigating in reverse.
assert.equal(reads.length,beforeWarm);
for(let i=0;i<22;i++){
  env.opNavigate("right");tick();
  await new Promise(setImmediate);
  assert.equal(env.windowStart+env.view[0],2956+(i+19)*54);
}
assert.equal(events.length,1);
assert.equal(reads.at(-1).priority,"prefetch");
assert.equal(reads.at(-1).start,events[0].start);
assert.equal(reads.length,beforeWarm+1);
const time=1234567;
assert.equal(await env.opGotoDate(time),Math.ceil(time/60000));
tick();
await new Promise(setImmediate);
assert.equal(env.windowStart+env.view[0],0);
await assert.rejects(env.opGotoDate(-1),/Дата/);
await assert.rejects(env.opGotoDate(total*60000),/Дата/);
console.log("Bidirectional paging, cache, seek and bounds passed");
