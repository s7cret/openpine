"use strict";

window.opDrawing=(()=>{
  const G=window.opDrawingGeometry;
  const {catalog,groups,anchors,pin,clamp,dist,toScreen,toValue}=G;
  const uid=()=>crypto.randomUUID();
  const validPoint=p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite)&&Math.abs(p[0])<8.64e15;
  const color=v=>typeof v==="string"&&/^#[a-f0-9]{6}$/i.test(v);
  const scopes={local:"Этот график",layout:"Раскладка · тот же инструмент и интервал",all:"Все графики инструмента"};
  const magnets={off:"Выкл.",weak:"Слабый · 9 px",strong:"Сильный"};
  const seriesKinds=new Set(["regression","vwap","bars","profile","anchoredProfile"]);
  const textKinds=new Set(["text","note","priceNote","label","table","callout","comment","post","idea"]);
  const node=(name,text,cls)=>{
    const el=document.createElement(name);if(text!=null)el.textContent=text;if(cls)el.className=cls;return el;
  };
  const button=(label,fn)=>{const b=node("button",label);b.type="button";b.onclick=fn;return b};
  function select(options,value,change){
    const sel=node("select");
    for(const [id,title] of Object.entries(options))sel.add(new Option(title,id));
    sel.value=value;sel.onchange=()=>change(sel.value);
    return sel;
  }
  const ev=name=>window.dispatchEvent(new Event(name));
  const editors=new Set(),assets=new Map(),templates=new Map();
  let records=[],past=[],future=[],clipboard=[];
  const maxImg=3*1024*1024;
  function style(raw={}){
    const out={};
    for(const k of ["color","fill"])if(color(raw[k]))out[k]=raw[k];
    for(const [k,min,max] of [["width",.5,24],["opacity",0,100],["fillOpacity",0,100],["font",8,72],
      ["deviation",.1,10],["capital",0,1e15],["risk",0,100],["qty",0,1e15],["bins",4,100]])
      if(Number.isFinite(raw[k]))out[k]=clamp(k==="bins"?Math.round(raw[k]):raw[k],min,max);
    for(const k of ["bold","left","right","details"])if(typeof raw[k]==="boolean")out[k]=raw[k];
    if(["solid","dashed","dotted"].includes(raw.dash))out.dash=raw.dash;
    if(Array.isArray(raw.levels))out.levels=raw.levels.slice(0,64).filter(v=>Number.isFinite(v?.value)&&Math.abs(v.value)<=1000)
      .map(row=>({value:row.value,...(color(row.color)?{color:row.color}:{}),...(row.hidden?{hidden:true}:{})}));
    return out;
  }
  function clean(raw,owner){
    if(!raw||typeof raw.kind!=="string"||!Object.hasOwn(catalog,raw.kind)||typeof raw.key!=="string")return null;
    const points=raw.pts??(catalog[raw.kind].n===1?[raw.a]:[raw.a,raw.b]);
    const n=catalog[raw.kind].n;
    if(!Array.isArray(points)||!points.every(validPoint)||points.length>4096||
      (n>0?points.length!==n:points.length<(n===0?1:2)))return null;
    const d={id:typeof raw.id==="string"&&raw.id?raw.id:uid(),kind:raw.kind,key:raw.key,owner};
    if(Object.hasOwn(scopes,raw.scope))d.scope=raw.scope;
    for(const name of ["name","text","group","image"])if(typeof raw[name]==="string")d[name]=raw[name].slice(0,2400);
    if(raw.style)d.style=style(raw.style);
    for(const name of ["hidden","locked"])if(typeof raw[name]==="boolean")d[name]=raw[name];
    if(Array.isArray(raw.frames))d.frames=raw.frames.filter(t=>typeof t==="string").slice(0,64);
    return pin(d,structuredClone(points));
  }
  function replace(owner,items){
    records=records.filter(d=>d.owner!==owner);
    const ids=new Set(records.map(d=>d.id));
    if(Array.isArray(items))for(const raw of items){
      const d=clean(raw,owner);if(!d)continue;
      if(ids.has(d.id))d.id=uid();
      ids.add(d.id);records.push(d);
    }
    past=[];future=[];
  }
  function resources(){
    const refs=new Set(records.map(d=>d.image));
    return {images:[...assets].filter(([id])=>refs.has(id)).map(([id,img])=>[id,img.src]),
      templates:structuredClone([...templates])};
  }
  function loadResources(saved){
    assets.clear();templates.clear();
    let size=0;
    for(const pair of Array.isArray(saved?.images)?saved.images:[]){
      if(!Array.isArray(pair))continue;
      const [id,src]=pair;
      if(typeof id==="string"&&typeof src==="string"&&src.startsWith("data:image/png;base64,")&&(size+=src.length)<=maxImg){
        const img=new Image();img.onload=()=>notify(false);img.src=src;assets.set(id,img);
      }
    }
    for(const pair of Array.isArray(saved?.templates)?saved.templates:[])
      if(Array.isArray(pair)&&typeof pair[0]==="string"&&pair[1])templates.set(pair[0],style(pair[1]));
  }
  function imageFile(done,report){
    const input=node("input");input.type="file";input.accept="image/png,image/jpeg,image/webp";
    input.onchange=async()=>{
      const file=input.files[0];if(!file)return;
      try{
        if(!["image/png","image/jpeg","image/webp"].includes(file.type)||file.size>12*1024*1024)
          throw Error("Выберите PNG, JPEG или WebP до 12 МиБ");
        const img=await createImageBitmap(file);
        const ratio=Math.min(1,1024/Math.max(img.width,img.height)),c=node("canvas");
        c.width=Math.max(1,Math.round(img.width*ratio));c.height=Math.max(1,Math.round(img.height*ratio));
        c.getContext("2d").drawImage(img,0,0,c.width,c.height);img.close();
        const src=c.toDataURL("image/png");
        if(resources().images.reduce((n,[,v])=>n+v.length,src.length)>maxImg)throw Error("Изображения в пространстве ограничены 3 МиБ");
        const id=uid(),el=new Image();el.src=src;await el.decode();assets.set(id,el);done(id);
      }catch(error){report(error.message)}
    };
    input.click();
  }
  function notify(change=true){
    for(const editor of editors)editor.refresh(change);
    if(change)ev("op-tools-change");
  }
  function commit(next){
    if(next.length===records.length&&next.every((d,i)=>records[i]===d))return;
    // Snapshots share unmodified records and image references.
    past.push(records);future=[];
    if(past.length>80)past.shift();
    records=next;
    notify();
  }
  function history(from,to){
    if(!from.length)return;
    to.push(records);records=from.pop();notify();
  }
  function belongs(d,ctx,owner){
    if(!ctx)return false;
    const key=JSON.stringify([ctx.symbol,ctx.timeframe]);
    if(d.scope==="all"){
      try{return JSON.parse(d.key)[0]===ctx.symbol}catch{return false}
    }
    if(d.owner!==owner&&d.scope!=="layout")return false;
    if(d.key===key)return true;
    if(!d.frames?.length)return false;
    try{return JSON.parse(d.key)[0]===ctx.symbol}catch{return false}
  }
  function objects(owner){return structuredClone(records.filter(d=>d.owner===owner))}
  // Read only the historical pages needed for statistics outside the current viewport.
  const ranges=new Map(),activeRanges=new WeakMap();
  async function fetchBars(ref,lo,hi,total){
    const read=async(start,limit)=>(await api("/api/datasets/"+ref+"/chart?start="+start+"&limit="+limit)).bars;
    let a=0,b=total;
    while(a<b){
      const mid=Math.floor((a+b)/2),[bar]=await read(mid,1);
      if(bar.time<lo)a=mid+1;else b=mid;
    }
    const bars=[];
    for(let i=a;i<total;i+=2000){
      const part=await read(i,2000);
      if(!part.length)break;
      bars.push(...part);
      if(part.at(-1).time>=hi)break;
    }
    return bars;
  }
  function extra(d,ctx,g){
    if(!seriesKinds.has(d.kind))return;
    const start=d.a[0],end=["anchoredProfile","vwap"].includes(d.kind)?g.bars[g.end-1].time:anchors(d)[1][0];
    const lo=Math.min(start,end),hi=Math.max(start,end);
    if(lo>=g.bars[0].time&&hi<=g.bars.at(-1).time)return;
    if(!ctx.ref||!ctx.total)return {status:"Вне доступной истории"};
    const through=["anchoredProfile","vwap"].includes(d.kind)?Math.max(hi,g.bars.at(-1).time):hi;
    const key=[ctx.ref,lo,through].join("/");
    const previous=activeRanges.get(d);
    if(previous?.key===key)return previous;
    if(!ranges.has(key)){
      const result={key,status:"Расчёт по истории…",waiting:new Set()};
      ranges.set(key,result);
      if(ranges.size>8)ranges.delete(ranges.keys().next().value);
      fetchBars(ctx.ref,lo,through,ctx.total).then(bars=>{
        result.bars=bars;result.status=null;
      }).catch(e=>{result.status="Данные недоступны · "+e.message}).finally(()=>{
        for(const target of result.waiting)for(const editor of editors)editor.invalidate(target);
        delete result.waiting;
      });
    }
    const result=ranges.get(key);
    result.waiting?.add(d);
    activeRanges.set(d,result);
    return result;
  }
  function dialog(title,anchor){
    const menu=node("dialog",null,"drawing-popup");
    menu.setAttribute("aria-label",title);
    const head=node("header");head.append(node("strong",title),button("×",()=>menu.close()));
    menu.append(head);document.body.append(menu);
    menu.onclose=()=>menu.remove();
    menu.onpointerdown=e=>{
      const r=menu.getBoundingClientRect();
      if(e.clientX<r.left||e.clientY<r.top||e.clientX>r.right||e.clientY>r.bottom)menu.close();
    };
    menu.showModal();
    if(anchor)queueMicrotask(()=>{
      menu.style.margin="0";
      menu.style.left=clamp(anchor[0],5,Math.max(5,innerWidth-menu.offsetWidth-5))+"px";
      menu.style.top=clamp(anchor[1],5,Math.max(5,innerHeight-menu.offsetHeight-5))+"px";
    });
    return menu;
  }


  function properties(d,save){
    const modal=dialog(catalog[d.kind].label),spec=catalog[d.kind],s=structuredClone(d.style||{});
    const body=node("div",null,"drawing-fields");
    modal.append(body);
    const field=(title,el,section=body)=>{
      const label=node("label");label.append(node("span",title),el);section.append(label);return el;
    };
    const input=(type,value,attrs={})=>Object.assign(node("input"),{type,value},attrs);
    const name=field("Название",input("text",d.name||spec.label,{maxLength:100}));
    const text=field(d.kind==="table"?"Строки, ячейки через |":"Текст",node("textarea"));
    text.value=d.text||"";text.maxLength=2400;
    if(d.kind==="sign"){
      const icons=node("div",null,"drawing-badges");
      for(const icon of ["★","◆","✓","✕","⇧","⇩","⚑","⚠","😀","🚀","🎯","🐂","🐻","🔥","🔔","💡"])
        icons.append(button(icon,()=>text.value=icon));
      body.append(icons);
    }
    const group=field("Группа",input("text",d.group||"",{maxLength:80}));
    const scope=field("Синхронизация",select(scopes,d.scope||"local",()=>{}));
    const frames=field("Интервалы через запятую",input("text",(d.frames||[]).join(", "),{placeholder:"Все · например 5, 60, D"}));
    const styleFields=node("div",null,"drawing-fields");
    function control(key,label,type,initial,options={}){
      const el=input(type,initial,options);field(label,el,styleFields);
      if(type==="checkbox")el.checked=s[key]??initial;
      else el.value=s[key]??initial;
      el.oninput=()=>{s[key]=type==="number"?el.valueAsNumber:type==="checkbox"?el.checked:el.value};
    }
    function renderStyle(){
      styleFields.replaceChildren();
      control("color","Цвет","color",G.defaultColor);
      control("width","Толщина, px","number",d.kind==="marker"?15:1.6,{step:.1,min:.5,max:24});
      field("Линия",select({solid:"Сплошная",dashed:"Штриховая",dotted:"Пунктирная"},s.dash||"solid",v=>s.dash=v),styleFields);
      control("opacity","Непрозрачность, %","number",100,{min:0,max:100});
      control("fill","Заливка","color",s.color||G.defaultColor);
      control("fillOpacity","Заливка, %","number",14,{min:0,max:100});
      control("font","Шрифт, px","number",d.kind==="sign"?28:12,{min:8,max:72});
      control("bold","Жирный","checkbox",false);
      control("details","Подписи","checkbox",true);
      if(["trend","data","angle","parallel","flat","diverging","regression","fib","extension","fibChannel"].includes(d.kind)){
        control("left","Продлить влево","checkbox",false);control("right","Продлить вправо","checkbox",false);
      }
      if(d.kind==="regression")control("deviation","Отклонения, σ","number",2,{step:.1});
      if(["profile","anchoredProfile"].includes(d.kind)){
        styleFields.append(node("small","Приближение по OHLCV. Объём свечи распределён равномерно от минимума до максимума."));
        control("bins","Число уровней","number",24,{min:4,max:100});
      }
      if(["long","short"].includes(d.kind)){
        control("capital","Капитал","number",10000,{min:0});
        control("risk","Риск, %","number",1,{step:.1,min:0,max:100});
        control("qty","Объём · 0 = авто","number",0,{min:0,step:"any"});
      }
      if(spec.category===1){
        const levels=node("div",null,"drawing-levels");
        const fill=()=>{
          levels.replaceChildren();
          const rows=s.levels??=G.standard(d.kind).map(value=>({value}));
          for(const row of rows){
            const r=node("div"),visible=input("checkbox","",{checked:!row.hidden}),value=input("number",row.value,{step:"any"}),
              ink=input("color",row.color||s.color||G.defaultColor);
            visible.title="Показать уровень";ink.title="Цвет уровня";value.title="Коэффициент";
            value.oninput=()=>row.value=value.valueAsNumber;
            ink.oninput=()=>row.color=ink.value;
            visible.onchange=()=>row.hidden=!visible.checked;
            r.append(visible,value,ink,button("×",()=>{rows.splice(rows.indexOf(row),1);fill()}));levels.append(r);
          }
          levels.append(button("＋ Уровень",()=>{if(rows.length<64)rows.push({value:1});fill()}));
        };
        field("Набор уровней",select({"":"Свой",...Object.fromEntries(Object.keys(G.presets).map(n=>[n,n]))},"",id=>{
          if(id){s.levels=G.presets[id].map(value=>({value}));fill()}
        }),styleFields);
        styleFields.append(levels);fill();
      }
    }
    const templateNames=()=>Object.fromEntries([["","Выбрать"],...[...templates.keys()].map(n=>[n,n])]);
    const preset=field("Шаблон",select(templateNames(),"",id=>{
      if(!templates.has(id))return;
      for(const k of Object.keys(s))delete s[k];
      Object.assign(s,structuredClone(templates.get(id)));renderStyle();
    }));
    const buttons=node("div",null,"drawing-row");
    buttons.append(button("Сохранить стиль",()=>{
      const title=prompt("Имя шаблона")?.trim().slice(0,80);
      if(!title)return;
      if(!templates.has(title))preset.add(new Option(title,title));
      templates.set(title,style(s));preset.value=title;ev("op-tools-change");
    }),button("Удалить шаблон",()=>{
      if(!templates.delete(preset.value))return;
      preset.remove(preset.selectedIndex);ev("op-tools-change");
    }));
    body.append(buttons,styleFields);renderStyle();
    const positions=node("details");positions.append(node("summary","Координаты · время UTC в мс и цена"));
    const points=structuredClone(anchors(d));
    points.forEach((p,i)=>{
      if(spec.n===0&&i!==0&&i!==points.length-1)return;
      const row=node("div",null,"drawing-row");
      const time=input("number",p[0],{step:1}),value=input("number",p[1],{step:"any"});
      time.title=new Date(p[0]).toISOString();value.title="Цена";
      time.oninput=()=>p[0]=time.valueAsNumber;value.oninput=()=>p[1]=value.valueAsNumber;
      row.append(node("span",i+1),time,value);positions.append(row);
    });
    const error=node("small");
    body.append(positions,error);
    const apply=button("Применить",()=>{
      if(!points.every(validPoint)||[...body.querySelectorAll("input[type=number]")].some(n=>!n.value||!n.checkValidity())){
        error.textContent="Проверьте значения полей";return;
      }
      const updated=pin({...d,style:style(s),name:name.value,text:text.value,group:group.value,scope:scope.value,
        frames:frames.value.split(",").map(v=>v.trim()).filter(Boolean)},points);
      save(updated);modal.close();
    });
    apply.className="drawing-apply";modal.append(apply);
  }
  function create(config){
    const {canvas,geometry,context,owner}=config;
    const abort=new AbortController(),signal=abort.signal;
    let selected=new Set(),draft=null,drag=null,ghost=null,pointer=null,tool="cursor",imageId=null;
    let cache=new WeakMap(),view=null,lastKey=null,frame=0;
    const key=()=>JSON.stringify([context()?.symbol,context()?.timeframe]);
    const current=()=>records.filter(d=>belongs(d,context(),owner));
    const settings=()=>config.settings();
    const visible=d=>!d.hidden&&(!d.frames?.length||d.frames.includes(String(context()?.timeframe)));
    const notifySelection=()=>{
      config.selection?.();
      ev("op-tools-selection");
    };
    const report=msg=>config.report?.(msg);
    function rendered(d,g){
      if(g!==view){cache=new WeakMap();view=g}
      if(!cache.has(d)){
        const dataset=seriesKinds.has(d.kind)&&drag?.preview?.has(d.id)?undefined:extra(d,context(),g);
        cache.set(d,G.geometry(d,g,dataset));
      }
      return cache.get(d);
    }
    function paint(c,g){
      if(!g||!g.bars.length)return;
      if(lastKey!==key()){lastKey=key();selected.clear();draft=drag=null}
      c.save();c.beginPath();c.rect(g.left,g.top,g.right-g.left,g.bottom-g.top);c.clip();
      const image=id=>assets.get(id);
      if(!settings().hidden)for(const d of current()){
        if(!visible(d))continue;
        const obj=drag?.preview?.get(d.id)||d;
        const geo=rendered(obj,g),[x,y,u,v]=geo.bounds;
        if(!["level","cross","vertical","hRay","profile","anchoredProfile","vwap"].includes(d.kind)&&
          (u<g.left||v<g.top||x>g.right||y>g.bottom))continue;
        G.paint(c,geo,obj,selected.has(d.id),image);
      }
      if(draft){
        const points=[...draft.points];
        if(ghost)points.push(ghost);
        if(points.length){
          const n=catalog[draft.kind].n;
          while(points.length<n)points.push(points.at(-1));
          const temp=pin(draft,points);
          G.paint(c,G.geometry(temp,g),temp,true,image);
        }
      }
      if(drag?.marquee&&drag.end){
        const [x,y]=drag.start,w=drag.end[0]-x,h=drag.end[1]-y;
        c.fillStyle="#4898ff22";c.strokeStyle="#8ac4ff";c.lineWidth=1;c.setLineDash([5,4]);
        c.fillRect(x,y,w,h);c.strokeRect(x,y,w,h);
      }
      c.restore();
    }
    function refresh(change){
      const ids=new Set(current().map(d=>d.id));
      for(const id of selected)if(!ids.has(id))selected.delete(id);
      config.repaint();if(change)config.changed?.();
    }
    function queue(){
      if(!frame)frame=requestAnimationFrame(()=>{frame=0;config.repaint()});
    }
    function pick(p){
      const g=geometry();if(!g||settings().hidden)return;
      const items=current();
      for(const d of items.toReversed()){
        if(!visible(d))continue;
        const handle=G.hit(rendered(d,g),d,p,selected.has(d.id));
        if(handle!==null)return {d,handle};
      }
    }
    function idsFor(ids,group=true){
      const rows=current();
      const out=new Set(ids==null?rows.map(d=>d.id):typeof ids==="string"?[ids]:ids);
      if(group){
        const names=new Set(rows.filter(d=>out.has(d.id)&&d.group).map(d=>d.group));
        for(const d of rows)if(names.has(d.group))out.add(d.id);
      }
      return out;
    }
    function list(){
      return current().map(d=>({...structuredClone(d),label:d.name||d.text||catalog[d.kind].label,
        selected:selected.has(d.id),visible:visible(d)}));
    }
    function choose(ids){
      selected=new Set(ids);notifySelection();config.repaint();
    }
    const locked=d=>d.locked||settings().locked;
    function selectTool(kind){
      if(!Object.hasOwn(catalog,kind)&&kind!=="cursor")return;
      if(kind==="image"&&!imageId){
        imageFile(id=>{imageId=id;selectTool(kind)},report);return;
      }
      tool=kind;draft=drag=ghost=pointer=null;selected.clear();notifySelection();
      config.selectedTool?.(tool);config.repaint();
    }


    function translate(d,dx,dy,g){
      return pin(d,anchors(d).map(p=>{
        const [x,y]=toScreen(g,p);return toValue(g,[x+dx,y+dy]);
      }));
    }
    function command(action,ids=selected,value){
      const targets=idsFor(ids,!["edit","rename","goto","ungroup"].includes(action));
      const picked=current().filter(d=>targets.has(d.id));
      const first=picked[0],editable=picked.filter(d=>!locked(d));
      if(action==="select")return choose(targets);
      if(action==="goto"&&first){choose(targets);return config.goto?.(first.a[0])}
      if(action==="copy"){clipboard=picked;return}
      if(action==="lock"||action==="hide"){
        const flag=action==="lock"?"locked":"hidden";
        const set=value??!picked.every(d=>d[flag]);
        return commit(records.map(d=>picked.includes(d)?{...d,[flag]:set}:d));
      }
      if(settings().locked)return;
      if(action==="undo")return history(past,future);
      if(action==="redo")return history(future,past);
      if(action==="paste"||action==="duplicate"){
        const groupNames=new Map(),g=geometry();
        const copies=(action==="paste"?clipboard:picked).map(d=>{
          const item={...d,key:key(),id:uid(),owner,locked:false};
          if(d.group){
            if(!groupNames.has(d.group))groupNames.set(d.group,d.group+" · "+item.id.slice(0,4));
            item.group=groupNames.get(d.group);
          }
          return g?translate(item,16,16,g):item;
        });
        if(!copies.length)return;
        selected=new Set(copies.map(d=>d.id));commit(records.concat(copies));notifySelection();return;
      }
      if(!editable.length)return;
      if(action==="edit"){
        properties(editable[0],d=>{
          commit(records.map(old=>old===editable[0]?d:editable.includes(old)?{...old,style:d.style}:old));
        });
        return;
      }
      const set=new Set(editable);
      const rest=records.filter(d=>!set.has(d));
      if(action==="delete"){selected.clear();commit(rest);notifySelection();return}
      if(action==="front")return commit(rest.concat(editable));
      if(action==="back")return commit(editable.concat(rest));
      const name=String(value||"").trim().slice(0,100);
      if(action==="group"&&!name)return;
      commit(records.map(d=>{
        if(!set.has(d))return d;
        switch(action){
          case "rename":return {...d,name};
          case "group":return {...d,group:name};
          case "ungroup":return {...d,group:""};
          case "style":return {...d,style:style({...d.style,...value})};
          case "scope":return {...d,scope:Object.hasOwn(scopes,value)?value:"local"};
          case "nudge":return translate(d,value[0],value[1],geometry());
          default:return d;
        }
      }));
    }
    function add(kind,points,opts={}){
      if(settings().locked||!context()||!Object.hasOwn(catalog,kind))return;
      const d=clean(pin({...opts,id:uid(),key:key(),kind,scope:opts.scope||settings().scope},points),owner);
      if(!d)return;
      settings().hidden=false;selected.clear();
      commit([...records,d]);return d.id;
    }
    function complete(){
      if(!draft)return;
      const {kind,points,text,image,style}=draft;
      draft=ghost=null;
      if(points.length>=Math.max(1,catalog[kind].n)&&(catalog[kind].n!==-1||points.length>=2))
        add(kind,points,{text,image,style});
      if(!settings().repeat||kind==="image"){imageId=null;selectTool("cursor")}
      else config.repaint();
    }
    function point(e,snap=true){
      const g=geometry(),b=canvas.getBoundingClientRect();
      const p=[e.clientX-b.left,e.clientY-b.top];
      const raw=toValue(g,[clamp(p[0],g.left,g.right),clamp(p[1],g.top,g.bottom)]);
      const i=clamp(Math.round(G.locate(g,raw[0])),g.start,g.end-1),bar=g.bars[i];
      const mode=settings().magnet===true?"strong":settings().magnet;
      if(snap&&!e.altKey&&mode&&mode!=="off"){
        const prices=[bar.open,bar.high,bar.low,bar.close];
        for(const layer of g.snapLayers||[]){
          if(!layer.hiddenLine&&layer.values&&!["fill","bgcolor","barcolor"].includes(layer.kind))
            prices.push(layer.values[i]);
        }
        let best=mode==="strong"?Infinity:9;
        for(const price of prices){
          if(!Number.isFinite(price))continue;
          const delta=Math.abs(g.y(price)-p[1]);
          if(delta<best){best=delta;raw[0]=bar.time;raw[1]=price}
        }
      }
      return {p,raw,i,bar,inside:p[0]>=g.left&&p[0]<=g.right&&p[1]>=g.top&&p[1]<=g.bottom};
    }
    function begin(kind,raw){
      let text;
      if(textKinds.has(kind)){
        text=prompt(kind==="table"?"Таблица · строки через перенос, ячейки через |":"Текст",kind==="table"?"Цена | Объём\n100 | 250":"")?.slice(0,2400);
        if(!text)return selectTool("cursor");
      }else if(kind==="sign"){
        const popup=dialog("Знак, эмодзи и иконки");
        const icons=node("div",null,"drawing-badges");
        for(const icon of ["★","◆","✓","✕","⇧","⇩","⚑","⚠","😀","🚀","🎯","🐂","🐻","🔥","🔔","💡"])
          icons.append(button(icon,()=>{popup.close();add(kind,[raw],{text:icon});if(!settings().repeat)selectTool("cursor")}));
        popup.append(icons);return;
      }
      draft={kind,points:[raw],text,image:imageId,style:settings().ink?{color:settings().ink}:undefined};
      if(catalog[kind].n===1)complete();
    }
    function menu(d,e){
      if(!selected.has(d.id))choose(idsFor([d.id]));
      const m=dialog(d.name||catalog[d.kind].label,[e.clientX,e.clientY]);
      const act=(label,key,value,disabled=false)=>{
        const b=button(label,()=>{m.close();command(key,selected,typeof value==="function"?value():value)});
        b.disabled=disabled;m.append(b);
      };
      act("Свойства","edit",null,locked(d));
      act("Копировать","copy");act("Вставить","paste",null,!clipboard.length);
      act("Дублировать","duplicate");act("На передний план","front");act("На задний план","back");
      if(selected.size>1)act("Сгруппировать","group",()=>prompt("Название группы","Группа"));
      if(d.group)act("Разгруппировать","ungroup");
      act(d.locked?"Разблокировать":"Заблокировать","lock",!d.locked);
      act("Скрыть","hide",true);act("Удалить","delete",null,locked(d));
      m.append(select(scopes,d.scope||"local",value=>{m.close();command("scope",selected,value)}));
    }
    function down(e){
      if(!config.enabled()||!geometry()||e.button!==0||pointer||e.pointerType==="touch"&&!e.isPrimary)return;
      config.focus?.();
      const {inside,p,raw}=point(e);if(!inside)return;
      const match=tool==="cursor"?pick(p):null;
      if(!match&&tool==="cursor"&&!e.shiftKey){
        if(selected.size)choose([]);
        return;
      }
      e.stopImmediatePropagation();e.preventDefault();
      if(tool!=="cursor"){
        if(settings().locked)return;
        if(!draft){begin(tool,raw);if(!draft)return}
        else draft.points.push(raw);
        ghost=null;
      }else if(match){
        const {d,handle}=match,group=idsFor([d.id]);
        if(e.shiftKey||e.ctrlKey||e.metaKey){
          const next=new Set(selected);
          for(const id of group)if(next.has(id))next.delete(id);else next.add(id);
          choose(next);return;
        }
        if(!selected.has(d.id))choose(group);
        if(locked(d))return;
        drag={d,handle,start:p,original:current().filter(item=>selected.has(item.id)&&!locked(item))};
      }else drag={start:p,marquee:true};
      pointer={id:e.pointerId,p};canvas.setPointerCapture(e.pointerId);config.repaint();
    }
    function move(e){
      if(!config.enabled()||!geometry()||pointer&&pointer.id!==e.pointerId)return;
      if(!pointer&&!draft)return;
      const {p,raw}=point(e),g=geometry();
      if(draft){
        if(catalog[draft.kind].n===0&&pointer){
          draft.points.push(raw);
          if(draft.points.length>3000)draft.points=draft.points.filter((_,i)=>!(i%2));
        }else ghost=raw;
      }else if(drag?.marquee)drag.end=p;
      else if(drag){
        const {handle,d,start,original}=drag;
        drag.preview=new Map();
        if(handle>=0){
          const pts=anchors(d).slice();pts[handle]=raw;drag.preview.set(d.id,pin(d,pts));
        }else for(const item of original)drag.preview.set(item.id,translate(item,p[0]-start[0],p[1]-start[1],g));
      }
      queue();
    }
    function up(e){
      if(!pointer||pointer.id!==e.pointerId)return;
      const first=pointer.p;pointer=null;
      if(!geometry())return selectTool("cursor");
      const {p,raw}=point(e);
      if(draft){
        const n=catalog[draft.kind].n;
        if(n===0||dist(first,p)>3&&draft.points.length<n)draft.points.push(raw);
        ghost=null;
        if(n>=0&&draft.points.length>=n)complete();
        else config.repaint();
      }
      if(drag?.marquee){
        const ids=[];
        for(const d of current()){
          if(!visible(d))continue;
          const [l,t,r,b]=rendered(d,geometry()).bounds;
          if(l<=Math.max(first[0],p[0])&&r>=Math.min(first[0],p[0])&&t<=Math.max(first[1],p[1])&&b>=Math.min(first[1],p[1]))ids.push(d.id);
        }
        drag=null;choose(idsFor(ids));return;
      }
      const changes=drag?.preview;drag=null;
      if(changes&&dist(first,p)>1)commit(records.map(d=>changes.get(d.id)||d));
      config.repaint();
    }
    const listen=(target,type,fn)=>target.addEventListener(type,fn,{capture:true,signal});
    listen(canvas,"pointerdown",down);listen(canvas,"pointermove",move);listen(canvas,"pointerup",up);
    for(const event of ["pointercancel","lostpointercapture"])listen(canvas,event,e=>{
      if(pointer?.id===e.pointerId){pointer=null;selectTool("cursor")}
    });
    listen(canvas,"dblclick",e=>{
      if(!config.enabled()||!geometry())return;
      if(draft&&catalog[draft.kind].n===-1){
        e.stopImmediatePropagation();
        const a=draft.points;
        if(a.length>=3&&dist(toScreen(geometry(),a.at(-1)),toScreen(geometry(),a.at(-2)))<3)a.pop();
        complete();return;
      }
      const match=pick(point(e).p);
      if(match){e.stopImmediatePropagation();command("edit",[match.d.id])}
    });
    listen(canvas,"contextmenu",e=>{
      if(!config.enabled()||!geometry())return;
      const hit=point(e);if(!hit.inside)return;
      e.preventDefault();e.stopImmediatePropagation();config.focus?.();
      const match=pick(hit.p);
      if(match)menu(match.d,e);
      else if(config.contextMenu)config.contextMenu(e,hit);
      else{
        const m=dialog("График",[e.clientX,e.clientY]);
        m.append(button("Провести уровень",()=>{add("level",[hit.raw]);m.close()}),
          button("Вставить",()=>{command("paste");m.close()}));
      }
    });
    listen(window,"keydown",e=>{
      if(!config.enabled()||config.active?.()===false||e.defaultPrevented||
        e.target.closest?.("input,textarea,select,[contenteditable=true],.CodeMirror,.cm-editor")||
        [...document.querySelectorAll("dialog[open]")].some(m=>m.id!=="op-desk"))return;
      const key=e.code?.replace(/^Key/,"")||e.key.toUpperCase();
      const ctrl=e.metaKey||e.ctrlKey;
      const action=ctrl?({Z:e.shiftKey?"redo":"undo",Y:"redo",C:"copy",V:"paste",D:"duplicate",A:"select"})[key]:null;
      const shortcut=e.altKey&&!ctrl?Object.values(catalog).find(v=>v.shortcut===key):null;
      if(shortcut)selectTool(shortcut.kind);
      else if(e.key==="Escape")selectTool("cursor");
      else if(e.key==="Enter"&&draft&&catalog[draft.kind].n===-1)complete();
      else if(e.key==="Delete"&&selected.size)command("delete");
      else if(action){
        if(action==="copy"&&!selected.size||action==="paste"&&!clipboard.length)return;
        command(action,action==="select"?null:selected);
      }else if(selected.size&&e.key.startsWith("Arrow")){
        const delta=e.shiftKey?10:1;
        command("nudge",selected,[e.key==="ArrowLeft"?-delta:e.key==="ArrowRight"?delta:0,e.key==="ArrowUp"?-delta:e.key==="ArrowDown"?delta:0]);
      }else return;
      e.preventDefault();e.stopImmediatePropagation();
    });
    const editor={paint,refresh,objects:list,command,add,selectTool,tool:()=>tool,selected:()=>[...selected],
      invalidate(d){cache.delete(d);queue()},
      destroy(){abort.abort();cancelAnimationFrame(frame);editors.delete(editor)}};
    editors.add(editor);return editor;
  }
  return {create,replace,objects,resources,loadResources,notify,button,node,dialog,select,scopes,magnets,
    canUndo:()=>!!past.length,canRedo:()=>!!future.length,hasClipboard:()=>!!clipboard.length};
})();
