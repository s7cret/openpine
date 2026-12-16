/* Studio shell. Keep a single source, snapshot and execution pipeline across all views. */
(()=>{
"use strict";
const shell=opShell,root=$("op-shell"),side=$("op-inspect"),dock=$("op-differences");
const {el,button,row,input,show,main,modal,safely}=opStudio.ui;
const sections={markets:"Инструменты",inputs:"Индикаторы",options:"Запуск",reference:"Эталон",objects:"Объекты"};
const modes={chart:["markets",null],code:["inputs","editor"],tester:["options","strategy"],audit:["reference","differences"]};
let overrides={};
let mode="chart",section="markets",layouts={},favorites=[],font=14,dense=false,serial=0;
const parked=new Map(),source=$("source");
const press=(node,on)=>node.setAttribute("aria-pressed",String(on));
const runAction=id=>shell.guard(()=>shell.action(id));
const command=(text,id)=>button(text,()=>{modal.close();return runAction(id)});
function attach(node,parent){
 if(!parked.has(node)){
 const marker=document.createComment("sidebar");node.before(marker);parked.set(node,marker);
 }
 parent.append(node);
}
function detach(){
 ++serial;
 for(const [node,marker] of parked)marker.replaceWith(node);
 parked.clear();
}
function repaint(){
 requestAnimationFrame(()=>{opIDE.refresh();window.opChartRefresh?.();window.opStrategyRefresh?.()});
}
function style(){
 root.classList.toggle("dense",dense);root.style.setProperty("--editor-size",font+"px");repaint();
}
function markMode(){
 for(const b of $("op-modes").children)press(b,b.dataset.op==="mode-"+mode);
}
function setMode(next){
 if(mode!==next){
 layouts[mode]={size:parseInt(root.style.getPropertyValue("--dock")),section,closed:root.classList.contains("no-side"),
 panel:document.querySelector('.op-tabs [aria-pressed="true"]')?.dataset.op,folded:root.classList.contains("folded")};
 }
 mode=next;markMode();
 const [group,panel]=modes[mode],layout=layouts[mode]||{};
 shell.split(layout.size||innerHeight*.35);
 shell.dock(["editor","values","journal","saved","strategy","differences"].includes(layout.panel)?layout.panel:panel||"editor");
 root.classList.toggle("folded",layout.folded??!panel);
 root.classList.toggle("no-side",innerWidth<900||!!layout.closed);
 render(Object.hasOwn(sections,layout.section)?layout.section:group,true);
 repaint();
}
function resetComparison(){
 dock.replaceChildren(row(command("Открыть эталон CSV","reference"),command("Сравнить запуски","compare")),
 el("p","Сравните видимое окно расчёта с CSV. Здесь появятся отличия и переходы по барам."));
}
function strategyFields(){
 const text=source.value,match=/^strategy[ \t]*\(([^()\n]*)\)/m.exec(text);
 if(!match)return;
 const suffix=match[1].replace(/^(?:"[^"]*"|'[^']*')/,"");
 if(/["'\\\/]/.test(suffix)||!/^(\s*,\s*\w+\s*=\s*[\w.]+\s*)*$/.test(suffix))return;
 const form=el("details"),fields=[];
 form.append(el("summary","Свойства стратегии"));
 for(const [key,label] of [["initial_capital","Начальный капитал"],["commission_value","Комиссия по типу стратегии"],["slippage","Проскальзывание, тики"],["pyramiding","Пирамидинг"]]){
 const pattern=new RegExp("(,\\s*"+key+"\\s*=\\s*)([\\w.]+)");
 const value=pattern.exec(suffix)?.[2];
 if(value&&!/^\d+(\.\d+)?$/.test(value))continue;
 const control=input(value||"","По умолчанию");control.type="number";control.step=["slippage","pyramiding"].includes(key)?"1":"any";control.min="0";
 const title=el("label",label);title.append(control);form.append(title);fields.push({key,control,pattern,value});
 }
 form.append(button("Применить в коде Pine",()=>{
 if(source.value!==text||busy)throw Error("Откройте настройки заново после изменения кода или расчёта");
 let updated=suffix;
 for(const {key,control,pattern,value} of fields){
 if(!control.checkValidity()||(!control.value&&value)||control.value&&!/^\d+(\.\d+)?$/.test(control.value))throw Error("Проверьте значения стратегии");
 if(control.value)updated=value?updated.replace(pattern,(_,prefix)=>prefix+control.value):updated+", "+key+"="+control.value;
 }
 const cm=opIDE.editor(),end=match.index+match[0].length-1;
 cm.replaceRange(updated,cm.posFromIndex(end-suffix.length),cm.posFromIndex(end));shell.dock("editor");render("options");
 }));
 side.append(form);
}
function appearance(series,i){
 if(root.hidden||!result?.program_sha256||result.program_sha256!==overrides.program)return {};
 const style=overrides.items?.[i],out={};
 if(!style)return out;
 if([1,2,3,4].includes(style.width))out.linewidth=style.width;
 if(/^#[a-f0-9]{6}$/i.test(style.color)){
 const tint=c=>c?style.color+c.slice(7):c;
 out.color=style.color;
 if(series.colors)out.colors=series.colors.map(tint);
 if(Object.hasOwn(series,"last_color"))out.last_color=tint(series.last_color);
 }
 return out;
}
function appearancePanel(){
 const panel=el("details");
 panel.append(el("summary","Стиль линий"));
 for(const b of $("legend").querySelectorAll("[data-output-index]")){
 const i=+b.dataset.outputIndex,series=result.result.outputs[i],style=appearance(series,i);
 const color=input((style.color||series.colors?.find(Boolean)||colors[i%colors.length]).slice(0,7),"Цвет");
 color.type="color";
 const width=el("select");width.setAttribute("aria-label","Толщина");
 width.add(new Option("Из кода",""));
 for(let w=1;w<=4;w++)width.add(new Option(w+" px",w));
 width.value=style.linewidth||"";
 function update(field,value){
 if(overrides.program!==result.program_sha256)overrides={program:result.program_sha256,items:{}};
 (overrides.items[i]??={})[field]=value;
 draw();shell.later();
 }
 color.onchange=()=>update("color",color.value);width.onchange=()=>update("width",Number(width.value));
 const toggle=button(b.textContent,()=>b.click());
 press(toggle,visible[i]);
 toggle.dataset.layer=i;
 panel.append(row(toggle,color,width));
 }
 panel.append(button("Сбросить стиль",()=>{overrides={};draw();panel.replaceWith(appearancePanel());shell.later()}),command("Шкала и сетка","settings-scale"));
 return panel;
}
function render(key,autocheck=false){
 detach();section=key;
 const request=serial;
 $("op-side-title").textContent=sections[key];
 for(const b of $("op-sections").children)press(b,b.dataset.op===key);
 $("op-instruments").hidden=key!=="markets";side.hidden=key==="markets";side.replaceChildren();
 if(key==="markets")return;
 if(key==="objects")return window.opLayers?.tree(side);
 if(key==="inputs"){
 side.append(el("h3",sourceName),command("ƒx Индикаторы и стратегии","indicators"));
 const hint=el("p","Параметры доступны после компиляции.");
 function sync(){
 hint.textContent=inputPanel.hidden?"Параметры input не найдены. Проверьте код или обновите параметры.":"";
 }
 if(compiled)sync();
 side.append(hint,button("Обновить параметры",async()=>{
 if(!busy&&await compile()&&serial===request)sync();
 }));
 attach(inputPanel,side);
 if(resultJob&&result?.program_sha256)side.append(appearancePanel());
 side.append(command("Применить и запустить","run"));
 if(autocheck&&!compiled&&!busy&&mode==="code"&&!$("op-run").disabled)shell.guard(async()=>{if(await compile()&&serial===request)sync()});
 }else if(key==="options"){
 const d=snapshot?.identity;
 side.append(el("h3",d?d.symbol+" · "+intervalLabel(d.timeframe):"Нет снимка"));
 if(d)side.append(el("p",[d.first_ms,d.last_ms].map(v=>new Date(v).toLocaleDateString("ru",{timeZone:"UTC"})).join(" — ")+" · "+d.count+" баров"));
 strategyFields();
 for(const node of [$("launch-window-enabled").parentElement,$("launch-window"),$("launch-allow-gaps").parentElement])attach(node,side);
 side.append(command("Контексты, исполнение и прогрев ↗","launch"),command("Эксперименты и оптимизация","experiments"),command("История заданий","jobs"));
 }else{
 side.append(button("Обновить диапазон",()=>render(key)));
 shell.guard(()=>opLab.open("lab",side));
 }
}
function select(key){
 root.classList.remove("no-side");render(key,true);repaint();
}
function columns(title,groups,initial){
 show(title);
 const frame=el("div",null,"wb-frame"),nav=el("nav"),content=el("div",null,"wb-body");
 function switchTo(group){
 for(const b of nav.children)press(b,b.textContent===group);
 content.replaceChildren();groups[group](content);
 }
 for(const group of Object.keys(groups))nav.append(button(group,()=>switchTo(group)));
 frame.append(nav,content);main.append(frame);switchTo(initial);
}
function choices(title,items,value,apply){
 const group=row(el("span",title));
 for(const [key,label] of items){
 const b=button(label,()=>{
 apply(key);for(const n of group.querySelectorAll("button"))press(n,n===b);shell.later();
 });press(b,key===value);group.append(b);
 }
 return group;
}
function settings(group="Внешний вид"){
 const links=items=>box=>{for(const [title,id] of items)box.append(command(title,id))};
 columns("Настройки OpenPine",{
 "Внешний вид":box=>box.append(choices("Тема",[["dark","Тёмная"],["light","Светлая"]],opStudio.state().theme,opStudio.theme),
 choices("Интерфейс",[[false,"Обычный"],[true,"Компактный"]],dense,v=>{dense=v;style()}),
 choices("Шрифт редактора",[12,14,16,18].map(n=>[n,n+" px"]),font,v=>{font=v;style()})),
 "Панель графика":box=>{
 const scale=$("op-scale");
 box.append(choices("Шкала",[...scale.options].map(o=>[o.value,o.text]),scale.value,v=>{scale.value=v;scale.dispatchEvent(new Event("change"))}),
 choices("Сетка",[[true,"Вкл"],[false,"Выкл"]],opChartOptions.grid,v=>{if(v!==opChartOptions.grid)runAction("grid")}),
 row(command("Весь диапазон","fit"),command("Последняя свеча","last"),command("Раскладка","desk")),
 row(command("Обзор","play"),command("Шаг","step"),command("Стоп","stop")),el("p","Интервалы и виды графика закрепляются звёздочкой в меню на верхней панели."));
 },
 "Рынки и данные":links([["Каталог инструментов","symbols"],["Маркет-данные и скринер","market"],["Источники и импорт","data"],["Реальное время","live"],["Инспектор свечей","inspector"]]),
 "Индикаторы":links([["Объекты и слои","objects"],["Библиотека","indicators"],["Параметры скрипта","inputs"],["Сохранённые скрипты","saved"]]),
 "Тестер":links([["Параметры запуска","options"],["Контексты и прогрев","launch"],["Эксперименты","experiments"],["Сверка с CSV","lab"],["Сравнение и трассировка","compare"]]),
 "Рабочее место":links([["Рабочие пространства","spaces"],["Сохранить пространство","save"],["Файлы и примеры Pine","library"],["Команды · Ctrl + K","commands"],["Классический вид","classic"]]),
 "Система":links([["Задания","jobs"],["Процессы и уведомления","monitor"],["Хранилище","store"],["Корпус примеров","corpus"]])
 },group);
}
const templates=[
 ["ema","Две EMA","Тренд","indicator(\"Две EMA\", overlay=true)\nfast = input.int(12, \"Быстрая\")\nslow = input.int(26, \"Медленная\")\nplot(ta.ema(close, fast), \"EMA 12\", color=color.teal)\nplot(ta.ema(close, slow), \"EMA 26\", color=color.orange)"],
 ["sma","Простая средняя · SMA","Тренд",'indicator("SMA", overlay=true)\nlength = input.int(20, "Период")\nplot(ta.sma(close, length), "SMA")'],
 ["rsi","Индекс относительной силы · RSI","Осцилляторы",'indicator("RSI")\nlength = input.int(14, "Период")\nplot(ta.rsi(close, length), "RSI")'],
 ["atr","Средний истинный диапазон · ATR","Волатильность",'indicator("ATR")\nlength = input.int(14, "Период")\nplot(ta.atr(length), "ATR")'],
 ["volume","Объём торгов","Объём",'indicator("Объём")\nplot(volume, "Volume", style=plot.style_columns)'],
 ["bb","Полосы Боллинджера · BB","Волатильность",'indicator("BB", overlay=true)\n[basis, upper, lower] = ta.bb(close, 20, 2)\nplot(basis, "Basis")\nplot(upper, "Upper")\nplot(lower, "Lower")'],
 ["macd","Схождение и расхождение средних · MACD","Осцилляторы",'indicator("MACD")\n[m, s, h] = ta.macd(close, 12, 26, 9)\nplot(m, "MACD")\nplot(s, "Signal", color=color.orange)\nplot(h, "Histogram", style=plot.style_columns)'],
 ["ema-protection","EMA с защитой","Тренд",'strategy("EMA с защитой", overlay=true, initial_capital=1000000)\nfast = ta.ema(close, 12)\nslow = ta.ema(close, 26)\nif ta.crossover(fast, slow)\n    strategy.entry("L", strategy.long)\n    strategy.exit("X", "L", stop=math.round(close * 0.98), limit=math.round(close * 1.04))\nplot(fast, "EMA 12")\nplot(slow, "EMA 26", color=color.orange)'],
 ["breakout","Пробой диапазона","Тренд",'strategy("Пробой диапазона", overlay=true, initial_capital=1000000)\nupper = ta.highest(high, 20)\nlower = ta.lowest(low, 20)\nif close > upper[1]\n    strategy.entry("L", strategy.long)\nif close < lower[1]\n    strategy.close("L")\nplot(upper, "Верхняя граница")\nplot(lower, "Нижняя граница")'],
 ["strategy","Стратегия с TP и SL","Тренд",shell.strategySource]
].map(([id,name,group,code])=>({id,name,group,kind:code.startsWith("strategy(")||id==="strategy"?"strategy":"indicator",code:code.startsWith("//")?code:"//@version=6\n"+code}));
function library(){
 let kind="all",saved=[],refresh;
 const q=input("","Поиск по названию или функции"),groups={};
 for(const group of ["Все","★ Избранное","Мои скрипты",...new Set(templates.map(t=>t.group))])groups[group]=box=>{
 const list=el("div",null,"wb-items");
 refresh=()=>{
 const items=[...saved,...templates].filter(t=>(group==="Все"||group===t.group||group==="★ Избранное"&&favorites.includes(t.id))
 &&(kind==="all"||t.kind===kind)&&[t.name,t.code].join(" ").toLowerCase().includes(q.value.toLowerCase().trim()));
 list.replaceChildren(...items.map(t=>{
 const active=favorites.includes(t.id);
 const star=button(active?"★":"☆",()=>{favorites=active?favorites.filter(x=>x!==t.id):[...favorites,t.id];refresh();shell.later()});
 star.setAttribute("aria-label","Избранное · "+t.name);press(star,active);
 const add=button(t.name,async()=>{
 if(busy)throw Error("Дождитесь завершения операции");
 if(t.code){
 const pinned=snapshot?.provenance?.environment?.instrument?.mintick;
 const code=pinned&&t.id==="ema-protection"?t.code.replaceAll("math.round(","math.round_to_mintick("):t.code;
 await shell.addTab(t.id+".pine",code);
 }else await opScripts.open(t.id);
 modal.close();
 if(["indicator","strategy"].includes(t.kind))await runAction("run");
 });
 add.title="Открыть в редакторе и запустить";
 return row(star,add,el("small",t.kind==="strategy"?"Стратегия":t.group));
 }));
 if(!items.length)list.append(el("p","Нет подходящих скриптов"));
 };
 box.append(choices("",[["all","Все"],["indicator","Индикаторы"],["strategy","Стратегии"]],kind,v=>{kind=v;refresh()}),list);
 refresh();
 };
 columns("Индикаторы и стратегии",groups,"Все");
 main.prepend(q);q.oninput=()=>refresh();q.focus();
 safely(async()=>{saved=(await opScripts.list()).map(t=>({...t,group:"Мои скрипты"}));refresh()});
}
function action(key){
 if(key.startsWith("mode-"))setMode(key.slice(5));
 else if(Object.hasOwn(sections,key))select(key);
 else if(key==="symbols")return opInstruments.open();
 else if(key==="favorite")return opInstruments.favorite();
 else if(key==="library"||key==="indicators")library();
 else if(key==="chart"||key==="settings-scale")settings("Панель графика");
 else if(key==="settings")settings();
 else return runAction(key);
 shell.later();
}
window.opUI={appearance,action,documentChanged(){if(!root.hidden&&["inputs","options"].includes(section)&&!$("op-modal").open)render(section)},detach,reattach(){if(!root.hidden&&!root.classList.contains("no-side")&&!parked.size&&["inputs","options"].includes(section))render(section)},
 handles:key=>Object.hasOwn(sections,key)||["symbols","indicators","settings","settings-scale"].includes(key)||key.startsWith("mode-")&&Object.hasOwn(modes,key.slice(5)),
 docked(id){if(id==="editor")requestAnimationFrame(()=>opIDE.refresh());if(id==="saved")window.opScripts?.refresh?.()},
 state:()=>({mode,section,layouts,font,dense,favorites,overrides}),
 restore(v={}){
 overrides=v.overrides?.items&&typeof v.overrides.items==="object"?v.overrides:{};
 mode=Object.hasOwn(modes,v.mode)?v.mode:"chart";layouts=v.layouts||{};dense=!!v.dense;
 font=[12,14,16,18].includes(v.font)?v.font:14;favorites=Array.isArray(v.favorites)?v.favorites:[];
 style();markMode();render(Object.hasOwn(sections,v.section)?v.section:"markets");
 }};
let lastJob;
window.addEventListener("op-chart",()=>{
 if(lastJob!==resultJob){resetComparison();lastJob=resultJob}
 if(!root.hidden&&!$("op-modal").open&&["reference","options","inputs"].includes(section))render(section);
});
root.addEventListener("click",e=>{if(e.target.closest('[data-op="side"]')&&!root.classList.contains("no-side"))opUI.reattach()});
window.addEventListener("op-view",()=>{
 for(const b of side.querySelectorAll("[data-layer]"))press(b,visible[+b.dataset.layer]);
});
markMode();resetComparison();render(section);
})();
