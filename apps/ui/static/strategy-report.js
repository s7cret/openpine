/* Run-level analytics are independent of the panned price window. */
(() => {
  const panel = document.getElementById('op-strategy');
  const viewport = document.getElementById('op-strategy-window');
  const request = new LatestRequest();
  const tabs = {summary:'Обзор',trade:'Сделки',journal:'Заявки и исполнения',
    month:'Периоды',compare:'Сравнить',window:'На графике',help:'Формулы'};
  const names = {fill:'Исполнение',entry:'Вход',exit:'Выход',partial:'Частичный выход',
    add:'Добавление',order:'Заявка',cancelled:'Отмена',replaced:'Замена',ignored:'Пропуск',
    commission_calculated:'Комиссия',protection_trigger:'Защита',entry_trigger:'Условие входа',
    trailing_updated:'Перенос стопа',risk_liquidation:'Ликвидация'};
  const metrics = {profit:'P&L',return_pct:'Доход, %',max_dd:'Макс. просадка',max_dd_pct:'Просадка, %',
    trades:'Сделки',win_rate:'Выигрыши, %',profit_factor:'Profit Factor',sharpe:'Sharpe',sortino:'Sortino',
    commission:'Комиссии',slippage:'Проскальзывание',hold_pct:'Buy & Hold, %',initial:'Старт',
    equity:'Капитал',balance:'Баланс',position:'Позиция',orders:'Заявки',cancelled:'Отмены',
    fills:'Исполнения',entries:'Входы',exits:'Выходы',partials:'Частичные',max_lots:'Макс. лотов'};
  const formatter = new Intl.NumberFormat('ru',{maximumSignificantDigits:9});
  const fmt = n => n == null ? '—' : Number.isFinite(+n) ? formatter.format(+n) : String(n);
  const date = ms => new Date(ms).toISOString().slice(0,19).replace('T',' ');
  const tone = n => n > 0 ? 'op-gain' : n < 0 ? 'op-loss' : '';
  const period = () => ['day','month','year'].includes(tab);
  const node = (tag,text,cls) => {
    const n = document.createElement(tag);
    if (text != null) n.textContent = text;
    if (cls) n.className = cls;
    return n;
  };
  function action(label,fn,disabled=false) {
    const b=node('button',label);
    b.type='button'; b.onclick=fn; b.disabled=disabled;
    return b;
  }
  function select(label,values,current) {
    const s=node('select');
    s.setAttribute('aria-label',label);
    for(const [k,v] of Object.entries(values)) s.add(new Option(v,k));
    s.value=current;
    return s;
  }
  const header=node('nav',null,'sr-tabs'), body=node('section',null,'sr-body');
  panel.prepend(header,body);
  let job, tab='summary', filters={}, summary, offset=0, shown=false;
  const url = (id,kind,params) => '/api/jobs/'+id+'/strategy-'+kind+'?'+new URLSearchParams(params);
  function csv(type,params={}) {
    const a=node('a',type==='curve'?'Кривые CSV':'Скачать CSV');
    a.href=url(job,'csv',{tab:type,...params});
    a.download=job+'-'+type+'.csv';
    return a;
  }
  function values(s) {
    return {...s,...s.final,...s.sides.all,...s.ratios,
      hold_pct:s.final.hold == null || +s.initial<=0 ? null : (+s.final.hold/+s.initial-1)*100};
  }
  function table(columns,rows,open) {
    const wrapper=node('div',null,'sr-scroll'),t=node('table'),h=t.createTHead().insertRow();
    for(const title of Object.values(columns)) h.append(node('th',title));
    const b=t.createTBody();
    for(const row of rows) {
      const tr=b.insertRow();
      for(const field of Object.keys(columns)) {
        const td=tr.insertCell(), v=row[field];
        if(v instanceof Node) td.append(v);
        else td.textContent=v??'—';
        if(['profit','net_profit','return_pct','closed'].includes(field)) td.className=tone(row.sign);
      }
      if(open) {
        tr.tabIndex=0;
        tr.onclick=()=>open(row);
        tr.onkeydown=e=>{if(e.key==='Enter') open(row);};
      }
    }
    wrapper.append(t);
    return wrapper;
  }
  function display(columns,rows) {
    return rows.map(r=>Object.fromEntries(Object.keys(columns).map(k=>[k,fmt(r[k])])));
  }
  function curve(s,fields) {
    const chart=node('div',null,'sr-curve');
    const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
    svg.setAttribute('viewBox','0 0 760 96');svg.setAttribute('preserveAspectRatio','none');
    const vals=s.curve.flatMap(p=>fields.map(([k])=>p[k]).filter(n=>n!=null).map(Number));
    const low=Math.min(...vals),high=Math.max(...vals),caption=node('div',null,'sr-inline');
    const range=node('small',fmt(low)+' … '+fmt(high));
    function describe(p) {
      caption.replaceChildren();
      for(const [k,name,color] of fields) {
        const label=node('span',name+' '+fmt(p[k]));
        label.style.color=color;
        caption.append(label);
      }
      caption.append(node('small',date(p.time)+' UTC'),range);
    }
    describe(s.final);
    const x=p=>4+752*(p.bar-s.curve[0].bar)/Math.max(1,s.final.bar-s.curve[0].bar);
    for(const [k,,color] of fields) {
      const path=document.createElementNS(ns,'path');
      path.setAttribute('d',s.curve.filter(p=>p[k]!=null).map((p,i)=>
        (i?'L':'M')+x(p)+' '+(high===low?48:91-86*(+p[k]-low)/(high-low))+'h0.3').join(' '));
      path.setAttribute('stroke',color);path.setAttribute('fill','none');
      path.setAttribute('stroke-width','1.75');path.setAttribute('vector-effect','non-scaling-stroke');
      svg.append(path);
    }
    const nearest=e=>{
      const r=svg.getBoundingClientRect(),at=(e.clientX-r.left)*760/r.width;
      return s.curve.reduce((a,b)=>Math.abs(x(a)-at)<Math.abs(x(b)-at)?a:b);
    };
    svg.onpointermove=e=>describe(nearest(e));
    svg.onpointerleave=()=>describe(s.final);
    svg.onclick=e=>window.opJump(nearest(e).bar);
    chart.append(caption,svg);
    return chart;
  }
  function overview(s) {
    const line=node('div',null,'sr-inline'), data=values(s);
    line.append(node('strong',s.symbol+' · '+s.timeframe),node('span',date(s.start)+' → '+date(s.end)+' UTC'),
      node('span',s.job_id.slice(0,8)),csv('curve'));
    const cards=node('div',null,'sr-cards');
    for(const [k,label] of Object.entries(metrics)) {
      const item=node('div');
      item.append(node('small',label),node('strong',fmt(data[k]),['profit','return_pct'].includes(k)?tone(data[k]):''));
      cards.append(item);
    }
    const charts=node('div',null,'sr-charts');
    charts.append(curve(s,[['balance','Баланс','#81adfb'],['hold','Buy & Hold','#ffbc68'],['equity','Капитал','#25c6a2']]),
      curve(s,[['drawdown','Просадка','#f36273']]));
    const columns={side:'Направление',trades:'Сделки',wins:'Плюс',losses:'Минус',win_rate:'Плюс, %',
      closed:'Закрытый P&L',gain:'Прибыль',loss:'Убыток',fees:'Комиссии',profit_factor:'Profit Factor',
      average:'Средняя',mean_bars:'Баров в среднем'};
    const rows=display(columns,Object.entries(s.sides).map(([k,v])=>({...v,side:{all:'Все',long:'Long',short:'Short'}[k]})));
    body.replaceChildren(line,cards,charts,table(columns,rows),
      node('small','Sharpe и Sortino · '+s.ratios.months+' мес. UTC · ставка '+fmt(s.rate)+'% годовых · прочерк означает отсутствие данных или нулевой знаменатель.'));
  }

  function controls() {
    const form=node('form',null,'sr-inline');
    if(period()) {
      for(const [k,label] of Object.entries({day:'По дням',month:'По месяцам',year:'По годам'}))
        form.append(action(label,()=>choose(k),tab===k));
    } else {
      const side=select('Направление',{'':'Оба направления','1':tab==='trade'?'Long':'Покупка','-1':tab==='trade'?'Short':'Продажа'},filters.side||'');
      const variant=tab==='trade'?'outcome':'kind';
      const extra=select('Фильтр',tab==='trade'?{'':'Любой P&L','1':'Прибыль','-1':'Убыток'}:{'':'Все события',...names},filters[variant]||'');
      const search=node('input');search.placeholder='ID или текст';search.maxLength=160;search.value=filters.query||'';
      const dates=['start','end'].map((key,i)=>{
        const n=node('input');n.type='date';n.title=i?'До конца дня UTC':'С начала дня UTC';
        n.setAttribute('aria-label',n.title);
        if(filters[key]!=null) n.value=date(+filters[key]-i*86400000).slice(0,10);
        return n;
      });
      const submit=node('button','Применить');submit.type='submit';
      form.append(search,side,extra,...dates,submit,action('Сбросить',()=>choose(tab)));
      form.onsubmit=e=>{
        e.preventDefault();
        const params={query:search.value.trim(),side:side.value,[variant]:extra.value};
        dates.forEach((n,i)=>{if(n.value) params[i?'end':'start']=n.valueAsNumber+i*86400000;});
        choose(tab,params);
      };
    }
    form.append(csv(tab,filters));
    return form;
  }

  function rows(result) {
    const trade=tab==='trade';
    const columns=trade?{entry_time:'Вход UTC',exit_time:'Выход UTC',entry_id:'ID',direction:'Сторона',
      quantity:'Объём',entry_price:'Вход',exit_price:'Выход',commission:'Комиссия',net_profit:'P&L',
      mae:'MAE',mfe:'MFE',bars:'Бары',duration:'Время',depth:'Лот №'}:period()?
      {period:'UTC',start:'Начало',equity:'Конец',profit:'P&L',return_pct:'Доход, %',trades:'Сделки',
       closed:'Закрытый P&L',fees:'Комиссии сделок',win_rate:'Плюс, %',profit_factor:'Profit Factor'}:
      {time:'UTC',bar:'Бар',kind:'Событие',role:'Роль',entry_id:'ID входа',exit_id:'ID выхода',
       direction:'Сторона',quantity:'Объём',price:'Цена',limit:'Limit',stop:'Stop',commission:'Комиссия',
       reference:'До сдвига',slippage:'Проскальзывание',depth:'Лотов',reason:'Причина',order_id:'Заявка'};
    const detail=node('div',null,'sr-selection');
    function inspect({raw:r}) {
      detail.replaceChildren();
      if(trade) {
        detail.append(action('Вход · '+r.entry_bar,()=>window.opJump(r.entry_bar)),
          action('Выход · '+r.exit_bar,()=>window.opJump(r.exit_bar)),
          action('Исполнение входа',()=>choose('journal',{query:r.entry_fill_id})),
          action('Исполнение выхода',()=>choose('journal',{query:r.exit_fill_id})));
        window.opJump(r.exit_bar);
      } else {
        window.opJump(r.bar);
        detail.append(action('Бар '+r.bar,()=>window.opJump(r.bar)));
        if(r.order_id) detail.append(action('История заявки',()=>choose('journal',{query:r.parent_order||r.order_id})));
        if(r.fill_id) detail.append(action('Связанные сделки',()=>choose('trade',{query:r.fill_id})));
      }
      const raw=node('details');
      raw.append(node('summary','Подробности · №'+r.sequence),node('pre',JSON.stringify(r,null,2)));
      detail.append(raw);
      panel.scrollTop=0;
    }
    const items=result.rows.map(r=>{
      const [row]=display(columns,[r]);
      row.raw=r;row.sign=r.net_profit??r.profit;
      if(period())return row;
      row.direction=r.direction===1?(trade?'Long':'Покупка'):r.direction===-1?(trade?'Short':'Продажа'):'—';
      row.entry_id=r.entry_id??'—';row.exit_id=r.exit_id??'—';
      if(trade) {
        row.entry_time=date(r.entry_time); row.exit_time=date(r.exit_time);
        row.duration=fmt(r.duration_ms/60000)+' мин';
        if(r.extremes==='close'){row.mae+=' *';row.mfe+=' *';}
      } else {
        row.time=date(r.time);row.kind=names[r.kind]||r.kind;row.role=names[r.role]||r.role||'—';
      }
      return row;
    });
    const actions=controls();
    actions.append(action('←',()=>choose(tab,filters,offset-50),!offset),
      node('span',items.length?(offset+1)+'–'+(offset+items.length):'Нет записей'),
      action('→',()=>choose(tab,filters,result.next),result.next==null));
    body.replaceChildren(actions,detail,table(columns,items,period()?null:inspect));
    if(trade)body.append(node('small','* Оценка по ценам исполнения и закрытиям. Выберите строку для перехода к сделке.'));
  }

  function compare(jobs) {
    const list=jobs.filter(j=>j.result_sha256&&j.job_id!==job);
    const picker=select('Другой запуск',{'':'Выберите завершённый запуск',...Object.fromEntries(list.map(j=>[j.job_id,j.job_id]))},'');
    const diff=node('div');
    body.replaceChildren(picker,diff);
    picker.onchange=()=>{
      request.invalidate();diff.replaceChildren();
      if(!picker.value)return;
      diff.textContent='Расчёт…';
      request.run(signal=>api(url(picker.value,'report',{}),undefined,{signal}),other=>{
        const a=values(summary),b=values(other);
        const same=summary.snapshot===other.snapshot&&summary.start===other.start&&summary.end===other.end;
        const columns={name:'Метрика',a:job.slice(0,8)+' · '+summary.symbol,b:other.job_id.slice(0,8)+' · '+other.symbol,delta:'B − A'};
        const data=Object.entries(metrics).map(([k,name])=>({name,a:fmt(a[k]),b:fmt(b[k]),
          delta:a[k]!=null&&b[k]!=null?fmt(+b[k]-a[k]):'—'}));
        diff.replaceChildren(node('p',same?'Один снимок и диапазон':'Снимки или диапазоны различаются. Значения приведены в единицах каждого запуска.'),
          node('small','B · '+date(other.start)+' → '+date(other.end)+' UTC · '+other.timeframe),
          table(columns,data));
      }).catch(e=>{diff.textContent=e.message;});
    };
  }
  function help() {
    body.replaceChildren(...[
      'Капитал — equity по закрытиям в единицах брокера. Баланс = капитал − нереализованный P&L. Прибыль = конечный капитал − начальный. Доход = прибыль / начальный капитал × 100%.',
      'Просадка = капитал − максимум капитала с начала расчёта, включая начальную сумму. Максимум в карточке показан по модулю. Процент рассчитывается от соответствующего пика. График прорежен, расчёт учитывает все отметки.',
      'Одна сделка — закрытая часть лота. P&L учитывает обе комиссии. Profit Factor = сумма положительных P&L / модуль суммы отрицательных. Доля побед включает нулевые сделки в знаменателе. Время измеряется по меткам баров.',
      'MAE и MFE — неблагоприятное и благоприятное отклонения стоимости закрытого количества без комиссий. Звёздочка означает оценку по входу, наблюдаемым закрытиям и выходу, без внутрибара.',
      'Периоды UTC включают неполные интервалы. Месячная доходность r — изменение капитала относительно предыдущего закрытия месяца или начального капитала. База ≤ 0 пропускается. Числитель обоих коэффициентов = среднее r − годовая ставка в процентах / 1200. Sharpe делит его на стандартное отклонение по совокупности, Sortino — на √среднего min(r,0)². Без годового пересчёта.',
      'Buy & Hold = начальная сумма × цена закрытия / первое закрытие расчёта. Эталон без комиссий и плеча. Проскальзывание — стоимость сдвига по настройкам симулятора, уже включённая в цены. Лимитное исполнение не сдвигается.',
      'В журнале направление относится к исполнению или команде. Номер лота отражает число открытых лотов сразу после входа. Период сделки и фильтр дат определяются по выходу. CSV включает всю отфильтрованную выборку. Время CSV — миллисекунды UTC.'
    ].map(t=>node('p',t)));
  }

  function choose(next,params={},start=0) {
    tab=next;filters=params;offset=start;
    request.invalidate();
    const local=tab==='window';
    viewport.hidden=!local;
    body.hidden=local;
    panel.scrollTop=0;
    header.replaceChildren(...Object.entries(tabs).map(([k,title])=>{
      const b=action(title,()=>choose(k));
      b.setAttribute('aria-pressed',String((period()?'month':tab)===k));
      return b;
    }));
    if(local)return;
    if(tab==='help')return help();
    if(tab==='summary'&&summary)return overview(summary);
    body.textContent='Чтение журнала…';
    request.run(async signal=>{
      const get=path=>api(path,undefined,{signal});
      if(tab==='compare')return [summary||await get(url(job,'report',{})),await get('/api/jobs')];
      return get(url(job,'report',{tab,...filters,offset}));
    },data=>{
      if(tab==='summary')overview(summary=data);
      else if(tab==='compare'){summary=data[0];compare(data[1]);}
      else rows(data);
    }).catch(e=>body.replaceChildren(node('span',e.message),action('Повторить',()=>choose(tab,filters,offset))));
  }
  function refresh() {
    if(document.body.classList.contains('terminal-on') && !panel.hidden && job && !shown) {
      shown=true;
      choose('summary');
    }
  }
  window.opStrategyMarker=e=>{
    if(!job)return;
    document.querySelector('[data-op="strategy"]')?.click();
    shown=true;
    choose('journal',{query:e.value.fill_id});
  };
  function bind({detail}) {
    detail=window.opLayers?.strategy(detail)??detail;
    const id=detail.response?.result?.simulation?.journal ? detail.jobId : null;
    if(id!==job) {
      job=id;shown=false;summary=null;
      request.invalidate();
      header.replaceChildren();body.replaceChildren();viewport.hidden=false;
    }
    refresh();
  }
  for(const name of ['op-view','op-chart'])window.addEventListener(name,bind);
  const old=window.opStrategyRefresh;
  window.opStrategyRefresh=()=>{old?.();refresh();};
})();
