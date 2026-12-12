"""Remaining boundaries for versioned visual and parameter calls."""
from tools import batch_inputs, batch_visual


def gap(version, row):
    name = row['name']
    if name in ('study', 'indicator', 'max_bars_back'):
        return batch_inputs.gap(version, row)
    if name == 'input' or name.startswith('input.'):
        if version < 5:
            return 'только глобальное объявление, тип source выбирает одно из полей OHLCV'
        if name == 'input.source' or 'series float' in row['result_type_spellings']:
            return 'источник только из OHLCV, без подключения выходов другого скрипта'
        if name == 'input':
            return 'универсальная форма только в прямом глобальном объявлении'
        if name in ('input.price', 'input.time'):
            return 'подтверждение через форму без выбора точки на графике'
        if name == 'input.session':
            return 'ввод расписания ограничен синтаксисом локального календаря'
        if name in ('input.symbol', 'input.timeframe'):
            return 'значения ограничены форматом закреплённых инструментов и интервалов'
        if name in ('input.int', 'input.float', 'input.bool', 'input.color', 'input.enum',
                    'input.string', 'input.text_area'):
            return None
    if name.startswith('color') or version < 3 and name != 'barcolor':
        return batch_visual.gap(version, row)
    if name == 'barcolor' and version < 3:
        return ('архив не задаёт тип editable, принят постоянный bool' if version == 1
                else batch_visual.gap(version, row))
    if name in ('plotbar', 'plotcandle', 'fill'):
        return None
    if name == 'hline':
        return ('вместо числового значения linestyle принимаются только токены стиля'
                if version < 5 else 'ширина горизонтального уровня ограничена диапазоном 1–64')
    if name in ('barcolor', 'bgcolor', 'plot', 'plotarrow', 'plotchar', 'plotshape'):
        if version == 5:
            return 'смещение фиксируется на весь запуск, переменный series int не поддержан'
        if version == 6:
            return 'смещение принимает const и input int, без вычисляемого simple int'
        if name in ('barcolor', 'bgcolor'):
            return None
        if name == 'plot':
            return 'ширина линии ограничена диапазоном 0–64'
        if name == 'plotarrow':
            return 'высота стрелок ограничена диапазоном 1–1000 пикселей'
        return 'текст ограничен 4096 символами, смещение от −10000 до 10000'
    raise ValueError(row['entry_id'])
