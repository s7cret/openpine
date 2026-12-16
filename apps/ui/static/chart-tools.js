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
  const drawKinds=["trend","level","vertical","box","fib","brush","text","measure"];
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
  const init=()=>({pins:Object.keys(styles).slice(0,4),magnet:false,locked:false,hidden:false,lines:[]});
  let state=init(),active="cursor",draft=null,context=null,history=[];
  const key=()=>JSON.stringify([context?.symbol,context?.timeframe]);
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
  function refreshRail(){
    for(const button of rail.querySelectorAll("button[data-tool]")){
      const id=button.dataset.tool;
      if(id==="clear")button.disabled=state.locked||!state.lines.some(d=>d.key===key());
      else if(id==="undo")button.disabled=state.locked||!history.some(h=>h.key===key());
      else{
        pressed(button,active===id||state[id]===true);
        button.disabled=state.locked&&drawKinds.includes(id);
      }
    }
    hint.textContent=state.locked?"Рисунки заблокированы":active==="cursor"?"":tools[active][0]+" · Esc для выхода";
    hint.hidden=!hint.textContent;
  }
  function finish(){
    draft=null;active="cursor";refreshRail();redraw();
  }
  function commit(d){
    if(state.locked)return;
    const k=key(),before=state.lines.filter(item=>item.key===k);
    if(d){
      state.hidden=false;state.lines.push(d);
    }else state.lines=state.lines.filter(item=>item.key!==k);
    history.push({key:k,before});
    if(history.length>64)history.shift();
    finish();changed();
  }
  function undo(){
    if(state.locked)return;
    const i=history.findLastIndex(h=>h.key===key());
    if(i<0)return;
    const [{before}]=history.splice(i,1);
    state.lines=state.lines.filter(item=>item.key!==key()).concat(before);
    finish();changed();
  }
  function select(id){
    if(id==="undo")return undo();
    if(id==="clear")return commit(null);
    draft=null;
    if(["hidden","magnet","locked"].includes(id)){
      state[id]=!state[id];if(state.locked)active="cursor";changed();
    }else active=id;
    refreshRail();redraw();
  }
  for(const [id,[label,path]] of Object.entries(tools)){
    if(["trend","brush","measure","clear"].includes(id))rail.append(node("hr"));
    if(id==="magnet")rail.append(node("div",null,"op-tool-gap"));
    const b=button(label,()=>select(id),path);
    b.dataset.tool=id;rail.append(b);
  }


  // Anchors use UTC and raw prices so they survive paging and nonlinear scales.
  function locate(g,t){
    let lo=0,hi=g.bars.length;
    while(lo<hi){
      const m=(lo+hi)>>1;
      if(g.bars[m].time<t)lo=m+1;else hi=m;
    }
    const a=g.bars[Math.max(0,lo-1)],b=g.bars[Math.min(lo,g.bars.length-1)];
    if(t===b.time)return Math.min(lo,g.bars.length-1);
    if(a!==b)return lo-1+(t-a.time)/(b.time-a.time);
    const step=g.bars.length>1?g.bars[1].time-g.bars[0].time:60000;
    return (lo?lo-1:0)+(t-a.time)/Math.max(1,step);
  }
  function point(e,magnetic){
    const g=canvas.opGeometry,box=canvas.getBoundingClientRect();
    const x=e.clientX-box.left,y=e.clientY-box.top;
    const pos=g.start+(x-g.left)/(g.right-g.left)*(g.end-g.start)-.5;
    const i=Math.max(g.start,Math.min(g.end-1,Math.round(pos))),bar=g.bars[i];
    let price=g.invertY(Math.max(g.top,Math.min(g.bottom,y))),time=bar.time;
    if(magnetic){
      const values=[bar.open,bar.high,bar.low,bar.close].filter(Number.isFinite);
      if(values.length)price=values.sort((a,b)=>Math.abs(g.y(a)-y)-Math.abs(g.y(b)-y))[0];
    }else{
      const k=Math.floor(pos),a=g.bars[k],b=g.bars[k+1];
      if(a&&b)time=Math.round(a.time+(pos-k)*(b.time-a.time));
    }
    return {p:[time,price],inside:x>=g.left&&x<=g.right&&y>=g.top&&y<=g.bottom,i,bar};
  }
  function drawShape(c,g,d){
    const [a,v]=d.a,[b,w]=d.b;
    const first=locate(g,a),last=locate(g,b);
    const x=g.x(first),y=g.y(v),u=g.x(last),z=g.y(w);
    if(!["level","brush"].includes(d.kind)&&(Math.min(x,u)>g.right||Math.max(x,u)<g.left))return;
    if(d.kind==="measure"&&(Math.min(y,z)>g.bottom||Math.max(y,z)<g.top))return;
    const line=(x1,y1,x2,y2)=>{c.beginPath();c.moveTo(x1,y1);c.lineTo(x2,y2);c.stroke()};
    const label=(s,px,py)=>{
      const width=Math.min(c.measureText(s).width,Math.max(1,g.right-g.left-8));
      if(d.kind!=="text"||px>=g.left&&px<=g.right)
        px=Math.max(g.left+4,Math.min(px,g.right-width-4));
      c.fillStyle="#101b2cee";c.fillRect(px-3,py-13,width+6,17);
      c.fillStyle=d.kind==="text"?"#ffd076":"#a6cbff";c.fillText(s,px,py,width);
    };
    c.fillStyle="#578def22";
    switch(d.kind){
      case "trend":line(x,y,u,z);break;
      case "level":
        line(g.left,y,g.right,y);
        label(g.format(v),g.left+6,y-3);break;
      case "vertical":line(x,g.top,x,g.bottom);break;
      case "box":
      case "measure":
        c.fillRect(x,y,u-x,z-y);c.strokeRect(x,y,u-x,z-y);
        if(d.kind==="measure"){
          const delta=v?" · "+((w-v)/Math.abs(v)*100).toFixed(2)+"%":"";
          const caption=Math.abs(Math.round(first)-Math.round(last))+" бар. · "+g.format(v)+" → "+g.format(w)+delta;
          label(caption,Math.max(g.left+3,Math.min(x,u,g.right-c.measureText(caption).width-4)),
            Math.max(g.top+14,Math.min(y,z)-6));
        }
        break;
      case "fib":
        for(const f of [0,.236,.382,.5,.618,.786,1]){
          const value=v+f*(w-v),h=g.y(value);
          line(x,h,u,h);label(f+" · "+g.format(value),Math.min(x,u)+3,h-3);
        }
        break;
      case "brush":
        c.beginPath();
        for(const [t,p] of d.pts)c.lineTo(g.x(locate(g,t)),g.y(p));
        c.stroke();break;
      case "text":label(d.text,x,y);break;
    }
  }
  function redraw(){
    const g=canvas.opGeometry,ratio=window.devicePixelRatio||1;
    if(overlay.width!==canvas.width)overlay.width=canvas.width;
    if(overlay.height!==canvas.height)overlay.height=canvas.height;
    const c=overlay.getContext("2d");
    c.clearRect(0,0,overlay.width,overlay.height);
    if(!enabled()||!g.bars.length)return;
    c.save();c.scale(ratio,ratio);
    c.beginPath();c.rect(g.left,g.top,g.right-g.left,g.bottom-g.top);c.clip();
    c.font="12px system-ui";c.lineWidth=1.6;c.strokeStyle="#7aafff";c.lineJoin=c.lineCap="round";
    const k=key();
    if(!state.hidden)for(const d of state.lines)if(d.key===k)drawShape(c,g,d);
    if(draft&&draft.key===k)drawShape(c,g,draft);
    c.restore();
  }
  function note(p){
    const text=prompt("Текст заметки")?.trim().slice(0,300);
    if(text)commit({key:key(),kind:"text",a:p,b:p,text});
    else finish();
  }
  function extend(e){
    if(!draft||draft.pointer!==e.pointerId||!enabled())return;
    const {p}=point(e,state.magnet);draft.b=p;
    if(draft.pts){
      const previous=draft.pts.at(-1);
      if(previous[0]!==p[0]||previous[1]!==p[1])draft.pts.push(p);
      if(draft.pts.length>1200)draft.pts=draft.pts.filter((_,i)=>!(i%2));
    }
  }
  canvas.addEventListener("pointerdown",e=>{
    if(!enabled()||e.button!==0||active==="cursor"||state.locked||!e.isPrimary&&e.pointerType==="touch")return;
    const {inside,p}=point(e,state.magnet);
    if(!inside)return;
    e.preventDefault();e.stopImmediatePropagation();
    if(active==="text")return note(p);
    if(active==="level"||active==="vertical")return commit({key:key(),kind:active,a:p,b:p});
    canvas.setPointerCapture(e.pointerId);
    draft={key:key(),kind:active,a:p,b:p,pointer:e.pointerId};
    if(active==="brush")draft.pts=[p];
    redraw();
  },true);
  canvas.addEventListener("pointermove",e=>{
    if(!draft)return;
    extend(e);redraw();
  });
  canvas.addEventListener("pointerup",e=>{
    if(draft?.pointer!==e.pointerId)return;
    if(!enabled())return finish();
    extend(e);
    const {pointer,...record}=draft;
    commit(record);
  });
  for(const name of ["pointercancel","lostpointercapture"])canvas.addEventListener(name,e=>{
    if(draft?.pointer===e.pointerId)finish();
  });
  canvas.addEventListener("contextmenu",e=>{
    if(!enabled())return;
    const {inside,p,i,bar}=point(e,state.magnet);
    if(!inside)return;
    e.preventDefault();
    const label=Number(p[1].toPrecision(10)).toString();
    const title=[context?.symbol,context?.timeframe].filter(Boolean).join(" · ")||"График";
    const item=(text,action,blocked=false)=>{
      const b=button(text,()=>{popup.close();action()});b.disabled=blocked;return b;
    };
    const external=action=>()=>{
      const run=()=>window.opUI?.action(action);
      return window.opShell?.guard?window.opShell.guard(run):run();
    };
    popup.replaceChildren(node("strong",title),
      item("Копировать цену · "+label,async()=>{
        try{await navigator.clipboard.writeText(label)}catch{prompt("Скопируйте цену",label)}
      }),
      item("Провести уровень",()=>commit({kind:"level",a:p,b:p,key:key()}),state.locked),
      item("Добавить заметку",()=>note(p),state.locked),node("hr"),
      item("Индикаторы и стратегии",external("library")),
      item("Данные свечи",async()=>{
        const index=(context?.data?.start||0)+i;
        window.dispatchEvent(new CustomEvent("op-cursor",{detail:{bar,index,live:false}}));
        await external("inspector")();
        const row=document.querySelector('#studio-dialog[open] .lab-scroll tr[data-bar="'+index+'"]');
        if(row){
          row.focus({preventScroll:true});
          row.scrollIntoView({block:"center"});
        }
      }),
      item("Изменить избранное",external("favorite")),
      item("Настройки графика",external("chart")));
    show(e.clientX,e.clientY,title);
  });
  window.addEventListener("keydown",e=>{
    if(e.defaultPrevented||!enabled()||document.querySelector("dialog[open]")||
      e.target.closest?.("input,textarea,select,[contenteditable=true],.CodeMirror"))return;
    if(e.key==="Escape")finish();
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="z"&&!e.shiftKey){
      e.preventDefault();undo();
    }
  });
  window.addEventListener("op-view",e=>{
    const old=key();context=e.detail;
    if(old!==key())finish();else redraw();
  });
  function restore(saved){
    state=init();history=[];
    if(saved){
      if(Array.isArray(saved.pins))state.pins=[...new Set(saved.pins.filter(id=>typeof id==="string"&&Object.hasOwn(styles,id)))].slice(0,4);
      for(const field of ["magnet","locked","hidden"])state[field]=saved[field]===true;
      const valid=p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite);
      if(Array.isArray(saved.lines))for(const d of saved.lines){
        if(!d||!drawKinds.includes(d.kind)||typeof d.key!=="string"||!valid(d.a)||!valid(d.b))continue;
        if(d.kind==="brush"&&(!Array.isArray(d.pts)||!d.pts.every(valid)))continue;
        if(d.kind==="text"&&typeof d.text!=="string")continue;
        state.lines.push(structuredClone(d));
      }
      if(typeof saved.type==="string"&&Object.hasOwn(styles,saved.type)&&saved.type!==choice.value)apply(saved.type);
    }
    controls();finish();
  }
  window.opTools={state:()=>structuredClone({...state,type:choice.value}),restore};
  controls();refreshRail();
})();
