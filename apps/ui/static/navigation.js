"use strict";

// Storage windows and the viewport use absolute half-open intervals. Only the
// renderer indexes the current page locally, including projected Pine layers.
function opRange(left, size, total, limit=2000) {
  const count=Math.min(limit,total,Math.max(2,Math.round(size)));
  const start=Math.max(0,Math.min(total-count,Math.round(left)));
  return [start,start+count];
}
function opZoom([a,b], factor, anchor, total, limit=2000) {
  const size=opRange(0,(b-a)*factor,total,limit)[1];
  return opRange(a+anchor*(b-a-size),size,total,limit);
}
function opPage([a,b],total,limit=2000) {
  return Math.max(0,Math.min(total-limit,Math.floor((a+b-limit)/2)));
}

(() => {
  const enabled=()=>document.body.classList.contains("terminal-on");
  const actual=()=>view.map(i=>i+(chartData.start??0));
  const inside=([a,b],start,count)=>a>=start&&b<=start+count;
  let wanted=null, pending=null, frame=0, timer=0, replay=null, drag=null;
  function stop(){
    clearInterval(timer);
    timer=0;
    replay=null;
  }
  window.opCancelNavigation=()=>{
    stop();
    drag=null;
    wanted=null;
    pending?.abort();
    pending=null;
    cancelAnimationFrame(frame);
    frame=0;
    clearCursor();
  };
  window.opChartEvent=name=>{
    const [start,end]=actual();
    const {symbol,timeframe}=chartData.data;
    const detail={jobId:resultJob,symbol,timeframe,response:result,data:chartData,start,end,total:windowTotal};
    window.dispatchEvent(new CustomEvent(name,{detail}));
  };
  window.opPreview=(data,pageProvider)=>{
    if((result&&!result.preview)||chartLoad||!data.data.bars.length)return;
    window.opCancelNavigation();
    const {symbol,timeframe,bars}=data.data;
    result={status:"executed",preview:true,result:{data:{symbol,timeframe},identity:{language_version:6},
      declaration:{title:symbol,overlay:true},outputs:[],observation_count:bars.length}};
    chartData={...data,pageProvider};
    resultJob=null;
    windowStart=data.start??0;
    windowTotal=pageProvider?data.total:bars.length;
    visible=[];
    view=opRange(bars.length-160,160,bars.length);
    $("charts").hidden=false;
    $("empty-chart").hidden=true;
    $("chart-title").textContent=symbol;
    $("chart-subtitle").textContent=timeframe+(symbol.startsWith("DEMO:")?" · Демо":"");
    draw();
    window.opChartEvent("op-chart");
  };

  function schedule(){
    if(!frame)frame=requestAnimationFrame(()=>{
      frame=0;
      flush();
    });
  }
  // One outstanding read at most. A continuous drag can change the target
  // while a page is loading. Never paint the superseded viewport.
  async function flush(){
    if(!wanted||!result||chartLoad)return;
    if(inside(wanted,windowStart,chartData.data.bars.length)){
      view=wanted.map(i=>i-windowStart);
      wanted=null;
      draw();
      return;
    }
    if(pending)return;
    const request=pending=new AbortController();
    const jobId=resultJob, start=opPage(wanted,windowTotal);
    try{
      const sample=chartData.pageProvider;
      const page=sample?{start,total:windowTotal,bars:await sample(start,2000,request.signal)}:await api(`/api/jobs/${jobId}/chart?start=${start}&limit=2000`,
        undefined,{signal:request.signal});
      if(request!==pending||jobId!==resultJob||!wanted)return;
      if(!page.bars?.length||page.start!==start||page.total!==windowTotal)
        throw new Error("Сервер вернул неполное окно графика");
      if(!inside(wanted,start,page.bars.length)){
        if(inside(wanted,start,2000))throw new Error("Неполный диапазон свечей");
        return;
      }
      const range=wanted.map(i=>i-start);
      wanted=null;
      if(sample){
        windowStart=start;
        chartData={...chartData,start,data:{...chartData.data,bars:page.bars}};
        result.result.observation_count=page.bars.length;
        view=range;
        draw();
        window.opChartEvent("op-chart");
      }else showChartPage(chartData.summary,page,jobId,range,visible);
    }catch(error){
      if(request===pending){
        wanted=null;
        stop();
        diagnostic(error.message);
      }
    }finally{
      if(request===pending){
        pending=null;
        if(wanted)schedule();
      }
    }
  }
  function move(range){
    clearCursor();
    wanted=range;
    schedule();
  }
  function step(){
    if(pending||wanted)return;
    const [a,b]=actual();
    if(!replay)replay={start:a,end:a+Math.min(2,b-a),width:b-a};
    else replay.end++;
    const {start,end,width}=replay;
    move([Math.max(start,end-width),end]);
    if(end>=windowTotal)stop();
  }
  function fit(){
    if(window.opChartOptions){
      window.opChartOptions.manual=null;
      window.opChartOptions.paneManual=null;
    }
    move([windowStart,windowStart+chartData.data.bars.length]);
  }
  window.opRestore=async(start,end,flags)=>{
    if(!result||chartLoad)return;
    window.opCancelNavigation();
    if(Array.isArray(flags)&&flags.length===visible.length&&flags.every(v=>typeof v==="boolean")){
      visible=flags.slice();
      for(const button of $("legend").querySelectorAll("button[data-output-index]")){
        button.setAttribute("aria-pressed",String(visible[Number(button.dataset.outputIndex)]));
      }
    }
    if(!Number.isSafeInteger(start)||start<0||start>=windowTotal){draw();return;}
    const size=Number.isSafeInteger(end)&&end>start?end-start:160;
    wanted=opRange(start,size,windowTotal);
    await flush();
  };
  window.opJump=index=>{
    if(!result||chartLoad||!Number.isFinite(index))return;
    stop();
    const width=Math.min(160,view[1]-view[0]);
    move(opRange(index-width/2,width,windowTotal));
  };
  window.opNavigate=action=>{
    if(!result||chartLoad)return;
    if(action==="step"){clearInterval(timer);timer=0;step();return;}
    if(action==="play"){
      if(timer){clearInterval(timer);timer=0;}
      else {timer=setInterval(step,350);step();}
      return;
    }
    const range=wanted??actual(), [a,b]=range, count=b-a;
    if(action==="stop"&&replay){
      move(opRange(replay.start,replay.width,windowTotal));
    }
    stop();
    if(action==="fit")fit();
    if(action==="last")move(opRange(windowTotal-count,count,windowTotal));
    if(action==="in"||action==="out")move(opZoom(range,action==="in" ? .8 : 1.25,.5,windowTotal));
    if(action==="left"||action==="right")
      move(opRange(a+(action==="left"?-1:1)*Math.ceil(count/3),count,windowTotal));
  };
  window.opRedraw=draw;
  window.opChartRefresh=()=>{
    clearCursor();
    draw();
    if(typeof drawLive==="function"&&!$("live-charts").hidden)drawLive();
  };

  // Reuse the live session poller and its generation check. Pin the visible
  // interval in history mode, or keep its right edge attached to new candles.
  let liveRange=null,session=null,liveWidth=160;
  window.opLiveRange=(canvas,bars)=>{
    if(!enabled())return [0,bars.length];
    if(bars.length<2){
      liveRange=[liveStart,liveStart+bars.length];
      return [0,bars.length];
    }
    if(session!==liveId){session=liveId;liveWidth=160;liveRange=null;}
    if(liveFollow||!liveRange||!inside(liveRange,liveStart,bars.length)){
      const offset=liveFollow?Math.max(0,bars.length-liveWidth):0;
      liveRange=opRange(liveStart+offset,Math.min(liveWidth,bars.length),liveStart+bars.length,501);
    }
    return liveRange.map(i=>Math.max(0,i-liveStart));
  };
  function moveLive(range,g){
    liveWidth=range[1]-range[0];
    liveRange=range;
    const follow=range[1]>=liveWindow.total;
    if(follow!==liveFollow||!inside(range,liveStart,g.bars.length)){
      liveFollow=follow;
      if(!follow)liveStart=opPage(range,liveWindow.total,500);
      pollLive();
    }else drawLive();
  }

  const overlays=[];
  function overlay(canvas,kind,css){
    const node=document.createElement("div");
    node.className="op-"+kind;
    node.style.cssText="position:absolute;z-index:5;pointer-events:none;"+css;
    node.hidden=true;
    canvas.parentElement.append(node);
    overlays.push(node);
    return node;
  }
  function position(node,x,y){
    node.hidden=false;
    node.style.transform=`translate(${Math.round(x)}px,${Math.round(y)}px)`;
  }
  function clearCursor(){
    for(const node of overlays)node.hidden=true;
  }
  function bind(live){
    const pair=["price-chart","output-chart"].map(id=>$((live?"live-":"")+id));
    const label="top:0;left:0;padding:3px 6px;border-radius:3px;background:#1a293eee;color:#edf4ff;font:11px/1.5 monospace;max-width:95%;";
    const line="top:0;left:0;border-color:#94acc4;opacity:.85;";
    const vertical=pair.map(c=>overlay(c,"cross-x",line+"border-left:1px dashed #94acc4;"));
    const ohlc=overlay(pair[0],"ohlc",label);
    const redraw=()=>live?drawLive():draw();
    const range=()=>live?liveRange:(wanted??actual());
    const total=g=>live?Math.max(liveWindow.total,(liveWindow.start??liveStart)+g.bars.length):windowTotal;
    const setRange=(v,g)=>live?moveLive(v,g):move(v);
    for(const canvas of pair){
      const manual=canvas===pair[0]?"manual":"paneManual";
      const horizontal=overlay(canvas,"cross-y",line+"border-top:1px dashed #94acc4;");
      const price=overlay(canvas,"cross-price",label);
      const geometry=()=>enabled()&&(live?liveWindow:result&&!chartLoad)&&canvas.opGeometry;
      function hit(e,g){
        const rect=canvas.getBoundingClientRect();
        const x=e.clientX-rect.left,y=e.clientY-rect.top;
        const anchor=Math.min(1,Math.max(0,(x-g.left)/(g.right-g.left)));
        return {x,y,anchor,axis:x>=g.right||x<g.left?"price":y>=g.bottom?"time":"plot"};
      }
      function hover(g,{anchor,y,axis}){
        clearCursor();
        canvas.style.cursor=axis==="price"?"ns-resize":axis==="time"?"ew-resize":"crosshair";
        if(axis!=="plot"||y<g.top)return;
        const i=Math.min(g.end-1,g.start+Math.floor(anchor*(g.end-g.start)));
        const bar=g.bars[i];
        if(!bar)return;
        pair.forEach((pane,j)=>{
          const geom=pane.opGeometry;
          if(!geom)return;
          vertical[j].style.height=geom.bottom-geom.top+"px";
          position(vertical[j],pane.offsetLeft+geom.x(i),pane.offsetTop+geom.top);
        });
        horizontal.style.width=g.right-g.left+"px";
        position(horizontal,canvas.offsetLeft+g.left,canvas.offsetTop+y);
        price.textContent=g.format(g.invertY(y));
        position(price,canvas.offsetLeft+g.right,canvas.offsetTop+y-11);
        price.style.transform+=` translateX(${Math.min(0,canvas.clientWidth-g.right-price.offsetWidth)}px)`;
        const time=new Date(bar.time).toISOString().slice(0,19).replace("T"," ");
        ohlc.textContent=[time+" UTC",...["open","high","low","close","volume"]
          .map(k=>k[0].toUpperCase()+" "+number(bar[k]))].join("   ");
        position(ohlc,pair[0].offsetLeft+6,pair[0].offsetTop+5);
        window.dispatchEvent(new CustomEvent("op-cursor",{detail:{bar,index:(live?liveStart:windowStart)+i,live}}));
      }
      function scale(g,anchor,factor){
        const low=g.invertY(anchor+(g.bottom-anchor)*factor);
        const high=g.invertY(anchor+(g.top-anchor)*factor);
        if(Number.isFinite(low)&&Number.isFinite(high)&&low<high){
          window.opChartOptions[manual]={low,high};
          redraw();
        }
      }
      canvas.addEventListener("pointerdown",e=>{
        const g=geometry();
        if(!g||e.button!==0||drag)return;
        stop();
        clearCursor();
        drag={...hit(e,g),canvas,g,range:range(),id:e.pointerId};
        canvas.setPointerCapture(e.pointerId);
      });
      canvas.addEventListener("pointermove",e=>{
        const g=geometry();
        if(!g)return;
        const point=hit(e,g);
        if(!drag)return hover(g,point);
        if(drag.canvas!==canvas||drag.id!==e.pointerId)return;
        const dx=point.x-drag.x,dy=point.y-drag.y;
        const [a,b]=drag.range;
        if(drag.axis==="price")scale(drag.g,(drag.g.top+drag.g.bottom)/2,Math.exp(dy/150));
        else if(drag.axis==="time")setRange(opZoom(drag.range,Math.exp(-dx/250),1,total(g),live?500:2000),g);
        else {
          canvas.style.cursor="grabbing";
          setRange(opRange(a-dx*(b-a)/(drag.g.right-drag.g.left),b-a,total(g)),g);
        }
      });
      for(const type of ["pointerup","lostpointercapture","pointercancel"])
        canvas.addEventListener(type,e=>{
          if(drag?.id===e.pointerId)drag=null;
          canvas.style.cursor="";
          clearCursor();
        });
      canvas.addEventListener("pointerleave",()=>{
        clearCursor();
        if(!live&&enabled()&&chartData&&result){
          const bar=chartData.data.bars[view[1]-1];
          window.dispatchEvent(new CustomEvent("op-cursor",{detail:{bar,index:windowStart+view[1]-1,live}}));
        }
      });
      canvas.addEventListener("dblclick",e=>{
        const g=geometry();
        if(!g)return;
        const {axis}=hit(e,g);
        window.opChartOptions[manual]=null;
        if(axis==="price")redraw();
        else if(live)moveLive([Math.max(0,liveWindow.total-160),liveWindow.total],g);
        else window.opNavigate("fit");
      });
      canvas.addEventListener("wheel",e=>{
        const g=geometry();
        if(!g)return;
        e.preventDefault();
        stop();
        clearCursor();
        const {axis,anchor,y}=hit(e,g);
        const factor=e.deltaY>0?1.25:.8;
        if(axis==="price")scale(g,y,factor);
        else if(e.shiftKey||Math.abs(e.deltaX)>Math.abs(e.deltaY)){
          const [a,b]=range(),delta=e.deltaX||e.deltaY;
          setRange(opRange(a+Math.sign(delta)*Math.ceil((b-a)/10),b-a,total(g)),g);
        }else setRange(opZoom(range(),factor,anchor,total(g),live?500:2000),g);
      },{passive:false});
    }
  }
  bind(false);
  bind(true);
})();
