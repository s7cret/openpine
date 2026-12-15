"use strict";
// One prepared context graph is shared by historical execution and every research form.
let launchId=null,launchSignature=null,launchRestoring=false,launchHydrated=false,launchBroker=null,historicalWatch=0;
let launchRequirements=[],launchChoices=new Map(),launchSnapshots=[],launchNextOffset=0,savedLaunchConfiguration=null,launchShownState=null,launchProviderTimeframes=[];
let launchParameterized=false;
const requirementsRequest=new LatestRequest();
const launchLabels={preparing:'Подготовка данных',ready:'Готов к запуску',submitted:'Задание создано',cancelled:'Подготовка отменена',failed:'Ошибка подготовки'};
const launchCard=document.createElement('section');launchCard.className='card launch-card';
launchCard.innerHTML=`<div class="experiment-body"><h2>Контексты и подготовка запуска</h2><p>Источники определяются по скомпилированному скрипту. Каждый снимок закрепляется на время расчёта и исследований.</p><label>Сохранённая подготовка<select id="launch-select"><option value="">Новая подготовка</option></select></label><div class="live-actions"><button id="launch-open">Открыть подготовку</button><button id="launch-refresh">Обновить список</button><button id="launch-snapshot-more">Ещё сохранённые снимки</button></div><div id="launch-contexts" class="context-grid"></div><label><input id="launch-allow-gaps" type="checkbox"> Разрешить пропуски с отчётом</label><label><input id="launch-window-enabled" type="checkbox"> Задать прогрев и интервал оценки</label><div id="launch-window" hidden><label>Начало прогрева, UTC<input id="launch-warmup" type="datetime-local" step="1"></label><label>Начало оценки, UTC<input id="launch-score" type="datetime-local" step="1"></label><label>Конец, UTC (исключительно)<input id="launch-end" type="datetime-local" step="1"></label><p>Состояние начинается на выбранной истории. Необходимый прогрев задаётся явно; закрытые свечи не создаются и не пересчитываются.</p></div><div class="live-actions"><button id="launch-prepare" class="secondary">Подготовить запуск</button><button id="launch-cancel" class="danger" disabled>Отменить подготовку</button><button id="launch-resume" disabled>Продолжить подготовку</button></div><p id="launch-status" role="status">Скомпилируйте скрипт и выберите основные данные.</p><div id="launch-coverage" class="context-grid"></div></div>`;
$('data-summary').closest('section').after(launchCard);
const fxFields=document.createElement('div');
fxFields.innerHTML='<label>Курсы валют для расчёта (JSON)<input id="launch-fx-file" type="file" accept=".json,application/json"></label><span id="launch-fx-status" role="status"></span><button type="button" id="launch-fx-clear" class="text-button" hidden>Убрать курсы</button>';
$('launch-coverage').before(fxFields);
let launchFxSnapshot=null, launchFxRevision=0;
function restoreLaunchFx(id){
  launchFxRevision++;
  launchFxSnapshot=id||null;
  $('launch-fx-file').value='';
  $('launch-fx-clear').hidden=!id;
  $('launch-fx-status').textContent=id?`Снимок курсов ${id}`:'';
}
$('launch-fx-file').addEventListener('change',()=>{
  launchFxRevision++;
  const file=$('launch-fx-file').files[0];
  launchFxSnapshot=null;
  $('launch-fx-status').textContent=file?file.name:'';
  $('launch-fx-clear').hidden=!file;
  invalidateLaunch();
});
$('launch-fx-clear').addEventListener('click',()=>{restoreLaunchFx(null);invalidateLaunch();});
async function selectedLaunchFx(){
  const file=$('launch-fx-file').files[0],revision=launchFxRevision;
  if(!file||launchFxSnapshot)return launchFxSnapshot;
  const rates=JSON.parse(await file.text());
  const result=await api('/api/fx-rates',rates);
  if(revision!==launchFxRevision)throw new Error('Файл курсов изменился. Повторите подготовку.');
  launchFxSnapshot=result.sha256;
  $('launch-fx-status').textContent=`${file.name} · ${launchFxSnapshot}`;
  return launchFxSnapshot;
}
const resolutionNote=document.createElement('p');resolutionNote.id='launch-resolution';resolutionNote.className='muted';resolutionNote.setAttribute('role','status');$('launch-contexts').before(resolutionNote);
const researchCatalogue=document.createElement('details');researchCatalogue.hidden=true;
researchCatalogue.innerHTML='<summary>Данные вариантов исследования</summary><label>Дополнительные снимки для вариантов<select id="research-context-catalog" multiple size="5" aria-label="Дополнительные снимки для вариантов"></select></label><p class="muted">Выберите сохранённые данные для других значений инструмента и интервала. Всего до 8 контекстов вместе с основным. Каждый вариант закрепляет только нужные ему снимки.</p>';
$('launch-coverage').before(researchCatalogue);
const savedOption=new Option('Сохранённый снимок','saved');$('data-source').append(savedOption);
const savedPrimary=document.createElement('div');savedPrimary.id='saved-fields';savedPrimary.hidden=true;
savedPrimary.innerHTML='<label>Сохранённые основные данные<select id="primary-snapshot"></select></label>';
$('file-fields').before(savedPrimary);
const oldPrepare=$('prepare').onclick;
$('prepare').onclick=async()=>{if($('data-source').value!=='saved')return oldPrepare();lock(true);try{const id=$('primary-snapshot').value;if(!id)throw new Error('Выберите сохранённый снимок');setSnapshot(await api('/api/datasets/'+id));}catch(error){diagnostic(error.message);}finally{lock(false);}};
$('data-source').addEventListener('change',()=>{savedPrimary.hidden=$('data-source').value!=='saved';invalidateLaunch();refreshLaunchRequirements().catch(launchError);});
const runControls=document.createElement('div');runControls.className='live-actions';
runControls.innerHTML='<button id="historical-pause" disabled>Пауза расчёта</button><button id="historical-resume" disabled>Продолжить расчёт</button><button id="historical-cancel" class="danger" disabled>Отменить расчёт</button>';
$('status').closest('section').append(runControls);
const savedView=document.createElement('details');savedView.id='saved-configuration';savedView.hidden=true;
savedView.innerHTML='<summary>Программа и параметры этого результата</summary><pre id="saved-configuration-info"></pre><textarea id="saved-source" aria-label="Исходник сохранённого запуска" readonly spellcheck="false"></textarea><button id="saved-copy">Открыть копию в редакторе</button><button id="saved-repeat" class="secondary">Повторить на этих данных</button>';
$('identity').after(savedView);

