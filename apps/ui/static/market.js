"use strict";
const liveConditionTemplateProfile = "openpine.alertcondition-templates.1";
// The existing editor and historical result viewer keep their own state.
let liveId=null,liveState=null,liveWindow=null,liveFollow=true,liveStart=0,liveTimer=null,liveGeneration=0;
const liveLabels={warming:"Прогрев",connecting:"Подключение",recovering:"Восстановление",live:"Подключено",backoff:"Повтор подключения",backpressure:"Ожидание расчёта",stopped:"Остановлено",failed:"Ошибка",source_failed:"Нет связи с источником",execution_interrupted:"Продолжение расчёта"};
liveLabels.execution_failed="Расчёт остановлен";liveLabels.storage_interrupted="Ошибка записи";
function intervalLabel(value){return ({D:'1 день',W:'1 неделя',M:'1 месяц'})[value]||(Number(value)%60===0?`${Number(value)/60} ч`:`${value} мин`);}
function liveWarmupStart(timeframe,bars){
  const now=Date.now();if(/^\d+$/.test(timeframe)){const size=Number(timeframe)*60000;return Math.max(0,Math.floor(now/size)*size-bars*size);}
  const date=new Date(now);date.setUTCHours(0,0,0,0);
  if(timeframe==='M'){date.setUTCDate(1);date.setUTCMonth(date.getUTCMonth()-bars);}
  else if(timeframe==='W')date.setUTCDate(date.getUTCDate()-(date.getUTCDay()+6)%7-bars*7);
  else date.setUTCDate(date.getUTCDate()-bars);
  return Math.max(timeframe==='W'?345600000:0,date.getTime());
}
for(const [value,title] of [['D','1 день'],['W','1 неделя'],['M','1 месяц']]){const option=document.createElement('option');option.value=value;option.textContent=title;$('live-timeframe').append(option);}
let acquisitionTask=null;
const historyControls=document.createElement('div');historyControls.className='history-controls';
const historyKind=document.createElement('select');historyKind.id='history-kind';historyKind.setAttribute('aria-label','Способ загрузки истории');
for(const [value,title] of [['rest','REST'],['archive','Месячные архивы с SHA256'],['auto','Авто · архив или REST']]){const option=document.createElement('option');option.value=value;option.textContent=title;historyKind.append(option);}
const gapLabel=document.createElement('label'),gapInput=document.createElement('input');gapInput.type='checkbox';gapInput.id='allow-data-gaps';gapLabel.append(gapInput,document.createTextNode(' Разрешить пропуски с отчётом'));
historyControls.append(historyKind,gapLabel);$('binance-fields').append(historyControls);
const cancelFetch=document.createElement('button');cancelFetch.id='cancel-fetch';cancelFetch.className='danger';cancelFetch.textContent='Отменить загрузку';cancelFetch.hidden=true;
cancelFetch.onclick=()=>acquisitionTask&&api(`/api/market/history/${acquisitionTask}/cancel`,{}).catch(e=>diagnostic(e.message));
$('prepare').parentElement.append(cancelFetch);
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));

async function waitAcquisition(id,onProgress=()=>{}){
  while(true){
    const state=await api(`/api/market/history/${id}`);onProgress(state);
    if(["succeeded","empty","failed","cancelled"].includes(state.status))return state;
    await pause(250);
  }
}

async function refreshInstruments(){
  const button=$("live-catalog-refresh");button.disabled=true;
  try{
    const task=await api("/api/market/catalog/refresh",{instrument:marketKey($("live-symbol").value)});
    const state=await waitAcquisition(task.task_id,s=>$("live-summary").textContent=`Каталог: ${labels[s.status]||s.status}`);
    if(state.status!=="succeeded")throw new Error(state.error||"Не удалось загрузить каталог");
    await searchInstruments();$("live-summary").textContent="Каталог обновлён. Можно выбрать инструмент.";
  }catch(error){diagnostic({diagnostics:[{message:error.message}]});}finally{button.disabled=false;}
}

async function searchInstruments(){
  const value=$("live-symbol").value.replace(/^[A-Z]+:/,"").split(".")[0];
  const response=await api(`/api/market/instruments?q=${encodeURIComponent(value)}&limit=50`);
  $("market-instruments").replaceChildren();
  for(const row of response.instruments){if(row.status!=="TRADING")continue;const option=document.createElement("option");option.value=marketName(row.instrument);option.label=`${row.base_asset} / ${row.quote_asset}`;$("market-instruments").append(option);}
}

function updateLiveStart() {
  $("live-start").disabled = busy || Boolean(liveId);
}

function updateLiveAlertOption(reset=false) {
  const option = $("live-alert-condition-option"), input = $("live-alert-condition-templates");
  if (liveId) {
    input.checked = liveState?.session_id === liveId && liveState.configuration?.alert_condition_profile === liveConditionTemplateProfile;
    input.disabled = true;
    option.hidden = !input.checked;
  } else {
    option.hidden = !compiledAlertTemplates;
    input.disabled = option.hidden;
    if (reset || option.hidden) input.checked = false;
  }
}

function selectedLiveAlertProfile() {
  const input = $("live-alert-condition-templates");
  return input.checked ? liveConditionTemplateProfile : null;
}

