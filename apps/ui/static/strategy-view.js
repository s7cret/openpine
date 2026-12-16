/* Strategy journal for the current historical viewport. Prices use chart-local coordinates. */
(() => {
  const root = document.getElementById('op-strategy');
  const panel = document.createElement('section');
  panel.id = 'op-strategy-window';
  root.append(panel);
  const hits = new WeakMap();
  const request = new LatestRequest();
  const colors = {TP:'#25c6a2', SL:'#f36273', Stop:'#ffbc68', Limit:'#80aeff',
    Trail:'#cda3ff', Avg:'#dae6fa'};
  const titles = {order:'Заявка', trade:'Сделка', cancelled:'Отмена', replaced:'Замена',
    protection_trigger:'Срабатывание защиты', protection_activated:'Защита активна',
    entry_trigger:'Условие входа', entry_activated:'Stop-limit активирован',
    entry_deferred:'Отложенный вход', reservation_reduced:'Уменьшение объёма',
    trailing_activated:'Трейлинг активирован', trailing_updated:'Перенос стопа',
    cancel_command:'Команда отмены', ignored:'Пропуск', commission_calculated:'Комиссия',
    quantity_resolved:'Расчёт объёма', risk_liquidation:'Ликвидация'};
  let view, page, timer, key, historyPage = 0, cursors = [], mode = 'all';
  const active = () => document.body.classList.contains('terminal-on');
  const fmt = new Intl.NumberFormat('ru', {maximumSignificantDigits:10});
  const valid = n => n != null && Number.isFinite(+n);
  const number = n => valid(n) ? fmt.format(+n) : '—';

  function levels(mark, put, bar) {
    if (+mark.position_size) put('Avg', mark.position_avg_price, 'position');
    for (const order of mark.entries || []) {
      const intent = order.intent;
      if (intent.stop != null && order.activated_bar == null) put('Stop', intent.stop, order.order_id);
      else put('Limit', intent.limit, order.order_id);
    }
    const exits = new Map(mark.exit_states?.map(o => [o.order_id, o.targets]));
    for (const p of mark.protections || [mark.protection]) {
      if (!p || p.target_kind === 'pending') continue;
      const targets = exits.get(p.order_id);
      if (!targets) {
        if (p.targets?.every(t => t.kind === 'pending')) continue;
        put('TP', p.limit, p.order_id);
        put('SL', p.stop, p.order_id);
        continue;
      }
      for (const t of targets) {
        if (t.kind === 'pending') continue;
        const id = p.order_id + '/' + t.target_id;
        const trail = t.stop_eligible_bar <= bar ? t.trail_stop : t.previous_trail_stop;
        const effective = [trail, t.stop].filter(valid).map(Number);
        if (effective.length) put('SL', (p.direction === 1 ? Math.max : Math.min)(...effective), id);
        put('TP', t.limit, id);
        if (t.activated_bar == null) put('Trail', t.activation, id);
      }
    }
  }

  function indexPage(data) {
    const exits = new Map(), marks = [], events = [], segments = [];
    let previous = new Map();
    for (const e of data.events) {
      const v = e.value, i = e.bar_index;
      if (e.kind === 'mark') {
        if (i >= data.start) marks.push(e);
        const current = new Map();
        levels(v, (kind, price, id) => {
          if (!valid(price)) return;
          const k = kind + id, prev = previous.get(k);
          if (prev && prev.end === i && prev.price === +price) {
            prev.end++;
            current.set(k, prev);
          } else {
            const segment = {kind, price:+price, start:i, end:i+1,
              last:prev?.end === i ? prev.price : null};
            segments.push(segment);
            current.set(k, segment);
          }
        }, i + 1);
        previous = current;
      } else if (i >= data.start) {
        events.push(e);
        if (e.kind === 'trade') {
          // A single exit can consume several lots. The last slice carries
          // the position remaining after the entire fill.
          const left = v.position_remaining_quantity ?? v.remaining_quantity;
          exits.set(v.exit_fill_id, +left > 0 ? 'Частичный выход' : 'Выход');
        }
      }
    }
    for (const e of events) {
      const incomplete = data.next != null && e.bar_index === data.events.at(-1).bar_index;
      e.title = e.kind === 'fill' ? (incomplete ? 'Исполнение' : exits.get(e.value.fill_id) || 'Вход')
        : titles[e.kind] || e.kind;
    }
    return {...data, marks, events, segments};
  }

  window.opDrawStrategy = (canvas, ctx, g) => {
    const markers = [];
    hits.set(canvas, markers);
    if (!active() || !page || page.job_id !== view.jobId || (g.bars && g.bars !== view.data.data.bars) ||
        page.start !== g.start + (view.data.start || 0) || page.end !== g.end + (view.data.start || 0)) return;
    const offset = view.data.start || 0;
    const x = bar => g.x(bar - offset);
    const y = price => g.y(+price);
    ctx.save();
    ctx.beginPath();
    ctx.rect(g.left, g.top, g.right-g.left, g.bottom-g.top);
    ctx.clip();
    ctx.lineWidth = 1.3;
    for (const s of page.segments) {
      if (s.end < offset + g.start || s.start >= offset + g.end) continue;
      ctx.strokeStyle = colors[s.kind];
      ctx.setLineDash(s.kind === 'Avg' ? [] : [5,3]);
      ctx.beginPath();
      ctx.moveTo(x(s.start), y(s.last ?? s.price));
      ctx.lineTo(x(s.start), y(s.price));
      ctx.lineTo(x(s.end), y(s.price));
      ctx.stroke();
    }
    ctx.setLineDash([2,3]);
    for (const {kind,value:v} of page.events) {
      if (kind !== 'trade') continue;
      ctx.strokeStyle = +v.net_profit >= 0 ? colors.TP : colors.SL;
      ctx.beginPath();
      ctx.moveTo(x(v.entry_bar), y(v.entry_price));
      ctx.lineTo(x(v.exit_bar), y(v.exit_price));
      ctx.stroke();
    }
    ctx.setLineDash([]);
    for (const e of page.events) {
      if (e.kind !== 'fill') continue;
      const v = e.value, d = v.direction, a = x(e.bar_index), b = y(v.price);
      markers.push({a,b,e});
      ctx.strokeStyle = '#0c111a';
      ctx.fillStyle = d > 0 ? colors.TP : colors.SL;
      ctx.beginPath();
      if (e.title === 'Вход') {
        ctx.moveTo(a,b-d*6); ctx.lineTo(a-6,b+d*5); ctx.lineTo(a+6,b+d*5);
      } else if (e.title === 'Частичный выход') {
        ctx.moveTo(a,b-6); ctx.lineTo(a+6,b); ctx.lineTo(a,b+6); ctx.lineTo(a-6,b);
      } else if (e.title === 'Выход') ctx.rect(a-4,b-4,8,8);
      else ctx.arc(a,b,4,0,Math.PI*2);
      ctx.closePath(); ctx.fill(); ctx.stroke();
    }
    ctx.restore();
  };

  const chart = document.getElementById('price-chart');
  let down;
  chart?.addEventListener('pointerdown', e => { down = [e.clientX,e.clientY]; });
  chart?.addEventListener('click', e => {
    if (!active() || !page || !window.opStrategyMarker ||
        down && Math.hypot(e.clientX-down[0], e.clientY-down[1]) > 5) return;
    const rect = chart.getBoundingClientRect();
    const distance = p => Math.hypot(p.a-e.clientX+rect.left,p.b-e.clientY+rect.top);
    const hit = hits.get(chart)?.filter(p => distance(p) <= 9).sort((a,b)=>distance(a)-distance(b))[0];
    if (hit && page.events.includes(hit.e)) {
      e.stopImmediatePropagation();
      window.opStrategyMarker(hit.e);
    }
  }, true);

  function element(tag, text, cls) {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }
  function button(label, action, disabled = false) {
    const node = element('button', label);
    node.type = 'button';
    node.disabled = disabled;
    node.onclick = action;
    return node;
  }
  function spark(label, points, color) {
    const block = element('div', null, 'op-equity');
    const caption = element('span', label + '  ' + number(points.at(-1)?.value));
    const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('viewBox','0 0 360 52');
    svg.setAttribute('preserveAspectRatio','none');
    const values = points.map(p => p.value), low = Math.min(...values), high = Math.max(...values);
    const path = document.createElementNS(svg.namespaceURI,'path');
    path.setAttribute('d', points.map(({bar,value},i) => {
      const px = 2 + 356*(bar-view.start)/Math.max(1,view.end-view.start-1);
      const py = low === high ? 26 : 49-46*(value-low)/(high-low);
      return (i && bar === points[i-1].bar+1 ? 'L' : 'M') + px + ' ' + py + 'h0.1';
    }).join(' '));
    path.setAttribute('stroke',color);
    path.setAttribute('fill','none');
    path.setAttribute('stroke-width','2');
    path.setAttribute('vector-effect','non-scaling-stroke');
    svg.append(path);
    block.append(caption,svg,element('small',number(low)+' … '+number(high)));
    return block;
  }

  function describe(v) {
    const o = v.intent || v;
    return [v.exit_id || o.exit_id || o.entry_id || v.entry_id,
      v.direction === 1 ? '↑' : v.direction === -1 ? '↓' : '',
      v.quantity ?? o.quantity, v.price ?? v.level ?? v.trail_stop,
      o.stop != null && 'Stop '+o.stop, o.limit != null && 'Limit '+o.limit,
      v.net_profit != null && 'PnL '+v.net_profit, v.reason, v.order_id?.slice(0,10)]
      .filter(Boolean).join(' · ');
  }

  function render() {
    if (!page || !active()) return;
    const visible = e => e.bar_index >= view.start && e.bar_index < view.end;
    const rows = page.events.filter(e => visible(e) && (mode === 'all' || mode === e.kind));
    const marks = page.marks.filter(visible);
    const equity = [], drawdown = [];
    let peak = -Infinity;
    for (const {bar_index:bar,value:v} of marks) {
      if (!valid(v.equity)) continue;
      const value = +v.equity;
      peak = Math.max(peak,value);
      equity.push({bar,value});
      drawdown.push({bar,value:value-peak});
    }
    const header = element('div',null,'op-journal');
    const truncated = page.next != null || page.sequence > 0;
    header.append(element('strong','Бары '+view.start+'–'+(view.end-1)),
      element('span','Отметки капитала '+equity.length+' / '+(view.end-view.start)));
    if (truncated) {
      header.append(element('b','Часть журнала · №'+page.events[0]?.sequence+'–'+page.events.at(-1)?.sequence),
        button('← События',()=>load(cursors.pop()),!cursors.length),
        button('События →',()=>{ cursors.push(page.sequence); load(page.next); },page.next == null));
    }
    const charts = element('div',null,'op-curves');
    if (equity.length) charts.append(spark('Капитал',equity,colors.TP),
      spark('Просадка от пика окна',drawdown,colors.SL));
    const legend = element('div',null,'op-journal');
    legend.append(element('span','▲▼ Вход   ■ Выход   ◆ Частичный выход   ··· Сделка'));
    for (const [label,color] of Object.entries(colors)) {
      const item = element('span','━ '+({Avg:'Позиция',Trail:'Активация'}[label] || label));
      item.style.color = color;
      legend.append(item);
    }
    const actions = element('div',null,'op-journal');
    for (const [id,label] of [['all','Все события'],['fill','Исполнения'],['trade','Сделки']]) {
      actions.append(button(label,()=>{ mode = id; historyPage = 0; render(); },mode === id));
    }
    const start = historyPage*40;
    actions.append(button('←',()=>{ historyPage--; render(); },!start),
      element('span',rows.length ? (start+1)+'–'+Math.min(start+40,rows.length)+' из '+rows.length : 'Нет событий'),
      button('→',()=>{ historyPage++; render(); },start+40 >= rows.length));
    const list = element('div');
    for (const e of rows.slice(start,start+40)) {
      const row = element('details');
      const summary = element('summary',e.bar_index+' · '+e.title+'  '+describe(e.value));
      row.append(summary,button('К бару '+e.bar_index,()=>window.opJump(e.bar_index)));
      if (e.kind === 'trade') row.append(button('К входу',()=>window.opJump(e.value.entry_bar)));
      row.ontoggle = () => {
        if (row.open && !row.querySelector('pre')) row.append(element('pre',JSON.stringify(e,null,2)));
      };
      list.append(row);
    }
    panel.replaceChildren(header,charts,legend,actions,list);
  }

  function load(sequence = 0) {
    const {jobId,start,end} = view;
    historyPage = 0;
    page = null;
    panel.replaceChildren(element('span','Загрузка журнала…'));
    window.opRedraw?.();
    request.run(signal => api('/api/jobs/'+jobId+'/strategy?start='+start+'&limit='+(end-start)+
      '&sequence='+sequence,undefined,{signal}), data => {
      page = indexPage(data);
      render();
      window.opRedraw?.();
    }).catch(error => {
      panel.replaceChildren(element('span',error.message),button('Повторить',()=>load(sequence)));
    });
  }

  function update(detail) {
    detail=window.opLayers?.strategy(detail)??detail;
    view = detail;
    if (!active()) {
      clearTimeout(timer);
      request.invalidate();
      key = page = null;
      return;
    }
    const id = detail.jobId && detail.response?.result?.simulation?.journal ? detail.jobId : null;
    const next = id ? [id,detail.start,detail.end].join('/') : 'empty';
    if (next === key) return;
    key = next;
    clearTimeout(timer);
    request.invalidate();
    page = null;
    cursors = [];
    if (!id) {
      panel.textContent = 'Для просмотра сделок откройте исторический расчёт стратегии.';
      return;
    }
    panel.textContent = 'Обновление диапазона…';
    timer = setTimeout(()=>load(),100);
  }
  for (const name of ['op-chart','op-view']) window.addEventListener(name,e=>update(e.detail));
  window.opStrategyRefresh = () => { if (view) update(view); };
  panel.textContent = 'Для просмотра сделок откройте исторический расчёт стратегии.';
})();
