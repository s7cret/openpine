"""Final review of the 107-function baseline. Never infer admission from evidence status."""
from collections import Counter

RISK = {'strategy.risk.allow_entry_in','strategy.risk.max_intraday_filled_orders'}
JUNE = RISK | {
    'bgcolor','fill','crossover','crossunder','strategy.cancel','strategy.cancel_all',
    'strategy.close','strategy.close_all','strategy.risk.max_drawdown',
    'strategy.risk.max_intraday_loss','strategy.risk.max_position_size',
    'strategy.risk.max_cons_loss_days',
}
OPTIONS = {'math.round','nz','time','time_close','dayofmonth','dayofweek','weekofyear'}
REASONS = ('SPEC_GAP','SPEC_CONFLICT','IMPLEMENTATION_GAP','DATA_DEPENDENCY','TV_VERIFICATION')


def decision(v, name, prior):
    if v == 1 and name in JUNE:
        return 'HISTORY', None, 'архивная форма июня 2015 года'
    if v == 2 and name in RISK:
        return 'HISTORY', None, 'документированная форма v2'
    if name in ('mfi','wpr') and v == 2:
        return 'HISTORY','SPEC_CONFLICT','датировка появления функции в 2020 году расходится с включением в v2'
    if name == 'strategy' and v in (5,6):
        return 'STRATEGY', None, 'ставка, глубина истории и версионные параметры расчёта'
    if name == 'request.seed' and v in (5,6):
        return 'DATA',None,'дневные закреплённые снимки, выбор версии CSV и динамических рядов'
    if name == 'request.footprint':
        return 'DATA','DATA_DEPENDENCY','без ленты объём распределяется по закрытиям доступных интервалов, до 4096 уровней'
    if name in ('renko','ticker.renko','pointfigure','ticker.pointfigure','kagi','ticker.kagi') and v != 2:
        if name.endswith('renko'):
            if v < 5:
                return 'DATA','TV_VERIFICATION','привязка первой цены к сетке и округление ATR требуют подтверждения'
            return 'DATA','DATA_DEPENDENCY','без ленты внутри OHLC порядок моделируется, ATR и сетка требуют сравнения'
        if name.endswith('pointfigure'):
            return 'DATA','TV_VERIFICATION','проверен приоритет продолжения HL, нет наблюдения Pine при достижении обоих порогов'
        return 'DATA','TV_VERIFICATION','не подтверждён момент публикации завершённого сегмента в security'
    if v == 1:
        if name in ('pivothigh','pivotlow'):
            return 'HISTORY','SPEC_GAP','известны плечи 2 и 1, не подтверждены дробные Series и явный источник'
        if name in ('strategy.entry','strategy.order'):
            return 'HISTORY','TV_VERIFICATION','найдена сигнатура, исполнение stop-limit внутри свечи v1 не подтверждено'
        if name == 'strategy.exit':
            return 'HISTORY','SPEC_GAP','не подтверждены выход без from_entry и правила сопровождения v1'
        if name == 'strategy':
            return 'HISTORY','SPEC_GAP','найдена предварительная сигнатура, нет подтверждения настроек сентябрьского выпуска'
    group = ('HISTORY' if v <= 2 else 'MATRIX' if name == 'bool' or name.startswith('matrix.')
             else 'STRATEGY' if name in ('strategy.entry','strategy.order') else None)
    if not group:
        raise ValueError((v,name))
    return group,*prior


def apply(rows, functions):
    counts = Counter()
    for v, entries in rows.items():
        for i, (name, suffix, status, scope) in enumerate(entries):
            source = functions.pop((v,name,suffix))
            if status == 'PARTIAL':
                pieces = scope.split(' · ')
                index, = [j for j,t in enumerate(pieces) if t.partition(' — ')[0] in REASONS]
                prior = pieces[index].split(' — ',1)
                group, reason, detail = decision(v,name,prior)
                counts[group] += 1
                status = 'FULL' if reason is None else 'PARTIAL'
                pieces[index] = detail if reason is None else f'{reason} — {detail}'
                scope = ' · '.join(pieces)
            elif any(r['rule'].startswith('resolved.') for r in source['rules']):
                group = 'OPTIONS' if name in OPTIONS else 'MATRIX'
            elif status == 'MISSING' and v == 1 and name == 'tickerid':
                group = 'HISTORY'
            else:
                continue
            entries[i] = (name,suffix,status,scope + f' · [Разбор](REMAINDER_{group}.md)')
    if functions or counts != dict(HISTORY=56, MATRIX=18, DATA=23, STRATEGY=10):
        raise ValueError(counts)