async function startLive(){
  if(busy)return;clearError();lock(true);
  try{
    const artifact=await compile();if(!artifact||!confirmInputValues())return;
    const alertProfile = selectedLiveAlertProfile();
    const symbol=$("live-symbol").value;
    const timeframe=$("live-timeframe").value,warmup=Number($("live-warmup").value);
    if(!Number.isInteger(warmup)||warmup<1||warmup>100000)throw new Error("Прогрев: от 1 до 100000 баров");
    const start=liveWarmupStart(timeframe,warmup);
    // Discovery is an explicit background task, never a blocking HTTP fetch.
    const cached=await api(`/api/market/instruments?q=${encodeURIComponent(marketKey(symbol).symbol)}&limit=100`);
    if(!cached.instruments.some(row=>marketName(row.instrument)===symbol&&row.status==="TRADING")){
      const task=await api("/api/market/catalog/refresh",{instrument:marketKey($("live-symbol").value)}),state=await waitAcquisition(task.task_id);
      if(state.status!=="succeeded")throw new Error(state.error||"Каталог недоступен");
    }
    const value=await api("/api/market/live",{input_ref:compiledRef,...(inputSchema?{inputs:getInputOverrides()}:{}),instrument:marketKey(symbol),timeframe,start_ms:start,broker_settings:null,...($("live-paper-orders").checked?{broker_profile:"openpine.observed-broker.1"}:{}),...($("live-calculation-updates").checked?{calculation_profile:"openpine.observed-calculation.1"}:{}),...($("live-calculation-fills").checked||$("live-process-close").checked?{cycle_settings:{...($("live-calculation-fills").checked?{calc_on_order_fills:true}:{}),...($("live-process-close").checked?{process_orders_on_close:true}:{})}}:{}),timeout_seconds:60,gap_policy:$("live-allow-gaps").checked?"allow_with_metadata":"fail",fresh_feed:$("live-fresh-feed").checked,
      ...(alertProfile ? {alert_condition_profile: alertProfile} : {})});
    liveId=value.session_id;liveFollow=true;liveStart=0;
    addLiveSession(value);$("live-session").value=liveId;
    alertJournal.useLive();
    localStorage.setItem("openpine.live",liveId);await pollLive();
  }catch(error){diagnostic({diagnostics:[{message:error.message}]});}finally{lock(false);}
}

function renderLiveStatus(state){
  liveState=state;const source=state.source,replay=state.replay;
  updateLiveAlertOption();
  alertJournal.setLive(replay);
  const waiting=state.replay?.waiting,waitLabels={host_memory:'Ожидание RAM',disk:'Ожидание диска',workers:'Ожидание worker'};
  $("live-status").textContent=waiting?(waitLabels[waiting.reason]||'Ожидание ресурсов'):(liveLabels[state.status]||state.status);
  $("live-status").dataset.connected=String(state.status==="live");
  $("live-stop").disabled=state.desired!=="running";$("live-resume").disabled=state.desired==="running"||state.status==="failed";
  const configuration=state.configuration||source.last_observation;
  if(configuration){$("live-symbol").value=marketName(configuration.instrument);$("live-timeframe").value=configuration.timeframe;if(state.warmup_done)$("live-warmup").value=Math.max(1,state.sources?.primary?.warmup_offset??state.warmup_offset??1);if(configuration.gap_policy)$("live-allow-gaps").checked=configuration.gap_policy==="allow_with_metadata";}
  if(configuration?.fresh_feed!==undefined)$("live-fresh-feed").checked=configuration.fresh_feed;
  for(const id of ['live-symbol','live-timeframe','live-warmup','live-allow-gaps','live-fresh-feed','live-paper-orders','live-calculation-updates','live-calculation-fills','live-process-close','live-start'])$(id).disabled=true;
  const selected=Array.from($("live-session").options).find(o=>o.value===state.session_id);if(selected)selected.textContent=`${state.session_id.slice(0,8)} · ${liveLabels[state.status]||state.status}`;
  $("live-summary").textContent=`${configuration?.instrument.symbol||""} · ${intervalLabel(configuration?.timeframe||'1')} · ${replay.confirmed_bars.toLocaleString("ru")} подтверждённых баров · очередь источников: ${state.unprojected_records} · событий ожидают расчёта: ${replay.pending_events} · сессия ${state.session_id.slice(0,8)}`;
  renderLiveContexts(state);
  $("live-paper-orders").checked=configuration?.broker_profile==="openpine.observed-broker.1";
  const cycle=configuration?.cycle_settings;
  $("live-calculation-updates").checked=!!cycle?.calc_on_every_tick||configuration?.calculation_profile==="openpine.observed-calculation.1";
  $("live-calculation-fills").checked=!!cycle?.calc_on_order_fills;
  $("live-process-close").checked=!!cycle?.process_orders_on_close;
  $("live-calculation-status").textContent=$("live-calculation-updates").checked?"Расчёт на полученных обновлениях · история фиксируется на закрытии свечи":"Стратегия рассчитывается на закрытии свечи; индикатор показывает предварительный расчёт.";
  if(cycle){const trace=replay.calculation;const labels={regular:"Основной расчёт",after_fill:"После исполнения",after_close_fill:"После исполнения на закрытии"};$("live-calculation-status").textContent=`Расчёт на обновлениях: ${cycle.calc_on_every_tick?'да':'нет'} · после исполнений: ${cycle.calc_on_order_fills?'да':'нет'} · обработка на закрытии: ${cycle.process_orders_on_close?'да':'нет'} · проходов: ${trace?.passes??0}${trace?.last_pass?' · '+labels[trace.last_pass.phase]:''}`;}
  const lower=replay.lower_tf;
  $("live-lower-status").hidden=!lower;
  if(lower){const counts=Object.values(lower.closed_children);$("live-lower-status").textContent=`Младшие закрытые свечи по запросам: ${counts.length?counts.join(', '):'0'} · опоздавших закрытий: ${lower.late_closes} · неполных закрытий основного бара: ${lower.incomplete_primary_closes} · ${lower.late_policy==='reject'?'строгий порядок закрытий':'опоздавшие не меняют опубликованное прошлое'} · прогрев закреплён при старте`;}
  renderPaperBroker(replay.simulation);
  const gaps=state.mapper.gaps,holes=(state.coverage?.counts.missing_candle||0)+(state.coverage?.counts.not_fetched||0);
  $("live-gap").hidden=!gaps&&!holes;
  $("live-gap").textContent=`Разрывов потока: ${gaps}. После разрывов восстановлено закрытых баров: ${state.mapper.recovered_bars}. Пропусков закрытых свечей: ${holes}. Пропущенные обновления внутри свечей не восстановлены.`;
  const current=state.preview_candle;
  $("live-current").textContent=current?`${current.closed?"Закрытая":"Предварительная"} свеча ${new Date(current.open_time).toISOString()} · O ${number(current.open)}  H ${number(current.high)}  L ${number(current.low)}  C ${number(current.close)}  V ${number(current.volume)}`:"Ожидаем первое обновление биржи.";
  if(state.error)diagnostic({diagnostics:[{code:"LIVE",message:state.error}]});
  else if(source.status==="failed")diagnostic({diagnostics:[{code:"SOURCE",message:source.error}]});
}