function launchError(error){$('launch-status').textContent=error.message||String(error);$('launch-resolution').textContent=error.message||String(error);diagnostic({diagnostics:[{message:error.message||String(error)}]});}
function launchKey(row){return JSON.stringify([row.symbol,row.timeframe]);}
function primaryPlanningContext(){
  if(document.getElementById('passport-mode')?.value==='replay'){
    const symbol=$('live-symbol')?.value,timeframe=$('live-timeframe')?.value;
    if(symbol&&timeframe)return{context_id:'primary',symbol,timeframe,source:'requirements-metadata.1',timezone:'UTC',session:'24x7',time_rule:/^\d+$/.test(timeframe)?'fixed-duration-utc.1':'calendar-utc.1'};
  }
  const mode=$('data-source').value;
  const saved=mode==='saved'?launchSnapshots.find(r=>r.snapshot_id===$('primary-snapshot').value)?.identity:null;
  const identity=saved||snapshot?.identity;
  if(identity)return{context_id:identity.context_id||'primary',symbol:identity.symbol,timeframe:identity.timeframe,source:'requirements-metadata.1',timezone:'UTC',session:'24x7',time_rule:/^\d+$/.test(identity.timeframe)?'fixed-duration-utc.1':'calendar-utc.1'};
  if(mode==='binance'){
    const symbol=$('symbol').value.trim(),tf=$('timeframe').value;
    if(!symbol||!tf)return null;
    return{context_id:'primary',symbol,timeframe:tf,source:'requirements-metadata.1',timezone:'UTC',session:'24x7',time_rule:/^\d+$/.test(tf)?'fixed-duration-utc.1':'calendar-utc.1'};
  }
  return null;
}
function invalidateLaunch(){if(typeof clearProgramPassport==='function')clearProgramPassport();if(launchRestoring||!launchHydrated)return;launchId=null;launchSignature=null;launchShownState=null;localStorage.removeItem('openpine.launch');if($('launch-status')){$('launch-status').textContent='Настройки изменены. Подготовьте запуск.';$('launch-coverage').replaceChildren();$('launch-cancel').disabled=true;$('launch-resume').disabled=true;}}
function launchDate(value){return new Date(value).toISOString().slice(0,19);}
function launchEnd(identity){const date=new Date(identity.last_ms),tf=identity.timeframe;if(tf==='M'){date.setUTCMonth(date.getUTCMonth()+1);return date.getTime();}return identity.last_ms+(tf==='D'?86400000:tf==='W'?604800000:Number(tf)*60000);}
function primarySnapshotChanged(){
  if(!launchRestoring)invalidateLaunch();
  if(snapshot?.identity){$('launch-warmup').value=launchDate(snapshot.identity.first_ms);$('launch-score').value=launchDate(snapshot.identity.first_ms);$('launch-end').value=launchDate(launchEnd(snapshot.identity));}
  refreshLaunchRequirements().catch(launchError);
}
function launchWindow(){if(!$('launch-window-enabled').checked)return null;const get=id=>{const value=Date.parse($(id).value+'Z');if(!Number.isSafeInteger(value)||value<0)throw new Error('Укажите корректное время UTC');return value;};const w={warmup_start_ms:get('launch-warmup'),score_start_ms:get('launch-score'),end_ms:get('launch-end')};if(!(w.warmup_start_ms<=w.score_start_ms&&w.score_start_ms<w.end_ms))throw new Error('Начало прогрева ≤ начало оценки < конец');return w;}
function setLaunchLock(on){for(const control of launchCard.querySelectorAll('input,select,button')){if(control.id==='launch-cancel')continue;if(on){if(!('launchWasDisabled' in control.dataset))control.dataset.launchWasDisabled=String(control.disabled);control.disabled=true;}else{control.disabled=control.dataset.launchWasDisabled==='true';delete control.dataset.launchWasDisabled;}}if(!on){$('launch-resume').disabled=!['cancelled','failed'].includes(launchShownState);$('launch-snapshot-more').disabled=launchNextOffset===null;}for(const control of savedView.querySelectorAll('button'))control.disabled=on||!savedLaunchConfiguration?.source;}
function fillSnapshotSelect(select,rows,selected=''){
  select.replaceChildren(new Option('Выберите снимок',''));
  for(const item of rows){const d=item.identity;select.append(new Option(`${d.symbol} · ${d.timeframe} · ${d.count} баров · ${item.snapshot_id.slice(0,10)}`,item.snapshot_id));}
  if(selected&&!rows.some(r=>r.snapshot_id===selected))select.append(new Option('Закреплённый снимок '+selected.slice(0,12),selected));
  select.value=selected;
}
async function loadLaunchSnapshots(reset=false){
  if(reset){launchSnapshots=[];launchNextOffset=0;}
  if(launchNextOffset===null)return;
  const page=await api(`/api/launches/snapshots?offset=${launchNextOffset}&limit=50`);launchNextOffset=page.next_offset;
  for(const row of page.items)if(!launchSnapshots.some(s=>s.snapshot_id===row.snapshot_id))launchSnapshots.push(row);
  fillSnapshotSelect($('primary-snapshot'),launchSnapshots,$('primary-snapshot').value);
  const selected=new Set(Array.from($('research-context-catalog').selectedOptions,o=>o.value));
  $('research-context-catalog').replaceChildren(...launchSnapshots.map(row=>{const d=row.identity,o=new Option(`${d.symbol} · ${d.timeframe} · ${d.count} баров · ${row.snapshot_id.slice(0,10)}`,row.snapshot_id);o.selected=selected.has(o.value);return o;}));
  $('launch-snapshot-more').disabled=launchNextOffset===null;
  renderLaunchRequirements();
}
async function refreshLaunchRequirements(){
  requirementsRequest.invalidate();
  if(typeof clearProgramPassport==='function')clearProgramPassport();
  document.getElementById('launch-history-memory')?.remove();
  launchRequirements=[];renderLaunchRequirements();$('launch-resolution').textContent=compiled?'Проверяем параметры и вычисляем контексты…':'Контексты определяются после компиляции.';
  if(!compiledRef||!compiled){launchRequirements=[];launchParameterized=false;researchCatalogue.hidden=true;renderLaunchRequirements();return;}
  const ref=compiledRef,inputs=getInputOverrides(),primary_context=primaryPlanningContext(),mode_options=typeof selectedPassportOptions==='function'?selectedPassportOptions():{},signature=typeof passportSelectionSignature==='function'?passportSelectionSignature():JSON.stringify([inputs,primary_context]);
  return requirementsRequest.run(signal=>api('/api/launches/requirements',{input_ref:ref,inputs,primary_context,explain:true,mode_options},{signal}),data=>{
    if(ref!==compiledRef||signature!==(typeof passportSelectionSignature==='function'?passportSelectionSignature():JSON.stringify([getInputOverrides(),primaryPlanningContext()])))return;
    if(typeof renderProgramPassport==='function')renderProgramPassport(data.passport,data.passport_json);
    if(data.status==='rejected')throw new Error(data.passport?.diagnostics?.map(d=>d.message).join('\n')||'Параметры программы не прошли проверку.');
    if(data.history_resources?.retained_charge_bytes||data.history_resources?.estimate_complete===false){
      const resources=data.history_resources,p=document.createElement('p');p.id='launch-history-memory';p.className='muted';p.setAttribute('role','status');
      const size=n=>n<1048576?`${(n/1024).toFixed(1)} КиБ`:`${(n/1048576).toFixed(2)} МиБ`;
      p.textContent=`История и состояния: до ${size(resources.retained_charge_bytes)} по доказанным границам; при восстановлении до ${size(resources.restore_peak_charge_bytes)}. Память выделяется постепенно. Оценка включает ${resources.contexts.length} контекст(а). Массивы, preview и восстановление делят бюджет задания; RSS процесса проверяется отдельно.`;
      if(!resources.estimate_complete)p.textContent+=' Прогрев EMA с неизвестной длиной ограничен байтовой квотой и не входит в эту оценку.';
      $('launch-resolution').after(p);
    }
    if(data.needs_primary){launchRequirements=[];launchParameterized=true;researchCatalogue.hidden=false;renderLaunchRequirements();$('launch-resolution').textContent='Нужен основной контекст: выберите инструмент и интервал или сохранённый снимок. История для разрешения целей не загружается.';return;}
    launchRequirements=data.contexts.map(row=>({...row,targetInputs:[...new Set((data.context_graph?.requests||[]).filter(r=>r.symbol===row.symbol&&r.timeframe===row.timeframe).flatMap(r=>Object.values(r.dependencies||{}).flat()))]}));
    launchParameterized=Boolean(data.context_graph);researchCatalogue.hidden=!launchParameterized;
    $('launch-resolution').textContent=(data.context_graph?.primary?`Основной контекст: ${data.context_graph.primary.symbol} · ${data.context_graph.primary.timeframe}. `:'')+(launchRequirements.length?'Контексты вычислены по выбранным параметрам. При подготовке запуска будут закреплены конкретные снимки.':'Дополнительные контексты не требуются.');renderLaunchRequirements();
  });
}
function renderLaunchRequirements(){
  $('launch-contexts').replaceChildren();
  const main=primaryPlanningContext();
  const required=launchRequirements.filter(r=>!(main?.symbol===r.symbol&&main.timeframe===r.timeframe));
  if(!required.length){const p=document.createElement('p');p.className='muted';p.textContent=compiled?'Дополнительные контексты не требуются.':'Контексты появятся после компиляции.';$('launch-contexts').append(p);}
  for(const [index,row]of required.entries()){
    const key=launchKey(row),choice=launchChoices.get(key),box=document.createElement('div');box.className='context-choice';
    const title=document.createElement('h3');title.textContent=`${row.symbol} · ${row.timeframe}`;box.append(title);
    if(row.targetInputs?.length){const dependencies=document.createElement('p');dependencies.className='muted';dependencies.textContent='Параметры контекста: '+row.targetInputs.map(id=>id==='primary:symbol'?'основной инструмент':id==='primary:timeframe'?'основной интервал':id.replace(/^input:/,'')).join(', ');box.append(dependencies);}
    const visibility=document.createElement('p');visibility.textContent=row.requests.some(r=>r.kind==='lower_tf')?'Младшие свечи: массивы закрытых свечей внутри основного бара. Пустой интервал возвращает пустой массив.':row.requests.some(r=>r.historical_future)?'Historical lookahead on: финальное значение старшего бара доступно с его открытия.':'Lookahead off: значение доступно после закрытия старшего бара.';box.append(visibility);
    const mode=document.createElement('select');mode.id=`context-${index}-source`;mode.setAttribute('aria-label','Источник '+row.symbol+' '+row.timeframe);
    for(const [value,label]of [['file','Файл OHLCV'],['snapshot','Сохранённый снимок'],['history','Загрузить у провайдера']]){const option=new Option(label,value);if(value==='history'&&(!/^(BINANCE|OKX|BYBIT|MOEX|DERIBIT):/.test(row.symbol)||!launchProviderTimeframes.includes(row.timeframe)))option.disabled=true;mode.append(option);}mode.value=choice?.mode||'file';box.append(mode);
    const file=document.createElement('input');file.type='file';file.accept='.json,application/json';file.id=`context-${index}-file`;file.setAttribute('aria-label','Файл '+row.symbol+' '+row.timeframe);box.append(file);
    const saved=document.createElement('select');saved.id=`context-${index}-snapshot`;saved.setAttribute('aria-label','Снимок '+row.symbol+' '+row.timeframe);
    fillSnapshotSelect(saved,launchSnapshots.filter(r=>r.identity.symbol===row.symbol&&r.identity.timeframe===row.timeframe),choice?.spec?.snapshot_id||'');box.append(saved);
    const provider=document.createElement('select');provider.id=`context-${index}-provider`;provider.append(new Option('REST биржи','rest'),new Option('Месячный архив с SHA256','archive'));provider.value=choice?.source||'rest';box.append(provider);
    const state=document.createElement('p');state.id=`context-${index}-status`;state.textContent=choice?.spec?.snapshot_id?'Снимок закреплён · '+choice.spec.snapshot_id.slice(0,12):'Выберите источник данных.';box.append(state);
    const update=()=>{file.hidden=mode.value!=='file';saved.hidden=mode.value!=='snapshot';provider.hidden=mode.value!=='history';};update();
    mode.onchange=()=>{invalidateLaunch();launchChoices.set(key,{mode:mode.value,source:provider.value});state.textContent='Выберите данные для этого источника.';update();};
    provider.onchange=()=>{invalidateLaunch();launchChoices.set(key,{mode:'history',source:provider.value});};
    saved.onchange=()=>{invalidateLaunch();launchChoices.set(key,{mode:'snapshot',spec:saved.value?{kind:'snapshot',snapshot_id:saved.value}:null});state.textContent=saved.value?'Снимок выбран.':'Выберите снимок.';};
    file.onchange=async()=>{invalidateLaunch();launchChoices.delete(key);try{const f=file.files[0];if(!f)return;if(f.size>8*1024*1024)throw new Error('Файл контекста: не более 8 МиБ. Для больших данных выберите снимок или провайдер.');state.textContent='Загрузка…';const saved=await api('/api/snapshots',{provider:'upload',raw:await f.text()}),manifest=await api('/api/datasets/'+saved.sha256);if(manifest.identity.symbol!==row.symbol||manifest.identity.timeframe!==row.timeframe)throw new Error('Файл относится к другому символу или таймфрейму');launchChoices.set(key,{mode:'file',spec:{kind:'snapshot',snapshot_id:saved.sha256}});state.textContent=`${manifest.identity.count} баров · снимок ${saved.sha256.slice(0,12)}`;}catch(error){state.textContent=error.message;launchError(error);}};
    if(busy)for(const control of box.querySelectorAll('input,select,button')){control.dataset.launchWasDisabled='false';control.disabled=true;}
    $('launch-contexts').append(box);
  }
}
function showLaunch(state){
  launchShownState=state.status;
  $('launch-status').textContent=state.error||`${launchLabels[state.status]} · ${state.sources.filter(s=>s.snapshot_id).length}/${state.sources.length} источников`;
  $('launch-cancel').disabled=!['preparing','ready'].includes(state.status);$('launch-resume').disabled=!['cancelled','failed'].includes(state.status);
  $('launch-coverage').replaceChildren();
  const coverage=$('launch-coverage');
  function detail(box,text){const line=document.createElement('p');line.textContent=text;box.append(line);}
  function range(start,end){return `${new Date(start).toISOString()} → ${new Date(end).toISOString()}`;}
  for(const row of state.prepared?.datasets||[]){
    const box=document.createElement('div');box.className='context-choice';
    detail(box,`${row.context.symbol} · ${row.context.timeframe} · ${row.context.source}`);
    detail(box,`Снимок ${row.snapshot_id}`);
    detail(box,`Загружено ${row.identity.count} баров · ${range(row.loaded_start_ms,row.loaded_end_ms)}`);
    const report=row.coverage;
    if(report){
      detail(box,`Запрошено ${range(report.start_ms,report.end_ms)} · получено баров: ${report.bars}`);
      detail(box,report.requested_complete?'Требуемый диапазон полный.':'Требуемый диапазон покрыт частично.');
      const labels={market_closed:'Рынок закрыт',missing_candle:'Пропущенные свечи',not_fetched:'Не загружено',not_closed:'Незакрытые свечи',before_available:'До начала истории'};
      for(const [key,label] of Object.entries(labels)){
        if(report.counts[key])detail(box,`${label}: ${report.counts[key]}`);
      }
      if(report.market_schedule_sha256)detail(box,`Расписание ${report.market_schedule_sha256}`);
    }else detail(box,'В этом диапазоне нет закрытия запрошенного бара.');
    coverage.append(box);
  }
  const fx=state.prepared?.requirements?.fx_snapshot;
  if(fx){
    const box=document.createElement('div');box.className='context-choice';
    detail(box,`Курсы валют · ${fx.source}`);
    detail(box,`Снимок ${fx.snapshot_id}`);
    for(const pair of fx.pairs)detail(box,`${pair.base}/${pair.quote} · ${range(pair.start_ms,pair.end_ms)}`);
    coverage.append(box);
  }
}
async function currentPreparedLaunch(newRun=false){
  if(document.getElementById('passport-mode'))$('passport-mode').value='history';
  if(!await compile())throw new Error('Исправьте ошибки компиляции');if(!snapshot)throw new Error('Подготовьте основные данные');
  await refreshLaunchRequirements();const window=launchWindow(),gap_policy=$('launch-allow-gaps').checked?'allow_with_metadata':'fail',contexts=[];
  for(const row of launchRequirements){if(snapshot.identity.symbol===row.symbol&&snapshot.identity.timeframe===row.timeframe)continue;const choice=launchChoices.get(launchKey(row));if(choice?.mode==='history'){contexts.push(await api('/api/launches/history-spec',{input_ref:compiledRef,snapshot_id:snapshot.sha256,symbol:row.symbol,timeframe:row.timeframe,window,gap_policy,inputs:getInputOverrides(),source:choice.source||'rest'}));}else{if(!choice?.spec)throw new Error(`Подготовьте контекст ${row.symbol} / ${row.timeframe}`);contexts.push(choice.spec);}}
  const config={schema_version:'openpine.launch-request.1',input_ref:compiledRef,primary:{kind:'snapshot',snapshot_id:snapshot.sha256},contexts,inputs:getInputOverrides(),timeout_seconds:Number($('timeout').value),gap_policy,...(window?{window}:{}),...(launchBroker?{broker_settings:launchBroker}:{}),...(getMagnifierConfiguration()?{magnifier:getMagnifierConfiguration()}:{})};
  const fx=await selectedLaunchFx();
  if(fx)config.fx_snapshot_id=fx;
  const signature=JSON.stringify(config);let state;
  if(launchId&&launchSignature===signature)state=await api('/api/launches/'+launchId);
  if(state?.status==='submitted'&&newRun){const prior=await api('/api/jobs/'+state.job_id);if(['succeeded','failed','cancelled','timed_out'].includes(prior.status))state=null;}
  if(!state){config.request_id=crypto.randomUUID().replaceAll('-','');state=await api('/api/launches',config);launchId=state.launch_id;launchSignature=signature;localStorage.setItem('openpine.launch',launchId);}
  showLaunch(state);
  while(state.status==='preparing'){await pause(250);state=await api('/api/launches/'+launchId);showLaunch(state);}
  if(!['ready','submitted'].includes(state.status))throw new Error(state.error||launchLabels[state.status]);
  await refreshLaunchList();if(typeof inspectBoundLaunch==='function'){const checked=await inspectBoundLaunch(state.launch_id,'validate');if(!checked||checked.validation.status!=='validated')throw new Error('Настройки изменены во время проверки. Подготовьте запуск заново.');}return state;
}
async function preparedResearchBase(){const state=await currentPreparedLaunch();return launchParameterized?api(`/api/launches/${state.launch_id}/research-base`,{snapshots:Array.from($('research-context-catalog').selectedOptions,o=>o.value)}):state.base;}
async function refreshLaunchList(){const selected=launchId||$('launch-select').value,rows=await api('/api/launches');$('launch-select').replaceChildren(new Option('Новая подготовка',''));for(const row of rows)$('launch-select').append(new Option(`${launchLabels[row.status]} · ${new Date(row.created_at*1000).toISOString()}`,row.launch_id));$('launch-select').value=selected||'';}
async function copyLaunchSource(source,inputs,primary,contexts,window,broker,timeout,magnifier,fxSnapshot){
  restoreLaunchFx(fxSnapshot);
  setMagnifierConfiguration(magnifier);
  launchRestoring=true;try{$('source').value=source.source;sourceName=source.source_name;$('source-name').textContent=sourceName;sourceChanged();await compile();if(!compiled)throw new Error('Сохранённый исходник не допускается текущей установкой');applyInputValues(inputs);setSnapshot(await api('/api/datasets/'+primary));launchChoices=new Map();for(const binding of contexts){const c=binding.context;launchChoices.set(launchKey(c),{mode:'snapshot',spec:{kind:'snapshot',snapshot_id:binding.snapshot_id}});}$('launch-window-enabled').checked=Boolean(window);$('launch-window').hidden=!window;if(window){$('launch-warmup').value=launchDate(window.warmup_start_ms);$('launch-score').value=launchDate(window.score_start_ms);$('launch-end').value=launchDate(window.end_ms);}launchBroker=broker||null;$('timeout').max='3600';$('timeout').value=timeout;await refreshLaunchRequirements();}finally{launchRestoring=false;}
}
async function openLaunch(key){
  let state=await api('/api/launches/'+key);const config=state.config;
  launchId=key;localStorage.setItem('openpine.launch',key);showLaunch(state);
  while(state.status==='preparing'){await pause(250);state=await api('/api/launches/'+key);showLaunch(state);}
  const prepared=state.prepared;
  const configuration=state.job_id?await api(`/api/jobs/${state.job_id}/configuration`):null;
  let source=configuration?.source;
  if(!source){const data=await api('/api/launches/'+key+'/source');source=data.source;}
  if(!source)throw new Error('Исходник отсутствует: сохранён только IR. Запуск через закреплённую подготовку доступен в API.');
  const primary=prepared?.request.snapshot_id||state.sources[0].snapshot_id;
  if(!primary){$('launch-status').textContent=state.error||'Подготовка остановлена до загрузки основных данных. Нажмите «Продолжить подготовку».';return;}
  const contexts=prepared?.request.contexts||[];
  await copyLaunchSource(source,configuration?.inputs||config.inputs,primary,contexts,config.window,config.broker_settings,config.timeout_seconds,config.magnifier,config.fx_snapshot_id);
  if(!prepared){for(let i=0;i<config.contexts.length;i++){const spec=config.contexts[i];const pair=await api('/api/launches/'+key+'/sources');const row=pair.sources[i+1];launchChoices.set(launchKey(row),{mode:spec.kind==='snapshot'?'snapshot':'history',spec:spec.kind==='snapshot'?spec:null,source:spec.request?.source});}renderLaunchRequirements();}
  $('launch-allow-gaps').checked=config.gap_policy==='allow_with_metadata';launchId=key;launchSignature=null;localStorage.setItem('openpine.launch',key);showLaunch(state);
  // A restored preparation is opened for inspection; repeating creates a fresh explicit intent.
  if(state.job_id){const jobState=await api('/api/jobs/'+state.job_id);setHistoricalControls(jobState);status(labels[jobState.phase]||labels[jobState.status]||jobState.status,jobState.completed,jobState.total);if(jobState.result_sha256)await loadJob(state.job_id);else if(['queued','running'].includes(jobState.status))await watchHistoricalJob(state.job_id);}
}
async function restoreLaunchSession(){try{const capabilities=await api('/api/market/capabilities');launchProviderTimeframes=capabilities.history_timeframes;await loadLaunchSnapshots(true);await refreshLaunchList();const key=localStorage.getItem('openpine.launch');if(key)try{await openLaunch(key);}catch(error){$('launch-status').textContent=error.message;}}finally{launchHydrated=true;}}
function renderJobResources(state){
  let panel=$('job-resources');if(!panel){panel=document.createElement('section');panel.id='job-resources';panel.className='card storage-card storage-body';panel.setAttribute('aria-label','Ресурсы расчёта');document.querySelector('.run-card').after(panel);}
  const size=n=>Number.isFinite(n)?n<1048576?`${(n/1024).toLocaleString('ru',{maximumFractionDigits:1})} КиБ`:`${(n/1048576).toLocaleString('ru',{maximumFractionDigits:1})} МиБ`:'нет замера';
  const host=state.host_memory,r=state.resources,lines=[];
  lines.push(`Свободно на машине: ${size(host?.available_bytes)} · резерв для системы: ${size(host?.os_reserve_bytes)}`);
  lines.push(`RSS worker: ${size(state.resident_bytes)} · максимум RSS: ${size(state.peak_resident_bytes)}`);
  lines.push(`Учтённая память состояния: ${size(r?.charged_bytes)} / ${size(r?.limit_bytes)} · максимум: ${size(r?.peak_charged_bytes)}`);
  lines.push(`Checkpoint: ${size(r?.checkpoint_bytes)}. Учтённые байты и оценка до запуска — отдельные показатели от RSS.`);
  if(state.waiting?.reason==='host_memory')lines.push(`Ожидание RAM: требуется ${size(state.waiting.required_available_bytes)} свободной памяти с учётом системного резерва и других работ. Запуск продолжится автоматически.`);
  if(state.waiting?.reason==='disk')lines.push(`Ожидание диска: требуется ${size(state.waiting.required_available_bytes)} свободного места. Запуск продолжится автоматически.`);
  if(state.waiting?.reason==='workers')lines.push('Ожидание свободного worker и очереди своего класса работ.');
  if(state.disk)lines.push(`Свободно на диске: ${size(state.disk.available_bytes)} · резерв временных операций: ${size(state.disk.pending_reservation_bytes)}`);
  if(host?.metric_status==='unavailable')lines.push('Замер RAM машины недоступен; действуют лимиты заданий и контроль RSS процессов.');
  const title=document.createElement('h3');title.textContent='Ресурсы расчёта';const text=document.createElement('p');text.className='muted';text.style.whiteSpace='pre-line';text.textContent=lines.join('\n');panel.replaceChildren(title,text);
}
function setHistoricalControls(state){job=state.job_id;renderJobResources(state);$('historical-pause').disabled=!['queued','running'].includes(state.status);$('historical-resume').disabled=state.status!=='paused';$('historical-cancel').disabled=!['queued','running','paused'].includes(state.status);}
async function watchHistoricalJob(key,start=0){const generation=++historicalWatch;let state=await api('/api/jobs/'+key);while(generation===historicalWatch){setHistoricalControls(state);status(labels[state.phase]||labels[state.status]||state.status,state.completed,state.total);if(terminal.has(state.status))break;await pause(200);state=await api('/api/jobs/'+key);}if(generation!==historicalWatch)return;setHistoricalControls(state);if(state.result_sha256)await loadJob(key,start);else if(state.error)diagnostic(state);await history();return state;}
async function inspectSavedJob(key){if(savedLaunchConfiguration?.job_id===key)return;const data=await api(`/api/jobs/${key}/configuration`);savedLaunchConfiguration=data;setHistoricalControls(data.state);$('saved-configuration').hidden=false;$('saved-source').value=data.source?.source||'Исходник не был сохранён; доступен закреплённый IR.';$('saved-configuration-info').textContent=data.datasets.map(d=>`${d.symbol} · ${d.timeframe} · ${d.count} баров`).join('\n')+'\nПараметры: '+JSON.stringify(data.inputs)+'\n'+(data.request.evaluation_window?'Прогрев и оценка: '+JSON.stringify(data.request.evaluation_window):'Оценка на всей выбранной истории')+(data.request.magnifier?'\nМладшие свечи: '+JSON.stringify(data.request.magnifier):'');for(const id of ['saved-copy','saved-repeat'])$(id).disabled=!data.source;}
async function copySavedJob(){const saved=savedLaunchConfiguration;if(!saved?.source)throw new Error('Сохранённый исходник недоступен');invalidateLaunch();const r=saved.request;$('launch-allow-gaps').checked=saved.launch_config?.gap_policy==='allow_with_metadata';await copyLaunchSource(saved.source,saved.inputs,r.snapshot_id,r.contexts||[],r.evaluation_window,r.broker_settings,r.timeout_seconds,r.magnifier,r.fx_snapshot_id);$('launch-status').textContent='Копия конфигурации открыта. Подготовьте новый запуск.';}
for(const id of ['launch-warmup','launch-score','launch-end','launch-allow-gaps','launch-window-enabled'])$(id).addEventListener('change',()=>{invalidateLaunch();$('launch-window').hidden=!$('launch-window-enabled').checked;});
$('input-fields').addEventListener('change',()=>{invalidateLaunch();refreshLaunchRequirements().catch(error=>{launchRequirements=[];renderLaunchRequirements();launchError(error);});});$('launch-select').onchange=()=>{};
for(const [id,event] of [['preset-select','change'],['input-reset','click']])$(id).addEventListener(event,()=>{invalidateLaunch();refreshLaunchRequirements().catch(launchError);});
for(const id of ['primary-snapshot','symbol','timeframe'])$(id).addEventListener('change',()=>{if(id==='primary-snapshot'){snapshot=null;$('data-summary').textContent='Основной снимок выбран. Подготовьте данные для запуска.';lock(false);}invalidateLaunch();refreshLaunchRequirements().catch(launchError);});
$('launch-prepare').onclick=async()=>{lock(true);try{await currentPreparedLaunch();}catch(error){launchError(error);}finally{lock(false);}};
$('launch-cancel').onclick=async()=>{try{if(launchId)showLaunch(await api(`/api/launches/${launchId}/cancel`,{}));}catch(error){launchError(error);}};
$('launch-resume').onclick=async()=>{const key=launchId||$('launch-select').value;if(!key)return;lock(true);try{showLaunch(await api(`/api/launches/${key}/resume`,{}));await openLaunch(key);}catch(error){launchError(error);}finally{lock(false);}};
$('launch-open').onclick=async()=>{lock(true);try{await openLaunch($('launch-select').value);}catch(error){launchError(error);}finally{lock(false);}};$('launch-refresh').onclick=()=>refreshLaunchList().catch(launchError);$('launch-snapshot-more').onclick=()=>loadLaunchSnapshots().catch(launchError);
$('historical-pause').onclick=async()=>{try{if(job)setHistoricalControls(await api(`/api/jobs/${job}/pause`,{}));}catch(error){launchError(error);}};
$('historical-resume').onclick=async()=>{if(!job)return;lock(true);try{await api(`/api/jobs/${job}/resume`,{});await watchHistoricalJob(job);}catch(error){launchError(error);}finally{lock(false);}};
$('historical-cancel').onclick=async()=>{try{if(job)setHistoricalControls(await api(`/api/jobs/${job}/cancel`,{}));}catch(error){launchError(error);}};
$('saved-copy').onclick=()=>copySavedJob().catch(launchError);$('saved-repeat').onclick=async()=>{try{await copySavedJob();await run();}catch(error){launchError(error);}};
