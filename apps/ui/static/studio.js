/* Local project and calculation controls. Text from Pine and imports is rendered as text. */
(()=>{
"use strict";
const shell=opShell,root=$("op-shell"),src=$("source");
let prefs={theme:"dark",side:330,templates:[]},cfg=null,bound=null,watch=0,events=[],dragging=null;
const el=(tag,text,cls)=>{const x=document.createElement(tag);if(text!=null)x.textContent=text;if(cls)x.className=cls;return x};
const modal=el("dialog",null,"studio"),head=el("header"),title=el("h2"),main=el("section"),err=el("div",null,"studio-error");
modal.id="studio-dialog";
async function safely(fn){try{err.textContent="";await fn()}catch(e){if(modal.open)err.textContent=e.message;else shell.msg(e.message,true)}}
function button(label,fn){
 const b=el("button",label);b.type="button";b.onclick=()=>safely(fn);return b;
}
function row(...nodes){const r=el("div",null,"studio-row");r.append(...nodes);return r}
function input(value="",label=""){const n=el("input");n.value=value;n.placeholder=label;n.setAttribute("aria-label",label);return n}
function show(text){
 main.replaceChildren();err.textContent="";title.textContent=text;
 if(!modal.open)modal.showModal();return main;
}
head.append(title,button("Закрыть ×",()=>modal.close()));modal.append(head,main,err);root.append(modal);
function download(name,data){
 const a=el("a");a.href=URL.createObjectURL(data instanceof Blob?data:new Blob([data],{type:"text/plain;charset=utf-8"}));
 a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
}
function notify(text){
 if(!text)return;
 events.unshift({text,time:new Date().toLocaleTimeString("ru")});events.length=Math.min(80,events.length);
}
for(const id of ["op-note","op-state"])new MutationObserver(()=>notify($(id).textContent)).observe($(id),{childList:true});
function setWidth(n){prefs.side=Math.min(Math.max(300,Number(n)||330),Math.max(310,innerWidth*.45));root.style.setProperty("--studio-side",prefs.side+"px");window.opChartRefresh?.()}
function theme(name){
 prefs.theme=name==="light"?"light":"dark";
 root.classList.toggle("day",prefs.theme==="light");document.body.classList.toggle("op-day",prefs.theme==="light");
 shell.later();window.opChartRefresh?.();
}
function restore(v={}){
 prefs.templates=Array.isArray(v?.templates)?v.templates.slice(0,12):[];
 setWidth(v?.side);theme(v?.theme);binding();
}
const resizer=el("div",null,"studio-resizer");resizer.title="Изменить ширину списка";$("op-watch").append(resizer);
resizer.onpointerdown=e=>resizer.setPointerCapture(e.pointerId);
resizer.onpointermove=e=>{if(resizer.hasPointerCapture(e.pointerId))setWidth(innerWidth-e.clientX)};
resizer.onpointerup=()=>shell.later();
const tabs=document.querySelector(".op-tabs");
for(const b of tabs.querySelectorAll("button:not([data-op=collapse])")){
 b.draggable=true;
 b.ondragstart=()=>dragging=b;
 b.ondragover=e=>e.preventDefault();
 b.ondrop=e=>{e.preventDefault();if(!dragging)return;tabs.insertBefore(dragging,b);prefs.order=[...tabs.querySelectorAll("button")].map(x=>x.dataset.op);shell.later()};
 b.ondragend=()=>dragging=null;
}
function checkpoint(){
 const t=shell.current();if(!t)return;
 const list=t.revisions??=[];
 let values;
 try{values=getInputOverrides()}catch{}
 if(list[0]?.text===src.value&&JSON.stringify(list[0]?.inputs)===JSON.stringify(values))return;
 list.unshift({text:src.value,at:Date.now(),inputs:values,ref:snapshot?.sha256});
 list.splice(12);shell.later();
}
const normal=obj=>JSON.stringify(Object.entries(obj||{}).map(([k,v])=>[k,v?.$int!==undefined&&Number.isSafeInteger(+v.$int)?+v.$int:v]).sort(([a],[b])=>a.localeCompare(b)));
function binding(){
 const b=$("op-bound");let label="",stale=false;
 if(resultJob&&result&&!result.preview){
 if(!cfg||bound!==resultJob){label="Связь с исходником не подтверждена";stale=true}
 else{
 const diff=[];
 if(cfg.source?.source!==src.value)diff.push("код");
 if(cfg.request.snapshot_id!==snapshot?.sha256)diff.push("данные");
 try{if(normal(cfg.inputs)!==normal(inputSchema?getInputOverrides():shell.current()?.inputs))diff.push("параметры")}catch{diff.push("параметры")}
 stale=diff.length>0;
 label=stale?"Старый расчёт · "+diff.join(", "):"Расчёт · "+resultJob.slice(0,8);
 }
 }
 b.hidden=!label;b.textContent=label;b.classList.toggle("stale",stale);b.title="Версии и конфигурация запуска";
 $("op-badge").classList.toggle("stale",stale);
 if(stale)$("op-badge").textContent="Другой расчёт";
 else if($("op-badge").textContent==="Другой расчёт")$("op-badge").textContent=snapshot?.identity?.symbol?.startsWith("DEMO:")?"Демо":"Расчёт";
}
async function track(){
 if(bound===resultJob&&cfg){binding();return}
 const id=bound=resultJob;cfg=null;binding();
 if(!id)return;
 try{
 const c=await api("/api/jobs/"+id+"/configuration");if(id!==resultJob)return;
 cfg=c;binding();
 if(c.source?.source===src.value&&shell.current()){shell.current().lastJob=id;shell.later()}
 }catch(e){notify(e.message)}
}
window.addEventListener("op-chart",track);
window.addEventListener("op-view",binding);
src.addEventListener("input",binding);
root.addEventListener("change",()=>queueMicrotask(binding));
function diff(a,b){
 const aa=a.split("\n"),bb=b.split("\n");let start=0,last=0;
 while(start<Math.min(aa.length,bb.length)&&aa[start]===bb[start])start++;
 while(last<Math.min(aa.length,bb.length)-start&&aa[aa.length-1-last]===bb[bb.length-1-last])last++;
 const out=el("pre",null,"studio-diff");
 out.append(el("span","С первой разницы на строке "+(start+1)+"\n"));
 for(const [array,sign,cls] of [[aa,"− ","old"],[bb,"+ ","new"]])
 for(const line of array.slice(start,array.length-last))out.append(el("span",sign+line+"\n",cls));
 return out;
}
async function repeat(key,start){
 if(busy)throw Error("Дождитесь текущего запуска");
 const c=await api("/api/jobs/"+key+"/configuration");
 if(!c.source)throw Error("В задании нет сохранённого текста");
 modal.close();
 await shell.addTab(c.source.source_name||"saved.pine",c.source.source);
 await inspectSavedJob(key);await copySavedJob();shell.snapshotTab();binding();
 if(start)await run();else await loadJob(key);
}
async function history(){
 const t=shell.current();shell.snapshotTab();show("Версии · "+t.name);
 main.append(row(button("Сохранить версию",()=>{checkpoint();history()}),button("Проект",project)));
 if(cfg&&resultJob===bound){
 const key=bound;
 main.append(el("h3","График · "+key),row(button("Открыть конфигурацию",()=>repeat(key,false)),button("Повторить запуск",()=>repeat(key,true))));
 if(cfg.source?.source!==undefined)main.append(cfg.source.source===src.value?el("p","Текст редактора совпадает с исходником расчёта."):diff(cfg.source.source,src.value));
 }
 const jobs=await api("/api/jobs");
 if(!modal.open||!title.textContent.startsWith("Версии"))return;
 const select=el("select");for(const j of jobs.filter(x=>x.result_sha256))select.add(new Option(j.job_id,j.job_id));
 if(select.length)main.append(row(select,button("Сравнить код с редактором",async()=>{
 const c=await api("/api/jobs/"+select.value+"/configuration");if(!c.source)throw Error("Нет исходника");
 main.prepend(diff(c.source.source,src.value));
 }),button("Повторить",()=>repeat(select.value,true))));
 main.append(el("h3","Локальные версии вкладки"));
 for(const v of t.revisions||[]){
 const item=el("details"),summary=el("summary",new Date(v.at).toLocaleString("ru")+" · "+v.text.length+" знаков");
 item.append(summary,diff(v.text,src.value),button("Открыть отдельной вкладкой",async()=>{
 modal.close();await shell.addTab(t.name,v.text);
 if(v.ref&&v.ref!==snapshot?.sha256)await shell.showSnapshot(v.ref);
 if(v.inputs&&await compile())applyInputValues(v.inputs);
 shell.snapshotTab();shell.later();
 }));main.append(item);
 }
}
function project(){
 show("Проект и рабочее пространство");shell.snapshotTab();
 const current=shell.current(),folder=input(current.folder||"","Папка текущей вкладки");
 const file=el("input");file.type="file";file.accept=".json";file.onchange=()=>safely(async()=>{
 const f=file.files[0];if(!f)return;
 if(f.size>8388608)throw Error("Размер проекта превышает 8 МиБ");
 const state=JSON.parse(await f.text());
 await api("/api/workspaces",{action:"validate",state,name:"Import"});
 if(!confirm("Заменить текущие вкладки проектом из файла?"))return;
 modal.close();await shell.restore({state});shell.persist();
 });
 main.append(row(button("Раскладки SQLite",()=>{modal.close();return shell.action("spaces")}),button("Экспорт проекта",()=>{
 const text=JSON.stringify(shell.state());if(new Blob([text]).size>8388608)throw Error("Удалите лишние версии или вкладки. Лимит проекта 8 МиБ.");
 download("openpine-project.json",text);
 }),file),el("p","Данные и задания остаются на сервере. Файл содержит исходники и ссылки на снимки."));
 main.append(row(folder,button("Переместить",()=>{current.folder=folder.value.trim().slice(0,80);project();shell.persist()}),
 button(current.favorite?"Убрать из избранного":"★ В избранное",()=>{current.favorite=!current.favorite;project();shell.persist()})));
 const groups=new Map();
 shell.state().tabs.forEach((t,i)=>{
 const key=t.folder||"Без папки";if(!groups.has(key))groups.set(key,[]);
 groups.get(key).push(button((t.favorite?"★ ":"")+t.name,()=>{modal.close();return shell.activate(i)}));
 });
 for(const [key,items] of groups)main.append(el("h3",key),row(...items));
 const name=input("","Название шаблона");
 main.append(el("h3","Шаблоны графиков"),row(name,button("Запомнить вид",()=>{
 if(!name.value.trim())throw Error("Введите название");
 prefs.templates.unshift({name:name.value.trim(),options:{...opChartOptions},desk:window.opDesk?.state()});prefs.templates.splice(12);project();shell.later();
 })));
 prefs.templates.forEach((t,i)=>main.append(row(button(t.name,async()=>{
 for(const key of ["type","scale"]){const select=$("op-"+key);select.value=t.options[key];select.dispatchEvent(new Event("change"))}
 if(t.options.grid!==opChartOptions.grid)await shell.action("grid");
 if(t.desk)await window.opDesk?.restore(t.desk);modal.close();shell.later();
 }),button("Удалить",()=>{prefs.templates.splice(i,1);project();shell.later()}))));
}
async function monitor(){
 const data=await api("/api/studio/monitor");
 const count=data.active.filter(x=>x.status==="running").length;
 $("op-health").textContent="Задания "+count+"/"+data.workers+" · "+Math.round(data.rss/1048576)+" МиБ";
 return data;
}
async function status(){
 show("Процессы и уведомления");const d=await monitor();
 if(!modal.open||title.textContent!=="Процессы и уведомления")return;
 main.append(el("p","Память сервера "+Math.round(d.rss/1048576)+" МиБ · бюджет воркеров "+d.budget_mb+" МиБ"),button("Обновить",status));
 for(const j of d.active)main.append(el("p",j.status+" · "+j.job_id));
 for(const e of events)main.append(el("p",e.time+"   "+e.text));
}
const commands=[
 ["Справочник Pine · F1",()=>window.opReference.open()],["Дерево объектов",()=>shell.action("objects")],
 ["Проект · папки, шаблоны, импорт и экспорт",project],["Сохранить версию",()=>{checkpoint();return history()}],
 ["Сравнить версии и запуски",history],["Монитор и уведомления",status],
 ["Переключить тему",()=>theme(prefs.theme==="dark"?"light":"dark")],
 ["Полный экран",()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen()],
 ["Определение · F12",()=>opIDE.definition()],["Подсказки · Ctrl+Space",()=>opIDE.complete()],
 ...[["desk","Графики и рисование"],["inspector","Инспектор свечей"],["lab","Сверка с CSV"],["debug","Отладчик"],["replay","Исполнение Replay"],["library","Библиотека"],["params","Параметры"],["market","Маркет-данные"],["jobs","Задания"],["run","Запустить · Ctrl+Enter"],["save","Сохранить пространство"],["settings","Настройки"],["indicators","Индикаторы и стратегии"],["symbols","Инструменты"],["classic","Классический вид"],["data","История и источники"],["launch","Настройки запуска"],["live","Реальное время"],["experiments","Эксперименты"],["compare","Сравнение и трассировка"],["store","Хранилище"],["corpus","Корпус примеров"]].map(([key,label])=>[label,()=>shell.action(key)])
];
function palette(){
 show("Команды");const q=input("","Найти действие…"),list=el("div",null,"studio-list");
 const render=()=>list.replaceChildren(...commands.filter(([s])=>s.toLowerCase().includes(q.value.toLowerCase())).map(([s,fn])=>button(s,()=>{modal.close();return fn()})));
 q.oninput=render;q.onkeydown=e=>{if(e.key==="Enter")list.querySelector("button")?.click()};render();main.append(q,list);q.focus();
}
function open(id){return ({history,monitor:status,commands:palette,project})[id]()}
root.addEventListener("contextmenu",e=>{if(e.target.closest(".op-tabs")){e.preventDefault();palette()}});
document.addEventListener("keydown",e=>{if(!root.hidden&&e.ctrlKey&&e.key.toLowerCase()==="k"&&!document.querySelector("dialog[open]")){e.preventDefault();palette()}});
window.opStudio={theme,open,checkpoint,state:()=>prefs,restore(v){restore(v);for(const key of prefs.order=Array.isArray(v?.order)?v.order:[]){
 const b=[...tabs.querySelectorAll("button")].find(x=>x.dataset.op===key);if(b)tabs.append(b);
 }},binding,ui:{el,button,row,input,show,main,modal,download,safely}};
window.addEventListener("op-ready",()=>{if(resultJob)track()});
$("op-desk")?.addEventListener("close",()=>shell.later());
$("op-desk")?.addEventListener("pointerup",()=>shell.later());
function poll(){if(!root.hidden&&token&&!document.hidden)monitor().catch(e=>notify(e.message))}
setInterval(poll,15000);setTimeout(poll,2200);track();
})();