function paperRow(holder,values){const row=document.createElement('tr');for(const value of values){const td=document.createElement('td');td.textContent=value;row.append(td);}holder.append(row);}
function renderPaperBroker(simulation){
  const observed=simulation?.observed_execution;$('live-paper').hidden=!observed;if(!observed)return;
  const stats=simulation.statistics;
  $('live-paper-status').textContent=observed.broker_committed?`Исполнения сохранены · ${observed.bar_confirmed?'свеча закрыта':'свеча ещё не закрыта'} · получено ${observed.observations} ценовых событий`:'Ожидание ценового события';
  $('live-paper-summary').textContent=`Капитал: ${stats.equity} · позиция: ${stats.position_size} · комиссия: ${stats.commission} · исполнений: ${stats.fills}`;
  const holder=$('live-paper-order-rows');holder.replaceChildren();
  for(const order of simulation.pending_entries||[]){const i=order.intent;paperRow(holder,[i.entry_id,({market:'По рынку',limit:'Limit',stop:'Stop',stop_limit:'Stop-limit'})[order.order_kind]||order.order_kind,i.quantity,[i.stop?'stop '+i.stop:'',i.limit?'limit '+i.limit:''].filter(Boolean).join(' · ')||'Следующая полученная цена']);}
  for(const order of simulation.pending_orders||[]){const i=order.intent;paperRow(holder,[i.entry_id||'Все входы','Закрытие по рынку',i.quantity||(order.targets||[]).map(t=>t.quantity).join(' + '),'Следующая полученная цена']);}
  for(const order of simulation.pending_protections||[]){const i=order.intent,states=simulation.exit_states?.find(s=>s.order_id===order.order_id)?.targets||[];const levels=states.map(s=>[s.effective_stop?'stop '+s.effective_stop:'',s.limit?'limit '+s.limit:'',s.status==='waiting_activation'?'ожидает trailing':''].filter(Boolean).join(' · ')).filter(Boolean).join('; ');paperRow(holder,[i.exit_id+' ← '+i.entry_id,'Защита',(order.targets||[]).map(t=>t.quantity).join(' + '),levels||[i.stop?'stop '+i.stop:'',i.limit?'limit '+i.limit:''].filter(Boolean).join(' · ')||'Ожидает входа']);}
  if(!holder.children.length)paperRow(holder,['Активных заявок нет','—','—','—']);
}
function renderPaperFills(events){
  const holder=$('live-paper-fills');holder.replaceChildren();
  for(const event of events.filter(e=>e.kind==='fill').slice(-20)){const f=event.value;paperRow(holder,[new Date(f.observation?.event_time??event.time).toISOString(),f.direction===1?'Покупка':'Продажа',f.quantity,f.price,f.commission]);}
  if(!holder.children.length)paperRow(holder,['Исполнений в последней странице журнала нет','—','—','—','—']);
}

function renderLiveContexts(state){
  const holder=$('live-contexts');holder.replaceChildren();
  const bindings=state.configuration?.bindings||{};
  const contexts=Object.keys(state.sources||{}).length?state.sources:{primary:{source:state.source,cursor:state.cursor,warmup_done:state.warmup_done,coverage:state.coverage}};
  for(const [id,row] of Object.entries(contexts)){
    const source=row.source,config=bindings[id]||state.configuration,card=document.createElement('div');card.className='context-card';
    const title=document.createElement('strong');title.textContent=`${config.instrument.symbol} · ${intervalLabel(config.timeframe)}`;
    const status=document.createElement('span');status.className='context-state';status.textContent=liveLabels[source.status]||source.status||'Ожидание';
    const values=document.createElement('p');values.textContent=`${id==='primary'?'Основной':'Запрошенный'} · подтверждено: ${state.replay.contexts?.[id]?.count||0} · очередь: ${source.accepted-row.cursor}`;
    const stamp=document.createElement('small');stamp.textContent=source.last_received_at?`Получено: ${new Date(source.last_received_at).toISOString()}`:(row.warmup_done?'Прогрев завершён':'Загрузка прогрева');
    card.append(title,status,values,stamp);
    if(source.error){const error=document.createElement('p');error.className='context-error';error.textContent=source.error;card.append(error);}
    holder.append(card);
  }
}

