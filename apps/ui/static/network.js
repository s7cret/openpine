"use strict";
const researchOperationCollections={experiment:'experiments',search:'searches',walkforward:'walkforwards'};
const apiWaiting=new Map();let apiSequence=0;
function readOnlyPost(path){return path==='/api/launches/requirements'||path==='/api/launches/history-spec'||/^\/api\/launches\/[0-9a-f]{32}\/research-base$/.test(path);}
class LatestRequest{
  constructor(){this.sequence=0;this.controller=null;}
  invalidate(){this.sequence++;this.controller?.abort();this.controller=null;}
  async run(load,accept){
    this.invalidate();const sequence=this.sequence,controller=new AbortController();this.controller=controller;
    try{const data=await load(controller.signal);if(sequence===this.sequence&&!controller.signal.aborted)return accept(data);}
    catch(error){if(sequence===this.sequence&&!controller.signal.aborted)throw error;}
    finally{if(sequence===this.sequence)this.controller=null;}
  }
}
function apiNotice(){
  let panel=document.getElementById('api-wait');
  if(!panel){panel=document.createElement('section');panel.id='api-wait';panel.className='card experiment-body';panel.setAttribute('role','status');panel.setAttribute('aria-live','polite');const text=document.createElement('p');text.id='api-wait-text';const stop=document.createElement('button');stop.id='api-wait-cancel';stop.textContent='Прекратить ожидание';stop.onclick=()=>{for(const item of apiWaiting.values())item.controller.abort();};const hint=document.createElement('p');hint.className='muted';hint.textContent='Принятые сервером запуски продолжатся. Пауза и отмена доступны в их карточках.';panel.append(text,stop,hint);document.querySelector('.run-card').after(panel);}
  panel.hidden=apiWaiting.size===0;
  if(apiWaiting.size){const item=Array.from(apiWaiting.values()).at(-1);document.getElementById('api-wait-text').textContent=`${item.reason==='resources'?'Ожидание ресурсов':'Повтор соединения'} · повтор ${item.attempt} из 8 · следующий запрос через ${(item.delay/1000).toFixed(1)} с`;}
}
function apiDelay(ms,signal){return new Promise((resolve,reject)=>{const stop=()=>{clearTimeout(timer);reject(new Error('Ожидание прекращено. Принятый запуск можно открыть из сохранённых.'));};const timer=setTimeout(()=>{signal.removeEventListener('abort',stop);resolve();},ms);signal.addEventListener('abort',stop,{once:true});if(signal.aborted)stop();});}
// Leave control requests out of the data budget. The default coordinator can
// admit two reads OR one preparation with one read, but not all three together.
const apiQueue=[], apiActive=new Set(), apiItems=new Map(), apiShared=new Map(), apiJournal=[];
const apiRanks={control:0,chart:1,interactive:1,normal:2,poll:3,prefetch:4};
function apiChanged(){window.dispatchEvent(new Event('op-network'));}
function apiLog(item,event,admission){
  const {id,path,priority,attempt,created}=item;
  apiJournal.unshift({id,path,priority,attempt,event,admission,time:Date.now(),ms:Date.now()-created});
  if(apiJournal.length>100)apiJournal.pop();
  apiChanged();
}
window.opNetwork={
  state:()=>Array.from(apiItems.values(),({controller,...detail})=>detail),
  history:()=>apiJournal.slice(),
  cancel:id=>apiItems.get(id)?.controller.abort()
};
function apiPump(){
  const score=item=>item.priority==='control'?0:Math.max(1,apiRanks[item.priority]-Math.floor((Date.now()-item.created)/4000));
  apiQueue.sort((a,b)=>score(a)-score(b)||a.id-b.id);
  for(const item of apiQueue.slice()){
    const running=[...apiActive].filter(r=>r.lane!=='control');
    if(item.lane==='control'?apiActive.size-running.length>=2:
      running.length>=2||item.lane==='write'&&running.some(r=>r.lane==='write'))continue;
    apiQueue.splice(apiQueue.indexOf(item),1);
    apiActive.add(item);
    item.phase='active';
    item.start();
    delete item.start;
    apiChanged();
  }
}
async function apiAttempt(item,path,options){
  const {signal}=item.controller;
  if(signal.aborted)throw signal.reason;
  try{
    await new Promise((resolve,reject)=>{
      const abort=()=>{
        const i=apiQueue.indexOf(item);
        if(i!==-1)apiQueue.splice(i,1);
        delete item.start;
        reject(signal.reason);
      };
      signal.addEventListener('abort',abort,{once:true});
      item.start=()=>{signal.removeEventListener('abort',abort);resolve();};
      item.phase='queued';
      apiQueue.push(item);
      apiChanged();
      apiPump();
    });
    const response=await fetch(path,{...options,signal});
    try{return {response,data:await response.json()};}
    catch{throw Object.assign(new Error('Сервер вернул некорректный ответ'),{protocol:true});}
  }finally{apiActive.delete(item);apiPump();}
}
function api(path,body,policy={}){
  // Independent AbortSignals must not cancel another consumer's read.
  if(body!==undefined&&!readOnlyPost(path)){
    // A read begun before this write cannot serve the post-write refresh.
    apiShared.clear();
    return apiRequest(path,body,policy).finally(()=>apiShared.clear());
  }
  if(body!==undefined||policy.signal||policy.requestId!==undefined)return apiRequest(path,body,policy);
  if(!apiShared.has(path)){
    const request=apiRequest(path,body,policy).finally(()=>{
      if(apiShared.get(path)===request)apiShared.delete(path);
    });
    apiShared.set(path,request);
  }
  return apiShared.get(path);
}
async function apiRequest(path,body,policy){
  const lane=/\/(cancel|stop|pause|resume)$/.test(path)?'control':body===undefined||readOnlyPost(path)?'read':'write';
  if(apiItems.size>=(lane==='control'?36:32))throw new Error('Очередь запросов заполнена. Повторите после завершения текущих операций.');
  const priority=lane==='control'?'control':Object.hasOwn(apiRanks,policy.priority)?policy.priority:
    /\/chart\b/.test(path)?'chart':/\/(progress|status|events)\b/.test(path)?'poll':'normal';
  const keyed=policy.requestId!==undefined;
  if(keyed&&(!/^\/api\/(experiments|searches|walkforwards)$/.test(path)||!/^[0-9a-f]{32}$/.test(policy.requestId)||body===undefined))throw new Error('Некорректный ключ отправки исследования');
  const controller=new AbortController(),sequence=++apiSequence,deadline=Date.now()+120000,timer=setTimeout(()=>controller.abort(),120000);
  const externalAbort=()=>controller.abort();if(policy.signal){policy.signal.addEventListener('abort',externalAbort,{once:true});if(policy.signal.aborted)controller.abort();}
  const options=body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-OpenPine-Token':token,...(keyed?{'X-OpenPine-Request':policy.requestId}:{})},body:JSON.stringify(body)};
  if(body&&Object.keys(body).length===0&&/^\/api\/(experiments|searches|walkforwards)\/[0-9a-f]{32}\/(pause|resume|cancel)$/.test(path))options.headers['X-OpenPine-Control-View']='progress';
  const safe=body===undefined||keyed||readOnlyPost(path);
  const item={id:sequence,controller,path:path.split('?')[0],lane,priority,created:Date.now()};
  apiItems.set(sequence,item);
  let last;
  try{
    for(let attempt=0;attempt<8;attempt++){
      item.attempt=attempt+1;
      let delay=Math.min(1600,100*2**attempt),reason='network';
      try{
        const {response,data}=await apiAttempt(item,path,options);
        if(response.ok){
          if(attempt||Date.now()-item.created>1000)apiLog(item,'Готово');
          return data;
        }
        const busy=response.status===503&&data.diagnostics?.length&&data.diagnostics.every(d=>d.code==='COORDINATOR_BUSY');
        const error=Object.assign(new Error(busy?'Координатор занят. Подробности в журнале запросов.':
          data.diagnostics?.map(d=>d.message).join('\n')||'HTTP '+response.status),{status:response.status,response:data});
        if(busy){
          item.admission=data.admission;
          apiLog(item,'Отказ в допуске',item.admission);
        }
        if(!busy||data.admission?.retryable===false||(!safe&&data.admission?.not_started!==true))throw error;
        last=error;reason='resources';
        const retry=response.headers.get('Retry-After');
        if(retry&&/^\d+(?:\.\d+)?$/.test(retry))delay=Number(retry)*1000;
        delay=Math.max(delay,Number(data.admission?.retry_after_ms)||0);
      }catch(error){
        if(controller.signal.aborted)throw Object.assign(new Error('Ожидание прекращено или истёк срок ответа. Проверьте сохранённые запуски.'),{cancelled:true});
        if(error.status||error.protocol||!safe)throw error;
        last=error;
      }
      if(attempt===7||Date.now()+delay>=deadline)break;
      Object.assign(item,{phase:'waiting',delay,reason,retryAt:Date.now()+delay});
      apiWaiting.set(sequence,{controller,attempt:attempt+1,delay,reason});
      apiNotice();
      apiChanged();
      await apiDelay(delay,controller.signal);
    }
    throw last||new Error('Истёк срок ожидания ответа');
  }catch(error){
    if(controller.signal.aborted)error.cancelled=true;
    apiLog(item,error.cancelled?'Остановлено':'Ошибка',item.admission);
    throw error;
  }finally{
    clearTimeout(timer);
    policy.signal?.removeEventListener('abort',externalAbort);
    apiWaiting.delete(sequence);
    apiItems.delete(sequence);
    if(document.getElementById('api-wait'))apiNotice();
    apiChanged();
  }
}
function researchCanonical(value){if(Array.isArray(value))return '['+value.map(researchCanonical).join(',')+']';if(value&&typeof value==='object')return '{'+Object.keys(value).sort().map(k=>JSON.stringify(k)+':'+researchCanonical(value[k])).join(',')+'}';return JSON.stringify(value);}
function pendingKey(kind){return 'openpine.pending-research.'+kind;}
function pendingRead(kind){const raw=localStorage.getItem(pendingKey(kind));if(!raw)return null;const value=JSON.parse(raw);if(value.kind!==kind||!/^[0-9a-f]{32}$/.test(value.request_id)||value.origin!==location.origin||!value.payload)throw new Error('Некорректная сохранённая отправка исследования');return value;}
function settleResearch(kind,receipt){localStorage.setItem('openpine.research-selection.'+kind,receipt.resource_id);localStorage.removeItem(pendingKey(kind));renderPendingResearch();return receipt;}
async function createResearch(kind,payload){
  if(!researchOperationCollections[kind])throw new Error('Неизвестный тип исследования');let saved=pendingRead(kind);
  if(saved&&researchCanonical(saved.payload)!==researchCanonical(payload))throw new Error('Сначала восстановите предыдущую отправку в панели незавершённых запросов.');
  if(!saved){saved={schema_version:'openpine.pending-research.1',kind,origin:location.origin,request_id:crypto.randomUUID().replaceAll('-',''),payload};const raw=JSON.stringify(saved);if(new TextEncoder().encode(raw).length>1024*1024)throw new Error('Запрос превышает 1 МиБ для восстановления в браузере; используйте CLI с файлом операции.');localStorage.setItem(pendingKey(kind),raw);}
  renderPendingResearch();
  try{const receipt=await api('/api/'+researchOperationCollections[kind],saved.payload,{requestId:saved.request_id});return settleResearch(kind,receipt);}
  catch(error){
    if([400,403,409,410].includes(error.status)){
      try{await api(`/api/operations/${kind}/${saved.request_id}`);}catch(lookupError){if([404,410].includes(lookupError.status)){localStorage.removeItem(pendingKey(kind));renderPendingResearch();}}
    }
    throw error;
  }
}
async function selectResearchReceipt(kind,identifier){
  if(kind==='experiment'){selectedExperiment=identifier;experimentPage=0;await refreshExperiments();await showExperiment();}
  else if(kind==='search'){selectedSearch=identifier;searchPage=0;await refreshSearches();await showSearch();}
  else{await refreshWalks();document.getElementById('walk-select').value=identifier;await showWalk();}
}
function renderPendingResearch(){
  let panel=document.getElementById('research-pending');if(!panel){panel=document.createElement('section');panel.id='research-pending';panel.className='card experiment-body';document.querySelector('.run-card').after(panel);}panel.replaceChildren();
  const title=document.createElement('h2');title.textContent='Незавершённые отправки';panel.append(title);let count=0;
  for(const kind of Object.keys(researchOperationCollections)){
    let saved;try{saved=pendingRead(kind);}catch(error){const p=document.createElement('p');p.textContent=error.message;panel.append(p);count++;continue;}
    if(!saved)continue;count++;const row=document.createElement('div'),text=document.createElement('p'),button=document.createElement('button');text.textContent=`${saved.payload.name||'Исследование'} · ответ о создании ещё не подтверждён`;button.textContent='Проверить и восстановить';button.className='secondary';
    button.onclick=async()=>{button.disabled=true;try{let receipt;try{receipt=await api(`/api/operations/${kind}/${saved.request_id}`);}catch(error){if(error.status!==404)throw error;receipt=await api('/api/'+researchOperationCollections[kind],saved.payload,{requestId:saved.request_id});}settleResearch(kind,receipt);await selectResearchReceipt(kind,receipt.resource_id);}catch(error){text.textContent=error.message;button.disabled=false;}};row.append(text,button);panel.append(row);
  }panel.hidden=count===0;
}
async function restoreResearchOperations(){
  renderPendingResearch();
  for(const kind of Object.keys(researchOperationCollections)){
    try{const saved=pendingRead(kind);if(saved){const receipt=await api(`/api/operations/${kind}/${saved.request_id}`);settleResearch(kind,receipt);await selectResearchReceipt(kind,receipt.resource_id);}
      else{const identifier=localStorage.getItem('openpine.research-selection.'+kind);if(identifier)await selectResearchReceipt(kind,identifier);}
    }catch(error){if([400,410].includes(error.status)){localStorage.removeItem('openpine.research-selection.'+kind);if(error.status===410)localStorage.removeItem(pendingKey(kind));renderPendingResearch();}else if(error.status!==404){const panel=document.getElementById('research-pending');const p=document.createElement('p');p.textContent=error.message;panel.append(p);panel.hidden=false;}}
  }
}
window.addEventListener('DOMContentLoaded',()=>restoreResearchOperations());
