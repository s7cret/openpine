/* One CodeMirror document per tab. Docking changes the host geometry only.
 * A future detached host can use the same attach() and state() boundary. */
(() => {
  const root=$('op-shell'),host=$('op-code'),editor=$('op-editor'),bar=$('ide-bar');
  const shell=opShell, ide=opIDE;
  const node=(tag,text,cls)=>{
    const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;
  };
  function button(label,fn,title=label) {
    const b=node('button',label);b.type='button';b.title=title;b.setAttribute('aria-label',title);
    b.onclick=()=>shell.guard(fn);return b;
  }
  function selectBox(label,items){
    const s=node('select');s.setAttribute('aria-label',label);
    for(const [v,title] of items)s.add(new Option(title,v));
    return s;
  }
  let prefs={position:'bottom',width:520,consoleHeight:135,console:false,minimap:false,wrap:false};
  const layoutBox=selectBox('Расположение редактора',[['bottom','Снизу'],['right','Справа'],['full','На весь экран']]);
  const wrap=button('↩',()=>{prefs.wrap=!prefs.wrap;apply();},'Перенос строк');
  const mapButton=button('▥',()=>{prefs.minimap=!prefs.minimap;apply();},'Миникарта');
  const monitor=button('>_',()=>showConsole(!prefs.console),'Консоль Pine');
  const badge=button('',()=>showConsole(true),'Результат проверки');
  monitor.id='op-console-toggle';badge.id='op-check-status';
  bar.prepend(monitor,badge,layoutBox,wrap,mapButton);
  const canvas=node('canvas');canvas.id='op-minimap';canvas.title='К строке';
  host.append(canvas);
  const output=node('section');output.id='op-console';output.hidden=true;
  const grip=node('div',null,'console-grip');
  grip.title='Высота консоли';grip.tabIndex=0;
  const tools=node('div',null,'console-tools'), lines=node('div',null,'console-lines');
  const level=selectBox('Уровень',[['','Все уровни'],['info','Info'],['warning','Warning'],['error','Error']]);
  const script=selectBox('Скрипт',[['','Все скрипты']]);
  const search=node('input');search.type='search';search.placeholder='Поиск сообщений';search.setAttribute('aria-label',search.placeholder);
  const counter=node('small'),previous=button('←',()=>{page--;render();}),next=button('→',()=>{page++;render();});
  const exportButton=button('↓ CSV',download,'Скачать отфильтрованные сообщения');
  tools.append(script,level,search,previous,counter,next,exportButton,button('Очистить',clear),button('×',()=>showConsole(false),'Закрыть консоль'));
  output.append(grip,tools,lines);bar.before(output);
  const history=new Map();
  let page=0, frame=0, last='', inEditor=false;
  const clamp=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
  function height(){
    const available=Math.max(60,editor.clientHeight-bar.offsetHeight-editor.firstElementChild.offsetHeight-44);
    output.style.height=clamp(prefs.consoleHeight,60,available)+'px';
  }
  function attach(position) {
    root.dataset.editor=(inEditor?position:'bottom');
    root.style.setProperty('--editor-width',prefs.width+'px');
    $('op-split').setAttribute('aria-orientation',inEditor&&position==='right'?'vertical':'horizontal');
    requestAnimationFrame(()=>{height();ide.refresh();map();window.opChartRefresh?.();});
  }
  function layout(position) {
    if(!['bottom','right','full'].includes(position))return;
    prefs.position=position;shell.dock('editor');apply();
  }
  layoutBox.onchange=()=>layout(layoutBox.value);
  function apply(save=true) {
    layoutBox.value=prefs.position;
    canvas.hidden=!prefs.minimap;
    output.hidden=!prefs.console;
    for(const [b,on] of [[mapButton,prefs.minimap],[wrap,prefs.wrap],[monitor,prefs.console]])b.setAttribute('aria-pressed',String(on));
    if(ide.editor()?.getOption('lineWrapping')!==prefs.wrap)ide.editor()?.setOption('lineWrapping',prefs.wrap);
    attach(prefs.position);
    if(save)shell.later();
  }
  function restore(p={}) {
    if(p&&typeof p==='object'){
      if(['bottom','right','full'].includes(p.position))prefs.position=p.position;
      for(const field of ['wrap','minimap','console'])prefs[field]=p[field]===true;
      if(Number.isFinite(p.width))prefs.width=clamp(p.width,280,3000);
      if(Number.isFinite(p.consoleHeight))prefs.consoleHeight=clamp(p.consoleHeight,60,1500);
    }
    apply(false);
  }
  function docked(id){inEditor=id==='editor';apply(false);}
  function drag(handle,callback,enabled=()=>true){
    let active=null;
    handle.addEventListener('pointerdown',e=>{
      if(!enabled())return;
      e.stopImmediatePropagation();e.preventDefault();
      active=e.pointerId;handle.setPointerCapture(active);
    },true);
    handle.addEventListener('pointermove',e=>{
      if(active!==e.pointerId)return;
      e.stopImmediatePropagation();callback(e);shell.later();
    },true);
    handle.addEventListener('lostpointercapture',()=>{active=null;});
  }
  const split=$('op-split'),right=()=>inEditor&&prefs.position==='right'&&innerWidth>720;
  const updateWidth=n=>{prefs.width=clamp(n,285,Math.max(285,$('op-bottom').parentElement.clientWidth-180));attach('right');};
  drag(split,e=>updateWidth($('op-bottom').getBoundingClientRect().right-e.clientX),right);
  split.addEventListener('keydown',e=>{
    if(!right()||!['ArrowLeft','ArrowRight'].includes(e.key))return;
    e.preventDefault();updateWidth(prefs.width+(e.key==='ArrowLeft'?20:-20));shell.later();
  });
  const updateHeight=n=>{prefs.consoleHeight=clamp(n,60,editor.clientHeight);height();shell.later();};
  drag(grip,e=>updateHeight(output.getBoundingClientRect().bottom-e.clientY));
  grip.onkeydown=e=>{if(['ArrowUp','ArrowDown'].includes(e.key))updateHeight(output.offsetHeight+(e.key==='ArrowUp'?15:-15));};
  new ResizeObserver(()=>{height();map();}).observe(editor);
  function map(){
    if(!prefs.minimap||frame)return;
    frame=requestAnimationFrame(()=>{
      frame=0;
      const cm=ide.editor(),h=canvas.clientHeight,w=canvas.clientWidth;
      if(!cm||!h||!w)return;
      canvas.height=h;canvas.width=w;
      const ctx=canvas.getContext('2d'),n=cm.lineCount(),step=Math.max(1,Math.floor(n/h));
      ctx.fillStyle='#648ba6';
      for(let i=0;i<n;i+=step){
        const text=cm.getLine(i);
        ctx.fillRect(text.search(/\S/),i*h/n,Math.min(w,text.trim().length),Math.min(2,Math.max(1,h/n*.6)));
      }
      const scroll=cm.getScrollInfo();
      ctx.fillStyle='#86c7ff36';ctx.fillRect(0,h*scroll.top/scroll.height,w,h*scroll.clientHeight/scroll.height);
    });
  }
  canvas.onclick=e=>ide.goto(1+Math.floor(e.offsetY/canvas.clientHeight*ide.editor().lineCount()));
  function toggle(line) {
    const doc=shell.current(),cm=ide.editor();
    const before=cm.lineInfo(line-1)?.gutterMarkers?.breakpoints;
    cm.setGutterMarker(line-1,'breakpoints',before?null:node('span','●','ide-stop'));
    persistStops(doc,cm);shell.later();
  }
  function persistStops(doc,cm) {
    const stops=[];
    cm.eachLine(l=>{if(l.gutterMarkers?.breakpoints)stops.push(cm.getLineNumber(l)+1);});
    doc.stops=stops;return stops;
  }
  function select(doc,cm) {
    if(Array.isArray(doc.stops))for(const line of doc.stops)
      if(Number.isInteger(line)&&line>0&&line<=cm.lineCount())cm.setGutterMarker(line-1,'breakpoints',node('span','●','ide-stop'));
    cm.setOption('lineWrapping',prefs.wrap);map();
  }
  function status(text,error=false) {
    badge.textContent=text;badge.classList.toggle('bad',error);
    badge.title=text;
  }
  function diagnostics(ds,text,name) {
    const error=ds.some(d=>d.severity!=='warning');
    status(ds.length?'Диагностика · '+ds.length:'✓ Проверено',error);
    const rows=ds.map(d=>({level:d.severity==='warning'?'warning':'error',time:Date.now(),
      line:d.span?.line,column:d.span?.column,message:[d.code,d.message].filter(Boolean).join(' · ')}));
    const key='draft:'+name;
    if(rows.length)add(key,{source_name:name,source:text},rows);
    else {history.delete(key);render();}
  }
  function add(id,source,rows){
    history.delete(id);
    history.set(id,{source,rows});
    while(history.size>20||[...history.values()].reduce((s,v)=>s+v.rows.length,0)>10000)history.delete(history.keys().next().value);
    page=0;render();
  }
  function clear(){history.clear();page=0;render();}
  function showConsole(on=true){
    if(on){
      shell.dock('editor');
      if(prefs.position==='bottom'&&editor.clientHeight<280)shell.split(Math.max(340,innerHeight*.45));
    }
    prefs.console=on;apply();render();
  }
  function rows(){
    const q=search.value.toLowerCase();
    return [...history.entries()].reverse().flatMap(([id,entry])=>
      script.value&&script.value!==id?[]:entry.rows.filter(r=>(!level.value||level.value===r.level)&&
        (!q||r.message.toLowerCase().includes(q))).map(r=>({...r,id,source:entry.source})));
  }
  async function jump(row){
    if(row.source?.source!=null&&row.source.source!==$('source').value)
      await shell.addTab(row.source.source_name,row.source.source);
    if(row.line)ide.goto(row.line,row.column);
    if(row.bar!=null&&row.id===resultJob)window.opJump(row.bar);
  }
  function render(){
    if(!prefs.console)return;
    const before=script.value;
    script.replaceChildren(new Option('Все скрипты',''));
    for(const [id,value] of [...history].reverse())script.add(new Option(
      (value.source?.source_name||'Pine')+' · '+(id.startsWith('draft:')?'проверка':id.slice(0,7)),id));
    if(history.has(before))script.value=before;
    const data=rows();
    page=clamp(page,0,Math.max(0,Math.ceil(data.length/100)-1));
    previous.disabled=!page;next.disabled=(page+1)*100>=data.length;
    counter.textContent=data.length?(page*100+1)+'–'+Math.min((page+1)*100,data.length)+' / '+data.length:'0';
    exportButton.disabled=!data.length;
    lines.replaceChildren();
    for(const row of data.slice(page*100,(page+1)*100)){
      const line=node('div',null,'console-row '+row.level);
      const time=row.time==null?'—':new Date(row.time).toISOString().replace('T',' ').slice(0,19);
      const pos=(row.source?.source_name||'Pine')+(row.line?' · '+row.line+':'+row.column:'')+(row.bar!=null?' · #'+row.bar:'');
      line.append(node('time',time+' UTC'),node('b',row.level),button(pos,()=>jump(row)),node('code',row.message));
      if(row.line)line.append(button('F1',()=>lookup(row),'Справочник по строке'));
      lines.append(line);
    }
    if(!data.length)lines.textContent='Нет сообщений. Журнал log.* доступен для запусков Pine v5–v6 в этом сеансе сервера.';
  }
  function lookup(row){
    const text=row.source?.source?.split('\n')[row.line-1]||'';
    const name=text.slice((row.column||1)-1).match(/[\w.]+/)?.[0]||'';
    return opReference.open(name,Number(row.source?.source?.match(/\/\/@version=(\d)/)?.[1])||1);
  }
  for(const control of [search,level,script])control.oninput=()=>{page=0;render();};
  function download(){
    const cells=v=>'"'+String(v??'').replace(/^(?=\s*[=+@-])/,"'").replaceAll('"','""')+'"';
    const csv=rows().map(r=>[r.id,r.source?.source_name,r.time,r.bar,r.line,r.column,r.level,r.message].map(cells).join(','));
    const a=node('a');a.download='pine-log.csv';
    a.href=URL.createObjectURL(new Blob(['\ufeffjob,source,time_ms,bar,line,column,level,message\r\n'+csv.join('\r\n')],{type:'text/csv;charset=utf-8'}));
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  }

  async function load(id) {
    if(!id||id===last)return;
    last=id;
    try{
      const data=await api('/api/jobs/'+id+'/pine-log');
      if(data.truncated)data.rows.push({level:'warning',message:'Достигнут предел журнала. Показана часть сообщений.'});
      if(data.rows.length) {
        add(id,data.source,data.rows);
        monitor.textContent='>_ '+data.rows.length;
      } else monitor.textContent='>_';
    }catch(error){last='';shell.msg(error.message,true);}
  }
  window.addEventListener('op-chart',e=>{if(!root.hidden)load(e.detail.jobId);});
  new MutationObserver(()=>{
    if(!root.hidden&&!$('diagnostics').hidden&&job)load(job);
  }).observe($('diagnostics'),{attributes:true,attributeFilter:['hidden']});
  $('source').addEventListener('input',map);
  function menu(event,pos,name) {
    const box=node('div',null,'editor-menu');
    const actions=[['Справочник Pine · F1',()=>opReference.open(name)],['Подсказки',ide.complete],
      ['К определению · F12',ide.definition],['Точка останова · F9',()=>toggle(pos.line+1)],
      ['Проверить',()=>ide.lint()],['Команды',()=>opStudio.open('commands')]];
    ide.editor().setCursor(pos);
    for(const [label,fn] of actions)box.append(button(label,()=>{box.remove();return fn();}));
    document.body.append(box);
    box.style.left=Math.max(0,Math.min(event.clientX,innerWidth-box.offsetWidth))+'px';
    box.style.top=Math.max(0,Math.min(event.clientY,innerHeight-box.offsetHeight))+'px';
    box.onkeydown=e=>{if(e.key==='Escape')box.remove();};
    box.firstChild.focus();
    document.addEventListener('pointerdown',e=>{if(!box.contains(e.target))box.remove();},{once:true,capture:true});
  }
  document.addEventListener('keydown',e=>{
    if(root.hidden||document.querySelector('dialog[open]'))return;
    if(e.key==='Escape'&&inEditor&&prefs.position==='full'&&$('op-manual').hidden)layout('bottom');
    if(e.key==='F9'&&inEditor){e.preventDefault();toggle(ide.editor().getCursor().line+1);}
    if((e.ctrlKey||e.metaKey)&&e.code==='Backquote'){e.preventDefault();showConsole(!prefs.console);}
  });
  window.opEditor={layout,restore,select,docked,toggle,status,diagnostics,map,menu,persistStops,console:showConsole,
    check:()=>ide.lint(),state:()=>({...prefs})};
  if(ide.editor()){select(shell.current(),ide.editor());docked(editor.hidden?'':'editor');}
})();