async function pollLive(){
  clearTimeout(liveTimer);if(!liveId)return;const generation=++liveGeneration;
  try{
    const state=await api(`/api/market/live/${liveId}`);if(generation!==liveGeneration)return;renderLiveStatus(state);
    if(liveFollow)liveStart=Math.max(0,state.replay.confirmed_bars-500);
    const window=await api(`/api/market/live/${liveId}/chart?start=${liveStart}&limit=500`);
    if(generation!==liveGeneration)return;liveWindow=window;
    $("live-charts").hidden=!liveWindow.bars.length&&!state.preview_candle;
    $("live-previous").disabled=liveStart===0;$("live-next").disabled=liveWindow.next>=liveWindow.total;
    drawLive();
    if($("live-trades").open||state.replay.simulation?.observed_execution){const total=state.replay.simulation?.journal?.records||0;const ledger=await api(`/api/market/live/${liveId}/ledger?start=${Math.max(0,total-50)}&limit=50`);renderPaperFills(ledger.events);$("live-ledger").textContent=ledger.events.map(e=>`${e.sequence} · ${new Date(e.time).toISOString()} · ${e.kind} · ${JSON.stringify(e.value)}`).join("\n")||"Событий пока нет.";}
  }catch(error){if(generation===liveGeneration){$("live-status").textContent="Ожидание сервера";diagnostic({diagnostics:[{message:error.message}]});}}
  if(liveId&&generation===liveGeneration)liveTimer=setTimeout(pollLive,1000);
}

function liveCanvas(canvas,primary,script,side,bars,market,plotNumber,explicit,order,overlay){
  renderPineCanvas(canvas,{primary,script,side,bars,start:0,end:bars.length,origin:liveStart,
    market,candles:market,centered:true,plotNumber,explicit,order,overlay});
}

function livePineLayers(window, preview, count, start, colors) {
  const outputs = new Map(window.outputs.map(o => [o.output_id, o]));
  const samples = new Map();
  const set = (id,index,fields) => {
    if(!samples.has(id))samples.set(id,new Map());
    const rows=samples.get(id);
    rows.set(index,{...rows.get(index),...fields});
  };
  for(const [index,,id,value] of window.rows)set(id,index,{value});
  for(const [index,id,color,textcolor] of window.visual_rows||[])set(id,index,{color,textcolor});
  for(const [index,id,bar] of window.ohlc_rows||[])set(id,index,{bar});
  for(const [index,id,gradient] of window.gradient_rows||[])set(id,index,{gradient});
  for(const o of preview?.outputs||[]){
    if(!outputs.has(o.output_id)){
      const {color,textcolor,bar,gradient,...meta}=o.presentation||{};
      const schema_version=o.presentation?("bar" in o.presentation?"openpine.ohlc-layer.1":
        "gradient" in o.presentation?"openpine.gradient-fill.1":
        "textcolor" in o.presentation?"openpine.signal-layer.1":
        meta.kind?"openpine.visual-layer.1":"openpine.plot-presentation.1"):undefined;
      outputs.set(o.output_id,{...o,presentation:schema_version?{...meta,schema_version}:undefined});
    }
    set(o.output_id,start+count-1,{value:o.value,color:o.presentation?.color,textcolor:o.presentation?.textcolor,
      bar:o.presentation?.bar,gradient:o.presentation?.gradient});
  }
  const total=(window.total??start+count-Number(Boolean(preview)))+Number(Boolean(preview));
  return [...outputs.values()].slice(0,32).map((o,i)=>{
    const rows=Array.from({length:count},(_,j)=>samples.get(o.output_id)?.get(start+j));
    const meta=o.presentation;
    const layer={...o,color:colors[i%colors.length],values:rows.map(row=>row?.value??null)};
    const pending=preview&&rows.at(-1);
    if(pending)layer.last=pending.value??null;
    if(!meta)return layer;
    Object.assign(layer,meta,{presentation_schema:meta.schema_version});
    layer.firstSignalIndex=firstSignalIndex(layer,start,total);
    if(isPineOHLC(layer)){
      layer.bars=rows.map(row=>row?.bar??null);
      if(pending)layer.last_close=pending.bar?.close??null;
    }else if(layer.presentation_schema==="openpine.gradient-fill.1")layer.gradients=rows.map(row=>row?.gradient??null);
    else {
      Object.assign(layer,{colors:rows.map(row=>row?.color??null),textcolors:rows.map(row=>row?.textcolor??null),
        halo:window.visual_halos?.[o.output_id]});
      if(layer.trackprice && pending)layer.last_color=pending.color??null;
      if(layer.kind==="plotarrow"){
        const pending=preview?Math.abs(rows.at(-1)?.value??0):0;
        layer.max_abs=Math.max(layer.max_abs??0,pending);
      }
    }
    return layer;
  });
}

