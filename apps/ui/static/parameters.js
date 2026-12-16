"use strict";
let inputSchema=null,inputControls=new Map(),inputPresets=[];
const inputPanel=document.createElement('section');inputPanel.id='input-panel';inputPanel.className='parameter-panel';inputPanel.hidden=true;
inputPanel.innerHTML='<h2>Параметры скрипта</h2><p class="muted">Настройки закрепляются при запуске. Изменение не затронет сохранённые результаты.</p><div id="input-fields"></div><label for="preset-select">Сохранённый набор</label><select id="preset-select"><option value="">По умолчанию</option></select><div class="live-actions"><input id="preset-name" placeholder="Название набора" aria-label="Название набора"><button id="preset-save" class="secondary">Сохранить</button><button id="input-reset" class="text-button">По умолчанию</button></div><p id="preset-status" role="status"></p>';
document.querySelector('.source-card').append(inputPanel);
function setInputLock(on){for(const control of inputPanel.querySelectorAll('input,textarea,select,button'))control.disabled=on||control.dataset.inactive==='true';}
function clearInputSchema(){inputSchema=null;inputControls.clear();inputPanel.hidden=true;}
async function setInputSchema(schema){
  clearInputSchema();if(!schema?.definitions?.length)return;inputSchema=schema;inputPanel.hidden=false;$('input-fields').replaceChildren();inputControls.clear();
  for(const definition of schema.definitions){
    const label=document.createElement('label'),caption=document.createElement('span');caption.textContent=(definition.group?definition.group+' · ':'')+(definition.title||definition.name);label.append(caption);
    const kind=definition.input_type,options=kind==='source'?(definition.source_slots||['open','high','low','close','volume']):definition.options_text||[],control=document.createElement(options.length?'select':kind==='text_area'?'textarea':'input');
    control.id='parameter-'+definition.name;control.dataset.kind=kind;control.dataset.inactive=String(!definition.active);control.title=definition.tooltip;control.disabled=busy||!definition.active;
    if(options.length)for(const [index,value] of options.entries()){const option=document.createElement('option');option.value=kind.startsWith('enum:')?definition.options[index]:value;option.textContent=value===''&&definition.inherits_primary?(kind==='symbol'?'Основной инструмент':'Основной интервал'):value;control.append(option);}
    else if(kind==='bool')control.type='checkbox';
    else if(kind==='time'){
      caption.textContent+=' · UTC';control.type='datetime-local';control.step='0.001';
      control.min='0001-01-01T00:00';control.max='9999-12-31T23:59:59.999';
    }else if(kind==='text_area'){control.rows=4;control.maxLength=4096;}
    else{control.type='text';if(['int','float','price'].includes(kind))control.inputMode=kind==='int'?'numeric':'decimal';}
    if(kind==='bool')control.checked=definition.default;
    else if(kind==='time')control.valueAsNumber=definition.default;
    else control.value=kind.startsWith('enum:')?definition.default:definition.default_text;
    if(kind==='symbol')control.placeholder='BINANCE:BTCUSDT';
    if(kind==='timeframe')control.placeholder='1, 60, D, W, M';
    if(kind==='session'&&!options.length){control.placeholder='0930-1600:23456';control.maxLength=87;}
    if(definition.inherits_primary){control.placeholder=kind==='symbol'?'Основной инструмент':'Основной интервал';const help=document.createElement('small');help.textContent='Пустое значение использует основной '+(kind==='symbol'?'инструмент.':'интервал.');label.append(help);}
    if(['bool','int','float'].includes(kind))control.addEventListener('change',refreshInputActivation);
    if(definition.confirm)caption.textContent+=' · подтвердить при запуске';
    if(kind==='color')attachColorPicker(label,control);
    inputControls.set(definition.input_id,{control,definition});label.append(control);if(definition.tooltip){const help=document.createElement('small');help.textContent=definition.tooltip;label.append(help);}$('input-fields').append(label);
    if ((kind==='price' || kind==='time') && definition.confirm) {
      const button=document.createElement('button');
      button.type='button';button.className='text-button point-picker';
      button.textContent='Выбрать на графике';button.disabled=control.disabled;
      button.dataset.inactive=control.dataset.inactive;
      button.onclick=()=>openInputChart(definition);
      $('input-fields').append(button);
    }
  }
  refreshInputActivation();
  $('preset-name').value='';$('preset-status').textContent='';await refreshInputPresets();
}
function inputIsActive(definition) {
  if (!definition.active_when?.length) return definition.active;
  const stack=[];
  for (const token of definition.active_when) {
    if (token.startsWith('input:')) stack.push(inputControls.get(token).control.checked);
    else if (token.startsWith('bool:input:')) stack.push(Boolean(Number(inputControls.get(token.slice(5)).control.value)));
    else if (token==='true'||token==='false') stack.push(token==='true');
    else if (token==='not') stack.push(!stack.pop());
    else {
      const right=stack.pop(), left=stack.pop();
      stack.push(token==='and'?left&&right:token==='or'?left||right:token==='=='?left===right:left!==right);
    }
  }
  return stack[0];
}
function refreshInputActivation() {
  for (const {control,definition} of inputControls.values()) {
    if (!definition.active_when?.length) continue;
    const active=inputIsActive(definition);
    const label=control.closest('label'),fields=[...label.querySelectorAll('input,textarea,select')];
    if (label.nextElementSibling?.classList.contains('point-picker')) fields.push(label.nextElementSibling);
    for (const field of fields) {
      field.dataset.inactive=String(!active);
      field.disabled=busy||!active;
    }
  }
}
function openInputChart(definition) {
  const ref=typeof snapshot==='undefined'?null:snapshot?.sha256;
  if (!ref) { $('preset-status').textContent='Подготовьте рыночные данные для выбора точки.'; return; }
  const schema=inputSchema, targets=[inputControls.get(definition.input_id)];
  if (definition.inline) {
    const pair=[...inputControls.values()].filter(({definition:d})=>
      d.confirm && d.inline===definition.inline && d.group===definition.group &&
      ['time','price'].includes(d.input_type) && inputIsActive(d));
    if (pair.length===2 && pair[0].definition.input_type!==pair[1].definition.input_type)
      targets.splice(0,1,...pair);
  }
  const dialog=document.createElement('dialog');
  dialog.className='input-chart';
  dialog.innerHTML='<h2></h2><p role="status"></p><canvas aria-label="Выбор свечи и цены"></canvas>'+
    '<div class="live-actions"><button class="secondary">← Ранее</button><button class="secondary">Позже →</button>'+
    '<button class="text-button">Отмена</button></div>';
  const [back,next,cancel]=dialog.querySelectorAll('button'), canvas=dialog.querySelector('canvas');
  const message=dialog.querySelector('p');
  dialog.querySelector('h2').textContent=targets.map(({definition:d})=>d.title||d.name).join(' · ');
  document.body.append(dialog);
  dialog.showModal();
  const limit=160;
  let bars=[], transform, start=0, total=0;
  function paint() {
    transform=bars.length && renderPineCanvas(canvas,{
      primary:pineCanvasDomain([],[],[],[],[],[],[],v=>Number(v.toPrecision(8)).toString()),
      bars,start:0,end:bars.length,origin:start,market:true,candles:true,centered:true
    });
  }
  const observer=new ResizeObserver(paint);
  observer.observe(canvas);
  dialog.onclose=()=>{observer.disconnect();dialog.remove();};
  cancel.onclick=()=>dialog.close();
  async function load(offset) {
    bars=[];transform=null;
    back.disabled=next.disabled=true;
    message.textContent='Загрузка свечей…';
    try {
      const page=await api('/api/datasets/'+ref+'/chart?start='+offset+'&limit='+limit);
      if (!dialog.open) return;
      if (page.snapshot_id!==ref || page.start!==offset || !page.bars.length)
        throw new Error('В этом окне нет свечей');
      ({bars,start,total}=page);
      message.textContent='Выберите точку · свечи '+(start+1)+'–'+(start+bars.length)+' из '+total;
      back.disabled=start===0;next.disabled=start+bars.length>=total;
      paint();
    } catch (error) { message.textContent=error.message; }
  }
  back.onclick=()=>load(Math.max(0,start-limit));
  next.onclick=()=>load(Math.min(start+bars.length,total-limit));
  function point(event) {
    if (!transform) return;
    const rect=canvas.getBoundingClientRect(),x=event.clientX-rect.left,y=event.clientY-rect.top;
    const {left,right,top,bottom}=transform;
    if (x<left||x>=right||y<top||y>bottom) return;
    const index=Math.min(bars.length-1,Math.floor((x-left)/(right-left)*bars.length));
    const time=bars[index].time,price=transform.price(y);
    if (!Number.isFinite(price)||!Number.isSafeInteger(time)||Math.abs(time)>8640000000000000) return;
    return {time,price,index,y};
  }
  canvas.onpointermove=event=>{
    const value=point(event);
    if (!value) return;
    const {time,price,index,y}=value;
    message.textContent=new Date(time).toISOString()+' · '+price.toPrecision(10);
    paint();
    const ctx=canvas.getContext('2d'), x=transform.x(index);
    ctx.strokeStyle='#5de4c2';ctx.setLineDash([4,3]);ctx.beginPath();
    ctx.moveTo(x,transform.top);ctx.lineTo(x,transform.bottom);
    ctx.moveTo(transform.left,y);ctx.lineTo(transform.right,y);ctx.stroke();ctx.setLineDash([]);
  };
  canvas.onclick=event=>{
    const value=point(event);
    if (!value) return;
    if (busy||inputSchema!==schema||snapshot?.sha256!==ref||targets.some(t=>t.control.disabled)) {
      dialog.close();return;
    }
    const candidate=targets.find(t=>t.definition.input_type==='time')?.control.cloneNode();
    if (candidate) {
      candidate.valueAsNumber=value.time;
      if (!candidate.validity.valid || candidate.valueAsNumber!==value.time) {
        message.textContent='Время открытия вне диапазона параметра';return;
      }
    }
    for (const {control,definition:d} of targets) {
      if (d.input_type==='time') control.valueAsNumber=value.time;
      else control.value=String(value.price);
    }
    for (const {control} of targets) control.dispatchEvent(new Event('change',{bubbles:true}));
    dialog.close();
  };
  load(Math.max(0,(snapshot.identity?.count??0)-limit));
}

