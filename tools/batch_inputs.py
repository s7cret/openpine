"""Residuals after reviewing the archived input, scalar and text signatures."""

from tools.string_scalar_contracts import V5_GAPS


def gap(version, row):
    name = row['name']
    if name == 'study':
        return ('только автоматическая глубина истории (max_bars_back=0)' +
                (' · resolution и resolution_gaps только по умолчанию' if version == 4 else '') +
                (' · нет linktoseries' if version >= 3 else ''))
    if name == 'indicator':
        return 'только значения по умолчанию для max_bars_back, timeframe, timeframe_gaps и calc_bars_count'
    if name == 'max_bars_back':
        if version == 4:
            return 'архив не раскрывает тип series, резервирование только для именованных чисел, bool и цвета'
        return ('резервирование для label и line не реализовано' if version == 5 else
                'только именованные числовые, логические и цветовые ряды, без ссылочных типов')
    if name == 'input' or name.startswith('input.'):
        if version < 5:
            return 'прямое глобальное объявление, confirm=true не поддержан'
        if name == 'input.source' or 'series float' in row['result_type_spellings']:
            return 'только OHLCV, без внешнего источника и display'
        return 'нет display' + (', active только литерал' if version == 6 else '') + (
            ', confirm=true не поддержан' if name != 'input' else ', только прямое глобальное объявление')
    if name == 'alert':
        return 'локальный replay с тремя режимами частоты, сообщение до 4096 байт UTF-8'
    if name == 'alertcondition':
        if version == 2:
            return 'первый аргумент восстановлен из примера, сообщения без подстановок'
        return 'события локального replay, только ограниченные константные выражения title и message'
    if name.startswith('log.'):
        if len(row['parameters']) > 1:
            return 'форматирование до 16 скаляров, без аргументов-массивов'
        return None
    if name == 'str.format':
        return 'до 32 скаляров и числовые шаблоны, без форматов date/time'
    if name == 'str.format_time':
        return 'подмножество календарных масок и закреплённые часовые пояса'
    if name == 'str.match':
        return 'ограниченный синтаксис регулярных выражений и бюджет поиска'
    if name == 'tostring':
        return 'ограниченные десятичные маски' + (', без массивов' if version == 4 else '')
    if name == 'str.tostring':
        collections = any(t.startswith(('array<', 'matrix<')) for t in row['parameters'][0]['type_spellings'])
        if collections:
            return 'без массивов и матриц'
        if len(row['parameters']) == 2:
            return 'только десятичные маски и format.mintick'
        return None
    if name == 'tonumber':
        return 'архив v4 не уточняет допустимость экспоненты, OpenPine принимает 1e3'
    if name == 'na' and version < 3:
        return 'результат bool, в архиве указан числовой результат'
    if name == 'na' and version == 5:
        return 'архив задаёт <arg_type> без перечня типов, нет проверки графических ID'
    if name == 'iff' and version == 4:
        return 'скалярные ветви, без массивов и графических ID'
    if name == 'offset' and version < 3:
        return 'не восстановлены типы трёх форм в архиве v1/v2'
    if version == 5 and name in V5_GAPS:
        return V5_GAPS[name]
    if version < 5 and name in ('na','nz','iff','fixnan','bool','int','float','string'):
        incomplete = [p['name'] for p in row['parameters'] if not p['type_spellings'] or 'series' in p['type_spellings']]
        if incomplete:
            return 'архив не задаёт точный тип аргументов ' + ', '.join(incomplete)
    if name == 'bool' and version == 5 and 'series bool' in row['result_type_spellings']:
        return 'преобразование числового пропуска в series bool даёт na, архив не задаёт этот результат'
    if name == 'bool' and version >= 5 and 'const bool' in row['result_type_spellings']:
        return 'архив включает input и simple числа в const-форму, движок сохраняет квалификатор'
    if name in ('runtime.error', 'str.length', 'str.replace_all', 'str.split',
                'str.pos', 'str.substring', 'str.tonumber', 'str.trim', 'fixnan', 'iff',
                'na', 'nz', 'offset', 'bool', 'int', 'float', 'string'):
        return None
    raise ValueError(f'Unreviewed environment overload: {row["entry_id"]}')
