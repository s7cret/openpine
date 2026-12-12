"""Limits of the reviewed TA subset, in addition to the prior window review."""
from tools.ta_window_contracts import gap as window_gap


def gap(version, row):
    name = row['name'].removeprefix('ta.')
    if version < 5:
        if not row['parameters']:
            return 'архив содержит только имя, позиционная форма восстановлена по более поздней версии'
        if name == 'macd' and version < 3:
            return 'в раннем архиве результат назван array, OpenPine возвращает три ряда'
        if name == 'rsi':
            return 'ранний архив не разделяет длину и ряд в y, при нулевых средних результат принят равным na'
        incomplete = [p['name'] for p in row['parameters']
                      if not p['type_spellings'] or any('тип не восстановлен' in t or
                         ('series' in t and 'series[' not in t) for t in p['type_spellings'])]
        missing = ['аргументы ' + ', '.join(incomplete)] if incomplete else []
        if not row['result_type_spellings'] or any('тип не восстановлен' in t or
                ('series' in t and 'series[' not in t) for t in row['result_type_spellings']):
            missing.append('результат')
        if missing:
            return 'базовый тип в архиве указан неполно (' + ', '.join(missing) + ')'
        if name == 'vwma':
            return 'в v4 OpenPine пропускает неполные пары цены и объёма, архив не задаёт выравнивание окон'
    else:
        residual = window_gap(row)
        if residual:
            return residual
    if name in ('highestbars', 'lowestbars'):
        return 'при повторе экстремума выбирается ближайший бар, архив не фиксирует выбор'
    if name in ('pivothigh', 'pivotlow'):
        return 'допускаются целые значения плеч, правило для дробных плеч и равных соседей не подтверждено'
    if name == 'percentile_linear_interpolation':
        return 'архив не определяет положение дробного ранга, OpenPine использует (length − 1) × p / 100'
    if name == 'vwap' and len(row['parameters']) == 1:
        return 'сброс по границе суток UTC, торговый календарь биржи не моделируется'
    if name == 'vwap' and len(row['parameters']) == 3:
        return 'полосы используют взвешенную дисперсию, архив не уточняет способ расчёта отклонения'
    if name in ('correlation', 'rci'):
        return 'нулевая дисперсия и окно из одного значения дают na, архив не задаёт эти случаи'
    if name == 'hma':
        return 'округление половины длины и квадратного корня вниз требует сверки'
    if name == 'dev' and version >= 5:
        return 'пример индексирует исходные бары, примечание предлагает игнорировать пропуски'
    if name in ('bb', 'bbw') and version >= 5:
        return 'целочисленный источник приводится к float до расчёта дисперсии и может потерять точность'
    return None
