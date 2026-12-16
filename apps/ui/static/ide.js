/* Pine language support for the offline CodeMirror distribution. */
(()=>{
"use strict";
const src=$("source"),host=$("op-code"),cache=new Map(),docs=new WeakMap();
const bar=document.createElement("div"),hint=document.createElement("span");
bar.id="ide-bar";bar.append(hint);host.after(bar);
let cm,current,ref={},suppress=false,marks=[],timer,seq=0,version=0,valid="";
const pineVersion=()=>Number(src.value.match(/^\s*\/\/@version\s*=\s*([1-6])\b/m)?.[1]||1);
const dictionary={
 plot:"Выводит числовой ряд на график",close:"Цена закрытия текущего бара",open:"Цена открытия",
 high:"Максимум бара",low:"Минимум бара",volume:"Объём",time:"Время открытия в миллисекундах UTC",
 "strategy.entry":"Размещает заявку на вход","strategy.exit":"Определяет условия выхода из позиции",
 "request.security":"Вычисляет выражение в запрошенном контексте",input:"Создаёт параметр скрипта",
 var:"Сохраняет значение между барами",varip:"Сохраняет значение между обновлениями бара",
 ema:"Экспоненциальное скользящее среднее",sma:"Простое скользящее среднее",rsi:"Индекс относительной силы"
};
function help(name){
 const rows=Object.hasOwn(ref,name)?ref[name]:[],desc=Object.hasOwn(dictionary,name)?dictionary[name]:Object.hasOwn(dictionary,name.split(".").pop())?dictionary[name.split(".").pop()]:"";
 return [desc,...rows.map(r=>r.signature+(r.kind?" · "+r.kind:""))].filter(Boolean).join("\n");
}
async function resolve(){
 const v=pineVersion();
 if(version===v)return;
 version=v;ref=Object.create(null);
 try{
 if(!cache.has(v))cache.set(v,api("/api/studio/reference/"+v));
 const data=await cache.get(v);
 if(v!==version)return;
 ref=Object.create(null);
 for(const row of data)(ref[row.name]??=[]).push(row);
 if(cm){cm.setOption("mode","openpine");info()}
 }catch(e){cache.delete(v);version=0;hint.textContent=e.message}
}
CodeMirror.defineMode("openpine",()=>({
 token(s){
 if(s.eatSpace())return null;
 if(s.match(/\/\/.*/))return s.current().startsWith("//@")?"meta":"comment";
 if(s.match(/"(?:[^"\\]|\\.)*"?|'(?:[^'\\]|\\.)*'?/))return "string";
 if(s.match(/#[a-fA-F0-9]{6,8}|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?/))return "number";
 if(s.match(/[a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*)*/)){
 const word=s.current();
 if(/^(if|else|for|to|by|while|switch|break|continue|var|varip|return|export|import|type|method|enum|and|or|not|in|const|series|simple)$/.test(word))return "keyword";
 if(/^(true|false|na)$/.test(word))return "atom";
 return Object.hasOwn(ref,word)?"builtin":s.match(/^\s*\(/,false)?"def":"variable";
 }
 s.next();return "operator";
 },fold:"indent",lineComment:"//"
}));
function symbol(position){
 if(!cm)return "";
 const p=position||cm.getCursor(),line=cm.getLine(p.line),a=line.slice(0,p.ch);
 const name=(a.match(/[@\w.]+$/)?.[0]||"")+(line.slice(p.ch).match(/^[@\w.]+/)?.[0]||"");
 if(name)return name;
 return cm.getTokenAt({line:p.line,ch:Math.min(line.length,p.ch+1)}).string.trim();
}
const signature=document.createElement("aside");
signature.id="ide-signature";signature.hidden=true;host.append(signature);
function activeArgument(p){
 const before=cm.getRange({line:Math.max(0,p.line-12),ch:0},p);
 const clean=before.replace(/"(?:[^"\\]|\\.)*"?|'(?:[^'\\]|\\.)*'?|\/\/[^\n]*/g,m=>" ".repeat(m.length));
 let depth=0,commas=0;
 for(let i=clean.length-1;i>=0;i--){
  const ch=clean[i];
  if(")]".includes(ch))depth++;
  if("([".includes(ch)){
   if(depth){depth--;continue;}
   if(ch==="[")return;
   const name=clean.slice(0,i).match(/([\w.]+)\s*$/)?.[1];
   const rows=ref[name];
   if(!Array.isArray(rows))return;
   const named=clean.slice(i+1).split(",").at(-1).match(/^\s*(\w+)\s*=(?!=)/)?.[1];
   return {name,rows,commas,named};
  }
  if(ch===","&&!depth)commas++;
 }
}
function parameterHint(p){
 signature.hidden=true;
 if(!cm.hasFocus()||cm.state.completionActive)return;
 const call=activeArgument(p);
 if(!call)return;
 signature.replaceChildren();
 for(const r of call.rows.slice(0,8)){
  const row=document.createElement("div"),i=r.signature.indexOf("("),end=r.signature.lastIndexOf(")");
  if(i<0)continue;
  row.append(r.signature.slice(0,i+1));
  r.signature.slice(i+1,end).split(", ").forEach((part,index)=>{
    const text=document.createElement((call.named?part.replace(/^\[/,"").startsWith(call.named+":"):index===call.commas)?"b":"span");
    text.textContent=part;
    if(index)row.append(", ");
    row.append(text);
  });
  row.append(r.signature.slice(end));signature.append(row);
 }
 const pos=cm.cursorCoords(null,"window"),hostRect=host.getBoundingClientRect();
 if(!signature.children.length||pos.bottom<hostRect.top||pos.top>hostRect.bottom)return;
 signature.hidden=false;
 signature.style.left=Math.max(2,Math.min(pos.left-hostRect.left,hostRect.width-signature.offsetWidth-5))+"px";
 signature.style.top=(pos.bottom+signature.offsetHeight<hostRect.bottom?pos.bottom-hostRect.top:Math.max(0,pos.top-hostRect.top-signature.offsetHeight))+"px";
}
function info(){
 if(!cm)return;
 const p=cm.getCursor(),s=cm.getLine(p.line).slice(0,p.ch);
 const word=help(symbol())?symbol():s.match(/([\w.]+)\([^()]*$/)?.[1];
 const text=help(word||"");
 hint.textContent="v"+version+"  ·  "+(p.line+1)+":"+(p.ch+1)+"  "+(text.replaceAll("\n","   |   ")||valid);
 hint.title=text||valid;
 parameterHint(p);
}
function definitions(){
 const defs=new Map();
 cm.eachLine(l=>{
 const m=l.text.match(/^\s*(?:(?:export|method|varip|var|const|simple|series|float|int|bool|string|color)\s+)*([a-zA-Z_]\w*)\s*(?:\([^)]*\)\s*=>|=(?!=))/);
 if(m&&!defs.has(m[1]))defs.set(m[1],cm.getLineNumber(l));
 });return defs;
}
function complete(){
 cm.showHint({completeSingle:false,hint:ed=>{
 const to=ed.getCursor(),part=ed.getLine(to.line).slice(0,to.ch).match(/[\w.]*$/)[0];
 const names=new Set([...definitions().keys(),...Object.keys(ref)]);
 const list=[...names].filter(n=>n.toLowerCase().startsWith(part.toLowerCase())).slice(0,120)
 .map(text=>({text,displayText:help(text).split("\n").find(x=>x.startsWith(text))||text}));
 return {from:CodeMirror.Pos(to.line,to.ch-part.length),to,list};
 }});
}
function goto(line,column=1){
 opShell.dock("editor");cm.refresh();
 const p=CodeMirror.Pos(Math.max(0,line-1),Math.max(0,column-1));
 cm.setCursor(p);cm.scrollIntoView(p,60);cm.focus();
}
function definition(){
 const name=symbol(),dest=definitions().get(name);
 if(dest!==undefined)goto(dest+1);
 else opShell.msg(help(name)||"Определение не найдено");
}
function diagnose(ds=[],publish=true){
 marks.forEach(m=>m.clear());marks=[];
 if(!cm)return;
 cm.clearGutter("problems");
 for(const d of ds){
 const p=d.span;if(!p?.line||p.line>cm.lineCount())continue;
 const l=p.line-1,c=Math.max(0,(p.column||1)-1),dot=document.createElement("button");
 dot.className="ide-error";dot.textContent="!";dot.title=d.message;dot.onclick=()=>goto(p.line,p.column);
 cm.setGutterMarker(l,"problems",dot);
 marks.push(cm.markText({line:l,ch:c},{line:l,ch:Math.max(c+1,(p.end_column||c+2)-1)},{className:"ide-issue",title:d.message}));
 }
 valid=ds[0]?.message||"Синтаксис проверен";info();
 if(publish)window.opEditor?.diagnostics(ds,src.value,sourceName);
}
let inflight=null;
async function check(text,name){
 if(inflight){
 const current=inflight;
 if(current.text===text&&current.name===name)return current.promise;
 try{await current.promise}catch{}
 return check(text,name);
 }
 const req={text,name,promise:api("/api/compile",{source:text,source_name:name})};
 inflight=req;
 try{return await req.promise}finally{if(inflight===req)inflight=null}
}
function lint(){
 clearTimeout(timer);
 const ticket=++seq,text=src.value,name=sourceName;
 diagnose([],false);
 valid=!text.trim()?"Пустой скрипт":new TextEncoder().encode(text).length>65536?"Превышено 64 КиБ":"Проверка…";info();
 window.opEditor?.status(valid);
 if(valid!=="Проверка…")return;
 timer=setTimeout(async function verify(){
 if(ticket!==seq||!cm)return;
 if(busy){timer=setTimeout(verify,450);return;}
 try{
 const data=await check(text,name);
 if(ticket===seq&&cm&&text===src.value)diagnose(data.diagnostics||[]);
 }catch(e){if(ticket===seq&&cm){valid=e.message;info();window.opEditor?.status(valid)}}
 },1100);
}
function sync(){
 if(!cm||suppress)return;
 if(cm.getValue()!==src.value){
 suppress=true;cm.setValue(src.value);suppress=false;
 }
 resolve();lint();
}
function select(doc){
 if(!cm||!doc)return;
 suppress=true;
 let d=docs.get(doc);
 if(!d||d.getValue()!==src.value){d=new CodeMirror.Doc(src.value,"openpine");docs.set(doc,d)}
 if(cm.getDoc()!==d)cm.swapDoc(d);
 current=doc;
 window.opEditor?.select(doc,cm);
 cm.setCursor(cm.posFromIndex(doc.at||0));cm.scrollTo(0,doc.top||0);suppress=false;
 resolve();lint();cm.refresh();
}
function mount(){
 if(cm)return;
 cm=CodeMirror(host,{value:src.value,mode:"openpine",lineNumbers:true,matchBrackets:true,autoCloseBrackets:true,
 indentUnit:4,tabSize:4,foldGutter:true,gutters:["breakpoints","problems","CodeMirror-linenumbers","CodeMirror-foldgutter"],
 extraKeys:{"Ctrl-Space":complete,"F12":definition,"Alt-F":ed=>ed.foldCode(ed.getCursor()),
 "Ctrl-F":"findPersistent","Ctrl-H":"replace","Ctrl-G":"jumpToLine",
 "Tab":ed=>ed.somethingSelected()?ed.indentSelection("add"):ed.replaceSelection("    "),"Shift-Tab":"indentLess"}});
 host.classList.add("enhanced");
 cm.setOption("readOnly",src.readOnly);
 cm.on("change",()=>{
 if(suppress)return;
 src.value=cm.getValue();src.dispatchEvent(new Event("input",{bubbles:true}));
 });
 cm.on("inputRead",(_,c)=>{if(!suppress&&!cm.state.completionActive&&c.origin==="+input"&&c.text[0]===".")complete()});
 cm.on("cursorActivity",info);
 cm.on("blur",()=>{signature.hidden=true});
 cm.on("scroll",()=>{signature.hidden=true;window.opEditor?.map()});
 cm.on("keydown",(_,e)=>{if(e.key==="Escape")signature.hidden=true;});
 cm.on("mousedown",(ed,e)=>{
  if(!(e.ctrlKey||e.metaKey))return;
  const name=symbol(ed.coordsChar({left:e.clientX,top:e.clientY},"window"));
  if(!name)return;
  e.preventDefault();e.stopPropagation();opShell.guard(()=>window.opReference.open(name));
 });
 cm.on("gutterClick",(_,l,g)=>{if(g==="problems")goto(l+1);else if(g==="breakpoints"||g==="CodeMirror-linenumbers")window.opEditor?.toggle(l+1)});
 cm.getWrapperElement().onmouseover=e=>{if(e.target.classList.contains("cm-builtin"))e.target.title=help(e.target.textContent)};
 cm.getWrapperElement().addEventListener("keydown",e=>{
 if(e.ctrlKey&&["Enter","k"].includes(e.key)){e.preventDefault();e.stopPropagation();opShell.guard(()=>opShell.action(e.key==="Enter"?"run":"commands"))}
 },true);
 cm.getWrapperElement().addEventListener("contextmenu",e=>{
  e.preventDefault();
  const pos=cm.coordsChar({left:e.clientX,top:e.clientY},"window");
  window.opEditor?.menu(e,pos,symbol(pos));
 });
}
function unmount(){
 if(!cm)return;
 clearTimeout(timer);seq++;signature.hidden=true;cm.getWrapperElement().remove();cm=null;current=null;host.classList.remove("enhanced");
}
new ResizeObserver(()=>cm?.refresh()).observe(host);
$("goto-error").addEventListener("click",()=>{if(cm&&lastSpan)goto(lastSpan.line,lastSpan.column)});
for(const [title,fn] of [["Поиск",()=>cm.execCommand("findPersistent")],["Заменить",()=>cm.execCommand("replace")],["Подсказки",complete],["F12",definition],["F1",()=>opShell.guard(()=>window.opReference.open(symbol()))]]){
 const b=document.createElement("button");b.textContent=title;b.onclick=fn;bar.append(b);
}
window.opIDE={symbol,version:pineVersion,lint,check,mount,unmount,sync,select,goto,diagnose,complete,definition,
 save(doc){if(cm&&current===doc){window.opEditor?.persistStops(doc,cm);doc.at=cm.indexFromPos(cm.getCursor());doc.top=cm.getScrollInfo().top}},
 refresh:()=>cm?.refresh(),editor:()=>cm};
if(document.body.classList.contains("terminal-on")){mount();select(opShell.current())}
})();
