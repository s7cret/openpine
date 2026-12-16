"use strict";

(() => {
  const panel=document.getElementById("op-instruments");
  const intervals=document.getElementById("op-intervals");
  const path="/api/studio/instruments";
  const statuses=[["","Все"],["star","★ Избранное"],["cache","В кэше"],["gaps","Есть пробелы"],["empty","Без свечей"]];
  const classes=["","Криптовалюты","Акции","Валюта","Индексы","Облигации","Фьючерсы","Опционы"];
  const frames=["1","3","5","15","30","60","120","240","360","480","720","D","W","M"];
  const label=tf=>({D:"1Д",W:"1Н",M:"1Мес"}[tf] || (+tf%60?tf+"м":(+tf/60)+"ч"));
  const span=ms=>new Date(ms).toISOString().slice(0,16).replace("T"," ");
  const money=new Intl.NumberFormat("ru",{maximumSignificantDigits:9});
  const defaults={q:"",venue:"",market:"",status:"",kind:"",days:30,tf:"60",pins:["5","15","60","D"]};
  let filters={...defaults},page=null,stars=new Set(),offset=0,hot=0,symbol="";
  let revision=0,delay=0,controller=null,refreshing=false,selection=null;
  const make=(tag,text,cls)=>{
    const node=document.createElement(tag);
    if(text!=null)node.textContent=text;
    if(cls)node.className=cls;
    return node;
  };
  function button(text,title,fn,cls){
    const b=make("button",text,cls);
    b.type="button";b.title=title;b.setAttribute("aria-label",title);
    b.addEventListener("click",event=>{event.stopPropagation();guard(fn);});
    return b;
  }
  function dialog(id,title){
    const node=make("dialog",null,"ins-dialog");
    node.id=id;
    node.setAttribute("aria-label",title);
    const top=make("div",null,"ins-line");
    top.append(make("strong",title),button("×","Закрыть",()=>node.close(),"ins-close"));
    node.append(top);
    document.getElementById("op-shell").append(node);
    return node;
  }
  const catalog=dialog("op-catalog","Поиск инструмента");
  const frameDialog=dialog("op-tf-picker","Интервал графика");
  const loadDialog=dialog("op-candles","Свечи биржи");
  const download=make("div");
  loadDialog.append(download);
  const notices=[];
  function notice(text,error=false){
    for(const node of notices){
      node.textContent=text;node.hidden=!text;
      node.classList.toggle("ins-error",error);
    }
    if(error)opShell.msg(text,true);
  }
  function message(){
    const node=make("div",null,"ins-notice");
    node.setAttribute("role","status");node.hidden=true;notices.push(node);
    return node;
  }
  async function guard(fn){
    try{await fn();}catch(e){if(e.name!=="AbortError")notice(e.message,true);}
  }
  function options(select,choices,current){
    select.replaceChildren(...choices.map(([value,name])=>new Option(name,value)));
    select.value=current;
  }
  function picker(name,field){
    const node=make("select");
    node.setAttribute("aria-label",name);
    node.onchange=()=>change({[field]:field==="days"?Number(node.value):node.value});
    return node;
  }
  function queryInput(placeholder){
    const node=make("input");
    node.type="search";node.maxLength=128;node.placeholder=placeholder;
    node.setAttribute("aria-label",placeholder);
    return node;
  }
  function chips(parent,choices,field){
    parent.replaceChildren(...choices.map(([value,name])=>{
      const b=button(name,name,()=>change({[field]:value}));
      b.setAttribute("aria-pressed",String((filters[field]||"")===value));
      return b;
    }));
  }
  function layout(parent,wide){
    const line=make("div",null,"ins-line"), query=queryInput(wide?"Тикер, название или ID, например BINANCE:BTCUSDT":"Тикер, пара, биржа или ID");
    const keys=make("div",null,"ins-chips"),row=make("div",null,"ins-filters");
    const venue=picker("Биржа","venue"),market=picker("Рынок","market"),status=picker("Статус","status");
    const days=picker("За период","days"),heading=make("div",null,"ins-line");
    const label=make("small");
    const list=make("div",null,"ins-list");
    const foot=make("div",null,"ins-line"),count=make("small");
    const prev=button("‹","Предыдущие инструменты",()=>refresh(Math.max(0,offset-100)));
    const next=button("›","Следующие инструменты",()=>refresh(offset+100));
    const sync=button("Загрузить каталог","Запросить публичный каталог и котировки",()=>chooseProfile());
    const reset=button("Сбросить","Сбросить поиск и фильтры",resetFilters);
    line.append(query,wide?button("×","Очистить запрос",()=>{change({q:""});query.focus();}):button("⤢","Расширенный поиск",open));
    row.append(venue,market);
    if(wide)row.append(status,reset);
    options(days,[1,7,30,90,365].map(n=>[n,n+" дн."]),filters.days);
    heading.append(label,days,sync);
    const head=make("div",null,"ins-head ins-row");
    for(const text of wide?["★","Инструмент","Рынок","Биржа","Цена","Свечи"]:["","Инструмент","Цена","Свечи"])
      head.append(make("span",text));
    foot.append(count,prev,next);
    if(wide)foot.append(make("small","↑ ↓ Выбор · Enter Открыть · Esc Закрыть","ins-keys"),
      button("В список справа →","Показать отфильтрованные инструменты в панели",()=>{
        catalog.close();return opShell.action("markets");
      }));
    parent.append(line,...(wide?[keys,row]:[row,keys]),heading,message(),head,list,foot);
    query.oninput=()=>change({q:query.value},true);
    query.onkeydown=e=>{
      if(!wide&&e.key==="Enter"){e.preventDefault();open();return;}
      if(!wide||!page?.rows.length)return;
      if(["ArrowDown","ArrowUp"].includes(e.key)){
        e.preventDefault();
        hot=Math.max(0,Math.min(page.rows.length-1,hot+(e.key==="ArrowDown"?1:-1)));
        for(const [i,node] of [...list.children].entries())node.classList.toggle("ins-hot",i===hot);
        list.children[hot]?.scrollIntoView({block:"nearest"});
      }else if(e.key==="Enter"){
        e.preventDefault();guard(()=>select(page.rows[hot]));
      }
    };
    return {wide,list,query,keys,venue,market,status,days,sync,label,prev,next,count};
  }
  const views=[layout(panel,false),layout(catalog,true)];
  const ready=()=>page?.profiles||[];
  function resetFilters(){
    change({q:"",kind:"",market:"",venue:"",status:""});
  }
  function change(update,typing=false){
    Object.assign(filters,update);
    opShell.later();
    clearTimeout(delay);
    revision++;
    controller?.abort();
    syncFilters();
    delay=setTimeout(()=>refresh(0),typing?240:0);
  }
  function syncFilters(){
    for(const v of views){
      if(v.query.value!==filters.q)v.query.value=filters.q;
      v.days.value=filters.days;
      v.label.textContent="Свечи · "+label(filters.tf);
      options(v.venue,[["","Все биржи"],...[...new Set(ready().map(p=>p.exchange))].sort().map(e=>[e,e.toUpperCase()])],filters.venue);
      options(v.market,[["","Все рынки"],...new Map(ready().map(p=>[p.market,p.market==="options"?"Опционы MOEX":p.label]))],filters.market);
      options(v.status,[["","Все статусы"],...statuses.slice(1)],filters.status);
      if(v.wide)chips(v.keys,classes.map(s=>[s,s||"Все"]),"kind");
      else{
        chips(v.keys,statuses.slice(0,filters.status==="empty"?5:4),"status");
        if(filters.kind)v.keys.append(button(filters.kind+" ×","Убрать класс",()=>change({kind:""})));
      }
      v.sync.disabled=refreshing||!ready().length;
      v.sync.textContent=refreshing?"Обновление…":"Загрузить каталог";
    }
    drawPins();
  }
  const percent=r=>r.expected?Math.min(r.complete?100:99,Math.floor(r.count/r.expected*100)):null;
  function instrument(r,wide,index){
    const row=make("div",null,"ins-row");
    const favorite=stars.has(r.symbol);
    row.classList.toggle("ins-active",r.symbol===symbol);
    row.classList.toggle("ins-hot",wide&&index===hot);
    const star=button(favorite?"★":"☆",(favorite?"Убрать из избранного · ":"В избранное · ")+r.symbol,()=>toggle(r.symbol),"ins-star");
    star.setAttribute("aria-pressed",String(favorite));
    const ticker=button("",r.symbol+" · "+r.label+(r.trading?" · "+r.trading:""),()=>select(r),"ins-ticker");
    const id=make("span");
    const market=r.label+(r.kind==="trade"?"":" · "+r.kind);
    id.append(make("b",r.ticker),make("small",wide?(r.title||r.symbol):r.exchange.toUpperCase()+" · "+market));
    if(wide)ticker.append(make("span",r.ticker[0],"ins-coin"));
    ticker.append(id);
    const price=make("span",r.price==null?"—":money.format(r.price),"ins-price");
    price.title=r.observed?"Котировка · "+stamp(r.observed):"Котировка не загружена";
    const pct=percent(r);
    const summary="Свечи · "+r.count+(r.expected!=null?" из "+r.expected:" · уточните торговую сессию");
    const state=!r.available?"Недоступно":r.complete?"Открыть":r.count?"Догрузить":"Загрузить";
    const action=button(!r.available?"—":r.complete?(wide?"✓ Открыть":"✓"):r.count?(pct==null?r.count:pct+"%")+" ↓":wide?"Загрузить ↓":"↓",
      state+" · "+summary,()=>select(r,true),"ins-cache");
    action.classList.toggle("ins-full",r.complete);
    action.classList.toggle("ins-some",!!r.count&&!r.complete);
    action.disabled=!r.available;
    row.append(star,ticker);
    if(wide)row.append(make("span",market,"ins-segment"),make("span",r.exchange.toUpperCase(),"ins-venue"));
    row.append(price,action);
    row.onclick=()=>guard(()=>select(r));
    return row;
  }
  const stamp=t=>span(t)+" UTC";
  function paint(reset=true){
    if(!page)return;
    for(const v of views){
      if(v.wide&&!catalog.open)continue;
      v.count.textContent=page.total?(offset+1)+"–"+(offset+page.rows.length)+" из "+page.total:"Нет совпадений";
      v.prev.disabled=!offset;v.next.disabled=offset+100>=page.total;
      const scroll=v.list.scrollTop;
      v.list.replaceChildren(...page.rows.map((r,i)=>instrument(r,v.wide,i)));
      if(!page.rows.length){
        v.list.append(make("p","Совпадений нет. Загрузите каталог биржи или укажите точный ID, например BINANCE:BTCUSDT."));
        if(filters.q||filters.status||filters.market||filters.venue||filters.kind)
          v.list.append(button("Сбросить фильтры","Сбросить фильтры",resetFilters));
      }
      v.list.scrollTop=reset?0:scroll;
    }
  }
  async function refresh(next=offset){
    const id=++revision;
    clearTimeout(delay);
    controller?.abort();
    controller=new AbortController();
    const {pins,...criteria}=filters;
    try{
      const data=await api(path+"?"+new URLSearchParams({...criteria,offset:next}),undefined,{signal:controller.signal});
      if(id!==revision)return;
      if(!data.rows.length&&next)return refresh(0);
      stars=new Set(data.watch.symbols);
      page=data;
      const reset=offset!==next||next===0;
      hot=0;offset=next;
      syncFilters();paint(reset);
    }catch(error){if(id===revision)notice(error.message,true);}
  }
  function open(){
    if(!catalog.open)catalog.showModal();
    syncFilters();paint();views[1].query.focus();views[1].query.select();
    if(!page)refresh();
  }
  async function toggle(id){
    if(!id||!ready().some(p=>id.startsWith(p.exchange.toUpperCase()+":")))throw Error("Сначала выберите инструмент биржи.");
    const result=await api(path,{action:"favorite",symbol:id,enabled:!stars.has(id)});
    stars=new Set(result.symbols);
    paint(false);
    if(filters.status==="star")await refresh();
    opShell.msg(stars.has(id)?"Добавлено в избранное":"Удалено из избранного");
  }

  const profileDialog=dialog("op-profile","Загрузка каталога и котировок");
  function chooseProfile(){
    if(refreshing)return;
    const select=make("select");
    select.setAttribute("aria-label","Публичный рынок");
    const candidates=ready().filter(p=>(!filters.venue||p.exchange===filters.venue)&&(!filters.market||p.market===filters.market));
    const profiles=candidates.length?candidates:ready();
    options(select,profiles.map(p=>[p.exchange+"."+p.market,p.exchange.toUpperCase()+" · "+p.label]),
      profiles.some(p=>p.exchange==="binance"&&p.market==="spot")?"binance.spot":profiles[0].exchange+"."+profiles[0].market);
    profileDialog.querySelector("section")?.remove();
    const area=make("section");
    const submit=button("Загрузить","Запросить открытые данные у биржи",async()=>{
      const [venue,market]=select.value.split(".");
      profileDialog.close();
      refreshing=true;
      change({venue,market,kind:"",status:""});
      notice("Запрашиваю каталог и котировки "+venue.toUpperCase()+"…");
      try{
        const {tasks}=await api(path,{action:"refresh",venue,market});
        window.opTransfers.track(tasks);
        notice("Каталог и котировки в очереди · "+venue.toUpperCase());
      }finally{refreshing=false;}
    },"ins-confirm");
    area.append(make("p","Данные поступят из публичного API без ключей. Котировки сохраняются на момент запроса."),select,submit);
    profileDialog.append(area);
    profileDialog.showModal();
  }
  async function display(ref){
    await opShell.showSnapshot(ref);
    if(catalog.open)catalog.close();
    if(loadDialog.open)loadDialog.close();
    if(innerWidth<900)document.getElementById("op-shell").classList.add("no-side");
    window.opChartRefresh?.();
  }
  let pending=0;
  async function select(item,fill=false,tf=filters.tf){
    if(!item.available)throw Error(item.symbol+" не поддерживает "+label(tf)+". Выберите другой интервал.");
    const id=++pending;
    const args={symbol:item.symbol,tf,days:filters.days};
    selection?.abort();
    const request=selection=new AbortController();
    let data;
    try{
      data=await api(path,{...args,action:"open"},{signal:request.signal,priority:"interactive"});
    }catch(error){
      if(request.signal.aborted||id!==pending)return;
      throw error;
    }finally{if(selection===request)selection=null;}
    if(id!==pending)return;
    if(data.snapshot_id&&(!fill||data.coverage?.confirmed_complete))return display(data.snapshot_id);
    const text=make("p",item.symbol+" · "+label(args.tf)+" · "+span(data.start)+" — "+stamp(data.end));
    const info=make("p");
    const report=data.coverage;
    info.textContent=report?"В кэше "+report.bars+" · не запрошено "+report.counts.not_fetched+
      " · пропуски "+report.counts.missing_candle+(report.counts.market_closed?" · рынок закрыт "+report.counts.market_closed:""):
      "Точное покрытие определится после получения торгового календаря биржи.";
    const status=make("p","Будут запрошены только отсутствующие интервалы и пропуски.");
    const load=button(data.snapshot_id?"Догрузить свечи":"Загрузить свечи","Загрузить подтверждённые свечи",async()=>{
      load.disabled=true;
      loadDialog.close();
      if(catalog.open)catalog.close();
      const finish=window.opTransfers.start(item.symbol+" · "+label(tf));
      try{
        const submitted=await api(path,{...args,action:"load"});
        window.opTransfers.track([submitted],ref=>id===pending&&display(ref));
        notice("Запрос принят · "+item.symbol);
      }finally{finish();}
    },"ins-confirm");
    download.replaceChildren(text,info,status,load);
    if(data.snapshot_id)download.append(button("Открыть из кэша","Показать имеющиеся свечи",()=>display(data.snapshot_id)));
    loadDialog.showModal();
  }
  function drawPins(){
    intervals.replaceChildren(...filters.pins.map(tf=>{
      const b=button(label(tf),"Интервал "+label(tf),()=>chooseTime(tf));
      b.setAttribute("aria-pressed",String(tf===filters.tf));
      return b;
    }),button((filters.pins.includes(filters.tf)?"":label(filters.tf)+" ")+"⌄","Каталог интервалов",showIntervals));
  }
  function pin(tf){
    const pins=filters.pins.slice();
    if(pins.includes(tf))pins.splice(pins.indexOf(tf),1);
    else if(pins.length<4)pins.push(tf);
    else{
      replacePins.replaceChildren(make("span","Заменить на "+label(tf)+" · выберите интервал"));
      for(const [i,old] of pins.entries())replacePins.append(button(label(old),"Заменить "+label(old),()=>{
        pins[i]=tf;filters.pins=pins;opShell.later();drawPins();drawIntervals();
      }));
      return;
    }
    filters.pins=pins;opShell.later();drawPins();drawIntervals();
  }
  const frameInput=queryInput("Поиск · 5м, 1ч, 1Д");
  const frameList=make("div"),replacePins=make("div",null,"ins-line");
  frameDialog.append(frameInput,replacePins,frameList);
  frameInput.oninput=drawIntervals;
  function showIntervals(){
    frameInput.value="";
    drawIntervals();
    frameDialog.showModal();
    frameInput.focus();
  }
  function drawIntervals(){
    replacePins.replaceChildren(make("small","★ До четырёх на панели · "+filters.pins.length+"/4"));
    frameList.replaceChildren();
    for(const [name,items] of [["Минуты",frames.slice(0,6)],["Часы",frames.slice(6,11)],["Дни, недели и месяцы",frames.slice(11)]]){
      const block=make("div",null,"ins-frames");
      for(const tf of items){
        if(!(name+" "+label(tf)+" "+tf).toLowerCase().includes(frameInput.value.trim().toLowerCase()))continue;
        const pair=make("div");
        const selected=filters.pins.includes(tf);
        const choice=button(label(tf),"Выбрать "+label(tf),()=>chooseTime(tf));
        choice.setAttribute("aria-pressed",String(tf===filters.tf));
        const star=button(selected?"★":"☆",(selected?"Открепить ":"Закрепить ")+label(tf),()=>pin(tf),"ins-star");
        star.setAttribute("aria-pressed",String(selected));
        pair.append(choice,star);block.append(pair);
      }
      if(block.children.length)frameList.append(make("h4",name),block);
    }
    if(!frameList.children.length)frameList.append(make("p","Нет подходящих интервалов."));
  }
  async function chooseTime(tf){
    if(frameDialog.open)frameDialog.close();
    const token=++pending;
    const selected=symbol;
    if(selected&&ready().some(p=>selected.startsWith(p.exchange.toUpperCase()+":"))){
      const data=await api(path+"?"+new URLSearchParams({q:selected,tf,days:filters.days}));
      if(token!==pending||symbol!==selected)return;
      const item=data.rows.find(r=>r.symbol===selected);
      if(item){
        if(!item.available)throw Error("На этом рынке нет интервала "+label(tf));
        await select(item,false,tf);
        return;
      }
    }
    change({tf});
    notice("Выберите инструмент для "+label(tf)+". Открытый снимок не изменён.");
    await opShell.action("markets");
  }
  let offered=null;
  window.addEventListener("op-left-edge",({detail})=>{
    if(!snapshot?.provenance?.provider?.endsWith(".rest.1")||offered===snapshot.sha256||snapshot.identity.symbol!==detail.symbol)return;
    const ref=offered=snapshot.sha256;
    window.opTransfers.offer(detail.symbol+" · начало снимка. Запросить у биржи до 2 000 предыдущих свечей?",async()=>{
      if(snapshot.sha256!==ref||!result?.preview)return;
      const id=++pending;
      const finish=window.opTransfers.start(detail.symbol+" · расширение истории");
      try{
        const task=await api(path,{action:"extend",snapshot_id:ref});
        window.opTransfers.track([task],async(next,t)=>{
          if(id!==pending||snapshot.sha256!==ref||!result?.preview)return;
          if(t.confirmed<=snapshot.identity.count)return notice("У биржи нет более ранних свечей в запрошенном диапазоне.");
          const anchorMs=chartData.data.bars[view[0]].time,width=view[1]-view[0];
          const shift=t.confirmed-snapshot.identity.count;
          const start=Math.max(0,windowStart+view[0]+shift-Math.floor((2000-width)/2));
          const {manual,paneManual}=window.opChartOptions;
          await opShell.showSnapshot(next,{start,anchorMs,width,manual,paneManual});
        });
      }finally{finish();}
    });
  });
  window.addEventListener("op-view",({detail})=>{
    if(offered&&(detail.start>0||snapshot?.sha256!==offered||!result?.preview)){
      offered=null;
      window.opTransfers?.offer();
    }
  });
  window.addEventListener("op-chart",({detail})=>{
    if(!detail)return;
    if(symbol!==detail.symbol||filters.tf!==detail.timeframe)pending++;
    symbol=detail.symbol||"";
    if(frames.includes(detail.timeframe))filters.tf=detail.timeframe;
    drawPins();paint(false);
  });
  const state=()=>({...filters,pins:[...filters.pins]});
  function restore(saved){
    const next={...defaults};
    if(saved&&typeof saved==="object"){
      for(const k of ["q","venue","market","kind","status"])if(typeof saved[k]==="string")next[k]=saved[k].slice(0,128);
      if([1,7,30,90,365].includes(saved.days))next.days=saved.days;
      if(frames.includes(saved.tf))next.tf=saved.tf;
      if(Array.isArray(saved.pins))next.pins=[...new Set(saved.pins.filter(v=>frames.includes(v)))].slice(0,4);
    }
    filters=next;
    syncFilters();
    return refresh(0);
  }
  window.opInstruments={open,refresh,state,restore,notice,intervals:showIntervals,favorite:()=>guard(()=>toggle(symbol))};
  syncFilters();
})();