function drawLive(){
  if(!liveWindow||!liveState)return;
  const bars=[...liveWindow.bars];const raw=liveState.preview_candle;
  if(liveFollow&&raw&&!raw.closed&&(!bars.length||raw.open_time>bars.at(-1).time))bars.push({...raw,time:raw.open_time,preview:true});
  const preview=liveWindow.preview;
  const usePreview=liveFollow&&bars.at(-1)?.preview&&preview?.time===bars.at(-1).time;
  const {chart_scale:scale,plot_overlay:overlay,visual_order:order}=liveWindow;
  const independent=pineIndependentScale(scale,overlay);
  const liveLabels=usePreview?preview.labels:liveWindow.labels;
  const lines=splitPineDrawings((usePreview?preview.lines:liveWindow.lines)||[],liveWindow.line_overlay,independent);
  const linefills=(usePreview?preview.linefills:liveWindow.linefills)||[];
  const boxes=(usePreview?preview.boxes:liveWindow.boxes)||[];
  const polylines=splitPineDrawings((usePreview?preview.polylines:liveWindow.polylines)||[],liveWindow.polyline_overlay,independent);
  const tables=splitPineDrawings((usePreview?preview.tables:liveWindow.tables)||[],liveWindow.table_overlay);
  renderPineTables($("live-price-tables"),tables.price);
  renderPineTables($("live-output-tables"),tables.pane);
  const labels = splitPineDrawings(pineLabelWindow(liveLabels || [], bars, liveStart), liveWindow.label_overlay,independent);
  const zones = splitPineDrawings(boxes, liveWindow.box_overlay,independent);
  const layers=livePineLayers(liveWindow,usePreview?preview:null,bars.length,liveStart,colors);
  const outputs=splitPineOutputs(layers,overlay,independent);
  const plots=pineValuePlots(layers,liveWindow.language_version);
  const fallback=value=>number(value);
  const formatting=pineNumberFormatting(liveWindow.number_format,liveWindow.price_precision,fallback);
  const priceCanvas=$("live-price-chart"), outputCanvas=$("live-output-chart");
  const domain=(key,ticks=formatting.chart)=>pineCanvasDomain(outputs[key],labels[key],lines[key],zones[key],
    linefills,polylines[key],pineAxisPlots(plots,overlay,key,independent),ticks);
  liveCanvas(priceCanvas,domain("price",fallback),independent?domain("script"):null,independent?scale:null,bars,true,formatting.plot,Boolean(scale),order,overlay);
  liveCanvas(outputCanvas,domain("pane"),null,!overlay?scale:null,bars,false,formatting.plot,Boolean(scale&&!overlay),order,overlay);
  updatePineValueSurfaces($("live-plot-status-line"),$("live-plot-data-window"),plots,bars,[0,bars.length],[priceCanvas,outputCanvas],true,formatting.plot);
  $("live-legend").replaceChildren();for(const layer of layers){if(isPineLayerHidden(layer))continue;const span=document.createElement("span");span.style.color=layer.color;span.textContent=layer.title||layer.output_id;$("live-legend").append(span);}
}

$("live-start").onclick=startLive;
for(const id of ["live-price-chart","live-output-chart"])bindPineLabelHover($(id),$("live-label-tooltip"));
$("live-catalog-refresh").onclick=refreshInstruments;
$("live-symbol").addEventListener("change",()=>searchInstruments().catch(e=>diagnostic(e.message)));
$("live-stop").onclick=async()=>{const selected=liveId;try{const state=await api(`/api/market/live/${selected}/stop`,{});if(liveId===selected)renderLiveStatus(state);}catch(e){if(liveId===selected)diagnostic(e.message);}};
$("live-resume").onclick=async()=>{try{await api(`/api/market/live/${liveId}/resume`,{});await pollLive();}catch(e){diagnostic(e.message);}};
$("live-previous").onclick=()=>{liveFollow=false;liveStart=Math.max(0,liveStart-500);pollLive();};
$("live-next").onclick=()=>{liveFollow=false;liveStart=Math.min(Math.max(0,liveWindow.total-1),liveWindow.next);pollLive();};
$("live-tail").onclick=()=>{liveFollow=true;pollLive();};
function addLiveSession(state){if(Array.from($("live-session").options).some(o=>o.value===state.session_id))return;const option=document.createElement('option');option.value=state.session_id;option.textContent=`${state.session_id.slice(0,8)} · ${liveLabels[state.status]||state.status}`;$("live-session").append(option);}
$("live-session").onchange=()=>{clearTimeout(liveTimer);liveGeneration++;liveId=$("live-session").value||null;liveState=null;liveFollow=true;alertJournal.setLive(null);alertJournal.useLive();updateLiveAlertOption(true);updateLiveStart();if(liveId){localStorage.setItem('openpine.live',liveId);pollLive();}else{localStorage.removeItem('openpine.live');for(const id of ['live-symbol','live-timeframe','live-warmup','live-allow-gaps','live-fresh-feed','live-paper-orders','live-calculation-updates','live-calculation-fills','live-process-close'])$(id).disabled=false;$("live-stop").disabled=true;$("live-resume").disabled=true;$("live-status").textContent='Новое наблюдение';$("live-summary").textContent='Выберите параметры нового наблюдения. Сохранённые сессии остаются в списке.';$("live-gap").hidden=true;$("live-charts").hidden=true;}};
new ResizeObserver(drawLive).observe($("live-charts"));
$('live-session').addEventListener('change',()=>{if(!liveId)$('live-contexts').replaceChildren();});
(async()=>{try{const config=await api("/api/config");token=config.token;await searchInstruments();const sessions=(await api("/api/market/live")).sort((a,b)=>(b.created_at||0)-(a.created_at||0));for(const s of sessions)addLiveSession(s);const saved=localStorage.getItem("openpine.live");const selected=sessions.find(s=>s.session_id===saved)||sessions.find(s=>s.desired==="running")||sessions[0];if(selected){liveId=selected.session_id;$("live-session").value=liveId;await pollLive();}}catch(error){diagnostic(error.message);}})();
let venueProfiles=[];
function knownVenue(value,tf) {
  try {
    const k=marketKey(value);
    return venueProfiles.some(p=>p.exchange===k.exchange&&p.market===k.market&&p.price_kinds.includes(k.price_kind)&&p.timeframes.includes(tf));
  } catch {return false;}
}
function marketKey(value) {
  const [venue, name, extra] = value.split(":");
  if (!name || extra !== undefined || (venue !== "MOEX" && value.toUpperCase() !== value))
    throw new Error("Укажите биржу и тикер, например OKX:BTC-USDT-SWAP.SWAP");
  const exchange = venue.toLowerCase(), parts = name.split(".");
  const price_kind = exchange !== "moex" && parts.length > 1 && ["MARK","INDEX"].includes(parts.at(-1))
    ? parts.pop().toLowerCase() : "trade";
  const market = parts.length > 1 && /^[A-Z]+$/.test(parts.at(-1)) ? parts.pop().toLowerCase()
    : exchange === "moex" ? "equities" : exchange === "deribit" ? "perpetual" : "spot";
  return {exchange,market,symbol:parts.join("."),price_kind};
}

