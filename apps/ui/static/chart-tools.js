"use strict";

(() => {
  const byId=id=>document.getElementById(id);
  const rail=byId("op-tools"),types=byId("op-types"),choice=byId("op-type"),canvas=byId("price-chart");
  if(!rail||!types||!choice||!canvas)return;
  const styles={
    candles:["Японские свечи","M7 2v4m0 11v5m10-19v6m0 9v3M4 6h6v11H4zM14 9h6v9h-6z"],
    bars:["Бары","M7 2v19M3 9h4m0 6h4m6-11v17m-4-7h4m0-7h4"],
    line:["Линия","M3 17l6-8 5 4 7-10"],
    area:["Область","M3 19V15l6-7 5 4 7-9v16zM7 15v4m4-7v7m4-4v4m3-8v8"],
    step:["Ступенчатая линия","M2 18h6v-8h6v4h4V5h4"],
    columns:["Столбцы","M3 20h18M5 17v-6h2v6zm6 0V4h2v13zm6 0V8h2v9z"],
    hollow:["Пустые свечи","M7 2v4m0 11v5m10-19v6m0 9v3M4 6h6v11H4zM14 9h6v9h-6zM17 10v7"],
    points:["Линия с точками","M3 18l6-8 5 4 7-10M1 18a2 2 0 1 0 4 0a2 2 0 1 0-4 0M7 10a2 2 0 1 0 4 0a2 2 0 1 0-4 0M12 14a2 2 0 1 0 4 0a2 2 0 1 0-4 0"]
  };
  const tools={
    cursor:["Курсор","M12 2v6m0 8v6M2 12h6m8 0h6M10 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0"],
    trend:["Линия тренда","M5 17L17 5M2 18a2 2 0 1 0 4 0a2 2 0 1 0-4 0M16 4a2 2 0 1 0 4 0a2 2 0 1 0-4 0"],
    level:["Горизонтальный уровень","M2 12h8m4 0h8M10 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0"],
    vertical:["Вертикальная линия","M12 2v8m0 4v8M10 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0"],
    box:["Прямоугольник","M4 7v11h13M7 5h13v10M2 3h4v4H2zM18 16h4v4h-4z"],
    fib:["Фибоначчи","M3 4h18M3 9h18M3 13h18M3 16h18M3 20h18M3 20L21 4"],
    brush:["Кисть","M10 14L20 3q2-1 1 2l-8 12zM10 14q-4 0-5 4l-3 2q10 3 11-3"],
    text:["Текст","M5 8V4h14v4M12 4v16m-4 0h8"],
    measure:["Линейка","M2 16L16 2l6 6L8 22zM6 12l3 3m0-6 2 2m1-5 3 3"],
    magnet:["Магнит OHLC","M4 4h5v10a3 3 0 0 0 6 0V4h5v10a8 8 0 0 1-16 0zM4 9h5m6 0h5"],
    locked:["Блокировка","M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3m-4 4v3"],
    hidden:["Скрыть рисунки","M2 12Q12-3 22 12Q12 27 2 12zM9 12a3 3 0 1 0 6 0a3 3 0 1 0-6 0M3 3l18 18"],
    undo:["Отменить действие · Ctrl+Z","M8 5l-5 5 5 5M3 10h12a5 5 0 0 1 0 10h-4"],
    clear:["Удалить рисунки","M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"]
  };

  const node=(name,text,cls)=>{
    const el=document.createElement(name);
    if(text!=null)el.textContent=text;
    if(cls)el.className=cls;
    return el;
  };
  const button=(name,action,path,caption=false)=>{
    const b=node("button");b.type="button";b.title=name;b.setAttribute("aria-label",name);
    if(path){
      const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
      svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("aria-hidden","true");
      const p=document.createElementNS(svg.namespaceURI,"path");
      p.setAttribute("d",path);svg.append(p);b.append(svg);
    }
    if(!path||caption)b.append(name);
    b.onclick=action;return b;
  };
  const overlay=node("canvas"),hint=node("div"),popup=node("dialog");
  overlay.id="op-drawings";overlay.setAttribute("aria-hidden","true");
  hint.id="op-drawing-hint";hint.hidden=true;
  popup.id="op-chart-popup";
  canvas.after(overlay,hint);document.body.append(popup);
  popup.onpointerdown=e=>{
    const box=popup.getBoundingClientRect();
    if(e.clientX<box.left||e.clientX>box.right||e.clientY<box.top||e.clientY>box.bottom)popup.close();
  };
  const D=window.opDrawing,G=window.opDrawingGeometry;
  const init=()=>({pins:Object.keys(styles).slice(0,4),magnet:"off",locked:false,hidden:false,
    repeat:false,scope:"local",last:["trend","fib","xabcd","long","brush","text"]});
  let state=init(),context=null;
  const enabled=()=>document.body.classList.contains("terminal-on")&&!!canvas.opGeometry;
  const changed=()=>window.dispatchEvent(new Event("op-tools-change"));
  const pressed=(b,yes)=>b.setAttribute("aria-pressed",String(yes));
  function show(x,y,title){
    popup.setAttribute("aria-label",title);
    if(!popup.open)popup.showModal();
    popup.scrollTop=0;
    popup.style.left=Math.max(6,Math.min(innerWidth-popup.offsetWidth-6,x))+"px";
    popup.style.top=Math.max(6,Math.min(innerHeight-popup.offsetHeight-6,y))+"px";
  }
  for(const [id,[label]] of Object.entries(styles)){
    if(!Array.from(choice.options).some(opt=>opt.value===id))choice.add(new Option(label,id));
  }
  function apply(id){
    if(popup.open)popup.close();
    choice.value=id;choice.dispatchEvent(new Event("change",{bubbles:true}));
  }
  function styleButton(id,full=false){
    const [label,path]=styles[id];
    const b=button(label,()=>apply(id),path,full);
    b.dataset.chartType=id;pressed(b,choice.value===id);return b;
  }
  function controls(){
    types.replaceChildren(...state.pins.map(id=>styleButton(id)));
    const b=button("Тип графика",()=>menu(),"M6 9l6 6 6-6");
    b.setAttribute("aria-haspopup","dialog");
    if(!state.pins.includes(choice.value)&&Object.hasOwn(styles,choice.value)){
      b.prepend(styleButton(choice.value).firstChild);pressed(b,true);
    }
    types.append(b);
  }
  function menu(replace){
    popup.replaceChildren(node("strong",replace?"Что заменить?":"Тип графика"));
    if(replace){
      for(const pin of state.pins){
        const b=styleButton(pin,true);
        b.onclick=()=>{state.pins[state.pins.indexOf(pin)]=replace;controls();changed();menu()};
        popup.append(b);
      }
      popup.append(button("Назад",()=>menu()));
    }else{
      popup.append(node("span","Быстрый доступ · "+state.pins.length+"/4"));
      for(const [section,ids] of [["Цена",["bars","candles","hollow"]],["Линии",["line","points","step","area"]],["Столбцы",["columns"]]]){
        popup.append(node("small",section));
        for(const id of ids){
          const row=node("div",null,"op-style-row"),pinned=state.pins.includes(id);
          const star=button((pinned?"Открепить ":"Закрепить ")+styles[id][0],()=>{
            if(pinned)state.pins=state.pins.filter(item=>item!==id);
            else if(state.pins.length===4)return menu(id);
            else state.pins.push(id);
            controls();changed();menu();
          });
          star.textContent=pinned?"★":"☆";pressed(star,pinned);
          row.append(styleButton(id,true),star);popup.append(row);
        }
      }
    }
    const box=types.getBoundingClientRect();
    show(box.left,box.bottom+5,"Тип графика");
  }
  choice.addEventListener("change",()=>{controls();changed()});

  const icons={
    pattern:"M3 19L7 6l6 9 5-12 3 15M3 19l10-4 8 3",
    position:"M3 4h18v16H3zM3 14h18M8 9h8m-4-3v6",
    repeat:"M4 10V6h14m-3-3 3 3-3 3m5 5v4H6m3-3-3 3 3 3",
    scope:"M8 16l8-8M6 11l-2 2a5 5 0 0 0 7 7l3-3m4-4 2-2a5 5 0 0 0-7-7l-3 3",
    redo:"M16 5l5 5-5 5M21 10H9a5 5 0 0 0 0 10h4",
    tree:"M4 4h16v5H4zM4 13h16M4 18h16"
  };
  const helperLabels={repeat:"Продолжать рисование",scope:"Синхронизация",redo:"Повторить · Ctrl+Y",tree:"Дерево слоёв"};
  const report=msg=>window.opShell?.msg(msg,true);
  const run=fn=>window.opShell?.guard?window.opShell.guard(fn):fn();
  function redraw(){
    if(overlay.width!==canvas.width)overlay.width=canvas.width;
    if(overlay.height!==canvas.height)overlay.height=canvas.height;
    const c=overlay.getContext("2d");
    c.clearRect(0,0,overlay.width,overlay.height);
    if(!enabled())return;
    c.save();c.scale(window.devicePixelRatio||1,window.devicePixelRatio||1);
    editor.paint(c,canvas.opGeometry);c.restore();
  }
  function showToolMenu(i,b){
    const group=G.groups[i],bounds=b.getBoundingClientRect();
    const m=D.dialog(group.title,[bounds.right+5,bounds.top-20]);
    for(const spec of group.entries){
      const label=spec.label+(spec.shortcut?" · Alt+"+spec.shortcut:"");
      const item=D.button(label,()=>{m.close();editor.selectTool(spec.kind)});
      item.dataset.drawingKind=spec.kind;pressed(item,state.last[i]===spec.kind);
      m.append(item);
    }
  }
  function optionsMenu(key,b){
    const bounds=b.getBoundingClientRect();
    const menu=D.dialog(helperLabels[key]||tools[key][0],[bounds.right+5,bounds.top]);
    if(key==="magnet"||key==="scope"){
      for(const [id,title] of Object.entries(key==="scope"?D.scopes:D.magnets)){
        const item=D.button(title,()=>{
          state[key]=id;
          if(key==="scope"&&editor.selected().length)editor.command("scope",editor.selected(),id);
          menu.close();refreshRail();changed();
        });
        pressed(item,state[key]===id);menu.append(item);
      }
      return;
    }
    const action={locked:"lock",hidden:"hide",clear:"delete"}[key];
    for(const [kind,title] of Object.entries({drawings:"Рисунки",studies:"Индикаторы",orders:"Позиции",all:"Все слои"})){
      const row=node("div",null,"drawing-row");
      const count=window.opLayers?.count(kind)??editor.objects().length;
      const apply=value=>{
        menu.close();
        if(value===false&&["drawings","all"].includes(kind)&&key!=="clear")state[key]=false;
        if(window.opLayers)opLayers.command(action,kind,value);
        else editor.command(action,null,value);
        refreshRail();redraw();changed();
      };
      row.append(node("span",title+" · "+count));
      if(key==="clear")row.append(D.button("Удалить",()=>apply(true)));
      else row.append(D.button(key==="locked"?"Закрыть":"Скрыть",()=>apply(true)),D.button(key==="locked"?"Открыть":"Показать",()=>apply(false)));
      menu.append(row);
    }
  }
  const mainButtons=new Map();
  function railButton(key,click,expand){
    const group=typeof key==="number",id=group?state.last[key]:key;
    const label=group?G.catalog[id].label:helperLabels[id]||tools[id]?.[0];
    const icon=tools[id]?.[1]||icons[id]||icons.pattern;
    const wrap=node("div",null,"drawing-slot");
    const b=button(label,click,icon);b.dataset.tool=id;
    wrap.append(b);mainButtons.set(key,b);
    if(expand){
      const arrow=button(group?G.groups[key].title:"Варианты · "+label,()=>expand(key,wrap),"M7 5l7 7-7 7");
      arrow.className="drawing-more";arrow.setAttribute("aria-haspopup","dialog");
      wrap.append(arrow);
      b.oncontextmenu=e=>{e.preventDefault();expand(key,wrap)};
    }
    rail.append(wrap);
  }
  function buildRail(){
    rail.replaceChildren();mainButtons.clear();
    railButton("cursor",()=>editor.selectTool("cursor"));rail.append(node("hr"));
    G.groups.forEach((group,i)=>railButton(i,()=>editor.selectTool(state.last[i]),showToolMenu));
    rail.append(node("hr"));
    railButton("measure",()=>editor.selectTool("measure"));
    rail.append(node("div",null,"op-tool-gap"));
    railButton("magnet",()=>{state.magnet=state.magnet==="off"?"strong":"off";changed();refreshRail()},optionsMenu);
    railButton("repeat",()=>{state.repeat=!state.repeat;changed();refreshRail()});
    railButton("scope",()=>optionsMenu("scope",mainButtons.get("scope")));
    for(const key of ["locked","hidden"])railButton(key,()=>{
      state[key]=!state[key];editor.selectTool("cursor");changed();
    },optionsMenu);
    railButton("undo",()=>editor.command("undo"));
    railButton("redo",()=>editor.command("redo"));
    railButton("tree",()=>window.opLayers?.tree());
    rail.append(node("hr"));
    railButton("clear",()=>editor.command("delete",null),optionsMenu);
  }
  function refreshRail(){
    const active=editor.tool();
    for(const [key,b] of mainButtons){
      const group=typeof key==="number";
      if(group){
        const id=state.last[key],spec=G.catalog[id];
        const label=spec.label+(spec.shortcut?" · Alt+"+spec.shortcut:"");
        b.dataset.tool=id;b.title=label;b.setAttribute("aria-label",label);
        b.querySelector("path").setAttribute("d",tools[id]?.[1]||[tools.trend[1],tools.fib[1],icons.pattern,icons.position,tools.brush[1],tools.text[1]][key]);
      }
      if(key==="undo"||key==="redo")b.disabled=state.locked||!(key==="undo"?D.canUndo():D.canRedo());
      else if(key==="clear")b.disabled=state.locked||!editor.objects().length;
      else{
        b.disabled=state.locked&&(group||key==="measure");
        pressed(b,active===b.dataset.tool||state[key]===true||key==="magnet"&&state.magnet!=="off"||key==="scope"&&state.scope!=="local");
      }
    }
    const spec=G.catalog[active];
    hint.textContent=state.locked?"Рисунки заблокированы":!spec?"":spec.label+
      (spec.n>2?" · "+spec.n+" точки":spec.n===-1?" · Enter завершить":"")+" · Esc";
    hint.hidden=!hint.textContent;
  }
  const download=(blob,name)=>{
    const a=node("a");a.href=URL.createObjectURL(blob);a.download=name;a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  };
  function screenshot(){
    const out=node("canvas"),pane=byId("output-chart");
    out.width=canvas.width;out.height=canvas.height+(pane?.clientHeight?pane.height:0);
    const c=out.getContext("2d");c.drawImage(canvas,0,0);c.drawImage(overlay,0,0);
    if(pane?.clientHeight)c.drawImage(pane,0,canvas.height);
    out.toBlob(blob=>{if(blob)download(blob,"OpenPine.png")});
  }
  function exportWindow(){
    const {bars,start,end}=canvas.opGeometry,names=["time","open","high","low","close","volume"];
    const csv=[names.join(","),...bars.slice(start,end).map(b=>names.map(name=>b[name]??"").join(","))];
    download(new Blob([csv.join("\r\n")],{type:"text/csv"}),"OpenPine-OHLCV.csv");
  }
  function contextMenu(e,{raw:p,i,bar}){
    const index=(context?.data?.start||0)+i;
    const label=Number(p[1].toPrecision(10)).toString(),time=new Date(bar.time).toISOString();
    const title=[context?.symbol,context?.timeframe].filter(Boolean).join(" · ")||"График";
    const item=(text,action,blocked=false)=>{
      const b=button(text,()=>{popup.close();run(action)});b.disabled=blocked;return b;
    };
    const external=action=>()=>window.opUI?.action(action);
    const copy=async value=>{try{await navigator.clipboard.writeText(value)}catch{prompt("Скопируйте значение",value)}};
    popup.replaceChildren(node("strong",title),
      item("Копировать цену · "+label,()=>copy(label)),
      item("Копировать время · "+time.slice(0,16).replace("T"," "),()=>copy(time)),
      item("Перейти к дате",()=>{
        const date=prompt("Дата и время UTC",time);
        if(date)return window.opGotoDate(Date.parse(date));
      }),node("hr"),
      item("Провести уровень",()=>editor.add("level",[p]),state.locked),
      item("Добавить заметку",()=>{
        const text=prompt("Заметка")?.slice(0,2400);if(text)editor.add("note",[p],{text});
      },state.locked),
      item("Вставить",()=>editor.command("paste"),!D.hasClipboard()||state.locked),
      item("Индикаторы и стратегии",external("library")),
      item("Отладка с бара",()=>window.opDebug.atBar(index,"debug")),
      item("Replay с бара",()=>window.opDebug.atBar(index,"replay")),
      item("Данные свечи",async()=>{
        window.dispatchEvent(new CustomEvent("op-cursor",{detail:{bar,index,live:false}}));
        await external("inspector")();
        const row=document.querySelector('#studio-dialog[open] .lab-scroll tr[data-bar="'+index+'"]');
        if(row){row.focus({preventScroll:true});row.scrollIntoView({block:"center"})}
      }),node("hr"),
      item("Сохранить изображение PNG",screenshot),
      item("Экспорт диапазона · CSV",exportWindow),
      item("Изменить избранное",external("favorite")),
      item("Настройки графика",external("chart")));
    show(e.clientX,e.clientY,title);
  }
  const editor=D.create({owner:"main",canvas,geometry:()=>canvas.opGeometry,context:()=>context,
    settings:()=>state,enabled,active:()=>!byId("op-desk")?.open,contextMenu,report,repaint:redraw,changed:refreshRail,
    goto:time=>run(()=>window.opGotoDate(time)),
    selectedTool:id=>{
      if(id!=="cursor"){
        const spec=G.catalog[id];
        if(id!=="measure")state.last[spec.category]=id;
        changed();
      }
      refreshRail();
    }
  });
  window.addEventListener("op-view",e=>{
    const fresh=context?.symbol!==e.detail.symbol||context?.timeframe!==e.detail.timeframe;
    context={...e.detail,ref:e.detail.response?.snapshot_sha256||e.detail.data?.sha256||
      (typeof snapshot!=="undefined"?snapshot?.sha256:null)};
    if(fresh){editor.selectTool("cursor");refreshRail()}else redraw();
  });
  function restore(saved={}){
    state=init();
    if(saved){
      if(Array.isArray(saved.pins))state.pins=[...new Set(saved.pins.filter(id=>typeof id==="string"&&Object.hasOwn(styles,id)))].slice(0,4);
      for(const field of ["repeat","locked","hidden"])state[field]=saved[field]===true;
      state.magnet=Object.hasOwn(D.magnets,saved.magnet)?saved.magnet:saved.magnet===true?"strong":"off";
      if(Object.hasOwn(D.scopes,saved.scope))state.scope=saved.scope;
      state.last=state.last.map((id,i)=>G.catalog[saved.last?.[i]]?.category===i?saved.last[i]:id);
      if(typeof saved.type==="string"&&Object.hasOwn(styles,saved.type)&&saved.type!==choice.value)apply(saved.type);
    }
    D.replace("main",saved?.lines);D.loadResources(saved);
    controls();editor.selectTool("cursor");
  }
  window.opTools={state:()=>({...structuredClone(state),type:choice.value,lines:D.objects("main"),...D.resources()}),
    restore,objects:editor.objects,command:editor.command,add:editor.add,selectTool:editor.selectTool,catalog:G.catalog};
  buildRail();controls();refreshRail();
})();
