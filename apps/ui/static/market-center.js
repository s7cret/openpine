"use strict";
(()=>{
  const dialog=$("md-center"),panel=$("md-panel"),nav=$("md-nav"),status=$("md-message");
  const path="/api/market/",get=(route,p={})=>api(path+route+(Object.keys(p).length?"?"+new URLSearchParams(p):""));
  const post=(route,p)=>api(path+route,p);
  const el=(name,text,cls)=>{const n=document.createElement(name);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};
  const say=(text,error=false)=>{status.textContent=text;status.dataset.error=String(error);};
  const dt=t=>t?new Date(t).toLocaleString("ru-RU"):"—";
  const size=n=>(n/1048576).toLocaleString("ru",{maximumFractionDigits:2})+" МиБ";
  const cut=t=>new Date(t).toISOString().slice(0,16);
  const parse=v=>{const t=Date.parse(v+"Z");if(!Number.isFinite(t))throw Error("Укажите дату в UTC");return t;};
  let current=0,version=0,restore=null,remembered="",preferred="BINANCE:BTCUSDT";
  function button(label,fn,cls){
    const b=el("button",label,cls);
    b.onclick=async()=>{b.disabled=true;const id=version;
      try{await fn();}catch(e){if(version===id)say(e.message,true);}finally{b.disabled=false;}
    };
    return b;
  }
  function mount(id,root){
    const node=$(id),marker=document.createComment("market"),was=node.open;
    node.before(marker);root.append(node);node.open=true;
    restore=()=>{marker.replaceWith(node);node.open=was;};
  }
  function section(title,fn){
    const index=nav.children.length;
    const b=button(title,async()=>render(index));nav.append(b);
    screens.push({title,fn,b});
  }
  const screens=[];
  async function render(index){
    current=index;const generation=++version;
    if(restore){restore();restore=null;}
    screens.forEach((s,i)=>s.b.setAttribute("aria-current",String(index===i)));
    $("md-title").textContent=screens[index].title;
    const root=el("div");panel.replaceChildren(root);say("Загрузка…");
    const table=(headers,rows,append=root)=>{
      const scroll=el("div",null,"md-scroll"),t=el("table"),tr=t.createTHead().insertRow();
      headers.forEach(h=>tr.append(el("th",h)));
      const body=t.createTBody();
      for(const row of rows){
        const line=body.insertRow();
        for(const v of row){
          const c=line.insertCell();
          if(v instanceof Node)c.append(v);
          else if(Array.isArray(v))c.append(...v);
          else{c.textContent=v??"—";c.title=c.textContent;}
        }
      }
      if(!rows.length){const c=body.insertRow().insertCell();c.colSpan=headers.length;c.textContent="Пока нет записей";}
      scroll.append(t);append.append(scroll);
    };
    function metrics(p){
      const k=el("div",null,"md-kpis");
      for(const [name,value] of Object.entries(p)){const cell=el("div",name,"md-metric");cell.append(el("b",value));k.append(cell);}
      root.append(k);
    }
    const output=el("pre");
    function show(data){
      if(data?.snapshot_id)remembered=data.snapshot_id;
      output.textContent=JSON.stringify(data,null,2).slice(0,50000);root.append(output);
    }
    function tools(){
      const box=el("div",null,"md-tools");root.append(box);
      const field=(title,value,type="text")=>{
        const label=el("label",title),n=el(Array.isArray(value)?"select":type==="area"?"textarea":"input");
        if(Array.isArray(value))for(const item of value)n.add(new Option(item,item));
        else{if(type!=="area")n.type=type;n.value=value;}
        label.append(n);box.append(label);return n;
      };
      return {field,add:(label,fn)=>box.append(button(label,fn))};
    }
    function range(){
      const {field}=tools(),symbol=field("Инструмент",preferred),end=Math.floor(Date.now()/3600000)*3600000;
      const start=field("С UTC",cut(end-86400000),"datetime-local"),stop=field("До UTC",cut(end),"datetime-local");
      return ()=>({symbol:symbol.value.trim(),start:parse(start.value),stop:parse(stop.value)});
    }
    try{
      const text=await screens[index].fn({root,table,metrics,show,tools,range});
      if(generation===version)say(text||"");
    }catch(error){if(generation===version)say(error.message,true);}
  }
  const symbols=v=>v.trim().split(/[\s,]+/).filter(Boolean);
  section("Обзор",async({metrics,table})=>{
    const [venues,plans,quotes,store,streams]=await Promise.all([get("instrument/matrix"),get("data/schedules"),get("scanner",{limit:1}),get("partition/summary",{limit:1}),get("streams")]);
    metrics({"Площадки":new Set(venues.map(v=>v.profile.split(".")[0])).size,"Рынки":venues.length,"Котировки":quotes.total,"Потоки":streams.length,"События":size(store.bytes)});
    table(["Площадка","Профили","Проверено каналов","Частично","Ограничено","Недоступно"],Array.from(new Set(venues.map(v=>v.profile.split(".")[0]))).sort().map(exchange=>{
      const list=venues.filter(x=>x.profile.startsWith(exchange+"."));
      const cells=list.flatMap(r=>Object.values(r.channels));
      const count=s=>cells.filter(x=>x.status===s).length;
      return [exchange.toUpperCase(),list.length,count("VERIFIED")+" / "+cells.length,count("PARTIAL"),count("RESTRICTED"),count("UNAVAILABLE")];
    }));
    return "Активных расписаний · "+plans.filter(p=>p.enabled).length+"   /   Подтверждения из локального хранилища";
  });
  section("Биржи",async({table,show})=>{
    const rows=await get("instrument/matrix");
    table(["Рынок","Статус","Инструмент","Каналы","Действия"],rows.map(r=>[r.profile,r.status,r.sample,Object.keys(r.channels).length,
      [button("Проверить котировки",async()=>show(await post("instrument/probe",{profile:r.profile}))),button("Подробно",()=>show(r))]]));
    return "Каждое подтверждение относится к конкретному каналу и версии профиля.";
  });
  section("Инструменты",async({root,tools,table,show})=>{
    const {field,add}=tools(),q=field("Поиск",""),profile=field("Профиль",""),date=field("Срез UTC","","datetime-local");
    const results=el("div");root.append(results);let cursor="";
    async function load(after){
      const opts=date.value?{as_of:parse(date.value)}:{};
      const data=await get("instrument/catalog",{q:q.value,profile:profile.value,after,limit:100,...opts});
      cursor=data.next||"";results.replaceChildren();
      table(["Символ","База","Котировка","Статус","Шаг","Лот","Известен с"],data.rows.map(r=>[
        button(r.symbol,async()=>{preferred=r.symbol;native.value=preferred;show(await get("instrument/details",{symbol:r.symbol,...opts}));}),
        r.base_asset,r.quote_asset,r.status,r.tick_size,r.quantity_step,dt(r.observed_at)]),results);
    }
    add("Найти",()=>load(""));add("Дальше →",()=>cursor&&load(cursor));
    const native=field("Символ для обновления",preferred);
    add("Обновить каталог",async()=>show(await post("catalog/refresh",{instrument:marketKey(native.value.trim())})));
    await load("");return "Выберите инструмент для просмотра истории параметров. Обновление каталога использует выбранный рынок.";
  });
  section("Скринер",({root})=>{mount("scanner",root);$("scan-local").click();});
  section("Загрузка истории",({range,tools,show})=>{
    const read=range(),{field,add}=tools(),tf=field("Интервал","1"),kind=field("Источник",["rest","auto","archive"]);
    const load=async refresh=>{
      const {symbol,start,stop}=read();
      show(await post("history",{schema_version:"openpine.history-request.1",instrument:marketKey(symbol),timeframe:tf.value,
        start_ms:start,end_ms:stop,gap_policy:"fail",refresh,source:kind.value}));
    };
    add("Догрузить",()=>load(false));add("Перепроверить всё",()=>load(true));
    add("История версий",async()=>show(await get("partition/revisions",{...read(),timeframe:tf.value,profile:kind.value})));
    return "Правая граница диапазона исключается. Статус заданий доступен в журнале.";
  });
  section("Расписания",async({tools,table,show})=>{
    const {field,add}=tools(),name=field("Группа","daily"),list=field("Символы",preferred,"area"),kind=field("Задача",["history","repair","events","catalog","quotes"]);
    const tf=field("Интервал","60"),bars=field("Глубина",1000,"number"),period=field("Период, с",900,"number"),tail=field("Перепроверить свечей",2,"number");
    const priority=field("Приоритет 0–9",5,"number"),channel=field("Канал событий","funding");
    add("Сохранить",async()=>{await post("data/schedule",{name:name.value,kind:kind.value,symbols:symbols(list.value),timeframe:tf.value,
      interval:+period.value,bars:+bars.value,tail:+tail.value,priority:+priority.value,...(kind.value==="events"?{channel:channel.value}:{})});await render(current);});
    add("Из избранного",async()=>{list.value=(await get("scanner",{limit:1})).watch.symbols.join("\n");});
    const rows=await get("data/schedules");
    table(["Группа","Тип","Выполнено","Ошибок","Циклы","Следующий запуск","Действия"],rows.map(p=>[p.name,p.kind,p.completed+" / "+p.count,p.failed,p.cycles,p.enabled?dt(p.due):"Пауза",
      [button("Детали",()=>show(p)),...[[p.enabled?"pause":"resume",p.enabled?"Пауза":"Продолжить"],["run","Запустить"],["delete","Удалить"]].map(([a,label])=>button(label,async()=>{
        if(a==="delete"&&!confirm("Удалить расписание "+p.name+"?"))return;
        await post("data/"+a,{name:p.name});await render(current);
      }))]]));
    return "До 10 000 инструментов на группу. Приоритет 9 — наивысший.";
  });
  section("Карта покрытия",({root,tools,table,show})=>{
    const {field,add}=tools(),list=field("Инструменты",preferred,"area"),periods=field("Интервалы","1 5 60 D");
    const midnight=Math.floor(Date.now()/86400000)*86400000;
    const start=field("С UTC",cut(midnight-86400000),"datetime-local"),stop=field("До UTC",cut(midnight),"datetime-local");
    const cells=el("div");root.append(cells);
    add("Построить",async()=>{
      const keys=symbols(list.value),frames=symbols(periods.value);
      if(!keys.length||!frames.length||keys.length*frames.length>200)throw Error("Укажите от 1 до 200 ячеек");
      const lines=[];
      for(const symbol of keys){
        const line=[symbol];
        for(const timeframe of frames){
          if(!cells.isConnected)return;
          const p={symbol,timeframe,start:parse(start.value),stop:parse(stop.value)};
          try{
            const r=await get("data/coverage",p),missing=r.counts.missing_candle+r.counts.not_fetched;
            const score=missing+r.bars?Math.floor(100*r.bars/(missing+r.bars))+"%":"Закрыто";
            const cell=button(score,()=>{
              show(r);
              for(const x of r.intervals.filter(v=>["missing_candle","not_fetched"].includes(v.reason)).slice(0,20)){
                cells.append(button("Догрузить "+symbol+" · "+timeframe+" · "+dt(x.start_ms),async()=>show(await post("data/repair",{...p,start:x.start_ms,stop:x.end_ms}))));
              }
            },!missing?"md-good":r.bars?"md-warn":"md-bad");
            line.push(cell);
          }catch(e){line.push(button("Нет оценки",()=>show(e.message),"md-warn"));}
        }
        lines.push(line);
      }
      cells.replaceChildren();table(["Инструмент",...frames],lines,cells);
    });
    return "Покрытие REST. Нажмите на ячейку, чтобы увидеть пропуски и догрузить выбранный диапазон.";
  });
  section("Качество",async({tools,table,show})=>{
    const {field,add}=tools(),ref=field("Снимок",remembered||snapshot?.sha256||""),other=field("Второй снимок",""),
      jump=field("Скачок цены, %",25,"number"),volume=field("Множитель объёма",20,"number");
    add("Проверить",async()=>show(await post("data/audit",{snapshot_id:ref.value,price_jump:+jump.value/100,volume_multiple:+volume.value})));
    add("Сравнить",async()=>show(await post("data/compare",{left:ref.value,right:other.value})));
    const rows=await get("data/quality");
    table(["Инструмент","Период","Оценка","Строки","Пропуски","Статус"],rows.map(r=>[
      button(r.symbol,()=>{ref.value=r.snapshot_id;show(r);}),r.timeframe,r.score+"%",r.rows,r.missing,r.status]));
    return "Карантин сохраняет исходные данные. Строгий запуск из скринера отклоняет снимки с замечаниями.";
  });
  section("Агрегация",async({tools,show,range,table})=>{
    const {field,add}=tools(),ref=field("Снимок",remembered||snapshot?.sha256||""),target=field("Интервал","60"),zone=field("Часовой пояс","UTC");
    const mode=field("Источник",["derived","native","auto"]),follow=field("Обновлять при исправлениях",["Да","Нет"]);
    add("Получить свечи",async()=>show(await post("data/derive",{snapshot_id:ref.value,target:target.value,mode:mode.value,zone:zone.value,follow:follow.value==="Да"})));
    add("Сверить с биржей",async()=>show(await post("data/derive",{snapshot_id:ref.value,target:target.value,mode:"derived",zone:zone.value,compare:true})));
    const read=range(),sec=tools(),tf=sec.field("Секунды",["1S","5S","10S","15S","30S","45S"]);
    sec.add("Собрать из сделок",async()=>show(await post("data/seconds",{...read(),timeframe:tf.value,as_of:Date.now()})));
    const rows=await get("data/derived");
    table(["Инструмент","Источник","Период","Версия"],rows.map(r=>[r.symbol,r.lower,r.target,button(r.latest.slice(0,12),()=>show(r))]));
    return "Минутные интервалы до 1440, D, W и M. Секундные свечи доступны для анализа ленты.";
  });
  section("Потоки",({root})=>mount("venue-center",root));
  section("Стакан и replay",({range,tools,show})=>{
    const read=range(),{field,add}=tools(),qty=field("Объём",1,"number"),speed=field("Ускорение",10,"number");
    const channel=field("Канал",["book","trades"]),at=field("На момент UTC","","datetime-local");
    const window=()=>({...read(),as_of:at.value?parse(at.value):Date.now()});
    add("Стакан",async()=>show(await get("depth/book",{...window(),quantity:qty.value})));
    add("Replay",async()=>show(await get("depth/replay",{...window(),speed:speed.value,channel:channel.value})));
    add("Снимок Pine",async()=>show(await post("depth/snapshot",{...window(),timeframe:"1"})));
    return "Выберите диапазон сохранённых наблюдений. Ограничение окна — менее 10 000 событий.";
  });
  section("Маржа и исполнение",async({range,tools,show})=>{
    const read=range(),{field,add}=tools(),job=field("ID бэктеста",""),model=field("Режим",["journal","depth"]),dir=field("Контракт",["linear","inverse"]);
    const defaults=(await get("exchange/profile")).defaults;
    const input={};
    for(const [key,name] of Object.entries({capital:"Капитал",leverage:"Плечо",maintenance:"Поддерживающая маржа",maker:"Maker",taker:"Taker",multiplier:"Множитель"}))input[key]=field(name,defaults[key],"number");
    const rolls=field("Экспирации и переносы · JSON","[]","area");
    add("Переиграть",async()=>show(await post("exchange/replay",{...read(),as_of:Date.now(),job_id:job.value,execution:model.value,inverse:dir.value==="inverse",rolls:JSON.parse(rolls.value),
      ...Object.fromEntries(Object.entries(input).map(([k,v])=>[k,Number(v.value)]))})));
    return "Изолированная маржа. Ставки в долях единицы. Расчёт выполняется отдельно от исходного задания.";
  });
  section("Хранилище",async({tools,table,metrics,show})=>{
    const data=await get("partition/summary"),rule=await get("data/maintenance");
    metrics({"Блоки":data.blocks,"Объём":size(data.bytes),"Лимит":size(data.quota_bytes),"Обслуживание":data.maintenance.status});
    const {add,field}=tools(),op=field("Операция",["verify","compact","rebuild"]),period=field("Автозапуск, с · 0 выкл.",rule.interval||0,"number");
    add("Запустить",async()=>show(await post("partition/maintain",{operation:op.value})));
    add("Сохранить расписание",async()=>show(await post("data/maintenance",{operation:op.value,interval:+period.value})));
    table(["Раздел событий","Блоки","Размер","Начало","Конец"],data.partitions.map(p=>[p.partition,p.blocks,size(p.bytes),dt(p.first_ms),dt(p.last_ms)]));
    if(data.maintenance.error)show(data.maintenance);
    return "Восстановление индекса доступно только вручную. Периодическое обслуживание — от 300 секунд.";
  });
  section("Журнал",async({table,show})=>{
    const jobs=await get("data/log");
    table(["Задание","Символ","ТФ","Статус","Попытки","Ошибка","Снимок"],jobs.map(j=>[
      button(j.task_id.slice(0,10),async()=>show(await get("history/"+j.task_id))),j.symbol,j.timeframe,j.status,j.attempts,j.error,
      j.snapshot_id?button(j.snapshot_id.slice(0,12),()=>{remembered=j.snapshot_id;show(j);}):"—"]));
    return "Последние 100 заданий загрузки. Выбранный снимок доступен в разделах качества и агрегации.";
  });
  $("md-open").onclick=()=>{dialog.showModal();render(current);};
  $("md-close").onclick=()=>dialog.close();
  $("md-reload").onclick=()=>render(current);
  dialog.onclose=()=>{version++;if(restore){restore();restore=null;}};
})();