function marketName({exchange,market,symbol,price_kind}) {
  const suffix = market === (exchange === "moex" ? "equities" : exchange === "deribit" ? "perpetual" : "spot") ? "" : "."+market;
  return exchange.toUpperCase()+":"+symbol+(suffix+(price_kind === "trade" ? "" : "."+price_kind)).toUpperCase();
}

async function setupVenueSelector() {
  const profiles = venueProfiles = await api("/api/market/providers");
  const picker = document.createElement("select"), price = document.createElement("select");
  const info = document.createElement("small"), events = document.createElement("select");
  const capture = document.createElement("button"), symbol = $("symbol");
  capture.type = "button";
  capture.textContent = "Сохранить срез данных";
  for (const [select,title] of [[picker,"Биржа и рынок"],[price,"Тип цены"],[events,"Канал данных"]])
    select.setAttribute("aria-label",title);
  profiles.forEach((p,i)=>picker.add(new Option(p.exchange.toUpperCase()+" · "+p.market,i)));
  function choose(rewrite) {
    const p = profiles[picker.selectedIndex];
    price.replaceChildren(...p.price_kinds.map(k=>new Option(k,k)));
    events.replaceChildren(...p.events.map(k=>new Option(k,k)));
    capture.disabled = !p.events.length;
    historyKind.options[1].disabled = !p.archive;
    for(const o of $("timeframe").options)o.disabled=!p.timeframes.includes(o.value);
    if(!p.timeframes.includes($("timeframe").value))$("timeframe").value=p.timeframes[0];
    if (!p.archive && historyKind.value==="archive") historyKind.value = "rest";
    info.textContent = (p.access==="delayed" ? "С задержкой · " : "")+"Интервалы "+p.timeframes.map(intervalLabel).join(", ");
    if (rewrite) {
      symbol.value = marketName({...p,symbol:p.sample,price_kind:price.value});
      symbol.dispatchEvent(new Event("change",{bubbles:true}));
    }
  }
  picker.onchange = ()=>choose(true);
  price.onchange = ()=>{
    symbol.value = marketName({...marketKey(symbol.value),price_kind:price.value});
    if(price.value!=="trade" && historyKind.value==="archive")historyKind.value="auto";
    symbol.dispatchEvent(new Event("change",{bubbles:true}));
  };
  symbol.addEventListener("change",()=>{
    try {
      const key = marketKey(symbol.value);
      const idx = profiles.findIndex(p=>p.exchange===key.exchange && p.market===key.market);
      if (idx>=0) { picker.selectedIndex=idx;choose(false);price.value=key.price_kind; }
    } catch { info.textContent="Проверьте символ"; }
  });
  capture.onclick = async ()=>{
    capture.disabled=true;
    try {
      const task=await api("/api/market/events",{instrument:{...marketKey(symbol.value),price_kind:"trade"},channel:events.value});
      const result=await waitAcquisition(task.task_id);
      info.textContent=result.events ? "Сохранено событий "+result.events.inserted+" · повторов "+result.events.duplicates : result.error || result.status;
    } catch(error) { info.textContent=error.message; }
    finally { capture.disabled=false; }
  };
  $("binance-fields").prepend(picker,price,info);
  $("binance-fields").append(events,capture);
  picker.value=String(Math.max(0,profiles.findIndex(p=>p.exchange==="binance"&&p.market==="spot")));
  choose(false);
  function liveOptions(){
    const list=$("live-timeframe");
    let p;
    try{
      const k=marketKey($("live-symbol").value);
      p=profiles.find(r=>r.exchange===k.exchange&&r.market===k.market&&k.price_kind==="trade");
    }catch{}
    for(const o of list.options)o.disabled=!p?.live_timeframes.includes(o.value);
    if(p?.live_timeframes.length&&!p.live_timeframes.includes(list.value))list.value=p.live_timeframes[0];
    list.title=p?.live_timeframes.length?"Доступные интервалы":"Нет потока свечей для этого рынка";
  }
  $("live-symbol").addEventListener("change",liveOptions);
  liveOptions();
  setupScanner(profiles);
}
setupVenueSelector().catch(error=>diagnostic(error.message));

