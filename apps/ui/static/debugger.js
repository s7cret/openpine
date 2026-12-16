"use strict";

(() => {
  const panel=document.createElement("dialog");
  panel.id="op-debugger";
  panel.setAttribute("aria-label","Отладчик и воспроизведение Pine");
  panel.innerHTML=`
    <header>
      <button data-tab="debug">Отладчик Pine</button>
      <button data-tab="replay">Replay</button>
      <button data-action="close" aria-label="Закрыть">✕</button>
    </header>
    <div class="dbg-tools">
      <label>Источник<select id="dbg-source"></select></label>
      <label>Первый бар<input id="dbg-first" type="number" min="1" value="1" max="10000000"></label>
      <label data-mode="debug">Баров<input id="dbg-count" type="number" min="1" max="1000" value="5"></label>
      <button data-action="visible" data-mode="debug">Видимый диапазон</button>
      <button data-action="start" class="primary">Начать</button>
      <button data-mode="debug" data-action="cancel">Отменить расчёт</button>
      <small id="dbg-kind"></small>
    </div>
    <div id="dbg-status" role="status"></div>
    <section data-mode="debug">
      <div class="dbg-tools">
        <button data-trace="prevBar">‹ Бар</button><button data-trace="prev">← Шаг</button>
        <button data-trace="next">Шаг →</button><button data-trace="nextBar">Бар ›</button>
        <button data-trace="line">Следующая строка</button>
        <button data-trace="break">До точки останова</button>
        <button data-trace="editor">К строке в редакторе</button>
        <span id="dbg-index"></span>
      </div>
      <div class="dbg-grid">
        <article><h3>События · порядок вычисления</h3><div id="dbg-events"></div></article>
        <article><h3>Закреплённый Pine · нажмите строку для остановки</h3><div id="dbg-code"></div></article>
        <article><h3>Состояние на шаге</h3><div id="dbg-state"></div></article>
      </div>
    </section>
    <section data-mode="replay">
      <div class="dbg-tools">
        <button data-play="back">↶ Контрольная точка</button>
        <button data-play="bar">Бар →</button><button data-play="update">Обновление →</button>
        <select id="dbg-unit" aria-label="Единица шага"><option value="bar">Бары</option><option value="update">Обновления</option></select>
        <select id="dbg-speed" aria-label="Скорость"><option value="1">1×</option><option value="2">2×</option><option value="5">5×</option><option value="10">10×</option></select>
        <button data-play="play">▶ Пуск</button><button data-play="pause">Ⅱ Пауза</button>
        <button data-play="compare">Сравнить с историей</button>
      </div>
      <div class="dbg-replay">
        <article><h3 id="dbg-clock">Только полученные свечи</h3><canvas id="dbg-bars"></canvas></article>
        <article><h3>Результат движка</h3><div id="dbg-outputs"></div></article>
      </div>
      <small>Скорость задаёт количество баров или обновлений за один расчёт. Пауза действует после текущего расчёта. Можно вернуться на 31 контрольную точку назад.</small>
    </section>`;
  document.body.append(panel);
  const el=id=>document.getElementById("dbg-"+id);
  const all=selector=>panel.querySelectorAll(selector);
  const put=(parent,tag,text)=>{
    const node=document.createElement(tag);
    node.textContent=text;
    parent.append(node);
    return node;
  };
  const display=value=>{
    if(value===undefined||value===null)return "na";
    if(typeof value!=="object")return String(value);
    if("value" in value)return display(value.value);
    return ["na","void"].includes(value.type)?value.type:JSON.stringify(value);
  };
  const describe=(parent,label,value)=>{
    const row=put(parent,"div","");
    row.className="dbg-field";
    put(row,"span",label);
    put(row,"code",display(value));
  };
  const setStatus=(text,error=false)=>{
    el("status").textContent=text;
    el("status").classList.toggle("dbg-error",error);
  };
  const endpoint="/api/debug/replay";
  let mode="debug", epoch=0, active=null, playing=false, busyHere=false;
  let trace=null, events=[], at=0, code=null, timer=0, selection="";
  const stops=new Set(), calls=new Map(), children=new Map();
  const names={store:"Запись",store_reuse:"Сохранено",branch:"Условие",bar_commit:"Закрытие",
    candidate_complete:"Обновление",expression:"Выражение",output:"Выход",order_intent:"Заявка",
    branch_fork:"Ответвление",varip_carry:"Перенос varip",error:"Ошибка"};
  const source=()=>el("source").selectedOptions[0];
  const recorded=()=>source()?.dataset.kind==="recording";
  const stamp=t=>Number.isFinite(t)?new Date(t).toISOString().replace("T"," ").replace(".000Z"," UTC"):"—";
  function controls(){
    for(const node of all("[data-trace]"))node.disabled=!events.length||busyHere;
    for(const node of all("[data-play]")){
      const action=node.dataset.play;
      node.disabled=action==="pause"?!playing:busyHere||playing||!active||
        (action==="back"&&!active.can_back)||(action==="compare"&&(recorded()||!active.confirmed))||
        (action==="update"&&!recorded())||(["play","bar","update"].includes(action)&&active.done);
    }
    for(const node of all('[data-action="start"],#dbg-source,#dbg-first,#dbg-count'))
      node.disabled=busyHere||playing;
    panel.querySelector('[data-action="start"]').disabled ||= !source();
    panel.querySelector('[data-action="cancel"]').disabled=!trace||!busyHere;
    panel.querySelector('[data-action="visible"]').disabled=busyHere||!resultJob||el("source").value!==resultJob;
    el("unit").disabled=!recorded();
    if(!recorded())el("unit").value="bar";
  }
  function stop(){
    playing=false;
    clearTimeout(timer);
    controls();
  }
  async function run(fn){
    const token=epoch;
    busyHere=true;
    controls();
    try{await fn(token);}
    catch(error){if(token===epoch){stop();setStatus(error.message,true);}}
    finally{if(token===epoch){busyHere=false;controls();}}
  }
  function clear(){
    epoch++;
    stop();
    if(active)release(active);
    busyHere=false;
    active=null;
    trace=null;
    events=[];
    calls.clear();children.clear();stops.clear();
    for(const id of ["state","events","code","outputs","index"])el(id).replaceChildren();
    el("clock").textContent="Только полученные свечи";
    el("bars").width=1;
    controls();
  }
  function change(){
    clear();
    selection=el("source").value;
    el("kind").textContent=recorded()?"Наблюдавшиеся обновления · зафиксированный префикс":
      mode==="debug"?"До 1 000 баров · прогрев с начала истории":"OHLCV · только подтверждённые закрытия";
    setStatus(source()?"Укажите первый бар, начиная с 1.":"Сначала выполните скрипт или откройте запись наблюдения.");
  }
  function show(next="debug"){
    mode=next;
    for(const node of all("[data-tab]"))node.setAttribute("aria-pressed",String(node.dataset.tab===mode));
    for(const node of all("[data-mode]"))node.hidden=node.dataset.mode!==mode;
    const input=el("source");
    input.replaceChildren();
    function option(id,label,kind){
      if(!id||[...input.options].some(o=>o.value===id))return;
      const item=new Option(label,id);
      item.dataset.kind=kind;
      input.add(item);
    }
    if(resultJob&&result&&!result.preview)option(resultJob,"Текущий расчёт · "+resultJob.slice(0,8),"job");
    if(mode==="debug")for(const item of $("launch-select").options)option(item.value,item.label,"job");
    if(typeof liveState!=="undefined"&&liveState?.replay)
      option(liveState.replay.replay_id,"Запись наблюдения · "+liveState.replay.replay_id.slice(0,8),"recording");
    if([...input.options].some(o=>o.value===selection))input.value=selection;
    change();
    if(!panel.open)panel.showModal();
  }
  async function capture(token){
    const first=el("first").valueAsNumber, count=el("count").valueAsNumber;
    if(!el("first").checkValidity()||!Number.isInteger(first)||!el("count").checkValidity()||!Number.isInteger(count))
      throw Error("Выберите корректный диапазон до 1 000 баров.");
    const id=el("source").value, replay=recorded();
    const end=first-1+count;
    setStatus("Проверяю закреплённые входы…");
    const report=(await api(`/api/${replay?"replays":"launches"}/${id}/passport`)).passport;
    if(token!==epoch)return;
    const key=crypto.randomUUID().replaceAll("-","");
    const args={request_id:key,[replay?"replay_id":"launch_id"]:id,
      binding_sha256:report[replay?"replay_binding":"binding"].sha256,
      options:{debugger:true,start_bar:first-1,end_bar:!replay&&id===resultJob?Math.min(end,windowTotal):end}};
    let status=await api("/api/traces",args);
    if(token!==epoch)return;
    trace=key;controls();
    while(["queued","waiting_resources","running","starting"].includes(status.job.status)){
      setStatus("Запуск отладчика · "+(status.job.completed??0)+" баров обработано");
      await new Promise(resolve=>setTimeout(resolve,300));
      if(token!==epoch)return;
      status=await api("/api/traces/"+key);
      if(token!==epoch)return;
    }
    const original=await api("/api/traces/"+key+"/source");
    const collected=[];
    let page;
    do{
      if(token!==epoch)return;
      page=await api(`/api/traces/${key}/events?start=${collected.length}&limit=500`);
      collected.push(...page.events);
    }while(page.events.length&&collected.length<page.total);
    if(token!==epoch)return;
    if(!collected.length)throw Error(status.job.error?.message||"Событий нет · "+status.job.status);
    code=original.source;
    events=collected;
    for(const e of events){
      if(e.invocation_id&&["expression","error"].includes(e.kind))calls.set(e.invocation_id,e);
      if(e.parent_invocation_id){
        if(!children.has(e.parent_invocation_id))children.set(e.parent_invocation_id,[]);
        children.get(e.parent_invocation_id).push(e);
      }
    }
    const warning=status.trace?.truncated?" · достигнут предел трассы, часть событий недоступна":"";
    setStatus(`${original.source_name||"Без исходника"} · ${events.length} событий · ${status.job.status}${warning}`,Boolean(warning));
    renderCode();
    select(0);
  }

  function renderCode(){
    const area=el("code");
    if(!code){area.textContent="Для этого запуска сохранён только IR.";return;}
    const fragment=document.createDocumentFragment();
    code.split("\n").forEach((line,i)=>{
      const row=put(fragment,"button",String(i+1).padStart(4)+"   "+line);
      row.onclick=()=>{
        if(stops.has(i+1))stops.delete(i+1);else stops.add(i+1);
        row.setAttribute("aria-pressed",String(stops.has(i+1)));
      };
    });
    area.replaceChildren(fragment);
  }
  function select(index){
    at=Math.max(0,Math.min(index,events.length-1));
    const e=events[at], line=e.span?.line;
    el("index").textContent=`Бар ${e.primary_bar+1} · шаг ${at+1} / ${events.length}`;
    const list=el("events");
    list.replaceChildren();
    for(let i=Math.max(0,at-60);i<Math.min(events.length,at+61);i++){
      const item=events[i], title=item.variable?.name||item.operation||item.function_id||item.node_kind;
      const row=put(list,"button",`${item.primary_bar+1} · ${item.span?.line??"—"}  ${names[item.kind]||item.kind} ${title||""}`);
      row.onclick=()=>select(i);
      if(i===at)row.classList.add("current");
    }
    const selected=list.querySelector(".current");
    list.scrollTop=selected.offsetTop-list.clientHeight/2;
    const area=el("code");
    area.querySelector(".current")?.classList.remove("current");
    const highlighted=area.children[line-1];
    if(highlighted){
      highlighted.classList.add("current");
      highlighted.scrollIntoView({block:"nearest",inline:"nearest"});
    }
    const info=el("state");
    info.replaceChildren();
    describe(info,"Время",stamp(e.bar_time));
    describe(info,"Контекст",e.context_id+" · "+(e.context_bar+1));
    describe(info,"Фаза",[e.phase,e.pass_phase,e.pass_ordinal,e.event?.kind].filter(v=>v!=null).join(" · "));
    if(e.argument)describe(info,"Аргумент",e.argument.name);
    if(e.value)describe(info,e.kind==="branch"?"Условие":"Значение",e.value);
    if(e.error)describe(info,"Ошибка",e.error.message);
    for(const [k,v] of Object.entries(e.operands||{}))describe(info,k==="left"?"Слева":"Справа",v);
    for(const item of children.get(e.invocation_id)||[]){
      if(item.argument)describe(info,item.argument.name+" · "+item.argument.origin,item.value);
      if(item.history_role)describe(info,item.history_role==="offset"?"Смещение":"Сейчас",item.value);
    }
    if(e.previous){
      put(info,"h4","История ряда");
      e.previous.forEach((v,i)=>describe(info,"["+ (i+1) +"]",v));
    }
    const chain=[];
    for(let p=calls.get(e.parent_invocation_id);p;p=calls.get(p.parent_invocation_id)){
      if(p.site||p.function_id)chain.unshift(p);
    }
    if(chain.length){
      put(info,"h4","Стек вызовов");
      for(const call of chain)describe(info,"Строка "+(call.span?.line??"—"),call.function_id||call.operation||call.site);
    }
    put(info,"h4","Переменные · последнее наблюдение");
    const seen=new Set();
    for(let i=at;i>=0;i--){
      const other=events[i];
      if(other.context_id!==e.context_id||!other.variable||seen.has(other.binding_id))continue;
      if(other.branch_id&&other.branch_id!==e.branch_id)continue;
      seen.add(other.binding_id);
      describe(info,other.variable.mode+" "+other.variable.name+" · "+(other.primary_bar+1),other.value);
      if(seen.size===100)break;
    }
    if(!seen.size)put(info,"small","Присваиваний в выбранном диапазоне ещё не было.");
    const more=put(info,"details","");
    put(more,"summary","Полное событие");
    put(more,"pre",JSON.stringify(e,null,2));
    info.scrollTop=0;
  }
  function step(action){
    if(!events.length)return;
    const e=events[at];
    if(action==="editor"){
      if(!code||code!==$("source").value)throw Error("Откройте в редакторе исходник, совпадающий с закреплённым текстом.");
      if(!e.span)throw Error("У этого события нет позиции в исходнике.");
      close();
      window.opIDE.goto(e.span.line,e.span.column);
      return;
    }
    if(action==="line"){
      const next=events.findIndex((v,i)=>i>at&&v.span&&(v.primary_bar!==e.primary_bar||v.span.line!==e.span?.line));
      if(next>=0)select(next);
      return;
    }
    if(action==="break"){
      const next=events.findIndex((v,i)=>i>at&&stops.has(v.span?.line)&&
        (v.primary_bar!==e.primary_bar||v.span.line!==events[i-1].span?.line));
      if(next<0)throw Error("Дальше нет выбранных строк. Установите точку в исходнике.");
      return select(next);
    }
    if(action.endsWith("Bar")){
      const direction=action==="prevBar"?-1:1;
      let i=at;
      while(events[i]?.primary_bar===e.primary_bar)i+=direction;
      if(!events[i])return;
      while(events[i-1]?.primary_bar===events[i].primary_bar)i--;
      return select(i);
    }
    select(at+(action==="next"?1:-1));
  }

  function paint(){
    if(!active?.bars.length)return;
    const canvas=el("bars"),rect=canvas.getBoundingClientRect(),ratio=devicePixelRatio||1;
    const w=rect.width,h=rect.height;
    if(!w||!h)return;
    canvas.width=w*ratio;canvas.height=h*ratio;
    const ctx=canvas.getContext("2d");
    ctx.scale(ratio,ratio);
    const bars=active.bars, lo=Math.min(...bars.map(b=>b.low)),hi=Math.max(...bars.map(b=>b.high));
    const width=(w-85)/Math.max(14,bars.length),y=v=>18+(h-60)*(hi-v)/(hi-lo||1);
    ctx.font="11px monospace";
    for(let i=0;i<5;i++){
      const p=lo+(hi-lo)*i/4;
      ctx.fillStyle="#253340";ctx.fillRect(0,y(p),w-80,1);
      ctx.fillStyle="#9fadc2";ctx.fillText(String(+p.toPrecision(6)),w-75,y(p)+4);
    }
    bars.forEach((b,i)=>{
      const x=w-85-(bars.length-i-.5)*width;
      ctx.fillStyle=b.preview?"#edb554":b.close<b.open?"#f56270":"#28bf9c";
      ctx.fillRect(x,y(b.high),1,Math.max(1,y(b.low)-y(b.high)));
      ctx.fillRect(x-width*.32,y(Math.max(b.open,b.close)),Math.max(1,width*.64),Math.max(1,Math.abs(y(b.close)-y(b.open))));
    });
    ctx.fillStyle="#a5bbd6";
    ctx.fillText(stamp(bars[0].time),8,h-12);
    if(w>410)ctx.fillText(stamp(bars.at(-1).time),w-176,h-12);
  }
  function showState(value){
    active=value;
    const output=el("outputs");
    output.replaceChildren();
    const event=active.event;
    el("clock").textContent=event?`${stamp(event.event_time)} · ${event.context_id} · ${event.kind} #${event.revision}`:"До первого события";
    setStatus(`Закрыто баров · ${active.confirmed}    Событий · ${active.sequence+1}    ${active.done?"Конец записи":playing?"Воспроизведение":"Пауза"}`);
    const candle=active.bars.at(-1);
    if(candle){
      put(output,"h4",candle.preview?"Предварительная свеча":"Закрытая свеча");
      for(const key of ["open","high","low","close","volume"])describe(output,key,candle[key]);
    }
    if(active.equity!=null)describe(output,"Капитал",active.equity);
    const values=new Map(active.rows.filter(row=>row[0]===active.confirmed-1).map(row=>[row[2],row[3]]));
    for(const item of active.outputs)describe(output,item.title||item.id,values.get(item.id));
    if(active.preview.length){
      put(output,"h4","Предварительные значения");
      for(const item of active.preview)describe(output,item.title||item.output_id,item.value);
    }
    if(active.checkpoint)describe(output,"Checkpoint",active.checkpoint.slice(0,14));
    paint();
    controls();
  }
  const cursor=state=>({session:state.session,sequence:state.sequence});
  const release=state=>api(endpoint,{...cursor(state),action:"close"}).catch(()=>{});
  async function replay(action,token,steps=1){
    const first=el("first").valueAsNumber;
    if(action==="start"&&(!Number.isInteger(first)||!el("first").checkValidity()))throw Error("Укажите первый бар.");
    const args=action==="start"?{[recorded()?"replay_id":"job_id"]:el("source").value,target:first-1}:cursor(active);
    if(action==="bar"||action==="update")args.steps=steps;
    setStatus(action==="start"?"Готовлю состояние перед выбранным баром…":"Движок обрабатывает события…");
    const response=await api(endpoint,{action,...args});
    if(token!==epoch){if(response.session)release(response);return;}
    if(action==="compare"){
      showState(active);
      const output=el("outputs");
      output.replaceChildren();
      put(output,"h4","Закрытый бар "+(response.index+1)+" · "+stamp(response.time));
      for(const item of response.outputs){
        put(output,"h4",item.title+(item.equal?" · совпало":" · различие"));
        describe(output,"История",item.historical);
        describe(output,"Replay",item.replay);
      }
      if(!response.outputs.length)put(output,"small","Нет общих числовых рядов.");
      return;
    }
    showState(response);
    if(action==="start"&&response.confirmed<first-1&&!response.done){
      playing=true;
      controls();
      while(playing&&token===epoch&&active.confirmed<first-1&&!active.done)
        await replay("bar",token,Math.min(2000,first-1-active.confirmed));
      if(token===epoch){stop();showState(active);}
    }
  }
  function play(){
    playing=true;
    async function tick(){
      const token=epoch;
      await run(t=>replay(el("unit").value,t,Number(el("speed").value)));
      if(token!==epoch)return;
      if(active?.done)stop();
      if(playing)timer=setTimeout(tick,250);
    }
    tick();
  }
  panel.addEventListener("click",event=>{
    const {action,tab,trace:motion,play:command}=event.target.dataset;
    if(action==="close")return close();
    if(tab)return show(tab);
    if(action==="cancel"&&trace)return api("/api/traces/"+trace+"/cancel",{}).catch(e=>setStatus(e.message,true));
    if(action==="visible"){
      const count=Math.min(1000,view[1]-view[0]);
      el("first").value=(chartData.start??0)+view[1]-count+1;
      el("count").value=count;
      setStatus("Выбрано баров справа в текущем окне · "+count);
      return;
    }
    if(action==="start"){
      change();
      return run(token=>mode==="debug"?capture(token):replay("start",token));
    }
    if(motion)return run(()=>step(motion));
    if(command==="pause"){stop();if(active&&!busyHere)showState(active);return;}
    if(command==="play")return play();
    if(command)return run(token=>replay(command,token));
  });
  el("source").onchange=change;
  function close(){
    clear();
    panel.close();
  }
  panel.addEventListener("cancel",clear);
  new ResizeObserver(paint).observe(el("bars"));
  window.opDebug={open:show};
})();
