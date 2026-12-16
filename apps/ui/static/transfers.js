"use strict";
(()=>{
  const path="/api/studio/transfers";
  const make=(tag,text)=>{
    const node=document.createElement(tag);
    if(text!=null)node.textContent=text;
    return node;
  };
  function button(text,run,title=text){
    const node=make("button",text);
    node.title=title;
    node.type="button";
    node.setAttribute("aria-label",title);
    node.onclick=async()=>{
      node.disabled=true;
      try{await run();}
      catch(error){opShell.msg(error.message,true);}
      finally{node.disabled=false;}
    };
    return node;
  }
  const tray=make("aside"),cards=make("section"),waiting=make("section"),log=make("section");
  const prompt=make("section");
  tray.id="op-transfers";
  tray.setAttribute("aria-label","Загрузки и запросы");
  const shell=document.getElementById("op-shell");
  const toggle=button("↓ Загрузки",()=>show(tray.hidden),"Загрузки и журнал запросов");
  toggle.id="op-transfer-count";
  shell.querySelector(".op-foot .op-flex").after(toggle);
  const title=make("header");
  const history=button("История",()=>{manual=true;expanded=!expanded;paint();});
  const journal=button("Запросы",()=>{manual=true;log.hidden=!log.hidden;paintNetwork();});
  title.append(make("strong","Загрузки"),history,journal,button("−",()=>show(false),"Свернуть в строку состояния"));
  log.hidden=true;
  tray.hidden=true;
  tray.append(title,prompt,waiting,log,cards);
  shell.append(tray);
  const busy=t=>["queued","running","pausing","cancelling"].includes(t.status);
  const fmt=n=>n.toLocaleString("ru");
  const stamp=ms=>new Date(ms).toLocaleTimeString("ru");
  const status={queued:"В очереди",running:"Загрузка",paused:"На паузе",pausing:"Приостановка",
    cancelling:"Остановка",cancelled:"Отменено",failed:"Ошибка",interrupted:"Прервано",empty:"Нет свечей",succeeded:"Готово"};
  const reason={connections:"Заняты соединения",slot_limit:"Заняты рабочие слоты",memory_reservation:"Исчерпан резерв памяти",
    resident_memory:"Достигнут лимит памяти",host_memory:"Недостаточно памяти на компьютере",reservation_upgrade:"Конфликт резервирования",disk:"Занят диск"};
  const explain=a=>a?[reason[a.reason]||a.reason,a.kind,a.active&&Object.entries(a.active).map(([k,n])=>k+" "+n).join(", "),
      a.reserved_mb!=null&&a.reserved_mb+" МБ зарезервировано"].filter(Boolean).join(" · "):"";
  const name=t=>t.symbol?t.symbol+" · "+(Number(t.timeframe)?t.timeframe+"м":t.timeframe):
    (t.kind==="catalog"?"Каталог":"Котировки")+" · "+t.profile.toUpperCase();
  const tracking=new Map(),preparing=new Set(),recent=new Set(),actions=new Set(),rates=new Map(),alerted=new Set();
  let tasks=[],expanded=false,timer,reading=false,again=false,netFrame=0,netTimer,problem="";
  let manual=false,closeTimer,shownUntil=0;
  function show(visible,user=true){
    if(user)manual=visible;
    clearTimeout(closeTimer);
    tray.hidden=!visible;
    if(visible){paint();poll();}
  }
  function autoHide(){
    if(manual||tray.hidden||prompt.childElementCount||preparing.size||tracking.size||
        tasks.some(busy)||waiting.childElementCount)return;
    if(shownUntil>Date.now()||tray.matches(":hover")||tray.contains(document.activeElement)){
      closeTimer=setTimeout(autoHide,500);
      return;
    }
    tray.hidden=true;
  }
  function paintNetwork(){
    clearTimeout(netTimer);
    const now=Date.now();
    const delayed=opNetwork.state().filter(r=>r.phase==="waiting"||r.phase==="queued"&&now-r.created>=350||r.phase==="active"&&now-r.created>=3500);
    const requests=opNetwork.state();
    if(requests.length)netTimer=setTimeout(paintNetwork,500);
    for(const item of delayed)if(!alerted.has(item.id)){
      alerted.add(item.id);
      if(item.priority!=="prefetch"&&item.phase==="waiting")tray.hidden=false;
    }
    for(const id of alerted)if(!requests.some(r=>r.id===id))alerted.delete(id);
    const active=tasks.filter(busy).length+preparing.size;
    toggle.textContent=delayed.length?"Ожидание · "+delayed.length:active?"↓ "+active:"↓ Загрузки";
    if(tray.hidden)return;
    waiting.replaceChildren(...delayed.map(item=>{
      const row=make("article");
      const label=item.phase==="queued"?"В очереди":item.phase==="active"?"Ждём ответ":
        item.reason==="resources"?"Ожидание ресурсов":"Повтор соединения";
      const next=item.phase==="waiting"?" · повтор "+item.attempt+"/7 через "+Math.max(0,(item.retryAt-now)/1000).toFixed(1)+" с":"";
      row.append(make("b",label+next),make("div",item.path+" · "+((now-item.created)/1000).toFixed(1)+" с"),
        make("small",explain(item.admission)),button("Прекратить ожидание",()=>opNetwork.cancel(item.id),"Принятые сервером задачи продолжат работу"));
      return row;
    }));
    clearTimeout(closeTimer);
    autoHide();
    if(!log.hidden){
      const entries=opNetwork.history();
      log.replaceChildren(make("strong","Журнал текущего сеанса"),...entries.map(e=>{
        const row=make("details");
        row.append(make("summary",stamp(e.time)+" · "+e.event+" · "+e.path),
          make("div",e.priority+" · попытка "+e.attempt+" · "+e.ms+" мс"),
          make("small",explain(e.admission)));
        if(e.admission)row.append(make("pre",JSON.stringify(e.admission,null,2)));
        return row;
      }));
      if(!entries.length)log.append(make("p","Нет отказов или долгих запросов."));
    }
  }
  window.addEventListener("op-network",()=>{
    if(!netFrame)netFrame=requestAnimationFrame(()=>{netFrame=0;paintNetwork();});
  });
  async function act(t,action){
    if(actions.has(t.task_id))return;
    actions.add(t.task_id);
    try{
      const url=["pause","resume","cancel"].includes(action)?path+"/"+action:path;
      const task=await api(url,{action,task_id:t.task_id});
      rates.delete(t.task_id);
      if(action==="pause"||action==="cancel")tracking.delete(t.task_id);
      track([task]);
    }finally{actions.delete(t.task_id);poll();}
  }
  function progress(row,t){
    const meter=make("progress");
    meter.setAttribute("aria-label","Подтверждённое покрытие");
    let left;
    if(t.expected>0&&t.confirmed!=null){
      left=Math.max(0,t.expected-t.confirmed);
      meter.max=t.expected;
      meter.value=t.confirmed;
      const percentage=Math.floor(Math.min(1,t.confirmed/t.expected)*1000)/10;
      row.append(make("div",fmt(percentage)+"% · "+fmt(t.confirmed)+" / "+fmt(t.expected)+" · не хватает "+fmt(left)));
    }
    if(busy(t)||left!=null)row.append(meter);
    const speed=rates.get(t.task_id);
    if(!speed||speed.attempts!==t.attempts)rates.set(t.task_id,{attempts:t.attempts,time:Date.now(),bars:t.bars});
    const rate=speed&&t.status==="running"?(t.bars-speed.bars)/Math.max(1,(Date.now()-speed.time)/1000):0;
    let text=fmt(t.bars)+" свечей · "+fmt(t.pages)+" стр.";
    if(rate>0){
      text+=" · "+fmt(Math.round(rate*10)/10)+" св/с";
      if(left>0)text+=" · ≈ "+fmt(Math.ceil(left/rate))+" с";
    }
    row.append(make("small",text));
  }
  function card(t){
    const row=make("article"),buttons=make("div");
    row.dataset.task=t.task_id;
    row.dataset.status=t.status;
    row.append(make("strong",name(t)),make("div",status[t.status]+" · "+new Date(t.created_at*1000).toLocaleString("ru")));
    if(t.kind==="history"){
      row.title=[t.start,t.end].map(ms=>new Date(ms).toISOString().slice(0,16)).join(" — ")+" UTC";
      progress(row,t);
    }else if(t.status==="succeeded")row.append(make("small",fmt(t.catalog?.instruments??t.quotes)+(t.partial?" · частично":"")));
    else if(busy(t))row.append(make("progress"));
    if(t.waiting)row.append(make("small",explain(t.waiting)));
    if(t.error&&!["paused","cancelled"].includes(t.status))row.append(make("p",t.error.message||t.error));
    const control=(text,action)=>buttons.append(button(text,()=>act(t,action)));
    if(["queued","running"].includes(t.status))control("Пауза","pause");
    if(["paused","cancelled","failed","interrupted"].includes(t.status))control(t.status==="failed"?"Повторить":"Продолжить","resume");
    if(["queued","running","paused"].includes(t.status))control("Отменить","cancel");
    if(!busy(t)){
      if(t.snapshot_id)buttons.append(button("Открыть график",async()=>{tracking.clear();await opShell.showSnapshot(t.snapshot_id);show(false);}));
      if(t.gaps)control("Догрузить пропуски","gaps");
      buttons.append(button("Перезапустить",()=>act(t,"restart"),"Заново запросить весь диапазон у биржи"));
    }
    row.append(buttons);
    return row;
  }
  function paint(){
    paintNetwork();
    if(tray.hidden)return;
    history.textContent=expanded?"Текущие":"История";
    history.setAttribute("aria-pressed",String(expanded));
    const list=tasks.filter(t=>expanded||busy(t)||t.status==="paused"||recent.has(t.task_id));
    cards.replaceChildren();
    if(problem)cards.append(make("p",problem),button("Повторить",poll));
    for(const {text} of preparing)cards.append(make("article",text+" · подготовка запроса…"));
    for(const item of list)cards.append(card(item));
    if(!cards.children.length&&!waiting.children.length)cards.append(make("p",expanded?"История пуста.":"Сейчас нет загрузок."));
  }
  async function poll(){
    if(reading){again=true;return;}
    reading=true;
    clearTimeout(timer);
    try{
      const data=await api(path,undefined,{priority:"poll"});
      const prior=new Set(tasks.filter(busy).map(t=>t.task_id));
      tasks=data.tasks;
      problem="";
      let changed=false;
      for(const task of tasks){
        const id=task.task_id;
        if(busy(task)||!tracking.has(id)&&!prior.has(id))continue;
        const open=tracking.get(id);
        tracking.delete(id);
        recent.add(id);
        changed=true;
        const note=name(task)+" · "+status[task.status]+(task.gaps?" · пропусков "+task.gaps:"");
        opInstruments.notice(note,task.status==="failed");
        opShell.msg(note,task.status==="failed");
        if(open&&task.snapshot_id)Promise.resolve(open(task.snapshot_id,task)).catch(e=>opShell.msg(e.message,true));
      }
      for(const map of [recent,tracking,rates])for(const id of map.keys())
        if(!tasks.some(t=>t.task_id===id)&&!again)map.delete(id);
      if(changed){
        shownUntil=Date.now()+5000;
        opInstruments.refresh();
      }
      if(tasks.some(t=>busy(t)&&!prior.has(t.task_id)))tray.hidden=false;
    }catch(error){problem=error.message;}
    finally{
      reading=false;
      paint();
      if(again){again=false;timer=setTimeout(poll,0);}
      else if(tasks.some(busy)||tracking.size)timer=setTimeout(poll,problem?5000:1000);
    }
  }
  function track(submitted,open){
    for(const t of submitted){
      tracking.set(t.task_id,open);
      recent.add(t.task_id);
    }
    while(recent.size>4)recent.delete(recent.values().next().value);
    show(true,false);
  }
  function start(text){
    const row={text};
    preparing.add(row);
    tray.hidden=false;
    paint();
    return ()=>{preparing.delete(row);paint();};
  }
  function offer(text,run){
    prompt.replaceChildren();
    if(!run)return;
    const row=make("article");
    row.append(make("div",text),button("Загрузить слева",async()=>{offer();await run();}),
      button("Позже",()=>{offer();show(false);}));
    prompt.append(row);
    show(true,false);
  }
  window.opTransfers={track,start,offer,open:()=>show(true),refresh:poll,state:()=>tasks.slice()};
  window.addEventListener("op-ready",poll,{once:true});
})();
