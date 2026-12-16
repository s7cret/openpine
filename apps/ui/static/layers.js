/* Each layer is a reference to an immutable result. Never zip different candle snapshots. */
(()=>{
"use strict";
const root=$("op-shell"), charts=$("charts"),price=$("price-chart").parentElement,output=$("output-chart").parentElement;
const {el,button,row,input,show,modal}=opStudio.ui;
const guard=opShell.guard,enabled=()=>!root.hidden&&document.body.classList.contains("terminal-on");
const valid=id=>typeof id==="string"&&/^[a-f0-9]{32}$/.test(id);
const uid=()=>crypto.randomUUID().replaceAll("-","");
const empty=()=>pineCanvasDomain([],[],[],[],[],[],[],number);
const keys=["series","drawings","lines","boxes","linefills","polylines","axis"];
const merge=(dst,src)=>{for(const key of keys)dst[key].push(...src[key]);return dst};
const fresh=()=>({ref:null,items:[],sizes:{},order:[],collapsed:[],ordersHidden:false,ordersLocked:false});
let model=fresh(),pending=null,treeHost,drag,focus="",search="",activeGroup="",legendKey="",drawingScheduled=false;
const cache=new Map(),panes=new Map(),selected=new Set();
function node(text,title,fn){
 const b=button(text,fn);b.title=title;b.setAttribute("aria-label",title);return b;
}
const slot=id=>model.items.find(s=>s.id===id);
const current=()=>slot(resultJob);
const axisName=s=>s.pane==="price"?"Цена":s.pane==="left"?"Цена · слева":s.name;
function reset(){
 for(const entry of cache.values())entry.controller?.abort();
 cache.clear();focus="";selected.clear();model=fresh();
}
function snapshot(ref){
 if(ref!==model.ref){reset();model.ref=ref}
}
function restore(v){
 reset();
 if(!v||typeof v.ref!=="string"||!/^[a-f0-9]{64}$/.test(v.ref)||!Array.isArray(v.items))return;
 model.ref=v.ref;
 model.ordersLocked=!!v.ordersLocked;model.ordersHidden=!!v.ordersHidden;
 const paneKey=k=>valid(k)||k==="price"||k==="left";
 for(const s of v.items.slice(0,40)){
 if(!s||!valid(s.id)||slot(s.id)||!paneKey(s.pane))continue;
 model.items.push({id:s.id,owner:valid(s.owner)?s.owner:uid(),name:String(s.name||s.id).slice(0,100),
 group:String(s.group||"").slice(0,50),hidden:!!s.hidden,locked:!!s.locked,removed:!!s.removed,
 strategy:!!s.strategy,pane:s.pane,overlay:!!s.overlay,left:!!s.left,
 color:/^#[0-9a-f]{6}$/i.test(s.color)?s.color:"",width:[1,2,3,4].includes(s.width)?s.width:0,
 visible:Array.isArray(s.visible)?s.visible.slice(0,32).map(Boolean):[]});
 }
 for(const key of ["order","collapsed"])if(Array.isArray(v[key]))model[key]=[...new Set(v[key].filter(paneKey))].slice(0,42);
 for(const [k,n] of Object.entries(v.sizes||{}))if(paneKey(k)&&Number.isFinite(n))model.sizes[k]=Math.max(.01,Math.min(5000,n));
}
function begin(){
 if(!enabled())return;
 const doc=opShell.current();if(!doc)return;
 doc.studyOwner??=uid();
 pending={owner:doc.studyOwner,ref:snapshotRef(),range:chartData&&view.map(i=>i+(chartData.start||0))};
 const study=current();if(study)study.visible=visible.slice(0,32);
}
const snapshotRef=()=>chartData?.sha256||opShell.state().ref;
function accept(response,data,id){
 if(!enabled()||!valid(id))return;
 const ref=response.snapshot_sha256||data.sha256;
 if(!ref)return;
 snapshot(ref);
 const found=slot(id);
 if(found)return;
 const owner=pending?.ref===ref?pending.owner:uid(),old=model.items.find(s=>s.owner===owner);
 const r=response.result,isStrategy=!!r.simulation?.journal;
 const s={owner,name:r.declaration.title||sourceName,group:"",hidden:false,locked:false,
 pane:r.declaration.overlay?"price":uid(),color:"",width:0,left:r.declaration.chart_scale==="left",
 ...old,id,removed:false,overlay:!!r.declaration.overlay,strategy:isStrategy,visible:visible.slice(0,32)};
 if(old&&old.overlay!==s.overlay)s.pane=s.overlay?"price":uid();
 if(old)model.items.splice(model.items.indexOf(old),1,s);
 else model.items.push(s);
 // Only a single trade journal can own the strategy tester.
 model.items=model.items.filter(x=>x===s||!x.removed&&!(s.strategy&&x.strategy));
 if(model.items.length>40){model.items.shift();opShell.msg("В раскладке остаются 40 последних расчётов")}
 for(const [key,item] of cache)if(!slot(key)){item.controller?.abort();cache.delete(key)}
 const range=pending?.ref===ref&&pending.range;
 if(range&&range[0]>=data.start&&range[1]<=data.start+data.data.bars.length)view=range.map(i=>i-data.start);
 refreshTree();
}
function strategy(detail){
 if(!enabled())return detail;
 const s=model.items.find(x=>x.strategy&&!x.removed&&!x.hidden);
 if(!s||model.ordersHidden)return {...detail,jobId:null};
 if(s.id===detail.jobId)return detail;
 const entry=cache.get(s.id);
 if(!entry?.part||entry.start!==(detail.data?.start||0))return {...detail,jobId:null};
 return {...detail,jobId:s.id,response:entry.summary};
}
function refresh(){
 if(drawingScheduled)return;
 drawingScheduled=true;
 requestAnimationFrame(()=>{drawingScheduled=false;if(enabled())draw()});
}
function changed(){
 legendKey="";opShell.later();refresh();refreshTree();
}
let activeReads=0;
function load(s,start,bars){
 const prev=cache.get(s.id);
 if(prev?.start===start&&prev.length===bars.length)return prev.part;
 prev?.controller?.abort();
 if(activeReads>=4){cache.delete(s.id);return}
 activeReads++;
 const controller=new AbortController(),entry={start,length:bars.length,controller,summary:prev?.summary};
 cache.set(s.id,entry);
 const get=path=>api("/api/jobs/"+s.id+path,undefined,{signal:controller.signal,priority:"chart"});
 (async()=>{
 const data=entry.summary??await get("/summary");
 if(controller.signal.aborted)return;
 if(data.status!=="executed"||data.snapshot_sha256!==model.ref)throw Error("Для слоя нужен тот же снимок");
 entry.summary=data;
 const r=data.result;
 if(r.observation_count!==chartData.outputTotal)throw Error("Разные диапазоны расчёта");
 let part;
 if(r.series){
 part=await get("/chart?start="+start+"&limit="+bars.length);
 if(controller.signal.aborted)return;
 if(part.bars.length!==bars.length||part.bars.some((b,i)=>b.time!==bars[i].time))throw Error("Разные временные метки");
 }else{
 part={...r,outputs:r.outputs.map(o=>({...o,...Object.fromEntries(["values","colors","bars","textcolors"]
 .filter(k=>Array.isArray(o[k])).map(k=>[k,o[k].slice(start,start+bars.length)]))}))};
 }
 if(cache.get(s.id)!==entry)return;
 entry.part=part;legendKey="";refresh();refreshTree();
 })().catch(e=>{if(controller.signal.aborted)return;entry.error=e.message;opShell.msg(s.name+" · "+e.message,true);changed()}).finally(()=>{activeReads--;refresh()});
}
function style(s,layer){
 if(s.color){
 layer.color=s.color;
 if(layer.colors)layer.colors=layer.colors.map(c=>c?s.color+c.slice(7):c);
 if(layer.halo)layer.halo=layer.halo.map(p=>p.color?{...p,color:s.color}:p);
 if(layer.bars)layer.bars=layer.bars.map(b=>b&&({...b,color:s.color,wickcolor:s.color,bordercolor:s.color}));
 }
 if(s.width)layer.linewidth=s.width;
 return layer;
}
function append(s,part,dst,market,bars,start){
 const name=id=>s.id+"/"+id;
 const layers=part.outputs.map((o,i)=>style(s,{...o,output_id:name(o.output_id),
 references:o.references?.map(name),color:colors[i%colors.length],hiddenLine:s.visible[i]===false,
 firstSignalIndex:firstSignalIndex(o,start,chartData.outputTotal)}));
 const groups=splitPineOutputs(layers,false);
 dst.series.push(...groups.pane);market.series.push(...groups.price);
 for(const record of pineLabelWindow(part.labels||[],bars,start))
 (record.force_overlay?market:dst).drawings.push(record);
 for(const key of ["lines","boxes","polylines","linefills"])
 for(const r of part[key]||[])(r.force_overlay?market:dst)[key].push({...r,id:name(r.id),line1:name(r.line1),line2:name(r.line2)});
}
const title=el("div",null,"layer-quotes"),quotes=el("span"),legend=el("div",null,"layer-legend");
title.append(node("☷","Объекты и слои",()=>opShell.action("objects")),quotes);
charts.prepend(title,legend);
const mini=new Map();
function makePane(key){
 const native=key==="price",wrap=native?price:el("div",null,"chart-pane layer-pane");
 const canvas=native?$("price-chart"):el("canvas");
 const strip=el("div",null,"layer-strip"),splitter=el("div",null,"layer-resize");
 splitter.setAttribute("role","separator");splitter.title="Изменить высоту панели";
 const toggle=()=>{focus=focus===key?"":key;changed()};
 const label=el("span");
 strip.append(label,node("↑","Панель выше",()=>reorder(key,-1)),node("↓","Панель ниже",()=>reorder(key,1)),
 node("−","Свернуть или развернуть",()=>{focus="";model.collapsed=model.collapsed.includes(key)?model.collapsed.filter(x=>x!==key):[...model.collapsed,key];changed()}),
 node("⛶","Развернуть или восстановить",toggle));
 strip.ondblclick=toggle;
 if(!native){
 canvas.setAttribute("aria-label","Панель индикатора");
 wrap.append(canvas);charts.append(wrap);
 canvas.ondblclick=toggle;
 canvas.onwheel=e=>{e.preventDefault();$("price-chart").dispatchEvent(new WheelEvent("wheel",{deltaY:e.deltaY,deltaX:e.deltaX,shiftKey:e.shiftKey,clientX:e.clientX,clientY:price.getBoundingClientRect().top+30,cancelable:true}))};
 canvas.onpointermove=e=>{
 const g=canvas.opGeometry;if(!g||!chartData)return;
 const i=Math.round((e.clientX-canvas.getBoundingClientRect().left-g.x(g.start))/Math.max(.001,g.x(g.start+1)-g.x(g.start)))+g.start;
 if(i>=g.start&&i<g.end)cursor(i);
 };
 canvas.onpointerleave=()=>cursor(view[1]-1);
 }
 wrap.append(strip,splitter);
 splitter.onpointerdown=e=>{
 const pair=shown(),other=pair[pair.indexOf(key)-1];
 if(!other)return;
 const prev=panes.get(other).wrap,y=e.clientY,a=prev.offsetHeight,b=wrap.offsetHeight;
 if(a+b<90)return;
 const weights=pair.map(id=>[id,panes.get(id).wrap.offsetHeight]);
 splitter.setPointerCapture(e.pointerId);
 splitter.onpointermove=event=>{
 if(!splitter.hasPointerCapture(e.pointerId))return;
 Object.assign(model.sizes,Object.fromEntries(weights));
 model.sizes[other]=Math.max(44,Math.min(a+b-44,a+event.clientY-y));
 model.sizes[key]=a+b-model.sizes[other];
 refresh();opShell.later();
 };
 };
 panes.set(key,{wrap,canvas,label,splitter});
}
function shown(){return model.order.filter(k=>panes.has(k)&&!model.collapsed.includes(k))}
function reorder(id,step){
 const a=model.order,i=a.indexOf(id);
 if(i+step<0||i+step>=a.length)return;
 a.splice(i,1);a.splice(i+step,0,id);changed();
}
function arrange(domains){
 for(const [id,p] of panes)if(!domains.has(id)){p.wrap.remove();panes.delete(id)}
 for(const key of domains.keys())if(!panes.has(key))makePane(key);
 model.order=[...new Set([...model.order.filter(k=>domains.has(k)),...domains.keys()])];
 if(!panes.has(focus))focus="";
 if(!shown().length)model.collapsed=[];
 for(const [i,k] of model.order.entries()){
 const {wrap,label,splitter}=panes.get(k);
 const small=model.collapsed.includes(k)&&!focus;
 wrap.style.order=String(i);
 wrap.hidden=!!focus&&focus!==k;
 wrap.classList.toggle("layer-folded",small);
 wrap.style.flex=small?"0 0 25px":(model.sizes[k]|| (k==="price"?2.5:1))+" 1 0";
 splitter.hidden=!!focus||small||shown().indexOf(k)<=0;
 const name=k==="price"?chartData.data.symbol:model.items.filter(s=>s.pane===k&&!s.hidden&&!s.removed).map(s=>s.name).join(" + ");
 if(label.textContent!==name)label.textContent=name;
 }
}
function compose(layout){
 if(!enabled())return;
 const bars=chartData.data.bars,start=chartData.start||0;
 const native=layout.price,market=empty();
 market.series=native.series.filter(o=>o.marketSeries||o.protectionSeries&&!model.ordersHidden);
 native.series=native.series.filter(o=>!o.marketSeries&&!o.protectionSeries);
 if(!model.ordersHidden&&model.items.some(x=>x.strategy&&x.removed))market.series=market.series.filter(o=>!o.protectionSeries);
 const domains=new Map([["price",market]]);
 let secondary=null,scale=null;
 const active=current();
 const muted=!!(active?.hidden||active?.removed);
 $("price-tables").hidden=muted;
 charts.classList.add("layer-mode");
 output.hidden=true;
 if(!active&&resultJob)merge(market,native);
 for(const s of model.items){
 if(s.hidden||s.removed)continue;
 const primary=s===active;
 const customLeft=s.pane==="left";
 let dst=domains.get(s.pane);
 if(customLeft){
 secondary??=empty();scale="left";dst=secondary;
 }else if(!dst){
 dst=empty();domains.set(s.pane,dst);
 }
 if(primary){
 for(const d of [native,layout.script,layout.pane])if(d)for(const layer of d.series)style(s,layer);
 if(s.overlay){
 if(layout.script&&s.pane==="price"){
 secondary??=empty();scale=scale||layout.side;merge(secondary,layout.script);
 merge(market,native);
 }else{
 merge(dst,native);if(layout.script)merge(dst,layout.script);
 }
 }else{
 merge(market,native);merge(dst,layout.pane);
 }
 }else{
 const part=load(s,start,bars);
 if(part)append(s,part,dst,market,bars,start);
 }
 }
 layout.price=market;layout.script=secondary;layout.side=scale;layout.pane=empty();
 arrange(domains);
 for(const [key,d] of domains){
 if(key==="price")continue;
 const {wrap,canvas}=panes.get(key);
 if(wrap.hidden||model.collapsed.includes(key)&&!focus)continue;
 const left=model.items.find(s=>s.pane===key)?.left;
 canvas.opDeskOptions={grid:opChartOptions.grid};
 renderPineCanvas(canvas,{primary:d,script:null,side:left?"left":null,bars,start:view[0],end:view[1],
 origin:start,market:false,candles:false,explicit:true,plotNumber:number,overlay:false});
 }
 const host=panes.get(active?.pane)?.wrap||price;
 if($("output-tables").parentNode!==host)host.append($("output-tables"));
 $("output-tables").hidden=muted;
 renderLegend();cursor(view[1]-1);
}
function unmount(){
 charts.classList.remove("layer-mode");
 output.append($("output-tables"));
 $("price-tables").hidden=$("output-tables").hidden=output.hidden=price.hidden=false;
 for(const [key,p] of panes){
 if(key!=="price")p.wrap.remove();
 else{p.splitter.remove();p.label.parentElement.remove();p.wrap.style.flex="";p.wrap.style.order="";p.wrap.classList.remove("layer-folded")}
 }
 panes.clear();focus="";
}
function renderLegend(){
 const key=model.items.map(s=>[s.id,s.hidden,s.locked,s.removed,cache.get(s.id)?.error].join("/")).join("|");
 if(key===legendKey)return;
 legendKey=key;mini.clear();legend.replaceChildren();
 for(const s of model.items){
 if(s.removed)continue;
 const item=el("div"),value=el("span");
 mini.set(s.id,value);
 const edit=node("⚙","Параметры "+s.name,()=>configure(s));
 const del=node("×","Убрать "+s.name,()=>command("delete",[s.id]));
 const toggle=node(s.hidden?"○":"◉","Видимость "+s.name,()=>command("hide",[s.id],!s.hidden));
 del.disabled=edit.disabled=toggle.disabled=s.locked;
 item.append(el("strong",s.name),value,toggle,edit,del);
 legend.append(item);
 }
}
function cursor(i){
 const bars=chartData?.data?.bars,b=bars?.[i];
 if(!b)return;
 const prev=bars[i-1]?.close,delta=b.close-prev;
 const diff=Number.isFinite(delta)&&prev?"  "+(delta>=0?"+":"")+number(delta)+" ("+(delta/Math.abs(prev)*100).toFixed(2)+"%)":"";
 quotes.textContent=chartData.data.symbol+" · "+intervalLabel(chartData.data.timeframe)+"   "+
 ["О","МАКС","МИН","З","V"].map((n,k)=>n+" "+number(b[["open","high","low","close","volume"][k]])).join("  ")+diff;
 quotes.classList.toggle("down",delta<0);
 for(const s of model.items){
 const v=mini.get(s.id);if(!v)continue;
 const part=s.id===resultJob?result?.result:cache.get(s.id)?.part;
 v.textContent=s.hidden?"":!part?cache.get(s.id)?.error||"…":part.outputs.slice(0,32).filter((o,k)=>
 (s.id===resultJob?visible:s.visible)[k]!==false&&o.values&&!isPineLayerHidden(o)&&pineDisplays(o,"status_line"))
 .map(o=>number(o.values[i-(o.offset||0)])).join(" · ");
 }
}
function members(kind){
 return model.items.filter(x=>!x.removed&&(kind==="all"||kind==="studies"||Array.isArray(kind)&&kind.includes(x.id)));
}
function count(kind){
 return members(kind).length+((kind==="all"||kind==="drawings")?(window.opTools?.objects?.().length||0):0)+
 (kind==="orders"&&model.items.some(x=>x.strategy&&!x.removed)?1:0);
}
function command(action,kind,value){
 if(kind==="drawings"||kind==="all")window.opTools?.command?.(action,null,value);
 if(kind==="orders"||kind==="all"){
 if(action==="lock")model.ordersLocked=!!value;
 if(!model.ordersLocked&&action!=="lock")model.ordersHidden=action==="delete"||!!value;
 }
 for(const s of members(kind)){
 if(action==="lock")s.locked=!!value;
 if(s.locked)continue;
 if(action==="hide")s.hidden=!!value;
 if(action==="delete"){s.removed=true;cache.get(s.id)?.controller?.abort();cache.delete(s.id)}
 }
 model.items=model.items.filter(x=>!x.removed||x.id===resultJob);
 changed();
}
async function configure(s){
 if(s.locked||busy)throw Error("Завершите расчёт или снимите блокировку");
 const panel=show("Настройки слоя · "+s.name);
 const color=input(s.color||"#38d5ab","Цвет");color.type="color";
 const width=el("select");width.setAttribute("aria-label","Толщина");
 for(const n of [0,1,2,3,4])width.add(new Option(n?n+" px":"Из кода",n));
 width.value=s.width||0;
 color.onchange=()=>{s.color=color.value;changed()};
 width.onchange=()=>{s.width=Number(width.value);changed()};
 panel.append(row(el("span","Цвет и толщина"),color,width,button("Из кода",()=>{s.color="";s.width=0;changed();configure(s)})));
 const apply=async recalc=>{
 if(s.locked||busy||model.ref!==snapshotRef())throw Error("Слой изменился");
 const cfg=await api("/api/jobs/"+s.id+"/configuration");
 if(!cfg.source||cfg.request.snapshot_id!==model.ref)throw Error("Нет исходника или изменился снимок");
 const tabs=opShell.state().tabs,index=tabs.findIndex(t=>t.studyOwner===s.owner);
 const reuse=index>=0&&tabs[index].text===cfg.source.source;
 const overrides=reuse?tabs[index].inputs:null;
 if(reuse)await opShell.activate(index);
 else await opShell.addTab(cfg.source.source_name||"saved.pine",cfg.source.source);
 opShell.current().studyOwner=s.owner;
 await inspectSavedJob(s.id);await copySavedJob();
 if(overrides&&inputSchema)applyInputValues(overrides);
 opShell.snapshotTab();modal.close();
 if(recalc)await run();
 else{opShell.dock("editor");await opShell.action("inputs")}
 };
 panel.append(row(button("Параметры Pine и код",()=>apply(false)),button("Пересчитать",()=>apply(true))),
 el("p","Повторный расчёт обновляет выбранный слой. Изменённый текст в другой вкладке сохраняется."));
 const part=s.id===resultJob?result?.result:cache.get(s.id)?.part;
 for(const [i,o] of (part?.outputs||[]).slice(0,32).entries()){
 if(isPineLayerHidden(o))continue;
 const b=button(o.title||"Ряд "+(i+1),()=>{
 const flags=s.id===resultJob?visible:s.visible;
 flags[i]=flags[i]===false;s.visible=flags.slice();
 b.setAttribute("aria-pressed",String(flags[i]));changed();
 });
 b.disabled=o.editable===false;b.setAttribute("aria-pressed",String((s.id===resultJob?visible:s.visible)[i]!==false));
 panel.append(b);
 }
}
function moveLayer(s,where){
 if(s.locked)return;
 s.pane=where==="new"?uid():where;changed();
}
function reorderLayer(s,other){
 if(s===other||s.locked||other.locked)return;
 const a=model.items,from=a.indexOf(s),to=a.indexOf(other);
 if(from<0||to<0)return;
 a.splice(from,1);a.splice(to,0,s);changed();
}
function options(s){
 const select=el("select");
 select.setAttribute("aria-label","Панель для "+s.name);
 select.add(new Option("График цены","price"));
 select.add(new Option("График · левая шкала","left"));
 const seen=new Set(["price","left"]);
 for(const x of model.items)if(!x.removed&&!seen.has(x.pane)){
 select.add(new Option("Панель · "+x.name,x.pane));seen.add(x.pane);
 }
 select.add(new Option("Отдельная панель","new"));
 select.value=s.pane;select.disabled=s.locked;select.onchange=()=>moveLayer(s,select.value);
 const side=node(s.left?"←":"→","Сменить сторону шкалы",()=>{
 const left=!s.left;for(const item of model.items.filter(t=>t.pane===s.pane))item.left=left;
 changed();
 });
 side.disabled=s.locked||seen.has(s.pane)&&["price","left"].includes(s.pane);
 return row(select,side);
}
function tree(host){
 if(!host)return opShell.action("objects");
 treeHost=host;host.replaceChildren();
 const q=input(search,"Поиск по объектам и группам");
 q.type="search";q.oninput=()=>{search=q.value;refreshTree()};
 const list=el("div",null,"layer-tree");
 host.append(q,row(button("Сгруппировать",()=>{
 const group=prompt("Название группы");
 if(!group?.trim())return;
 groupSelection(group.trim().slice(0,50));
 }),button("Разгруппировать",()=>groupSelection(""))),list);
 refreshTree();
}
function groupSelection(name){
 for(const s of model.items)if(selected.has(s.id)&&!s.locked)s.group=name;
 const ids=(window.opTools?.objects?.()||[]).filter(s=>selected.has(s.id)).map(s=>s.id);
 if(ids.length)opTools.command(name?"group":"ungroup",ids,name);
 selected.clear();changed();
}
function refreshTree(){
 const list=treeHost?.querySelector(".layer-tree");if(!list)return;
 const groups=new Map();
 function add(s,drawing){
 const label=drawing?s.label||s.kind:s.name;
 if(![label,s.group].join(" ").toLowerCase().includes(search.toLowerCase().trim()))return;
 const category=s.group?"Группа · "+s.group:drawing?"Рисунки":s.strategy?"Стратегии":"Индикаторы";
 if(!groups.has(category))groups.set(category,[]);
 groups.get(category).push({s,drawing,label});
 }
 for(const s of model.items)if(!s.removed)add(s,false);
 for(const d of window.opTools?.objects?.()||[])add(d,true);
 list.replaceChildren(el("h3",chartData?.data?.symbol||"График"));
 for(const [name,items] of groups){
 const block=el("section");
 const set=(cmd,value)=>{
 const ids=items.filter(x=>x.drawing).map(x=>x.s.id);
 if(ids.length)opTools.command(cmd,ids,value);
 command(cmd,items.filter(x=>!x.drawing).map(x=>x.s.id),value);
 };
 block.append(row(el("strong",name),node("◉","Видимость группы",()=>set("hide",!items.every(x=>x.s.hidden))),
 node("🔒","Блокировка группы",()=>set("lock",!items.every(x=>x.s.locked)))));
 for(const {s,label,drawing} of items){
 const cmd=(action,value)=>drawing?opTools.command(action,[s.id],value):command(action,[s.id],value);
 const line=el("div",null,"layer-entry"),check=el("input");
 check.type="checkbox";check.checked=selected.has(s.id);check.setAttribute("aria-label","Выделить "+label);
 check.onchange=()=>{if(check.checked)selected.add(s.id);else selected.delete(s.id)};
 line.draggable=!s.locked;
 line.ondragstart=()=>drag={s,drawing};
 line.ondragover=e=>e.preventDefault();
 line.ondrop=e=>{e.preventDefault();if(!drag||drag.drawing!==drawing)return;
 if(drawing)opTools.command("front",[drag.s.id]);else reorderLayer(drag.s,s);drag=null};
 line.ondragend=()=>drag=null;
 const rename=node("✎","Переименовать",()=>{
 const value=prompt("Новое имя",label)?.trim().slice(0,80);if(!value)return;
 if(drawing)cmd("rename",value);else{s.name=value;changed()}
 });
 const edit=node("⚙","Настройки",()=>drawing?cmd("edit"):configure(s));
 const del=node("×","Убрать с графика",()=>cmd("delete"));
 const hide=node(s.hidden?"○":"◉","Видимость",()=>cmd("hide",!s.hidden));
 for(const b of [hide,edit,del,rename])b.disabled=!!s.locked;
 const open=node(label,drawing?"Выделить и перейти":label,()=>{
 if(drawing){cmd("select");cmd("goto")}
 else{focus=focus===s.pane?"":s.pane==="left"?"price":s.pane;changed()}
 });
 open.className="layer-name";
 if(s.selected)open.setAttribute("aria-pressed","true");
 line.append(check,open,hide,node(s.locked?"🔒":"◇","Блокировка",()=>cmd("lock",!s.locked)),rename,edit,del);
 block.append(line);
 if(!drawing){
 block.append(options(s));
 const err=cache.get(s.id)?.error;
 if(err)block.append(button("Повторить · "+err,()=>{cache.delete(s.id);changed()}));
 }
 }
 list.append(block);
 }
 if(model.items.some(s=>s.strategy&&!s.removed))list.append(row(node(model.ordersHidden?"○ Сделки":"◉ Сделки","Позиции и заявки",()=>command("hide","orders",!model.ordersHidden)),
 node(model.ordersLocked?"🔒":"◇","Закрепить сделки",()=>command("lock","orders",!model.ordersLocked))));
 if(!groups.size)list.append(el("p","Нет подходящих объектов"));
 list.append(button("Добавить индикатор",()=>opShell.action("indicators")));
}
for(const type of ["op-tools-change","op-tools-selection"])window.addEventListener(type,refreshTree);
window.addEventListener("op-chart",refreshTree);
window.addEventListener("op-cursor",e=>{if(!e.detail?.live&&chartData)cursor(e.detail.index-(chartData.start||0))});
window.opLayers={keepChart:()=>enabled()&&!!chartData&&!$("charts").hidden,tree,accept,begin,end(){pending=null},restore,state:()=>{const s=current();if(s)s.visible=visible.slice();return structuredClone(model)},snapshot,compose,unmount,strategy,command,count};
})();
