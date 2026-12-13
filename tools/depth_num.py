"""Additional decisions for the pinned numerical and clock rows in DEPTH_NUM.md."""

from tools import batch_calendar, batch_inputs, batch_math, batch_ta
from tools.depth_batch import family
from tools.numeric_batch import family as numeric_family


# Only unambiguous parameter migrations whose v4 shapes and return declarations
# are preserved. No general inference that v4 accepted every v5 call.
V4_NUMERIC = frozenset("""
    abs acos asin atan avg ceil exp floor log log10 max min round sign sqrt
    barssince cross ema kc kcw macd range rma supertrend swma tsi
    bool float int string iff
""".split())


def gap(version, row):
    group = family(version, row)
    name = row['name']
    if group == 'time':
        if name == 'timestamp' and version >= 5:
            fields = {p['name'] for p in row['parameters']}
            if 'timezone' in fields:
                return 'при переходе DST приняты ранняя копия часа и перенос вперёд через разрыв, выбор в архиве не задан'
            if 'dateString' not in fields:
                return None
        if name == 'timeframe.change':
            return None
        if name in ('time', 'time_close'):
            fields = {p['name'] for p in row['parameters']}
            if 'session' not in fields:
                return 'рыночные границы рассчитаны по непрерывному UTC-календарю, без праздников биржи'
            if 'timeframe_bars_back' in fields:
                return 'смещение по целевому периоду требует непрерывного UTC-календаря и кратного интервала'
            return 'явные сессии ограничены 1D, неоднозначные и пропущенные границы DST отклоняются'
        return batch_calendar.gap(version, row)
    if group != 'num':
        raise ValueError(row['entry_id'])
    if version == 4 and name in V4_NUMERIC:
        return None
    if name in ('ta.bb', 'ta.bbw', 'ta.change'):
        return None
    if name == 'na' and version == 5:
        return 'идентификаторы рисунков проверяются, но архив не задаёт полный перечень типов для <arg_type>'
    if name in ('ta.pivothigh', 'ta.pivotlow'):
        return 'дробные плечи усечены, равные соседи исключены, эти правила не уточнены в архиве'
    if name in ('highestbars', 'lowestbars', 'ta.highestbars', 'ta.lowestbars'):
        return None
    if name == 'median':
        return 'при чётной длине округление дробной медианы целочисленного ряда не определено архивом'
    if name == 'vwap':
        return 'расчёт с начала суток UTC, без отдельной биржевой сессии'
    if name == 'hma':
        return 'для половины длины и корня принят целый результат с округлением вниз'
    if name == 'cum':
        return 'справочник не уточняет накопление при последовательности na'
    if name == 'rsi':
        return 'поддержаны длина и отношение рядов, при нулевых росте и снижении принят na'
    reviewer = {'math': batch_math, 'ta': batch_ta}.get(numeric_family(version, row), batch_inputs)
    detail = reviewer.gap(version, row)
    if not detail:
        raise ValueError(row['entry_id'])
    return detail