function setupEventCenter() {
  const panel=$("venue-center"),symbol=$("venue-symbol"),channel=$("venue-channel"),status=$("venue-status");
  let profiles=[],busy=false;
  const showError=error=>{status.textContent=error.message||String(error);};
  const identity=()=>({symbol:symbol.value,channel:channel.value});
  const profile=()=>{
    const k=marketKey(symbol.value);
    return profiles.find(p=>p.exchange===k.exchange&&p.market===k.market);
  };
  function updateButtons(){
    const p=profile();
    $("venue-connect").disabled=!p?.streams.includes(channel.value);
    $("venue-sample").disabled=!p?.events.includes(channel.value);
    $("venue-bars").disabled=$("venue-pin").disabled=channel.value!=="trades";
  }
  function select(){
    const p=profile();
    if(!p)throw new Error("Выберите инструмент поддерживаемой биржи");
    const previous=channel.value;
    channel.replaceChildren(...Array.from(new Set([...p.events,...p.streams]),c=>new Option(c,c)));
    if(Array.from(channel.options).some(o=>o.value===previous))channel.value=previous;
    updateButtons();
  }
  function row(parent,title,body,action){
    const div=document.createElement("div"),name=document.createElement("strong"),text=document.createElement("p");
    div.className="venue-row";
    if(action){
      const button=document.createElement("button");
      button.textContent="Остановить";
      button.onclick=()=>action().catch(showError);
      div.append(button);
    }
    name.textContent=title;text.textContent=body;div.append(name,text);parent.append(div);
  }
  async function refresh(){
    if(!panel.open||busy)return;
    busy=true;
    try{
      const data=await api("/api/market/streams");
      $("venue-count").textContent="Потоков "+data.length;
      const list=$("venue-feeds");list.replaceChildren();
      for(const f of data){
        row(list,f.symbol+" · "+f.channel+" · "+f.status,
          [f.error,"Записано "+f.written,"Задержка "+(f.lag_ms??"—")+" мс","Разрывы "+f.gaps,
          "Скачки "+f.outliers,"Карантин "+f.rejected,"Подписчики "+f.subscribers].filter(Boolean).join(" · "),
          async()=>{await api("/api/market/streams/"+f.subscriptions[0]+"/stop",{});await refresh();});
      }
    }finally{busy=false;}
  }
  async function update(){
    profiles=await api("/api/market/providers");
    const matrix=$("venue-matrix");matrix.replaceChildren();
    for(const p of profiles)row(matrix,p.exchange.toUpperCase()+" · "+p.market,
      [Object.entries(p.coverage).map(([k,v])=>k+" "+({OBSERVED:"✓",UNVERIFIED:"?",RESTRICTED:"доступ ограничен"}[v.status])).join(" · "),
       p.observations.length?"Получено "+p.observations.map(o=>o.symbol+" "+o.channel).join(", "):"Нет локальных подтверждений"].join(" · "));
    select();await refresh();
  }
  function bind(id,action){
    $("venue-"+id).onclick=async function(){
      this.disabled=true;status.textContent="";
      try{await action();}catch(e){showError(e);}
      finally{this.disabled=false;try{updateButtons();}catch{}}
    };
  }
  const timed=()=>{
    const start=Date.parse($("start").value+"Z"),stop=Date.parse($("end").value+"Z");
    if(!Number.isFinite(start)||!Number.isFinite(stop)||start>=stop)throw new Error("Укажите диапазон истории UTC");
    return {...identity(),start,stop,as_of:Date.now(),prints:$('venue-prints').value,timeframe:$("venue-tf").value};
  };
  const display=(target,value)=>{$(target).textContent=JSON.stringify(value,null,2).slice(0,32000);};
  const economics=()=>({symbol:symbol.value,inverse:$("venue-model").value==="inverse",multiplier:Number($("venue-scale").value),as_of:Date.now()});
  bind("resolve",async()=>{
    const item=await api("/api/market/resolve?symbol="+encodeURIComponent(symbol.value));
    const peers=await api("/api/market/scanner?resolve="+encodeURIComponent(item.symbol));
    display("venue-preview",{...item,quotes:peers.rows});
  });
  bind("contract",async()=>{
    if(!snapshot?.sha256)throw new Error("Сначала подготовьте основной снимок");
    const result=await api("/api/market/events/contract",{...economics(),snapshot_id:snapshot.sha256});
    setSnapshot(await api("/api/datasets/"+result.snapshot_id));
    display("venue-preview",result);
  });
  bind("revalue",async()=>{
    const {start,stop}=timed();
    display("venue-preview",await api("/api/market/events/replay",{...economics(),start,stop,job_id:$("venue-job").value.trim()}));
  });
  bind("connect",async()=>{
    await api("/api/market/streams",{...identity(),persistent:$("venue-persist").checked});
    await refresh();
  });
  bind("sample",async()=>{
    const task=await api("/api/market/events",{instrument:marketKey(symbol.value),channel:channel.value});
    const result=await waitAcquisition(task.task_id);
    status.textContent=result.events?"Добавлено "+result.events.inserted:result.error||result.status;
    await update();
  });
  bind("read",async()=>{
    const {symbol,channel,start,stop}=timed();
    display("venue-preview",await api("/api/market/events?"+new URLSearchParams({symbol,channel,start,stop,limit:50})));
  });
  for(const [id,method] of [["bars","aggregate"],["pin","snapshot"]])
    bind(id,async()=>display("venue-preview",await api("/api/market/events/"+method,timed())));
  for(const [id,method] of [["policy","policy"],["compact","compact"],["preview-expire","expire"],["save","configure"]])
    bind(id,async()=>{
      const data=identity();
      if(id==="save"){
        data.quota_bytes=$("venue-quota").value?Number($("venue-quota").value)*1048576:null;
        data.retention_ms=$("venue-days").value?Number($("venue-days").value)*86400000:null;
      }
      display("venue-storage",await api("/api/market/events/"+method,data));
    });
  bind("update",update);
  symbol.onchange=()=>{try{select();}catch(e){showError(e);}};
  channel.onchange=updateButtons;
  panel.ontoggle=()=>{if(panel.open)update().catch(showError);};
  setInterval(()=>{if(panel.open&&!document.hidden)refresh().catch(showError);},3000);
}
setupEventCenter();

