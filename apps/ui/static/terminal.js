"use strict";
(()=>{
const ui=id=>document.getElementById("op-"+id);
const make=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n};
const icons={
 market:"M3 19V9m5 10V4m5 15v-7m5 7V6M2 21h20",
 files:"M4 5h6l2 3h8v12H4z M4 11h16",
 flask:"M9 3h6m-5 0v7l-6 10h16l-6-10V3M8 14h8",
 gears:"M4 7h3m4 0h9M4 17h9m4 0h3 M7 4h4v6H7z M13 14h4v6h-4z",
 wave:"M2 12h5l3-8 4 16 3-8h5",
 compare:"M4 7h16l-4-4M20 17H4l4 4",
 history:"M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v5l3 2",
 chart:"M3 3v17h18M6 15l4-6 4 3 6-7",
 play:"M7 4l12 8-12 8z",pause:"M8 5v14m8-14v14",step:"M5 5l10 7-10 7zM19 5v14",
 fit:"M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6",
 last:"M6 6l6 6-6 6m7-12 6 6-6 6",side:"M3 4h18v16H3z M14 4v16",
 save:"M4 3h13l4 4v14H4zM8 3v6h8V3M8 21v-8h8v8",
 close:"M6 6l12 12M6 18L18 6",plus:"M12 5v14M5 12h14",minus:"M5 12h14",
 grid:"M4 4h16v16H4zM4 12h16M12 4v16",book:"M3 4h7l2 2 2-2h7v15h-7l-2 2-2-2H3zM12 6v14",
 storage:"M3 4h18v6H3zM3 14h18v6H3zM7 7h1m-1 10h1"
};
const icon=k=>'<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+icons[k]+'"/></svg>';
const btn=(action,title,k,text="")=>'<button data-op="'+action+'" aria-label="'+title+'" title="'+title+'">'+(k?icon(k):"")+text+'</button>';
const rail=[["data","История и источники","market"],["library","Библиотека скриптов","files"],["launch","Параметры запуска","gears"],["live","Реальное время","wave"],["experiments","Эксперименты и оптимизация","flask"],["compare","Сравнение и трассировка","compare"],["jobs","Задания и результаты","history"],["store","Хранилище и диагностика","storage"],["corpus","Корпус примеров","book"]];
const shell=make("div");shell.id="op-shell";shell.hidden=true;
shell.innerHTML=`
<header class="op-top">
 <div id="op-brand"></div>
 <button data-op="spaces" id="op-workspace">Моё пространство</button>
 ${btn("save","Сохранить пространство","save")}
 <i></i>${btn("market","Маркет-данные","market","Маркет-данные")}
 <button data-op="desk">Графики</button><button data-op="lab">Сверка</button>
 <button data-op="commands" title="Палитра команд · Ctrl+K">⌘</button>
 <span class="op-flex"></span>
 <span id="op-note" role="status"></span>
 <button data-op="classic" class="op-classic">Классический вид</button>
 ${btn("side","Список инструментов","side")}
 <button data-op="run" id="op-run" title="Ctrl + Enter">${icon("play")}Запустить</button>
 <button data-op="cancel" id="op-cancel" hidden>Остановить</button>
</header>
<nav class="op-rail" aria-label="Разделы терминала">${rail.map(([id,title,k])=>btn(id,title,k)).join("")}</nav>
<div class="op-main">
 <div class="op-controls">
 <button id="op-pair" data-op="data">Данные</button><span id="op-time"></span><span id="op-badge">Демо</span><i></i>
 <select id="op-type" aria-label="Тип графика"><option value="candles">Свечи</option><option value="bars">Бары</option><option value="line">Линия</option><option value="area">Область</option></select>
 <select id="op-scale" aria-label="Шкала цены"><option value="linear">Обычная</option><option value="log">Логарифм</option><option value="percent">Проценты</option></select>
 ${btn("grid","Сетка","grid")}${btn("fit","Показать весь доступный диапазон","fit")}
 <button data-op="replay">Replay</button>
 <span class="op-flex"></span>
 ${btn("out","Отдалить","minus")}${btn("in","Приблизить","plus")}${btn("last","Последний бар","last")}<i></i>
 ${btn("play","Воспроизвести график","play","Обзор")}${btn("step","Следующая свеча","step")}${btn("stop","Остановить воспроизведение","pause")}
 </div>
 <div id="op-plot"></div>
 <div id="op-split" role="separator" aria-label="Высота нижней панели" tabindex="0" aria-orientation="horizontal"></div>
 <div id="op-bottom">
 <nav class="op-tabs" aria-label="Нижняя панель">
 ${[["editor","Pine Editor"],["strategy","Тестер стратегий"],["values","Результаты"],["journal","Журнал"]].map(([k,t])=>btn(k,t,null,t)).join("")}
 <button data-op="debug">Отладчик</button><button data-op="inspector">Данные</button><button data-op="history">Версии</button><span class="op-flex"></span>${btn("collapse","Свернуть или развернуть панель","minus")}</nav>
 <div class="op-content" id="op-editor"><div class="op-docbar"><div id="op-docs"></div>${btn("new","Новый скрипт","plus")}${btn("library","Открыть библиотеку","files")}${btn("params","Параметры индикатора","gears")}<span class="op-flex"></span><button data-op="compile">Проверить</button></div><div id="op-code"><pre id="op-lines" aria-hidden="true"></pre></div></div>
 <div class="op-content" id="op-values" hidden></div>
 <div class="op-content" id="op-journal" hidden></div>
 </div>
</div>
<aside id="op-watch"><div class="op-section"><strong>Инструменты</strong>${btn("reload","Обновить список из кэша","history")}</div>
<input id="op-filter" type="search" placeholder="Поиск по символу" aria-label="Поиск по символу">
<div class="op-switch"><button data-op="favorites">Избранное</button><button data-op="recent">Снимки</button></div>
<div id="op-list"></div><button data-op="market" class="op-open">Открыть скринер ↗</button>
<div id="op-info"></div></aside>
<div class="op-foot"><span class="op-led"></span>OpenPine · локально<i></i><span id="op-state"></span><button data-op="history" id="op-bound"></button><button data-op="monitor" id="op-health">Процессы</button><span class="op-flex"></span><span id="op-range"></span><i></i><span id="op-clock"></span></div>
<dialog id="op-modal"><div class="op-section"><h2 id="op-heading"></h2>${btn("dismiss","Закрыть","close")}</div><div id="op-modal-body"></div><div id="op-error" role="alert"></div></dialog>`;
document.body.append(shell);
const classic=make("button","Терминал");classic.id="op-back";$("md-open").after(classic);
ui("brand").append(document.querySelector(".brand").cloneNode(true));
ui("brand").querySelector("span").textContent="R6.7";
const options=window.opChartOptions={type:"candles",scale:"linear",grid:true,manual:null};
const demoSource='//@version=6\nindicator("Средние", overlay=true)\nfast = input.int(12, "Быстрая", minval=1)\nslow = input.int(26, "Медленная", minval=1)\nplot(ta.ema(close, fast), "EMA fast", color=color.teal)\nplot(ta.ema(close, slow), "EMA slow", color=color.orange)';
const strategySource=`//@version=6
strategy("Демонстрация", overlay=true, initial_capital=1000000)
if bar_index % 50 == 0
    strategy.entry("L", strategy.long)
    strategy.exit("X", "L", stop=math.round(close) - 120, limit=math.round(close) + 180)
plot(ta.ema(close, 20), "EMA", color=color.orange)`;
const demo=()=>{
 let n=19327,price=63850;
 const rand=()=>((n=n*16807%2147483647)/2147483647);
 const bars=Array.from({length:840},(_,i)=>{
 const open=price;
 price=Math.round(Math.max(1,price+115*(rand()-.49)+13*Math.cos(i/15)+7*Math.sin(i/6)));
 return {time:Date.UTC(2026,0,1)+i*3600000,open,high:Math.max(open,price)+Math.ceil(rand()*38),low:Math.min(open,price)-Math.ceil(rand()*38),close:price,volume:100+rand()*1200};
 });
 return {schema_version:"openpine.historical-bars.2",context_id:"terminal.demo",symbol:"DEMO:BTCUSDT",timeframe:"60",bars};
};
const fmt=v=>Number.isFinite(v)?v.toLocaleString("ru",{maximumFractionDigits:6}):"—";
const msg=(s,bad=false)=>{ui("note").textContent=s;ui("note").title=s;ui("note").classList.toggle("bad",bad);if(ui("modal").open)ui("error").textContent=s};
const guard=async fn=>{try{return await fn()}catch(e){msg(e.message||String(e),true)}};
const move=(node,target,back)=>{
 if(!node)return;
 const marker=document.createComment("terminal-slot");node.before(marker);target.append(node);
 back.push(()=>marker.replaceWith(node));
};
const undo=back=>{while(back.length)back.pop()()};
let slots=[],modalSlots=[],tabs=[],active=0,name="",revision=null,panel="editor",watchMode="recent",lastData=null,ready=false,loading=false;
let draftTimer,watched=0;
const modal=ui("modal"),body=ui("modal-body");
const saveKey="openpine.terminal.1";
const resize=()=>requestAnimationFrame(()=>{window.opChartRefresh?.();window.opStrategyRefresh?.()});
function dock(id){
 panel=id;
 shell.classList.remove("folded");
 for(const k of ["editor","strategy","values","journal"]){
 ui(k).hidden=k!==id;
 shell.querySelector('[data-op="'+k+'"]').setAttribute("aria-pressed",String(k===id));
 }
 resize();
}
function split(height){
 const v=Math.max(140,Math.min(innerHeight*.62,Number(height)||240));
 shell.style.setProperty("--dock",v+"px");
 ui("split").setAttribute("aria-valuenow",Math.round(v));
}
ui("split").onpointerdown=e=>{ui("split").setPointerCapture(e.pointerId)};
ui("split").onpointermove=e=>{if(ui("split").hasPointerCapture(e.pointerId)){shell.classList.remove("folded");split(ui("bottom").getBoundingClientRect().bottom-e.clientY);resize();}};
ui("split").onkeydown=e=>{if(["ArrowUp","ArrowDown"].includes(e.key)){e.preventDefault();split(ui("bottom").clientHeight+(e.key==="ArrowUp"?20:-20));resize()}};
function snapshotTab(){
 if(!tabs[active])return;
 const prev=tabs[active],text=$("source").value;
 if(prev.text!==text)delete prev.inputs;
 Object.assign(prev,{name:sourceName,text,top:$("source").scrollTop,at:$("source").selectionStart});
 prev.run={timeout:$("timeout").value,gaps:$("launch-allow-gaps").checked};
 if(inputSchema)prev.inputs=getInputOverrides();
 window.opIDE?.save(prev);
}
function state(){
 snapshotTab();
 return {schema:1,desk:window.opDesk?.state(),studio:window.opStudio?.state(),tabs,active,panel,watchMode,side:!shell.classList.contains("no-side"),folded:shell.classList.contains("folded"),
 height:parseInt(shell.style.getPropertyValue("--dock")),options:{...options},symbol:$("symbol").value,timeframe:$("timeframe").value,
 ref:snapshot?.sha256,jobId:resultJob,viewStart:lastData?.start,viewEnd:lastData?.end,visible:[...visible]};
}
function persist(){
 if(!ready||loading||shell.hidden)return;
 try{localStorage.setItem(saveKey,JSON.stringify({name,revision,state:state()}))}catch(e){msg("Черновик не сохранён · "+e.message,true)}
}
function later(){clearTimeout(draftTimer);draftTimer=setTimeout(persist,400)}
function button(text,fn,title){
 const b=make("button",text);b.type="button";b.onclick=()=>guard(fn);if(title)b.title=title;return b;
}
function lines(){
 const source=$("source");
 ui("lines").textContent=Array.from({length:source.value.split("\n").length},(_,i)=>i+1).join("\n");
 ui("lines").scrollTop=source.scrollTop;
}
function documents(){
 ui("docs").replaceChildren();
 tabs.forEach((doc,i)=>{
 const b=button(doc.name,()=>activate(i),doc.name);
 b.setAttribute("aria-pressed",String(active===i));ui("docs").append(b);
 if(i===active&&tabs.length>1)ui("docs").append(button("×",()=>{
 if(!confirm("Закрыть вкладку «"+doc.name+"»?"))return;
 tabs.splice(i,1);activate(Math.min(i,tabs.length-1),false);
 },"Закрыть вкладку"));
 });
 lines();
}
async function activate(i,save=true){
 if(busy&&!loading)throw Error("Дождитесь завершения операции");
 if(save)snapshotTab();
 active=i;const doc=tabs[i];
 sourceName=doc.name;$("source-name").textContent=doc.name;
 $("source").value=doc.text;window.opIDE?.select(doc);sourceChanged();
 $("source").setSelectionRange(doc.at||0,doc.at||0);$("source").scrollTop=doc.top||0;
 documents();window.opStudio?.binding();
 if(doc.run){
 $("timeout").value=doc.run.timeout;
 $("launch-allow-gaps").checked=doc.run.gaps;
 }
 if(doc.inputs&&Object.keys(doc.inputs).length){
 await compile();
 if(active===i&&inputSchema){applyInputValues(doc.inputs);window.opStudio?.binding()}
 }
 later();
}
async function addTab(title,text){
 if(tabs.length>=24)throw Error("Максимум 24 открытые вкладки");
 if(busy)throw Error("Дождитесь завершения операции");
 snapshotTab();tabs.push({name:title,text});await activate(tabs.length-1,false);dock("editor");
}

let selection=0;
async function showSnapshot(ref){
 if(busy&&!loading)throw Error("Дождитесь завершения операции");
 const ticket=++selection;
 const manifest=await api("/api/datasets/"+ref),d=manifest.identity;
 if(ticket!==selection)return;
 const page=async(start,limit,signal)=>(await api("/api/datasets/"+ref+"/chart?start="+start+"&limit="+limit,undefined,{signal})).bars;
 const start=Math.max(0,d.count-2000),bars=await page(start,2000);
 if(ticket!==selection||busy&&!loading)return;
 cancelChartLoad();
 if(!bars.length)throw Error("Снимок пуст");
 $("data-source").value="saved";$("data-source").dispatchEvent(new Event("change"));
 const saved=$("primary-snapshot");
 if(![...saved.options].some(o=>o.value===ref))saved.add(new Option(d.symbol+" · "+d.timeframe+" · "+d.count,ref));
 saved.value=ref;
 setSnapshot(manifest);result=null;resultJob=null;renderProtection();
 $("legend").replaceChildren();$("outputs").replaceChildren();$("download-result").disabled=true;
 $("identity").hidden=true;
 options.manual=null;options.paneManual=null;
 window.opPreview({data:{symbol:d.symbol,timeframe:d.timeframe,bars},start,total:d.count,outputTotal:d.count},page);
 status("Снимок открыт");later();
}
async function preview(){
 const saved=await api("/api/snapshots",{provider:"upload",raw:JSON.stringify(demo())});
 await showSnapshot(saved.sha256);
}
async function restore(saved){
 const s=saved.state;
 if(!s||s.schema!==1||!Array.isArray(s.tabs)||!s.tabs.length)throw Error("Не удалось прочитать пространство");
 loading=true;
 try{
 name=saved.name||"";revision=saved.revision||null;ui("workspace").textContent=name||"Моё пространство";
 tabs=s.tabs;await activate(Math.max(0,Math.min(tabs.length-1,Number(s.active)||0)),false);
 const p=s.options||{};
 for(const id of ["type","scale"]){
 const list=ui(id);
 if([...list.options].some(o=>o.value===p[id]))list.value=p[id];
 options[id]=list.value;
 }
 options.grid=p.grid!==false;grid();
 if(typeof s.symbol==="string")$("symbol").value=s.symbol;
 if(s.timeframe)$("timeframe").value=s.timeframe;
 await window.opStudio?.restore(s.studio);
 watchMode=s.watchMode==="favorites"?"favorites":"recent";
 shell.classList.toggle("no-side",!s.side||innerWidth<900);split(s.height);
 dock(["editor","values","journal","strategy"].includes(s.panel)?s.panel:"editor");
 shell.classList.toggle("folded",Boolean(s.folded));
 if(s.ref)await showSnapshot(s.ref);else await preview();
 if(s.jobId&&/^[a-f0-9]{32}$/.test(s.jobId)){
 await loadJob(s.jobId,Math.max(0,Number(s.viewStart)||0));
 }
 for(const field of ["manual","paneManual"]){
 const range=p[field];
 if(Number.isFinite(range?.low)&&Number.isFinite(range?.high)&&range.high>range.low)options[field]=range;
 }
 await window.opRestore?.(s.viewStart,s.viewEnd,s.visible);
 window.opStudio?.binding();
 if(s.desk)await window.opDesk?.restore(s.desk);
 }finally{loading=false;syncLock();resize();watch();}
}
async function saveWorkspace(title){
 const value=await api("/api/workspaces",{action:"save",name:title,revision:name===title?revision:null,state:state()});
 name=value.name;revision=value.revision;ui("workspace").textContent=name;persist();msg("Сохранено · "+name);
 if(modal.open)modal.close();
}
function row(title,subtitle,fn){
 const b=button("",fn);b.className="op-row";b.append(make("strong",title),make("small",subtitle));return b;
}
function box(title,items){
 const block=make("section",null,"op-box");block.append(make("h3",title),...items);body.append(block);
}
async function spaces(){
 const title=make("input");title.placeholder="Название рабочего пространства";title.value=name;title.maxLength=60;
 title.setAttribute("aria-label",title.placeholder);
 box("Сценарии, настройки и раскладка",[title,button("Сохранить",()=>saveWorkspace(title.value.trim())),button("Проект · экспорт и импорт",()=>{modal.close();window.opStudio.open("project")})]);
 const items=await api("/api/workspaces");
 if(!modal.open||ui("heading").textContent!=="Рабочие пространства")return;
 for(const item of items){
 const group=make("div",null,"op-inline");
 group.append(row(item.name,"Открыть",async()=>{
 if(!confirm("Заменить текущие вкладки сохранённым пространством?"))return;
 const value=await api("/api/workspaces",{action:"open",name:item.name});
 await restore(value);modal.close();persist();
 }),button("Удалить",async()=>{
 if(!confirm("Удалить пространство «"+item.name+"»?"))return;
 await api("/api/workspaces",{action:"delete",...item});group.remove();
 if(item.name===name){name="";revision=null;ui("workspace").textContent="Моё пространство";persist()}
 }));
 body.append(group);
 }
}
async function library(){
 box("Открытые вкладки",tabs.map((t,i)=>row(t.name,t.text.split("\n")[0],async()=>{await activate(i);modal.close();dock("editor")})));
 const title=make("input");title.value=tabs[active].name;title.setAttribute("aria-label","Имя вкладки");title.maxLength=128;
 box("Текущий скрипт",[title,button("Переименовать",()=>{
 if(!title.value.trim())throw Error("Укажите имя");sourceName=tabs[active].name=title.value.trim();$("source-name").textContent=sourceName;sourceChanged();documents();persist();modal.close();
 }),button("Скачать .pine",()=>{
 const a=make("a");a.href=URL.createObjectURL(new Blob([$("source").value],{type:"text/plain"}));a.download=sourceName;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
 })]);
 const file=make("input");file.type="file";file.accept=".pine,.txt";file.setAttribute("aria-label","Открыть .pine");
 file.onchange=()=>guard(async()=>{const f=file.files[0];if(!f)return;if(f.size>65536)throw Error("Максимум 64 КиБ");await addTab(f.name,await f.text());modal.close()});
 box("С диска",[file]);
 box("Встроенные примеры",[row("Скользящие средние","Pine v6",async()=>{await addTab("ema.pine",demoSource);modal.close()}),
 row("Стратегия с TP и SL","Pine v6",async()=>{await addTab("strategy.pine",strategySource);modal.close()}),
 ...[6,5,4,3,2,1].map(v=>row("Pipeline · v"+v,"Пример Pine",async()=>{await addTab("v"+v+".pine",(await api("/api/examples/"+v)).source);modal.close()}))]);
}
async function watch(){
 const request=++watched,query=ui("filter").value.trim().toUpperCase(),list=ui("list");
 for(const k of ["favorites","recent"])shell.querySelector('[data-op="'+k+'"]').setAttribute("aria-pressed",String(watchMode===k));
 try{
 const favorites=watchMode==="favorites";
 const data=await api(favorites?"/api/market/scanner?watch=1&limit=1000&q="+encodeURIComponent(query):"/api/launches/snapshots?offset=0&limit=50");
 if(request!==watched)return;
 list.replaceChildren();
 if(favorites){
 for(const r of data.rows){
 const b=row(r.symbol,fmt(r.last)+"  ·  "+fmt(r.change_pct)+"%",()=>{open("data");$("data-source").value="binance";$("data-source").dispatchEvent(new Event("change"));$("symbol").value=r.symbol;$("symbol").dispatchEvent(new Event("change",{bubbles:true}))});
 b.title=r.flags.join(", ");b.dataset.sign=r.change_pct<0?"down":"up";list.append(b);
 }
 }else{
 for(const r of data.items){
 const d=r.identity;if(!d.symbol.toUpperCase().includes(query))continue;
 const b=row(d.symbol,intervalLabel(d.timeframe)+" · "+fmt(d.count)+" баров",async()=>{await showSnapshot(r.snapshot_id);if(innerWidth<900)shell.classList.add("no-side");resize()});
 b.title=new Date(d.first_ms).toISOString()+" — "+new Date(d.last_ms).toISOString();b.classList.toggle("selected",snapshot?.sha256===r.snapshot_id);list.append(b);
 }
 }
 if(!list.children.length)list.append(make("p",favorites?"Сохраните избранные инструменты в скринере и обновите котировки.":"Совпадений среди последних 50 снимков нет."));
 }catch(e){if(request===watched)list.textContent=e.message}
}
function describe(bar){
 if(!bar)return;
 const info=ui("info");info.replaceChildren(make("small",new Date(bar.time).toISOString().slice(0,16).replace("T"," ")+" UTC"));
 for(const [k,v] of [["Открытие",bar.open],["Максимум",bar.high],["Минимум",bar.low],["Закрытие",bar.close],["Объём",bar.volume]]){
 const div=make("div");div.append(make("span",k),make("b",fmt(v)));info.append(div);
 }
}
function refresh(detail){
 lastData=detail;
 const {data,symbol,timeframe,total,start,end}=detail;
 ui("pair").textContent=symbol||data?.data?.symbol||"График";
 ui("time").textContent=intervalLabel(timeframe||data?.data?.timeframe||"1");
 ui("badge").textContent=ui("pair").textContent.startsWith("DEMO:")?"Демо":detail.jobId?"Расчёт":"Снимок";
 ui("range").textContent=fmt(start+1)+" – "+fmt(end)+" / "+fmt(total);
 describe(data?.data?.bars[end-1-(data.start||0)]);
 later();
}
window.addEventListener("op-view",e=>refresh(e.detail));
window.addEventListener("op-chart",e=>{refresh(e.detail);watch()});
window.addEventListener("op-cursor",e=>{if(!e.detail?.live)describe(e.detail?.bar)});
function grid(){
 shell.querySelector('[data-op="grid"]').setAttribute("aria-pressed",String(options.grid));
 resize();
}
function closeModal(){undo(modalSlots);body.replaceChildren();ui("error").textContent="";resize()}
modal.addEventListener("close",closeModal);
modal.addEventListener("click",e=>{if(e.target===modal&&e.clientX<modal.getBoundingClientRect().left)modal.close()});
async function open(id){
 if(modal.open)return;
 const titles={spaces:"Рабочие пространства",params:"Параметры индикатора",...Object.fromEntries(rail.map(([id,title])=>[id,title]))};
 ui("heading").textContent=titles[id];
 modal.showModal();
 if(id==="spaces")return spaces();
 if(id==="library")return library();
 if(id==="params"){
 if(!await compile()){modal.close();dock("journal");return}
 if(inputPanel.hidden)body.append(make("p","В скрипте нет параметров input."));
 }
 const card=q=>document.querySelector(q);
 const panels={
 data:[card(".data-card")],launch:[launchCard,magnifierCard,passportCard],
 live:[card(".live-card")],experiments:[experimentCard,searchCard,researchCard,walkCard],
 compare:[comparisonPanel,tracePanel],store:[...document.querySelectorAll(".results-column > .storage-card:not(.comparison-card):not(.trace-card)")],
 corpus:[card(".corpus-card")],params:[inputPanel],jobs:[]
 };
 for(const node of panels[id]||[])move(node,body,modalSlots);
 if(id==="data"){
 body.prepend(button("Открыть демонстрацию · 840 свечей",async()=>{await preview();modal.close()}));
 body.append(button("Показать подготовленный снимок",async()=>{if(!snapshot)throw Error("Сначала подготовьте данные");await showSnapshot(snapshot.sha256);modal.close()}));
 }
 if(id==="jobs"){
 const jobs=await api("/api/jobs");
 if(!modal.open)return;
 if(!jobs.length)body.append(make("p","Сохранённых заданий пока нет."));
 for(const j of jobs){
 const b=row(j.job_id,labels[j.status]||j.status,async()=>{await loadJob(j.job_id);modal.close();dock("values")});
 b.disabled=!j.result_sha256;body.append(b);
 }
 }
 if(id==="live")requestAnimationFrame(()=>{if(liveWindow)drawLive()});
}

function enter(){
 if(!shell.hidden)return;
 shell.hidden=false;document.body.classList.add("terminal-on");
 move(document.querySelector(".chart-card"),ui("plot"),slots);
 move($("source"),ui("code"),slots);
 window.opIDE?.mount();
 move(document.querySelector(".chart-actions"),ui("values"),slots);
 move(document.querySelector(".values-card"),ui("values"),slots);
 move(document.querySelector(".run-card"),ui("journal"),slots);
 move($("diagnostics"),ui("journal"),slots);
 ui("bottom").append(ui("strategy"));ui("strategy").classList.add("op-content");
 if(!tabs.length)tabs=[{name:sourceName,text:$("source").value}];
 else snapshotTab();
 documents();window.opIDE?.select(tabs[active]);dock(panel);grid();watch();
}
function exit(){
 persist();window.opNavigate?.("stop");
 window.opIDE?.unmount();undo(slots);shell.hidden=true;document.body.classList.remove("terminal-on");
 localStorage.setItem("openpine.mode","classic");
 if(result?.preview){result=null;chartData=null;$("charts").hidden=true;$("empty-chart").hidden=false}
 else draw();
}
classic.onclick=()=>guard(async()=>{
 localStorage.setItem("openpine.mode","terminal");enter();
 if(!result&&snapshot)await showSnapshot(snapshot.sha256);
 syncLock();
});
function syncLock(){
 ui("run").disabled=$("run").disabled||loading;
 ui("cancel").hidden=$("cancel").hidden;
 ui("state").textContent=$("status").textContent;
}
const observer=new MutationObserver(syncLock);
for(const id of ["run","cancel","status"])observer.observe($(id),{childList:true,attributes:true,attributeFilter:["hidden","disabled"]});
new MutationObserver(()=>{if(!$("diagnostics").hidden&&!shell.hidden){dock("journal");msg($("diagnostic-text").textContent.split("\n")[0],true)}}).observe($("diagnostics"),{attributes:true,attributeFilter:["hidden"]});
$("goto-error").addEventListener("click",()=>{if(!shell.hidden){dock("editor");$("source").focus()}});
$("source").addEventListener("scroll",()=>ui("lines").scrollTop=$("source").scrollTop);
$("source").addEventListener("input",()=>{lines();later()});
$("source").addEventListener("keydown",e=>{
 if(e.key==="Tab"&&!e.shiftKey&&document.body.classList.contains("terminal-on")){
 e.preventDefault();e.target.setRangeText("    ",e.target.selectionStart,e.target.selectionEnd,"end");e.target.dispatchEvent(new Event("input"));
 }
});
ui("filter").oninput=watch;
for(const key of ["type","scale"])ui(key).onchange=e=>{options[key]=e.target.value;options.manual=null;resize();later()};
async function action(id){
 if(id==="desk")await window.opDesk.open();
 else if(id==="debug"||id==="replay")await window.opDebug.open(id==="replay"?"replay":undefined);
 else if(id==="inspector"||id==="lab")await window.opLab.open(id);
 else if(["commands","monitor","history"].includes(id))await window.opStudio.open(id);
 else if(["editor","values","journal","strategy"].includes(id))dock(id);
 else if(["play","stop","step","in","out","last","fit"].includes(id))window.opNavigate(id);
 else if(["favorites","recent"].includes(id)){watchMode=id;await watch()}
 else if(id==="dismiss")modal.close();
 else if(id==="classic")exit();
 else if(id==="collapse"){shell.classList.toggle("folded");resize()}
 else if(id==="side"){shell.classList.toggle("no-side");resize()}
 else if(id==="market")$("md-open").click();
 else if(id==="grid"){options.grid=!options.grid;grid()}
 else if(id==="save"&&name)await saveWorkspace(name);
 else if(id==="new")await addTab("script-"+(tabs.length+1)+".pine",'//@version=6\nindicator("Новый индикатор", overlay=true)\nplot(close)\n');
 else if(id==="reload")await watch();
 else if(["run","cancel","compile"].includes(id)){persist();msg("");$(id).click()}
 else await open(id==="save"?"spaces":id);
 later();
}
shell.addEventListener("click",e=>{const b=e.target.closest("[data-op]");if(b)guard(()=>action(b.dataset.op))});
document.addEventListener("keydown",e=>{
 if(shell.hidden||!ready||modal.open||document.querySelector("dialog[open]")||!(e.ctrlKey||e.metaKey))return;
 if(e.key==="Enter"||e.key.toLowerCase()==="s"){e.preventDefault();guard(()=>action(e.key==="Enter"?"run":"save"))}
});
window.addEventListener("pagehide",persist);
matchMedia("(max-width:899px)").addEventListener("change",e=>{if(e.matches)shell.classList.add("no-side")});
window.addEventListener("resize",()=>{if(!shell.hidden){split(parseInt(shell.style.getPropertyValue("--dock")));resize()}});
$("md-center").addEventListener("close",()=>{if(!shell.hidden)watch()});
function clock(){ui("clock").textContent=new Date().toISOString().slice(11,19)+" UTC"}
clock();setInterval(clock,1000);
async function start(){
 if(ready)return;
 ready=true;
 if(localStorage.getItem("openpine.mode")==="classic")return;
 loading=true;
 try{
 split(innerHeight*.28);
 shell.classList.toggle("no-side",innerWidth<900);
 enter();syncLock();
 const raw=localStorage.getItem(saveKey);
 if(raw)await restore(JSON.parse(raw));
 else if(!result&&snapshot?.identity?.symbol==="TEST:PIPELINE"&&!localStorage.getItem("openpine.launch")){
 tabs=[{name:"ema.pine",text:demoSource}];await activate(0,false);await preview();
 }else if(!result&&snapshot)await showSnapshot(snapshot.sha256);
 }catch(e){msg(e.message,true)}
 finally{loading=false;syncLock();resize()}
}
window.opShell={action,guard,dock,persist,later,addTab,activate,saveWorkspace,restore,state,showSnapshot,msg,
 current:()=>tabs[active],snapshotTab,refresh:documents};
window.addEventListener("op-ready",start);
if(token&&!busy)window.addEventListener("DOMContentLoaded",start,{once:true});
})();
