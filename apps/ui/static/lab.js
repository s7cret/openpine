/* Compare an external table only on an explicit chart window, by UTC timestamp. */
(()=>{
"use strict";
const prices=["open","high","low","close","volume"];
const names={open:"Открытие",high:"Максимум",low:"Минимум",close:"Закрытие",volume:"Объём",data:"OHLCV",series:"Значение Pine",missing_reference:"Нет в CSV",extra_reference:"Только в CSV"};
let report=null,serial=0;
function mark(canvas,ctx,g){
 if(!report||resultJob!==report.job||canvas.id!=="price-chart")return;
 ctx.save();ctx.fillStyle="#ff975247";
 for(let i=g.start;i<g.end;i++){
 if(report.times.has(g.bars[i].time)){
 const width=Math.max(2,(g.right-g.left)/(g.end-g.start));
 ctx.fillRect(g.x(i)-width/2,g.top,width,g.bottom-g.top);
 }
 }
 ctx.restore();
}
function duration(tf){
 if(/^\d+$/.test(tf))return +tf*60000;
 const m=/^(\d*)([SDW])$/.exec(tf);
 return m?Number(m[1]||1)*({S:1000,D:86400000,W:604800000})[m[2]]:null;
}
function header(line,sep){
 const names=[];let text="",q=false;
 for(let i=0;i<line.length;i++){
 const c=line[i];
 if(c==='"'){if(q&&line[i+1]==='"'){text+='"';i++}else q=!q}
 else if(c===sep&&!q){names.push(text);text=""}else text+=c;
 }
 if(q)throw Error("Некорректный заголовок CSV");
 return [...names,text];
}
async function open(mode,pane=null){
 if(!chartData||!result)throw Error("Сначала откройте снимок или расчёт");
 const {show,button,row,el,input,modal,download,safely}=opStudio.ui;
 const job=resultJob,ticket=++serial,base=chartData.start||0,start=base+view[0],limit=view[1]-view[0];
 const id=chartData.sha256||snapshot.sha256;
 const panel=pane||show(mode==="lab"?"Лаборатория сверки":"Инспектор рыночных данных");
 const current=()=>job===resultJob&&(pane?pane.isConnected:ticket===serial&&modal.open)&&panel.contains(body);
 const body=el("div"),bars=chartData.data.bars.slice(...view);
 if(!bars.length)throw Error("Нет свечей в текущем окне");
 panel.append(el("p",chartData.data.symbol+" · "+chartData.data.timeframe+" · "+limit+" баров · "+new Date(bars[0].time).toISOString()+" — "+new Date(bars.at(-1).time).toISOString()),body);
 const field=(title,control)=>{const label=el("label",title,"lab-field");label.append(control);return label};
 function select(items,initial){
 const s=el("select");for(const [v,label] of items)s.add(new Option(label,v));
 if(initial!==undefined)s.value=initial;return s;
 }
 function table(head,rows,fn){
 const scroll=el("div",null,"lab-scroll"),tbl=el("table"),tr=el("tr");
 for(const h of head)tr.append(el("th",h));tbl.append(tr);scroll.append(tbl);
 for(const r of rows){
 const line=el("tr");for(const v of r.values)line.append(el("td",v??"na"));
 if(r.bad)line.classList.add("bad");
 if(fn&&r.index!=null){line.dataset.bar=r.index;line.tabIndex=0;line.onclick=()=>fn(r.index);line.onkeydown=e=>{if(e.key==="Enter")fn(r.index)}}
 tbl.append(line);
 }
 return scroll;
 }
 const go=i=>{if(!pane)modal.close();if(job===resultJob)window.opJump(i)};
 if(mode==="inspector"){
 const cfg=job?await api("/api/jobs/"+job+"/configuration"):null;
 const ids=[id,...(cfg?.request.contexts||[]).map(x=>x.snapshot_id)];
 const snapshots=(await api("/api/launches/snapshots?offset=0&limit=50")).items;
 if(!current())return;
 const contexts=select(ids.map((x,i)=>[x,(i?"request.security · ":"Основной · ")+(cfg?.datasets[i]?.symbol||chartData.data.symbol)+" · "+x.slice(0,8)]));
 const other=select([["","Без сравнения"],...snapshots.map(x=>[x.snapshot_id,x.identity.symbol+" · "+x.identity.timeframe+" · "+x.snapshot_id.slice(0,8)])]);
 const offset=input(start,"Начало");offset.type="number";offset.min=0;
 const zone=input("UTC","Часовой пояс IANA"),box=el("div");
 let loadId=0;
 async function render(){
 const seq=++loadId,ref=contexts.value,at=Number(offset.value);
 if(!Number.isSafeInteger(at)||at<0)throw Error("Укажите индекс бара с нуля");
 const manifest=await api("/api/datasets/"+ref),d=manifest.identity;
 const env=manifest.provenance?.environment||{},instrument=env.instrument||{};
 const page=async(key,pos,n)=>(await api("/api/datasets/"+key+"/chart?start="+pos+"&limit="+n)).bars;
 const data=await page(ref,at,limit);
 if(!data.length)throw Error("Окно за пределами снимка");
 const compare=other.value,byTime=new Map();
 if(compare){
 const cmp=await api("/api/datasets/"+compare);
 let left=0,right=cmp.identity.count;
 while(left<right){
 const mid=Math.floor((left+right)/2);
 const [b]=await page(compare,mid,1);
 if(b.time<data[0].time)left=mid+1;else right=mid;
 }
 if(left<cmp.identity.count)for(const b of await page(compare,left,2000))byTime.set(b.time,b);
 }
 if(!current()||seq!==loadId)return;
 const time=new Intl.DateTimeFormat("ru",{timeZone:zone.value,dateStyle:"short",timeStyle:"medium"});
 const ms=duration(d.timeframe),seen=new Set();let gaps=0,duplicates=0,mismatches=0;
 const records=data.map((b,i)=>{
 const duplicate=seen.has(b.time);seen.add(b.time);
 const gap=i&&ms&&b.time-data[i-1].time>ms;
 if(duplicate)duplicates++;if(gap)gaps++;
 const alt=byTime.get(b.time);
 const diff=!compare?"":!alt?"Нет бара":prices.filter(k=>alt[k]!==b[k]).map(k=>k+"="+(alt[k]??"na")).join(", ");
 if(diff)mismatches++;
 const end=b.time_close??b.close_time;
 return {index:ref===id?at+i:null,bad:duplicate||gap||diff,
 values:[at+i,time.format(b.time),b.time,end?time.format(end):ms?"≈ "+time.format(b.time+ms):"—",...prices.map(k=>b[k]),duplicate?"Дубль":gap?"Интервал":"",diff]};
 });
 box.replaceChildren(el("p",d.symbol+" · "+d.timeframe+" · шаг "+(instrument.mintick??"нет метаданных")+" · сессия "+(instrument.session??"не задана")+" · TZ "+(instrument.timezone??"не задана")),
 el("p","Дубли "+duplicates+" · увеличенные интервалы "+gaps+" · отличия "+mismatches+" · ≈ расчётное закрытие по таймфрейму, без поправки на сессию"),
 row(button("CSV",()=>download("ohlcv.csv",["time,"+prices.join(","),...data.map(b=>[b.time,...prices.map(k=>b[k])].join(","))].join("\r\n"))),
 button("JSON",()=>download("ohlcv.json",JSON.stringify({ref,manifest,bars:data})))),
 table(["№","Открытие","UTC мс","Закрытие","O","H","L","C","V","Интервал","Второй снимок"],records,go));
 if(compare){
 const extra=[...byTime.keys()].filter(t=>t<=data.at(-1).time&&!seen.has(t));
 box.prepend(el("p","Дополнительные бары второго снимка в загруженном окне (до 2 000) · "+extra.length));
 }
 const info=el("details");info.append(el("summary","Происхождение, точность и контексты"),el("pre",JSON.stringify({identity:d,provenance:manifest.provenance,metadata:manifest.metadata,graph:cfg?.context_graph},null,2)));
 box.append(info);
 }
 contexts.onchange=()=>{offset.value=contexts.value===id?start:0;safely(render)};
 body.append(row(field("Источник",contexts),field("Второй снимок",other),field("С бара",offset),field("Время",zone),button("Показать",render)),box);
 return render();
 }
 if(!job){body.append(el("p","Рассчитайте скрипт, чтобы получить эталонные столбцы."));return}
 const file=el("input");file.type="file";file.accept=".csv,.txt";file.id=pane?"op-csv":"lab-file";
 const sep=select([[",","Запятая"],[";","Точка с запятой"],["\t","Табуляция"]]);
 const absolute=input("0.00000001","Абсолютный"),relative=input("0.00000001","Относительный"),mapping=el("div",null,"studio-list");
 const target=el("section");let raw="",clock,fields=[];
 const series=[...prices,...result.result.outputs.map((o,i)=>"#"+(i+1)+" "+(o.title||o.output_id))];
 function configure(){
 mapping.replaceChildren();fields=[];
 const keys=header(raw.replace(/^\uFEFF/,"").split(/\r?\n/)[0],sep.value);
 if(keys.length>256||new Set(keys).size!==keys.length)throw Error("Проверьте разделитель и заголовки");
 const opts=keys.map(k=>[k,k]);
 clock=select(opts,keys.find(k=>/^(time|datetime|timestamp|date|время)$/i.test(k))||keys[0]);
 mapping.append(field("Время UTC",clock));
 for(const name of series){
 const k=keys.find(k=>[name.toLowerCase(),name.replace(/^#\d+ /,"").toLowerCase()].includes(k.toLowerCase()));
 const s=select([["","Пропустить"],...opts],k||"");
 fields.push([name,s]);mapping.append(field(names[name]||name,s));
 }
 }
 file.onchange=()=>safely(async()=>{
 const f=file.files[0];if(!f)return;
 if(f.size>8388608)throw Error("Выберите CSV до 8 МиБ");
 raw=await f.text();const first=raw.split("\n")[0];sep.value=first.includes(";")?";":first.includes("\t")?"\t":",";configure();
 });
 sep.onchange=()=>safely(configure);
 const payload=()=>({job,start,limit,csv:raw,separator:sep.value,absolute:absolute.value,relative:relative.value,time:clock?.value,
 mapping:Object.fromEntries(fields.filter(([,s])=>s.value).map(([k,s])=>[k,s.value]))});
 async function compare(){
 if(!current())throw Error("Обновите окно сверки");
 if(!raw)throw Error("Укажите файл наблюдений");
 const value=await api("/api/studio/compare",payload());if(!current())return;
 report={...value,times:new Set(value.differences.map(d=>d.time))};window.opChartRefresh();
 target.replaceChildren(el("h3",value.status==="equal"?"Выбранные ряды совпали":"Обнаружены расхождения"),
 el("p","Общие бары "+value.matched_times+" / "+value.bars+" · "+Object.entries(value.counts).map(([k,v])=>names[k]+" "+v).join(" · ")),
 el("p",value.checked_prices.length===5?"Проверены столбцы OHLCV":"Входные OHLCV проверены частично или не сопоставлены"),
 button("Скачать отчёт",()=>download("comparison.json",JSON.stringify(value,null,2))));
 if(value.first?.bar!=null)target.append(button("Первое отличие",()=>go(value.first.bar)));
 target.append(table(["Бар","UTC","Тип","Ряд","OpenPine","CSV"],value.differences.map(d=>({index:d.bar,bad:true,values:[d.bar,new Date(d.time).toISOString(),names[d.kind],d.field,d.actual,d.expected]})),go));
 if(pane){$("op-differences").replaceChildren(target);opShell.dock("differences")}
 }
 async function zip(){
 const r=await fetch("/api/studio/export",{method:"POST",headers:{"X-OpenPine-Token":token,"Content-Type":"application/json"},body:JSON.stringify(payload())});
 if(!r.ok)throw Error((await r.json()).diagnostics?.[0]?.message||"Ошибка экспорта");
 download("experiment-"+job.slice(0,8)+".zip",await r.blob());
 }
 body.append(el("p","Эталон CSV · UTC в секундах, миллисекундах или ISO с часовым поясом. Проверяется видимое окно. Пустое поле и na обозначают пропуск."),
 row(file,sep,field("Абс. допуск",absolute),field("Отн. допуск",relative)),mapping,
 row(button("Сравнить",compare),button("Экспорт эксперимента ZIP",zip),button("Очистить подсветку",()=>{report=null;window.opChartRefresh()})),
 el("p","Подсветка и таблица показывают первые 500 отличий. Визуальное совпадение проверяется отдельно."),target);
}
window.opLab={open,mark};
})();
