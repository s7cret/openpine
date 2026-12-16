"use strict";

(() => {
  const palette=["#5b9aff","#ffc261","#b589ff","#25c6a2","#f36273","#68dcf4","#ee95d2","#b2dc69","#ffa178","#a0baff"];
  const D=window.opDrawing,G=window.opDrawingGeometry;
  const instruments={cursor:"Курсор",...Object.fromEntries(Object.values(G.catalog).map(s=>[s.kind,s.label]))};
  const owner=i=>"desk-"+i;
  const clamp=(n,lo,hi)=>Math.max(lo,Math.min(n,hi));
  const price=new Intl.NumberFormat("ru",{maximumSignificantDigits:8}).format;
  const refOK=id=>typeof id==="string"&&/^[a-f0-9]{64}$/.test(id);
  const jobOK=id=>typeof id==="string"&&/^[a-f0-9]{32}$/.test(id);
  const colorOK=s=>typeof s==="string"&&/^#[a-f0-9]{6}$/i.test(s);
  function node(tag,text,cls){
    const n=document.createElement(tag);
    if(text!=null)n.textContent=text;
    if(cls)n.className=cls;
    return n;
  }
  function button(text,run,title=text){
    const n=node("button",text);
    n.title=title;
    n.onclick=()=>attempt(run);
    return n;
  }
  function select(items,value,change,title){
    const n=node("select");
    n.title=title;
    n.setAttribute("aria-label",title);
    for(const [id,label] of items)n.add(new Option(label,id));
    n.value=value;
    n.onchange=()=>attempt(()=>change(n.value));
    return n;
  }
  function color(value,change){
    const n=node("input");
    n.type="color";n.title="Цвет";n.value=value;
    n.onchange=()=>change(n.value);
    return n;
  }
  function toggle(title,key){
    const b=button(title,()=>{model[key]=!model[key];toolbar()});
    b.setAttribute("aria-pressed",model[key]);
    return b;
  }
  const dialog=node("dialog"),bar=node("div",null,"desk-bar"),grid=node("div",null,"desk-grid"),
    sidebar=node("aside"),message=node("div",null,"desk-note");
  dialog.id="op-desk";
  dialog.setAttribute("aria-label","Рабочий стол графиков");
  dialog.append(bar,grid,sidebar,message);
  document.body.append(dialog);
  const note=text=>message.textContent=text;
  async function attempt(run){
    try{await run()}catch(error){note(error.message)}
  }
  const defaults=()=>({count:1,active:0,cursor:true,range:false,time:false,magnet:"weak",repeat:false,scope:"local",ink:"#ffc261",slots:[]});
  const create=ref=>({ref,studies:[],drawings:[],split:[.62,.19],type:window.opChartOptions?.type||"candles"});
  let model=defaults(),tool="cursor",tiles=[],sources=[],nextOffset=null,jobs=[],generation=0,moveId=0;
  const cache=new Map();
  // Share immutable historical windows across identical layers and charts.
  function read(path){
    if(cache.has(path))return cache.get(path);
    const p=api(path).catch(e=>{cache.delete(path);throw e});
    cache.set(path,p);
    if(cache.size>72)cache.delete(cache.keys().next().value);
    return p;
  }
  async function summary(id){
    if(!jobOK(id))throw Error("Некорректный запуск");
    const data=await read("/api/jobs/"+id+"/summary");
    if(data.status!=="executed"||!refOK(data.snapshot_sha256))throw Error("Нет сохранённого результата");
    return data;
  }
  async function studyPage(id,ref,start){
    const data=await summary(id);
    if(data.snapshot_sha256!==ref)throw Error("Индикатор принадлежит другому снимку");
    if(data.result.series)return read("/api/jobs/"+id+"/chart?start="+start+"&limit=2000");
    const r=data.result;
    return {...r,outputs:r.outputs.map(o=>({...o,...Object.fromEntries(["values","colors","bars","textcolors"]
        .filter(k=>Array.isArray(o[k])).map(k=>[k,o[k].slice(start,start+2000)]))}))};
  }
  const dataPath=(ref,start,limit=2000)=>"/api/datasets/"+ref+"/chart?start="+start+"&limit="+limit;
  function state(){
    const saved=structuredClone(model);
    saved.slots.forEach((s,i)=>{if(!s.drawings.some(d=>d.a?.i!=null))s.drawings=D.objects(owner(i))});
    return saved;
  }
  function detach(){
    for(const t of tiles)t.editor?.destroy();
  }
  function restore(saved){
    generation++;moveId++;
    detach();
    model=defaults();tool="cursor";
    for(let i=0;i<4;i++)D.replace(owner(i),[]);
    if(saved&&Array.isArray(saved.slots)){
      for(const key of ["time","range","cursor","repeat"])if(typeof saved[key]==="boolean")model[key]=saved[key];
      if(Object.hasOwn(D.magnets,saved.magnet))model.magnet=saved.magnet;
      else if(saved.magnet===false)model.magnet="off";
      if(Object.hasOwn(D.scopes,saved.scope))model.scope=saved.scope;
      if(colorOK(saved.ink))model.ink=saved.ink;
      for(const item of saved.slots.slice(0,4)){
        if(!refOK(item?.ref))continue;
        const s=create(item.ref);
        if(["candles","bars","line","area","step","columns","hollow","points"].includes(item.type))s.type=item.type;
        if(Array.isArray(item.view)&&item.view.length===2&&item.view.every(Number.isSafeInteger))s.view=item.view.slice();
        if(Array.isArray(item.split)&&item.split.length===2&&item.split.every(Number.isFinite))
          s.split=item.split.map(n=>clamp(n,.12,.85));
        if(Array.isArray(item.studies))for(const layer of item.studies.slice(0,32)){
          if(!jobOK(layer?.id))continue;
          s.studies.push({id:layer.id,color:colorOK(layer.color)?layer.color:null,pane:[1,2].includes(layer.pane)?layer.pane:0,
            hidden:!!layer.hidden,width:[1,2,3,4].includes(layer.width)?layer.width:1,
            style:["line","columns","circles","stepline"].includes(layer.style)?layer.style:""});
        }
        if(Array.isArray(item.drawings)){
          s.drawings=item.drawings.filter(d=>d&&Object.hasOwn(G.catalog,d.kind==="line"?"trend":d.kind));
          D.replace(owner(model.slots.length),s.drawings.filter(d=>Array.isArray(d.a)));
        }
        model.slots.push(s);
      }
      if([2,4].includes(saved.count)&&model.slots.length>=saved.count)model.count=saved.count;
      if(Number.isInteger(saved.active))model.active=clamp(saved.active,0,model.count-1);
    }
    if(dialog.open)return open();
  }

  function toolbar(){
    bar.replaceChildren(node("strong","Графики"));
    for(const n of [1,2,4]){
      const b=button(String(n),()=>layout(n));
      b.setAttribute("aria-pressed",model.count===n);bar.append(b);
    }
    bar.append(node("span","Связать"),toggle("Курсор","cursor"),toggle("Диапазон","range"),
      toggle("Время","time"),select(Object.entries(instruments),tool,value=>{
        tool=value;tiles[model.active]?.editor?.selectTool(value);
        note(tool==="cursor"?"Перетащите график или рисунок. Колесо меняет масштаб.":"Рисуйте на панели цены. Esc отменяет инструмент.");
      },"Инструменты рисования"),
      select(Object.entries(D.magnets).map(([id,v])=>[id,"Магнит · "+v]),model.magnet,v=>model.magnet=v,"Магнит OHLC и индикаторов"),
      select(Object.entries(D.scopes),model.scope,v=>model.scope=v,"Связать рисунки"),
      toggle("Повтор","repeat"),color(model.ink,v=>model.ink=v),
      button("↶",()=>tiles[model.active]?.editor?.command("undo"),"Отменить"),
      button("↷",()=>tiles[model.active]?.editor?.command("redo"),"Повторить"),
      button("PNG",download,"Скачать все графики"),button("Закрыть",()=>dialog.close()));
  }
  async function open(){
    if(!dialog.open)dialog.showModal();
    const ticket=++generation;
    note("Загружаю снимки и запуски…");toolbar();
    try{
      const [list,runs]=await Promise.all([api("/api/launches/snapshots?offset=0&limit=50"),api("/api/jobs")]);
      if(ticket!==generation)return;
      sources=list.items;nextOffset=list.next_offset;
      jobs=runs.filter(j=>j.result_sha256);
      if(!model.slots.length){
        const ref=result?.snapshot_sha256||snapshot?.sha256||sources[0]?.snapshot_id;
        if(!refOK(ref))throw Error("Сначала откройте снимок данных");
        const slot=create(ref);
        if(resultJob&&result?.snapshot_sha256===ref)
          slot.studies.push({id:resultJob,width:1,pane:result.result.declaration.overlay?0:1});
        if(chartData&&result&&view?.length)slot.view=view.map(i=>i+(chartData.start||0));
        model.slots.push(slot);
      }
      await layout(model.count);
    }catch(error){note(error.message);throw error}
  }
  dialog.onclose=()=>{detach();generation++;moveId++;observer.disconnect();tiles=[];grid.replaceChildren();cache.clear()};
  async function layout(count){
    const ticket=++generation;
    moveId++;observer.disconnect();detach();tool="cursor";
    model.count=count;model.active=Math.min(model.active,count-1);
    while(model.slots.length<count){
      const other=sources.find(item=>!model.slots.some(s=>s.ref===item.snapshot_id));
      const slot=other?create(other.snapshot_id):structuredClone(model.slots[0]);
      slot.drawings=[];model.slots.push(slot);
    }
    grid.dataset.count=count;
    grid.replaceChildren();
    tiles=model.slots.slice(0,count).map((slot,i)=>{
      const box=node("section"),head=node("div",null,"desk-head"),stack=node("div",null,"desk-stack");
      box.append(head,stack);grid.append(box);
      box.onpointerdown=()=>focus(i);
      return {box,head,stack,slot,i,pages:new Map(),panes:[]};
    });
    toolbar();focus(model.active,true);
    await Promise.all(tiles.map(async tile=>{
      const s=tile.slot;
      const {identity:d}=await read("/api/datasets/"+s.ref);
      if(ticket!==generation)return;
      if(!d.count)throw Error("Нет баров");
      tile.meta=d;
      s.view=s.view?opRange(s.view[0],s.view[1]-s.view[0],d.count):opRange(d.count-160,160,d.count);
      await load(tile,s.view);
    }));
    if(ticket!==generation)return;
    inspector();note("Выберите ячейку. Колесо меняет масштаб, перетаскивание двигает график. Изменения входят в рабочее пространство.");
  }


  function focus(index,force=false){
    if(!force&&index===model.active)return;
    model.active=index;
    if(!force&&tiles[index]?.editor&&tiles[index].editor.tool()!==tool)tiles[index].editor.selectTool(tool);
    tiles.forEach(t=>t.box.classList.toggle("active",t.i===index));
    inspector();paintMarks();
  }
  async function load(tile,range){
    const s=tile.slot,ticket=generation,serial=tile.serial=(tile.serial||0)+1;
    const start=tile.page&&range[0]>=tile.page.start&&range[1]<=tile.page.start+tile.page.bars.length?
      tile.page.start:opPage(range,tile.meta.count);
    const ids=[...new Set(s.studies.filter(l=>!l.hidden).map(l=>l.id))];
    // Keep active pages pinned even when forty distinct runs exceed the shared cache.
    const reuse=tile.page?.start===start;
    const [page,...entries]=await Promise.all([reuse?tile.page:read(dataPath(s.ref,start)),...ids.map(async id=>{
      if(reuse&&tile.pages.has(id))return [id,tile.pages.get(id)];
      const [data,part]=await Promise.all([summary(id),studyPage(id,s.ref,start)]);
      return [id,{data,part}];
    })]);
    if(ticket!==generation||tile.serial!==serial)return;
    tile.page=page;tile.pages=new Map(entries);s.view=range;
    if(s.drawings.some(d=>d.a?.i!=null)){
      const point=async p=>{
        if(!Number.isSafeInteger(p?.i)||!Number.isFinite(p.v)||p.i<0||p.i>=page.total)return null;
        const bar=page.bars[p.i-start]??(await read(dataPath(s.ref,p.i,1))).bars[0];
        return [bar.time,p.v];
      };
      const converted=[];
      for(const d of s.drawings){
        if(Array.isArray(d.a)){converted.push(d);continue}
        converted.push({kind:d.kind==="line"?"trend":d.kind,a:await point(d.a),b:await point(d.b),
          style:{color:d.color},text:d.text,locked:d.locked,key:JSON.stringify([tile.meta.symbol,tile.meta.timeframe])});
      }
      if(ticket!==generation||tile.serial!==serial)return;
      D.replace(owner(tile.i),converted);s.drawings=D.objects(owner(tile.i));
    }
    const positions=[0,1,2].filter(n=>!n||s.studies.some(l=>!l.hidden&&l.pane===n));
    if(String(positions)!==String(tile.panes.map(p=>p.index)))buildPanes(tile,positions);
    paint(tile);
  }
  function buildPanes(tile,positions){
    tile.editor?.destroy();
    for(const p of tile.panes)observer.unobserve(p.wrap);
    tile.stack.replaceChildren();
    tile.panes=positions.map((index,k)=>{
      if(k){
        const splitter=node("div",null,"desk-split");
        splitter.title="Потяните для изменения высоты";
        tile.stack.append(splitter);
        splitter.onpointerdown=e=>{
          e.preventDefault();splitter.setPointerCapture(e.pointerId);
          const initial=tile.panes.map(p=>p.wrap.clientHeight);
          const sum=initial.reduce((a,b)=>a+b,0),pair=initial[k-1]+initial[k];
          splitter.onpointermove=event=>{
            if(!splitter.hasPointerCapture(e.pointerId))return;
            const first=clamp(initial[k-1]+event.clientY-e.clientY,Math.min(68,pair/2),Math.max(pair-68,pair/2));
            tile.slot.split=initial.slice(0,2).map((height,j)=>(j===k-1?first:j===k?pair-first:height)/sum);
            size(tile);
          };
        };
      }
      const wrap=node("div",null,"desk-pane"),canvas=node("canvas"),marks=node("canvas");
      wrap.append(canvas,marks);tile.stack.append(wrap);observer.observe(wrap);
      const pane={index,wrap,canvas,marks};
      interact(tile,pane);
      return pane;
    });
    size(tile);
  }
  function size(tile){
    const [a,b]=tile.slot.split;
    const weights=tile.panes.length===1?[1]:tile.panes.length===2?[a,1-a]:[a,b,Math.max(.1,1-a-b)];
    tile.panes.forEach((p,k)=>p.wrap.style.flex=weights[k]+" 1 0");
  }
  const dirty=new Set();
  let frame=0;
  const observer=new ResizeObserver(entries=>{
    for(const tile of tiles)if(entries.some(e=>tile.stack.contains(e.target)))dirty.add(tile);
    if(!frame)frame=requestAnimationFrame(()=>{
      frame=0;
      for(const tile of dirty)if(tile.box.isConnected&&tile.page)paint(tile);
      dirty.clear();
    });
  });
  function title(tile,id){
    return tile.pages.get(id)?.data.result.declaration.title||id.slice(0,10);
  }
  function domain(tile,index){
    const {bars,start,total}=tile.page;
    const d=pineCanvasDomain([],[],[],[],[],[],[],price);
    // IDs are local to a Pine program. Qualify references before merging several runs.
    tile.slot.studies.forEach((l,k)=>{
      if(l.hidden||l.pane!==index)return;
      const page=tile.pages.get(l.id)?.part;
      if(!page)return;
      const name=id=>k+"/"+id;
      for(const o of page.outputs){
        const layer={...o,output_id:name(o.output_id),references:o.references?.map(name),
          firstSignalIndex:firstSignalIndex(o,start,total)};
        if(l.color){
          layer.color=l.color;
          if(o.colors)layer.colors=o.colors.map(c=>c==null?null:l.color+(o.kind==="fill"?"36":""));
          if(o.halo)layer.halo=o.halo.map(p=>p.color?{...p,color:l.color}:p);
          if(o.bars)layer.bars=o.bars.map(b=>b&&({...b,color:l.color,wickcolor:l.color,bordercolor:l.color}));
        }
        if(o.kind==="plot"||!o.kind){
          if(l.style)layer.style=l.style;
          if(l.width)layer.linewidth=l.width;
        }
        d.series.push(layer);
      }
      d.drawings.push(...pineLabelWindow(page.labels||[],bars,start));
      for(const key of ["lines","boxes","polylines","linefills"])
        for(const row of page[key]||[])d[key].push({...row,id:name(row.id),line1:name(row.line1),line2:name(row.line2)});
    });
    return d;
  }
  function paint(tile){
    const s=tile.slot,{start,bars}=tile.page;
    const [lo,hi]=s.view.map(i=>i-start);
    const {symbol,timeframe}=tile.meta;
    const interval=/^\d+$/.test(timeframe)?(+timeframe%60===0?(+timeframe/60)+" ч":timeframe+" мин"):timeframe;
    const names=tile.slot.studies.filter(l=>!l.hidden).map(l=>title(tile,l.id));
    const legend=[...new Set(names)].map(n=>{
      const count=names.filter(title=>title===n).length;
      return n+(count>1?" × "+count:"");
    });
    tile.head.replaceChildren(node("strong",symbol),node("span",interval),node("span",price(bars[hi-1].close)),
      node("span",legend.join(" · ")));
    for(const p of tile.panes){
      const primary=domain(tile,p.index);
      const candles=!p.index&&bars.some(b=>[b.open,b.high,b.low,b.close].every(Number.isFinite));
      if(!p.index&&!candles)primary.series.unshift({values:bars.map(b=>b.close),color:"#5b9aff",marketSeries:true});
      p.canvas.opDeskOptions={type:s.type,scale:window.opChartOptions?.scale,grid:window.opChartOptions?.grid};
      renderPineCanvas(p.canvas,{bars,start:lo,end:hi,origin:start,market:!p.index,candles,primary,plotNumber:price});
      p.marks.width=p.canvas.width;p.marks.height=p.canvas.height;
      overlay(tile,p);
    }
  }
  function inspector(){
    sidebar.replaceChildren();
    const t=tiles[model.active];
    if(!t?.meta)return;
    const s=t.slot;
    const choices=sources.map(({snapshot_id:id,identity:d})=>[id,d.symbol+" · "+d.timeframe+" · "+id.slice(0,6)]);
    if(!choices.some(([id])=>id===s.ref))choices.unshift([s.ref,t.meta.symbol+" · "+t.meta.timeframe]);
    sidebar.append(node("strong","График "+(t.i+1)),select(choices,s.ref,async ref=>{
      if(ref===s.ref)return;
      if((s.studies.length||D.objects(owner(t.i)).length)&&!confirm("Сменить снимок и убрать слои этой ячейки?")){inspector();return}
      D.replace(owner(t.i),[]);model.slots[t.i]=create(ref);await layout(model.count);
    },"Снимок и символ"),select([["candles","Свечи"],["bars","Бары"],["line","Линия"],["area","Область"],
      ["step","Ступенчатая линия"],["columns","Столбцы"],["hollow","Пустые свечи"],["points","Линия с точками"]],
      s.type,type=>{s.type=type;paint(t)},"Вид графика"));
    if(nextOffset!=null)sidebar.append(button("Ещё снимки",async()=>{
      const ticket=generation;
      const more=await api("/api/launches/snapshots?offset="+nextOffset+"&limit=50");
      if(ticket!==generation)return;
      sources.push(...more.items);nextOffset=more.next_offset;inspector();
    }));
    const add=async id=>{
      const info=await summary(id);
      if(t!==tiles[model.active])return;
      if(info.snapshot_sha256!==s.ref)throw Error("Этот запуск рассчитан на другом снимке. Выберите соответствующий график.");
      if(s.studies.length>=32)throw Error("До 32 индикаторов на ячейку");
      s.studies.push({id,pane:info.result.declaration.overlay?0:1,width:1});
      await load(t,s.view);inspector();note("Добавлен индикатор «"+info.result.declaration.title+"»");
    };
    sidebar.append(node("strong","Индикаторы · "+s.studies.length));
    const list=select([["","＋ Сохранённый запуск"],...jobs.map(j=>[j.job_id,j.job_id.slice(0,12)])],
      "",id=>{list.value="";if(id)return add(id)},"Добавить индикатор");
    sidebar.append(list);
    if(!jobs.length)sidebar.append(node("small","Запустите Pine-скрипт для этого снимка."));
    if(resultJob&&result?.snapshot_sha256===s.ref)sidebar.append(button("＋ Текущий результат",()=>add(resultJob)));
    const ref=s.ref;
    list.onfocus=()=>attempt(async()=>{
      for(const opt of Array.from(list.options).slice(1)){
        if(!list.isConnected)return;
        try{
          const info=await summary(opt.value);
          opt.disabled=ref!==info.snapshot_sha256;
          opt.textContent=info.result.declaration.title+" · "+info.result.data.symbol+" · "+opt.value.slice(0,6);
        }catch{opt.disabled=true}
      }
    });
    const refresh=async()=>{await load(t,s.view);inspector()};
    s.studies.forEach((l,i)=>{
      const row=node("div",null,"desk-layer"),actions=node("div"),style=node("div");
      const up=delta=>{
        const dest=i+delta;
        if(dest<0||dest>=s.studies.length)return;
        s.studies.splice(dest,0,...s.studies.splice(i,1));return refresh();
      };
      actions.append(button(l.hidden?"Показать":"Скрыть",()=>{l.hidden=!l.hidden;return refresh()}),
        button("↑",()=>up(-1),"Раньше"),button("↓",()=>up(1),"Позже"),
        button("＋",()=>add(l.id),"Дублировать"),button("×",()=>{s.studies.splice(i,1);return refresh()},"Удалить индикатор"));
      style.append(color(l.color||palette[i%10],v=>{l.color=v;paint(t)}),
        select([["","Pine"],["line","Линия"],["columns","Столбцы"],["circles","Точки"],["stepline","Ступени"]],
          l.style||"",v=>{l.style=v;paint(t)},"Стиль графика"),
        select([1,2,3,4].map(n=>[n,n+" px"]),l.width||1,v=>{l.width=+v;paint(t)},"Толщина"));
      row.append(node("b",title(t,l.id)),actions,style,
        select([[0,"Цена"],[1,"Панель 1"],[2,"Панель 2"]],l.pane,v=>{l.pane=+v;return refresh()},"Панель индикатора"));
      sidebar.append(row);
    });
    const drawings=t.editor?.objects()||[];
    sidebar.append(node("strong","Рисунки · "+drawings.length));
    for(const d of drawings){
      const row=node("div",null,"desk-drawing");
      const cmd=(action,value)=>t.editor.command(action,[d.id],value);
      const choose=button(d.label,()=>cmd("select"));
      choose.setAttribute("aria-pressed",d.selected);
      const remove=button("×",()=>cmd("delete"),"Удалить рисунок");
      remove.disabled=d.locked;
      row.append(choose,button(d.locked?"Открыть":"Закрепить",()=>cmd("lock",!d.locked)),remove);
      sidebar.append(row);
      if(d.selected){
        const actions=node("div",null,"desk-drawing");
        actions.append(button("Настроить",()=>cmd("edit")),button(d.hidden?"Показать":"Скрыть",()=>cmd("hide",!d.hidden)));
        sidebar.append(actions);
      }
    }
  }
  function localIndex(g,x){
    return clamp(g.start+Math.floor((x-g.left)/(g.right-g.left)*(g.end-g.start)),g.start,g.end-1);
  }
  function lower(bars,time){
    let a=0,b=bars.length;
    while(a<b){
      const m=(a+b)>>1;
      if(bars[m].time<time)a=m+1;else b=m;
    }
    return a;
  }
  function overlay(tile,p,cursor){
    const g=p.canvas.opGeometry;
    if(!g)return;
    const ctx=p.marks.getContext("2d"),ratio=devicePixelRatio||1;
    ctx.setTransform(ratio,0,0,ratio,0,0);ctx.clearRect(0,0,p.marks.width/ratio,p.marks.height/ratio);
    ctx.save();ctx.font="12px system-ui";ctx.beginPath();ctx.rect(g.left,g.top,g.right-g.left,g.bottom-g.top);ctx.clip();
    if(!p.index)tile.editor?.paint(ctx,g);
    ctx.restore();
    if(!cursor||(!model.cursor&&cursor.tile!==tile))return;
    const last=g.bars[g.end-1].time,interval=last-(g.bars[g.end-2]?.time??last);
    if(cursor.time<g.bars[g.start].time||cursor.time>=last+Math.max(1,interval))return;
    const i=lower(g.bars,cursor.time+1)-1,xx=g.x(i);
    ctx.strokeStyle="#99abc9";ctx.setLineDash([3,4]);ctx.beginPath();ctx.moveTo(xx,g.top);ctx.lineTo(xx,g.bottom);
    ctx.font="11px system-ui";
    const tag=(str,x,y,w)=>{
      ctx.fillStyle="#314057";ctx.fillRect(x,y-9,w,18);ctx.fillStyle="#fff";ctx.fillText(str,x+4,y+4,w-8);
    };
    if(cursor.p===p){
      ctx.moveTo(g.left,cursor.y);ctx.lineTo(g.right,cursor.y);
      tag(g.format(g.invertY(cursor.y)),g.right,cursor.y,82);
    }
    ctx.stroke();
    tag(new Date(g.bars[i].time).toISOString().slice(0,16).replace("T"," "),clamp(xx-57,0,g.right-114),g.bottom+12,114);
    if(!p.index){
      const bar=g.bars[i];
      tag(["open","high","low","close"].map(k=>k[0].toUpperCase()+" "+price(bar[k])).join("   "),g.left,g.top+9,Math.min(g.right-g.left,315));
    }
  }
  function paintMarks(cursor){
    for(const t of tiles)for(const p of t.panes)overlay(t,p,cursor);
  }
  async function indexAt(tile,time){
    const {bars,start,total}=tile.page;
    if(time>=bars[0].time&&time<=bars.at(-1).time)return start+lower(bars,time);
    let a=0,b=total;
    while(a<b){
      const mid=Math.floor((a+b)/2);
      const data=await read(dataPath(tile.slot.ref,mid,1));
      if(data.bars[0].time<time)a=mid+1;else b=mid;
    }
    return a;
  }
  async function navigate(tile,range){
    const n=++moveId;
    await load(tile,range);
    if(n!==moveId||(!model.range&&!model.time))return;
    const {bars,start}=tile.page;
    const first=bars[range[0]-start].time,last=bars[range[1]-start-1].time;
    await Promise.all(tiles.map(async other=>{
      if(other===tile||!other.page)return;
      const [a,b]=other.slot.view;
      let left=range[0],size=range[1]-range[0];
      if(model.time){
        const {first_ms,last_ms}=other.meta;
        if(first>last_ms||last<first_ms){
          note("Нет общих дат с "+other.meta.symbol+". Диапазон оставлен без изменений.");
          return;
        }
        const end=await indexAt(other,last+1);
        if(model.range){
          left=await indexAt(other,first);
          size=Math.max(2,end-left);
        }else{size=b-a;left=end-size}
      }
      if(n===moveId)await load(other,opRange(left,size,other.page.total));
    }));
  }
  function interact(tile,p){
    const c=p.marks,s=tile.slot;
    if(!p.index)tile.editor=D.create({
      owner:owner(tile.i),canvas:c,geometry:()=>p.canvas.opGeometry,
      context:()=>({...tile.meta,ref:s.ref,total:tile.page.total}),
      enabled:()=>dialog.open&&tile.box.isConnected,active:()=>model.active===tile.i,
      settings:()=>model,report:note,focus:()=>focus(tile.i),
      selectedTool:id=>{if(model.active===tile.i){tool=id;toolbar()}},
      repaint:()=>overlay(tile,p),selection:()=>{if(model.active===tile.i)inspector()},
      changed:()=>{if(model.active===tile.i)inspector()}
    });
    let drag=null;
    c.onpointerdown=e=>{
      focus(tile.i);
      const g=p.canvas.opGeometry,x=e.offsetX,y=e.offsetY;
      if(!g||x<g.left||x>g.right||y<g.top||y>g.bottom||e.button!==0)return;
      drag={x,range:s.view};c.setPointerCapture(e.pointerId);
    };
    c.onpointermove=e=>{
      const g=p.canvas.opGeometry,x=e.offsetX,y=e.offsetY;
      if(!g)return;
      if(drag){
        const [a,b]=drag.range;
        const range=opRange(a+(drag.x-x)*(b-a)/(g.right-g.left),b-a,tile.page.total);
        attempt(()=>navigate(tile,range));
      }else paintMarks({p,tile,time:g.bars[localIndex(g,x)].time,y});
    };
    c.onpointerup=c.onpointercancel=c.onlostpointercapture=()=>{drag=null};
    c.onpointerleave=()=>paintMarks();
    c.onwheel=e=>{
      const g=p.canvas.opGeometry;
      if(!g)return;
      e.preventDefault();
      focus(tile.i);
      const ratio=clamp((e.offsetX-g.left)/(g.right-g.left),0,1);
      attempt(()=>navigate(tile,opZoom(s.view,e.deltaY>0?1.2:.82,ratio,tile.page.total)));
    };
  }


  function png(){
    const out=node("canvas"),rect=grid.getBoundingClientRect(),r=devicePixelRatio||1;
    out.width=rect.width*r;out.height=rect.height*r;
    const ctx=out.getContext("2d");ctx.scale(r,r);
    ctx.fillStyle="#101722";ctx.fillRect(0,0,rect.width,rect.height);
    ctx.font="600 12px system-ui";ctx.fillStyle="#eef4ff";
    paintMarks();
    for(const t of tiles){
      const h=t.head.getBoundingClientRect();
      ctx.fillText(Array.from(t.head.children,n=>n.textContent).join("   "),h.left-rect.left+8,h.top-rect.top+19,h.width-14);
      for(const p of t.panes){
        const b=p.wrap.getBoundingClientRect();
        for(const canvas of [p.canvas,p.marks])ctx.drawImage(canvas,b.left-rect.left,b.top-rect.top,b.width,b.height);
      }
    }
    return out;
  }
  function download(){
    png().toBlob(blob=>{
      if(!blob){note("Не удалось создать PNG");return}
      const link=node("a");link.download="OpenPine.png";link.href=URL.createObjectURL(blob);
      link.click();setTimeout(()=>URL.revokeObjectURL(link.href),30000);
    });
  }
  async function benchmark(ids){
    if(!Array.isArray(ids)||![1,4].includes(ids.length))throw Error("Укажите один или четыре запуска");
    const slots=await Promise.all(Array.from({length:4},async(_,i)=>{
      const id=ids[i%ids.length],info=await summary(id),s=create(info.snapshot_sha256);
      if(!info.result.outputs.length)throw Error("В запуске нет рядов");
      s.studies=palette.map((color,j)=>({id,pane:j<8?0:1,color,width:1}));
      return s;
    }));
    const saved={...defaults(),count:4,slots};
    if(dialog.open)await restore(saved);
    else{restore(saved);await open()}
    return step(0);
  }
  async function step(n){
    const start=performance.now();
    if(!dialog.open||tiles.some(t=>!t.page))throw Error("Рабочий стол не готов");
    await Promise.all(tiles.map(t=>{
      const size=Math.min(t.page.total,120+n%120),end=t.page.total-(n%Math.min(300,t.page.total-size+1));
      return load(t,[end-size,end]);
    }));
    const tile=tiles[0],p=tile.panes[0],g=p.canvas.opGeometry;
    paintMarks({p,tile,time:g.bars[g.start+n%(g.end-g.start)].time,y:g.top+30});
    return {charts:tiles.length,indicators:tiles.reduce((v,t)=>v+t.slot.studies.filter(l=>!l.hidden&&t.pages.has(l.id)).length,0),
      ms:performance.now()-start};
  }
  window.opDesk={state,restore,open,benchmark,step,png};
})();