function setupScanner(profiles){
  const el=id=>$("scan-"+id), selected=new Set(), endpoint="/api/market/scanner";
  const report=t=>el("message").textContent=t;
  let offset=0;
  const show=async(first=false)=>{
    const params=new URLSearchParams({profile:el("market").value,q:el("query").value,order:el("order").value,sort:el("sort").value,limit:100,offset,threshold:el("threshold").value});
    if(el("only").checked)params.set("watch","1");
    const result=await api(endpoint+"?"+params);
    el("prev").disabled=!offset;
    el("next").disabled=result.next===null;
    if(first){
      result.watch.symbols.forEach(s=>selected.add(s));
      for(const [k,id] of [["interval","interval"],["timeframe","tf"],["bars","bars"]])
        if(result.watch[k]!=null)el(id).value=result.watch[k];
      if(result.watch.error)el("log").textContent=result.watch.error;
    }
    const body=el("body");body.replaceChildren();
    for(const r of result.rows){

      const tr=body.insertRow(),star=document.createElement("input"),use=document.createElement("button");
      star.type="checkbox";star.checked=selected.has(r.symbol);star.setAttribute("aria-label",r.symbol);
      star.onchange=()=>{if(star.checked)selected.add(r.symbol);else selected.delete(r.symbol);report("Выбрано "+selected.size+" · сохраните изменения");};
      tr.insertCell().append(star);
      use.textContent=r.symbol;use.onclick=()=>{$("symbol").value=r.symbol;$("symbol").dispatchEvent(new Event("change",{bubbles:true}));};
      tr.insertCell().append(use);
      for(const k of ["last","change_pct","volume","bid","ask","open_interest","funding","deviation_pct"])
        tr.insertCell().textContent=r[k]==null?"—":Number(r[k].toPrecision(7)).toString();
      tr.insertCell().textContent=new Date(r.observed_ms).toLocaleString();
      tr.insertCell().textContent=r.flags.join(", ")||"—";tr.title=r.task_id;
    }
    const health=el("health");health.replaceChildren();
    for(const [host,h] of Object.entries(result.health)){
      const line=document.createElement("div");
      line.textContent=host.replace("https://","")+" · "+h.status+" · "+h.latency_ms+" мс · ошибок "+h.errors+"/"+h.requests;
      health.append(line);
    }
    report("С позиции "+(offset+1)+" · показано "+body.rows.length+" из "+result.total+" · выбрано "+selected.size);
  };
  profiles.forEach(p=>{const name=p.exchange+"."+p.market;el("market").add(new Option(name,name));});
  const bind=(id,fn)=>{el(id).onclick=async()=>{el(id).disabled=true;
    try{await fn();}catch(e){report(e.message);}finally{el(id).disabled=false;}};};
  bind("local",()=>show());
  bind("prev",async()=>{offset=Math.max(0,offset-100);await show();});
  bind("next",async()=>{offset+=100;await show();});
  for(const id of ["query","sort","order","market","only","threshold"])el(id).onchange=()=>{offset=0;show().catch(e=>report(e.message));};
  const options=()=>({symbols:[...selected],timeframe:el("tf").value,bars:Number(el("bars").value)});
  bind("save",async()=>{await api(endpoint+"/watch",{...options(),interval:Number(el("interval").value)});report("Сохранено · "+selected.size);});
  async function submit(action,run=false){
    const ref=run&&(await compile())&&compiledRef;
    if(run&&!ref)return;
    const profile=el("market").value;
    const names=profile?[profile]:profiles.filter(p=>p.market===p.default_market).map(p=>p.exchange+"."+p.market);
    const tasks=await api(endpoint+"/"+action,action==="refresh"?{profiles:names}:options());
    el("log").textContent="";
    report("Заданий в очереди · "+tasks.length);
    await Promise.all(tasks.map(async(task,i)=>{
      try{
        const result=await waitAcquisition(task.task_id);
        let info=result.error||(result.partial?'Частичная выборка':result.status);
        if(run&&result.status==="succeeded"&&result.snapshot_id){
          const job=await api("/api/market/data/backtest",{policy:el("quality").value,request:{schema_version:"openpine.job-request.2",input_ref:ref,snapshot_id:result.snapshot_id,timeout_seconds:300}});
          if(Object.keys(job.warnings).length)el("log").textContent+=JSON.stringify(job.warnings)+"\n";
          info="Бэктест "+job.job_id;
        }
        el("log").textContent+=(action==="refresh"?names[i]:task.task_id)+" · "+info+"\n";
      }catch(e){el("log").textContent+=task.task_id+" · "+e.message+"\n";}
    }));
    await show();
  }
  bind("fetch",()=>submit("refresh"));bind("sync",()=>submit("sync"));bind("run",()=>submit("sync",true));
  show(true).catch(e=>report(e.message));
}
