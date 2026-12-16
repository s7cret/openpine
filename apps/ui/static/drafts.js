/* Browser cache for immediate reload, bounded independent SQLite drafts for recovery. */
(()=>{
"use strict";
const path="/api/studio/drafts",key="openpine.terminal.1",pointer=key+".sqlite";
const call=payload=>api(path,payload,{priority:"poll"});
const uuid=()=>crypto.randomUUID().replaceAll("-","");
let id=uuid(),revision=null,last="",pending="",timer,writing=false,epoch=0;
const badge=document.createElement("button");
badge.type="button";badge.title="Автосохранение рабочего места · Архив черновиков";
badge.onclick=()=>opShell.guard(archive);
$("op-health").after(badge);
function remember(){
 localStorage.setItem(pointer,JSON.stringify({id,revision}));
}
async function load(){
 const raw=localStorage.getItem(key);
 const meta=JSON.parse(localStorage.getItem(pointer)||"null");
 if(/^[a-f0-9]{32}$/.test(meta?.id)){
 id=meta.id;revision=meta.revision;
 if(!raw&&revision)return (await call({action:"open",id})).data;
 }
 return raw?JSON.parse(raw):null;
}
function save(data){
 const raw=JSON.stringify(data);
 if(raw===pending||!pending&&raw===last)return;
 pending=raw;
 try{localStorage.setItem(key,raw)}catch{
 // Never restore an older, smaller layout over a larger SQLite draft.
 localStorage.removeItem(key);
 }
 badge.textContent="Черновик…";
 if(!timer)timer=setTimeout(flush,1500);
}
async function flush(){
 clearTimeout(timer);timer=null;
 if(writing||!pending)return;
 writing=true;
 const ticket=epoch,raw=pending;
 try{
 const data=JSON.parse(raw);
 let answer=await call({action:"save",id,revision,data});
 if(ticket!==epoch)return;
 if(answer.conflict){
 id=uuid();revision=null;
 answer=await call({action:"save",id,revision,data});
 if(ticket!==epoch)return;
 opShell.msg("Другая вкладка изменила черновик. Сохранена отдельная копия.");
 }
 if(!answer.revision)throw Error("Нет подтверждения записи черновика");
 revision=answer.revision;remember();
 last=raw;
 if(pending===raw)pending="";
 badge.textContent="✓ SQLite";
 }catch(e){
 if(ticket===epoch){
 badge.textContent="⚠ Черновик";
 badge.title=e.message;
 opShell.msg("Автосохранение SQLite · "+e.message,true);
 }
 }finally{
 writing=false;
 if(pending&&pending!==raw&&!timer)timer=setTimeout(flush,1500);
 }
}
async function archive(){
 const {show,button,el,row,modal}=opStudio.ui,main=show("Восстановление рабочего места");
 const list=el("div",null,"studio-list");
 main.append(el("p","Автоматические копии в SQLite. Удаление копии не затрагивает сохранённые скрипты и проекты."),
 button("Сохранить текущий черновик",async()=>{opShell.persist();await flush();await archive()}),list);
 const items=await call({action:"list"});
 if(!items.length)list.append(el("p","Нет копий"));
 for(const item of items){
 const label=item.title+" · "+new Date(item.at).toLocaleString("ru")+(item.id===id?" · текущий":"");
 const open=button(label,async()=>{
 if(busy||writing)throw Error("Дождитесь окончания операции");
 if(!confirm("Заменить текущие вкладки копией «"+item.title+"»?"))return;
 const saved=await call({action:"open",id:item.id});
 epoch++;pending=last="";clearTimeout(timer);timer=null;
 id=uuid();revision=null;
 await opShell.restore(saved.data);modal.close();opShell.persist();
 });
 const remove=button("Удалить",async()=>{
 if(!confirm("Удалить эту копию из SQLite?"))return;
 if((await call({action:"delete",id:item.id,revision:item.revision})).conflict)throw Error("Копия изменилась. Откройте список заново.");
 await archive();
 });
 remove.disabled=item.id===id;list.append(row(open,remove));
 }
}
window.opDrafts={load,save,flush,archive};
document.addEventListener("visibilitychange",()=>{if(document.hidden){opShell.persist();flush()}});
window.addEventListener("pagehide",flush);
})();