function confirmInputValues() {
  const rows=[];
  for (const {control,definition} of inputControls.values()) {
    if (!definition.confirm || !inputIsActive(definition)) continue;
    const value=definition.input_type==='bool'?control.checked:control.selectedOptions?.[0]?.textContent??control.value;
    rows.push((definition.title||definition.name)+' = '+value);
  }
  return !rows.length || window.confirm('Подтвердите параметры запуска\n'+rows.join('\n'));
}
function getInputOverrides(){
  const values={};for(const [id,{control,definition}]of inputControls){let value=control.value;
    if(definition.input_type==='bool')value=control.checked;
    else if(definition.input_type==='time'){
      value=control.valueAsNumber;
      if(!Number.isSafeInteger(value)||!control.validity.valid)throw new Error('Введите корректные дату и время UTC для '+(definition.title||definition.name));
    }
    else if(definition.input_type==='int'){if(!/^(0|-?[1-9][0-9]*)$/.test(value))throw new Error(`Введите целое число: ${definition.title||definition.name}`);value={$int:value};}
    else if(['float','price'].includes(definition.input_type)){if(!value.trim()||!Number.isFinite(Number(value)))throw new Error(`Введите конечное число: ${definition.title||definition.name}`);value=Number(value);}
    else if(definition.input_type==='color'){if(!/^#[0-9a-f]{6}([0-9a-f]{2})?$/i.test(value))throw new Error(`Введите HEX-цвет: ${definition.title||definition.name}`);value=value.toUpperCase()+(value.length===7?'FF':'');}
    values[id]=value;
  }return values;
}
function applyInputValues(values){
  for(const [id,{control,definition}]of inputControls){
    const value=values?values[id]:definition.default;
    if(definition.input_type==='bool')control.checked=value;
    else if(definition.input_type==='time')control.valueAsNumber=value;
    else control.value=values?(value?.$int??String(value)):definition.input_type.startsWith('enum:')?definition.default:definition.default_text;
    if(definition.input_type==='color')control.dispatchEvent(new Event('input'));
  }
  refreshInputActivation();
}
async function refreshInputPresets(){
  if(!inputSchema)return;const hash=inputSchema.sha256,ref=compiledRef,data=await api('/api/presets?input_ref='+encodeURIComponent(ref));if(inputSchema?.sha256!==hash||compiledRef!==ref)return;
  inputPresets=data.presets;$('preset-select').replaceChildren(new Option('По умолчанию',''));for(const preset of inputPresets)$('preset-select').append(new Option(preset.name,preset.preset_id));
}
$('preset-select').onchange=()=>{const preset=inputPresets.find(p=>p.preset_id===$('preset-select').value);applyInputValues(preset?.inputs);$('preset-name').value=preset?.name||'';$('preset-status').textContent=preset?`Ревизия ${preset.revision}`:'';};
$('input-reset').onclick=()=>{applyInputValues(null);$('preset-select').value='';$('preset-name').value='';$('preset-status').textContent='Значения по умолчанию';};
$('preset-save').onclick=async()=>{try{const name=$('preset-name').value.trim(),old=inputPresets.find(p=>p.name===name);if(!name)throw new Error('Укажите название набора');const saved=await api('/api/presets',{input_ref:compiledRef,name,inputs:getInputOverrides(),expected_revision:old?.revision??null});await refreshInputPresets();$('preset-select').value=saved.preset_id;$('preset-status').textContent=`Сохранено · ревизия ${saved.revision}`;}catch(error){$('preset-status').textContent=error.message;}};

function attachColorPicker(label,control){
  const row=document.createElement('div'),picker=document.createElement('input'),alpha=document.createElement('input'),caption=document.createElement('small');
  picker.type='color';picker.setAttribute('aria-label','Цвет');alpha.type='range';alpha.min='0';alpha.max='255';alpha.step='1';alpha.setAttribute('aria-label','Непрозрачность');
  for(const element of [picker,alpha]){element.dataset.inactive=control.dataset.inactive;element.disabled=control.disabled;}
  function sync(){if(!/^#[0-9a-f]{6}([0-9a-f]{2})?$/i.test(control.value))return;picker.value=control.value.slice(0,7);alpha.value=String(control.value.length===9?parseInt(control.value.slice(7),16):255);caption.textContent='Непрозрачность: '+Math.round(Number(alpha.value)*100/255)+'%';}
  function change(){control.value=picker.value.toUpperCase()+Number(alpha.value).toString(16).padStart(2,'0').toUpperCase();sync();control.dispatchEvent(new Event('change',{bubbles:true}));}
  picker.oninput=change;alpha.oninput=change;control.addEventListener('input',sync);sync();row.append(picker,alpha,caption);label.append(row);
}
