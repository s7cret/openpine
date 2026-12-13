"""Audit of the exact 216 remaining scalar, math and TA records at 9a63efca."""

from tools.all_batch import family
from tools.batch_math import gap as math_gap


# The early archive distinguishes series and color_series. Each accepted shape
# has a complete positional spelling and its family has an explicit v4 result.
# These names are a closed list. Never apply this to an arbitrary series row.
EARLY = frozenset("""
    alma atr barssince cci change cog correlation cross dev ema falling fixnan
    highest highestbars iff linreg lowest lowestbars macd mom nz offset
    percentile_nearest_rank percentrank rising rma roc rsi sar sma stdev stoch
    sum swma tr tsi valuewhen variance vwap wma
""".split())
V3_SCALARS = frozenset("""
    abs acos asin atan avg ceil exp floor log log10 sign sqrt
""".split())
V4_ROWS = frozenset("""
    correlation fixnan hma mode nz rsi valuewhen vwap
""".split())
MODERN = frozenset("""
    ta.correlation ta.dev ta.hma ta.rci ta.rsi ta.vwma
""".split())


def typed_forms(row):
    """Only whole signatures, never a Cartesian product of merged parameters."""
    return tuple(s for s in row['syntax_spellings']
                 if ' → ' in s and ': ' in s and 'тип не восстановлен' not in s)


def gap(version, row):
    if family(version, row) != 'num':
        raise ValueError(row['entry_id'])
    name = row['name']
    short = name.removeprefix('ta.')
    if row['basis'] == 'unverified':
        return 'в раннем архиве нет сигнатуры, вычислительный пример не подтверждает её наличие'
    if name in ('min', 'max', 'pow', 'round', 'random', 'math.random'):
        return math_gap(version, row)
    if short in ('pivothigh', 'pivotlow'):
        return ('архив не задаёт правило равных экстремумов и дробных плеч, приняты строгие '
                'сравнения и ' + ('усечение плеч' if version >= 5 else 'целые плечи'))
    if short == 'percentile_linear_interpolation':
        return 'для интерполяции принята позиция (n−1)·p/100, выбор позиции не уточнён'
    if short == 'median':
        return 'дробная медиана целого ряда усечена к нулю, в источнике правило не задано'
    if short == 'cum':
        return 'при na сохраняется накопленная сумма, до первого числа результат na, пропуски не описаны'
    if name == 'vwma':
        return 'в v1–v4 используются полные пары цены и объёма, независимая выборка при na не подтверждена'
    if name == 'na':
        if version <= 2:
            return 'архив описывает числовой флаг 1/0, в OpenPine предикат возвращает bool'
        return 'в архиве нет исчерпывающего перечня типов, допустимых для проверки na'
    if name == 'bool':
        if row['result_type_spellings'] == ['series bool']:
            return 'явный bool числового пропуска в v5 сохраняет na, источник описывает лишь неявную проверку'
        return 'архив включает input и simple числа в const-форму, движок сохраняет квалификатор'
    if name == 'ta.vwap':
        if len(row['parameters']) == 1:
            return None
        return 'полосы используют взвешенную дисперсию цен, способ расчёта дисперсии не указан'
    if version <= 2 and name in EARLY:
        if not typed_forms(row):
            raise ValueError(row['entry_id'])
        return None
    if version == 3 and name in EARLY | V3_SCALARS:
        return None
    if version == 4 and name in V4_ROWS:
        return None
    if version >= 5 and name in MODERN:
        return None
    raise ValueError(row['entry_id'])
