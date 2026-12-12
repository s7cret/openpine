"""Calendar and ticker decisions against the pinned per-version function records."""


def gap(version, row):
    name = row['name']
    fields = [p['name'] for p in row['parameters']]
    if name in ('time', 'time_close'):
        if version < 5:
            return 'явные сессии ограничены текущим минутным интервалом и выровненным началом окна'
        if 'session' in fields:
            return 'внутри окон допустимы только кратные минутные интервалы, прогноз требует UTC 24×7'
        return 'младшие интервалы и календари бирж с перерывами не поддерживаются'
    if name == 'timeframe.change':
        return 'только равный или старший период в минутах либо D/W/M по UTC'
    if name == 'timeframe.from_seconds':
        return 'выбор единицы при равной длительности и округлении задан локальной таблицей'
    if name == 'timeframe.in_seconds':
        return None
    if name == 'timestamp':
        if version == 2:
            return 'в архиве только два примера без типов, поддержаны даты с 1970 года'
        if 'dateString' in fields:
            return 'строковая дата ограничена ISO или DD Mon YYYY и фиксированным смещением'
        if 'timezone' in fields:
            return 'повторяющийся или пропущенный час DST отклоняется, перенос переполненных полей отсутствует'
        return 'переполненные календарные поля отклоняются без переноса в соседний месяц или день'
    if name == 'weekofyear':
        return 'только нумерация ISO 8601, правило недель на стыке лет в архиве не уточнено'
    if name in ('year', 'month', 'dayofmonth', 'dayofweek', 'hour', 'minute', 'second'):
        if version <= 3:
            return 'в архиве тип series без базового типа, приняты целые Unix-миллисекунды'
        return None
    if name in ('syminfo.prefix', 'syminfo.ticker', 'ticker.standard'):
        return None
    if name == 'tickerid' and version == 2:
        return 'только архивная позиционная пара префикса и тикера без типов параметров'
    if name in ('tickerid', 'ticker.new', 'ticker.modify'):
        return 'явные session и adjustment требуют отсутствующих метаданных рынка'
    if name == 'ticker.inherit':
        return 'переносятся только преобразования свечей, без сессий и корректировок цен'
    if name in ('heikinashi', 'heikenashi', 'ticker.heikinashi'):
        return 'только одно преобразование обычного рынка, без вложенного синтетического источника'
    kind = name.removeprefix('ticker.')
    if kind in ('kagi', 'renko', 'pointfigure', 'linebreak'):
        if kind == 'linebreak':
            return 'не более 1000 линий, только подтверждённые свечи источника'
        if kind == 'pointfigure':
            return 'разворот ограничен 1000 клетками, без внутрисвечной последовательности тиков'
        if kind == 'renko':
            return 'до 4096 кирпичей на свечу, фитили реконструируются без истории тиков'
        return 'сегменты Kagi публикуются по подтверждённым разворотам без проекции открытой линии'
    raise ValueError(f'Unreviewed calendar/ticker row {row["entry_id"]}')
