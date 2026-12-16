/* Offline versioned reference. Browsing and comparing never replace the active tab. */
(() => {
  const root=$('op-shell'), cache=new Map(), key='openpine.manual.1';
  const categories={
    functions:['Функции','Functions'], methods:['Методы','Methods'], variables:['Переменные','Variables'],
    constants:['Константы','Constants'], operators:['Операторы','Operators'], annotations:['Аннотации','Annotations'],
    syntax:['Синтаксис','Syntax'], keywords:['Ключевые слова','Keywords'], types:['Типы','Types'],
    technical:['Технические записи','Technical entries'], migration:['Миграция','Migration']
  };
  const labels={FULL:['Полная','Full'],PARTIAL:['Частичная','Partial'],MISSING:['Отсутствует','Missing'],
    OBSERVED:['Проверен один пример','Single observed example'],UNKNOWN:['Не оценена','Not assessed'],UNCHECKED:['Не сверено','Unchecked']};
  const notes={
    close:['Цена закрытия. На незакрытом баре значение может изменяться.','Closing price. Can change on an open bar.'],
    open:['Цена открытия бара.','Bar opening price.'],high:['Максимум бара.','Bar high.'],low:['Минимум бара.','Bar low.'],
    volume:['Объём бара в единицах источника.','Volume in source units.'],
    bar_index:['Номер бара, начиная с нуля.','Zero-based bar number.'],
    time:['Время открытия в миллисекундах Unix.','Bar opening time in Unix milliseconds.'],
    plot:['Выводит ряд значений на график.','Plots a series on the chart.'],
    sma:['Простое скользящее среднее.','Simple moving average.'],
    ema:['Экспоненциальное скользящее среднее.','Exponential moving average.'],
    rsi:['Индекс относительной силы.','Relative strength index.'],
    na:['Недоступное значение. Для проверки используйте na(x).','Missing value. Test with na(x).'],
    nz:['Заменяет na указанным значением или значением по умолчанию.','Replaces na with a supplied value or the default.'],
    var:['Сохраняет значение между барами.','Persists across bars.'],
    varip:['Сохраняет изменения между обновлениями текущего бара.','Persists between updates of the current bar.'],
    'log.error':['Записывает ошибку без остановки расчёта.','Logs an error without halting execution.'],
    'runtime.error':['Останавливает расчёт с диагностикой.','Stops execution and reports a diagnostic.'],
    'strategy.entry':['Формирует заявку на вход.','Creates an entry order.'],
    'strategy.exit':['Задаёт условия выхода из позиции.','Sets exit conditions.']
  };
  const node=(tag,text,cls)=>{
    const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;
  };
  function button(text,fn) {
    const b=node('button',text);b.type='button';b.onclick=()=>opShell.guard(fn);return b;
  }
  let prefs={lang:0,favorites:[],recent:[],mode:'float'};
  try{const p=JSON.parse(localStorage.getItem(key));if(Array.isArray(p?.favorites)&&Array.isArray(p?.recent))prefs={...prefs,...p};}catch{}
  const persist=()=>{try{localStorage.setItem(key,JSON.stringify(prefs));}catch{}};
  const tr=(ru,en)=>prefs.lang?en:ru;
  const title=k=>(labels[k]||categories[k])?.[prefs.lang]||k;
  const panel=node('section');panel.id='op-manual';panel.hidden=true;panel.setAttribute('role','region');
  const top=node('div',null,'ref-top'), filters=node('div',null,'ref-filters');
  const main=node('div',null,'ref-main'),list=node('div',null,'ref-list'),card=node('article');
  const versions=[1,2,3,4,5,6];
  const query=node('input');query.type='search';
  const version=node('select'),other=node('select'),category=node('select'),implementation=node('select'),tv=node('select'),history=node('select');
  const choose=(select,items,label)=>{
    const was=select.value;
    select.setAttribute('aria-label',label);
    select.replaceChildren(...items.map(([v,name])=>new Option(name,v)));
    if(items.some(([v])=>String(v)===was))select.value=was;
  };
  const count=node('small');
  let ticket=0,data=null,comparison=null,groups=[],selected=null;
  function load(v) {
    if(!cache.has(v))cache.set(v,api('/api/studio/manual/'+v).catch(error=>{cache.delete(v);throw error;}));
    return cache.get(v);
  }
  function position(mode) {
    prefs.mode=mode;panel.dataset.mode=mode;
    root.classList.toggle('ref-pinned',mode==='right'&&!panel.hidden);
    persist();
    if(mode==='float'){
      panel.style.top=Math.max(0,Math.min(innerHeight-100,prefs.y??72))+'px';
      panel.style.left=Math.max(0,Math.min(innerWidth-panel.offsetWidth,prefs.x??(innerWidth-panel.offsetWidth)/2))+'px';
    }
  }
  function close() {
    panel.hidden=true;root.classList.remove('ref-pinned');window.opIDE.editor()?.focus();
  }
  function controls() {
    const v=versions.map(i=>[i,'Pine v'+i]);
    choose(version,v,tr('Версия','Version'));
    choose(other,[['',tr('Сравнить','Compare')],...v],tr('Сравнить с версией','Compare to version'));
    choose(category,[['',tr('Все категории','All categories')],...Object.keys(categories).map(k=>[k,title(k)])],tr('Категория','Category'));
    choose(implementation,[['','OpenPine'],...['FULL','PARTIAL','MISSING','UNKNOWN'].map(k=>[k,title(k)])],'OpenPine');
    choose(tv,[['','TradingView'],['UNCHECKED',title('UNCHECKED')],['OBSERVED',tr('Есть наблюдение','Sample observed')]],'TradingView');
    choose(history,[['',tr('Все','All')],['favorites',tr('★ Избранное','★ Favorites')],['recent',tr('Недавние','Recent')]],tr('Список','List'));
    query.placeholder=tr('Символ, параметр или тип','Symbol, argument or type');
    query.setAttribute('aria-label',query.placeholder);
    const heading=node('strong',tr('Справочник Pine','Pine manual'));
    panel.setAttribute('aria-label',heading.textContent);
    top.replaceChildren(heading,version,other,button(tr('EN','RU'),()=>{
      prefs.lang=1-prefs.lang;persist();controls();render();
    }),button(tr('Окно','Float'),()=>position('float')),button(tr('Справа','Right'),()=>position('right')),
      button(tr('Развернуть','Full'),()=>position('full')),button('✕',close));
    filters.replaceChildren(query,category,implementation,tv,history,count);
  }
  function groupRows(rows) {
    const map=new Map();
    for(const row of rows) {
      const id=row.category+'|'+row.name;
      if(!map.has(id))map.set(id,{id,name:row.name,category:row.category,rows:[]});
      map.get(id).rows.push(row);
    }
    return [...map.values()].sort((a,b)=>a.name.localeCompare(b.name));
  }
  async function reload() {
    const token=++ticket;
    list.textContent=tr('Загрузка…','Loading…');card.replaceChildren();
    const [a,b]=await Promise.all([load(+version.value),other.value?load(+other.value):null]);
    if(token!==ticket)return;
    data=a;comparison=b;groups=groupRows(a.rows);
    render();
  }
  function select(group) {
    selected=group.id;
    prefs.recent=[selected,...prefs.recent.filter(x=>x!==selected)].slice(0,60);persist();
    for(const b of list.children)b.setAttribute('aria-pressed',String(b.dataset.entry===selected));
    details(group);
  }
  function render() {
    if(!data)return;
    const q=query.value.trim().toLowerCase();
    if(category.value==='migration'){
      list.replaceChildren();count.textContent='';card.replaceChildren();
      migration();return;
    }
    const entries=groups.filter(g=>
      (!category.value||g.category===category.value)&&(!history.value||prefs[history.value].includes(g.id))&&
      g.rows.some(r=>(!implementation.value||implementation.value===r.implementation)&&(!tv.value||tv.value===r.tradingview)&&
        (!q||[r.name,...r.syntax,...r.returns,...r.params.map(p=>p.name),...(notes[r.name]||[])].join(' ').toLowerCase().includes(q))));
    if(history.value==='recent')entries.sort((a,b)=>prefs.recent.indexOf(a.id)-prefs.recent.indexOf(b.id));
    else if(q)entries.sort((a,b)=>Number(b.name.toLowerCase()===q)-Number(a.name.toLowerCase()===q));
    count.textContent=entries.length+' / '+groups.length;
    const chosen=entries.find(g=>g.id===selected)||entries[0];
    list.replaceChildren(...entries.map(g=>{
      const b=button((prefs.favorites.includes(g.id)?'★ ':'')+g.name,()=>select(g));
      b.dataset.entry=g.id;b.title=title(g.category);
      b.setAttribute('aria-pressed',String(g===chosen));return b;
    }));
    if(chosen)details(chosen);
    else card.textContent=tr('Нет совпадений в этой версии или с такими статусами.','No matches for this version or status.');
  }
  function migration() {
    card.append(node('h3',tr('Сопоставление версий','Version comparison')));
    card.append(node('p',tr('Изменения состава справочника. Это не автоматическая замена кода.','Reference inventory changes. Review your code before migration.')));
    const targets={'study':'indicator','sma':'ta.sma','ema':'ta.ema','rsi':'ta.rsi','security':'request.security','abs':'math.abs','round':'math.round'};
    for(const [a,b] of Object.entries(targets))card.append(node('code',a+'  →  '+b+'   ·   v4 → v5'));
    if(!comparison){card.append(node('p',tr('Выберите вторую версию в списке «Сравнить».','Select a second version above.')));return;}
    for(const [a,b] of [[data,comparison],[comparison,data]]) {
      const ids=new Set(groupRows(b.rows).map(g=>g.id));
      card.append(node('h4','v'+a.version+' − v'+b.version),
        node('p',groupRows(a.rows).filter(g=>!ids.has(g.id)).map(g=>g.name).join(' · ')||'—'));
    }
  }
  function signature(r) {
    if(r.syntax.length)return r.syntax.join('\n');
    return r.name+(r.params.length?'('+r.params.map(p=>p.name).join(', ')+')':'');
  }
  function describe(v,rows) {
    card.append(node('h4','Pine v'+v+' · '+tr('Перегрузки','Overloads')+' '+rows.length));
    if(!rows.length)card.append(node('p',tr('Нет записи в этой версии.','No entry for this version.')));
    for(const r of rows) {
      card.append(node('pre',signature(r)),node('div','OpenPine · '+title(r.implementation)+'     TradingView · '+title(r.tradingview),'ref-status'));
      if(r.scope)card.append(node('small',r.scope));
      if(r.issues.length)card.append(node('small',tr('Замечания к источнику','Source issues')+' · '+r.issues.join(', ')));
      for(const rule of r.claims)card.append(node('p',rule.status+' · '+rule.claim));
      if(r.params.length) {
        const table=node('table');
        for(const p of r.params) {
          const row=table.insertRow();
          for(const text of [p.name,p.types.join(' | ')||'—',p.required,...p.defaults])row.insertCell().textContent=text;
        }
        card.append(table);
      }
      card.append(node('p',tr('Возвращает','Returns')+' · '+(r.returns.join(' | ')||tr('нет данных','not documented'))));
      const source=node('details');source.append(node('summary',tr('Источники','Sources')+' · '+r.review+' · '+r.basis));
      for(const item of r.sources) {
        const link=node('a',item.label);link.href=item.url;link.target='_blank';link.rel='noopener noreferrer';
        source.append(link);
      }
      source.append(node('small',r.id));card.append(source);
    }
  }

  async function example(ex,command) {
    if(command==='copy'){await navigator.clipboard.writeText(ex.code);return;}
    if(busy)throw Error(tr('Дождитесь окончания расчёта','Wait for the current run.'));
    close();
    if(command==='insert'){
      const cm=opIDE.editor();
      opShell.dock('editor');cm.replaceSelection(ex.code,'end');cm.focus();return;
    }
    await opShell.addTab('pine-v'+data.version+'-'+ex.title.replace(/[^\w.-]/g,'-').slice(0,84)+'.pine',ex.code);
    if(command==='new')return;
    const before=resultJob;
    await run();
    if(command==='debug'&&resultJob&&resultJob!==before)window.opDebug.atBar(0,'debug');
  }
  function details(g) {
    const star=prefs.favorites.includes(g.id);
    const heading=node('h3');
    heading.append(node('span',g.name),button(star?'★':'☆',()=>{
      prefs.favorites=star?prefs.favorites.filter(x=>x!==g.id):[g.id,...prefs.favorites];
      selected=g.id;persist();render();
    }));
    card.replaceChildren(heading,node('small',title(g.category)+' · '+g.rows[0].namespace));
    const note=notes[g.name]||notes[g.name.split('.').at(-1)];
    if(note)card.append(node('p',note[prefs.lang]));
    describe(data.version,g.rows);
    if(comparison)describe(comparison.version,comparison.rows.filter(r=>r.name===g.name&&r.category===g.category));
    card.append(node('small',tr('Неуказанные особенности na и realtime не подтверждены. Статус OpenPine относится к историческому профилю.','Unlisted na and realtime details are unverified. OpenPine status refers to the historical profile.')));
    const related=groups.filter(x=>x.id!==g.id&&x.category===g.category&&x.rows[0].namespace===g.rows[0].namespace);
    if(related.length) {
      const row=node('div',null,'ref-actions');
      row.append(node('strong',tr('См. также','Related')));
      for(const x of related.slice(0,7))row.append(button(x.name,()=>open(x.name,+version.value)));
      card.append(row);
    }
    const examples=data.examples.filter(ex=>ex.names.includes(g.name));
    card.append(node('h4',tr('Примеры','Examples')));
    if(!examples.length)card.append(node('p',tr('Для этого символа нет проверенного примера. Ниже общие примеры версии.','No tested example for this symbol. General version samples follow.')));
    for(const ex of examples.length?examples:data.examples.filter(x=>!x.provenance)) {
      const box=node('details'),actions=node('div',null,'ref-actions');
      box.open=examples[0]===ex;
      box.append(node('summary',ex.title),node('pre',ex.code),actions);
      for(const [command,label] of Object.entries({copy:tr('Копировать','Copy'),insert:tr('Вставить в курсор','Insert at cursor'),
          new:tr('Новая вкладка','New tab'),run:tr('Запустить','Run'),debug:tr('Отладка','Debug')}))
        actions.append(button(label,()=>example(ex,command)));
      if(ex.provenance)box.append(node('small',ex.provenance));
      if(ex.fixture_required)box.append(node('p',tr('Для воспроизведения нужны входные данные исходного теста.','Reproduction requires the original test inputs.')));
      card.append(box);
    }
    card.scrollTop=0;
  }
  async function open(name='',v=opIDE.version()) {
    controls();version.value=String(v);other.value=category.value=implementation.value=tv.value=history.value='';
    query.value=name||'';selected=null;panel.hidden=false;position(prefs.mode);
    await reload();
    const exact=groups.find(g=>g.name===name);
    if(exact)select(exact);
    query.focus();query.select();
  }
  version.onchange=other.onchange=()=>opShell.guard(reload);
  category.onchange=implementation.onchange=tv.onchange=history.onchange=render;
  query.oninput=()=>{selected=null;render();};
  query.onkeydown=e=>{if(e.key==='Enter')list.firstElementChild?.click();};
  top.onpointerdown=e=>{
    if(prefs.mode!=='float'||e.target.closest('button,select'))return;
    const r=panel.getBoundingClientRect();
    top.setPointerCapture(e.pointerId);
    top.onpointermove=p=>{
      if(!top.hasPointerCapture(p.pointerId))return;
      prefs.x=r.left+p.clientX-e.clientX;prefs.y=r.top+p.clientY-e.clientY;
      position('float');
    };
  };
  panel.onkeydown=e=>{if(e.key==='Escape'){e.preventDefault();close();}};
  main.append(list,card);panel.append(top,filters,main);document.body.append(panel);
  const badge=document.querySelector('#op-file-actions .op-pine-badge');
  badge.tabIndex=0;badge.setAttribute('role','button');badge.title='Справочник Pine · F1';
  badge.onclick=()=>opShell.guard(()=>open());
  badge.onkeydown=e=>{if(['Enter',' '].includes(e.key))badge.click();};
  document.addEventListener('keydown',e=>{
    if(e.key==='F1'&&!root.hidden&&!document.querySelector('dialog[open]')){
      e.preventDefault();e.stopPropagation();opShell.guard(()=>open(opIDE.symbol()));
    }
  },true);
  new MutationObserver(()=>{if(root.hidden)close();}).observe(root,{attributes:true,attributeFilter:['hidden']});
  window.opReference={open,close,load};
})();
