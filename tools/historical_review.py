"""Apply the December archive decisions after the 107-row review."""
from tools.specification import value_sha

BASELINE = 'ea6dcaeba0fa63f0d37c5d9e554e9ab286b58bd539a53f517c1b43193a371c2a'
# Each decision requires prior compiler admission as well as a pinned source rule.
VISUAL = 'HISTORICAL_VISUAL'
SYMBOLS = 'HISTORICAL_SYMBOLS'
PRIMITIVES = 'HISTORICAL_PRIMITIVES'
STRATEGIES = 'HISTORICAL_STRATEGIES'
DECISIONS = {
    (1, 'tickerid'): (SYMBOLS, 'repository.six_chronology', 'две формы из клиента августа 2015'),
    (2, 'tickerid'): (SYMBOLS, 'audit.tickerid_bounds', 'фиксированный символ и сессия'),
    (2, 'linebreak'): (SYMBOLS, 'audit.early_linebreak', 'исторический источник и число линий'),
    (2, 'alertcondition'): (PRIMITIVES, 'repository.six_messages', 'локальное условие индикатора и константные тексты'),
    (2, 'color'): (PRIMITIVES, 'repository.six_priority', 'цвет и целая прозрачность'),
    (2, 'timestamp'): (PRIMITIVES, 'repository.six_timezone', 'пять чисел с зоной или без неё'),
    (2, 'strategy.cancel'): (STRATEGIES, 'repository.cancel_forms', 'отмена по ID и when'),
    (2, 'strategy.cancel_all'): (STRATEGIES, 'repository.all_orders', 'отмена всех по when'),
    (2, 'strategy.close'): (STRATEGIES, 'repository.close_shapes', 'закрытие по ID и when'),
    (2, 'strategy.close_all'): (STRATEGIES, 'repository.close_all_forms', 'закрытие всех по when'),
}
for name in ('plotbar', 'plotcandle'):
    DECISIONS[1, name] = VISUAL, 'audit.' + name, 'оформление OHLC в августе 2015'
    DECISIONS[2, name] = VISUAL, 'audit.' + name + '_bounds', 'форма OHLC реконструирована по двум снимкам'
for name in ('bgcolor', 'fill'):
    DECISIONS[2, name] = VISUAL, 'repository.client_delta_background', 'архивные цвет и прозрачность'
for name in ('crossover', 'crossunder'):
    DECISIONS[2, name] = PRIMITIVES, 'audit.scanner_cross', 'два ряда и равенство на предыдущем баре'


def review(rows, evidence):
    reviewed = []
    for version, entries in rows.items():
        for index, (name, suffix, status, scope) in enumerate(entries):
            first = (version, name) == (1, 'tickerid')
            if status != 'PARTIAL' and not first:
                continue
            key = (version, name, suffix)
            item = evidence[key]
            if status == 'MISSING' or not item['rules']:
                raise ValueError(f'No admission or evidence for {key}')
            reviewed.append(f'wiki:v{version}:functions:{name}' if suffix == '—' else
                            f'primary:v{version}:functions:{name}:overload:{suffix}')
            decision = DECISIONS.get((version, name))
            if decision:
                group, required, description = decision
                if (suffix != '—' or item['conflict'] or
                        required not in {r['rule'] for r in item['rules']}):
                    raise ValueError(f'Unexpected historical evidence for {key}')
                if not first:
                    pieces = scope.split(' · ')
                    slot, = [j for j, part in enumerate(pieces) if part.startswith('SPEC_GAP — ')]
                    pieces[slot] = description
                    scope = ' · '.join(pieces)
                else:
                    scope = description
                status = 'FULL'
            else:
                if name == 'plot':
                    group = VISUAL
                    scope = scope.replace('нет описания эффекта архивного dataoffset',
                                          'известна проекция клиента, не подтверждён публичный параметр dataoffset')
                elif name.startswith('strategy'):
                    group = STRATEGIES
                elif name in ('bool', 'mfi', 'wpr', 'pivothigh', 'pivotlow') or name.startswith('matrix.'):
                    group = 'HISTORICAL_BOUNDARIES'
                else:
                    group = SYMBOLS
            entries[index] = (name, suffix, status, scope + f' · [Сверка]({group}.md)')
    if value_sha(sorted(reviewed)) != BASELINE:
        raise ValueError('Historical review no longer covers the original 88 IDs')
