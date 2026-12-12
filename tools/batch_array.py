'''Limits of the 108 reviewed array rows in the numeric batch.'''

from tools.array_core_contracts import OPERATIONS as CORE, gap as core_gap
from tools.array_scalar_contracts import GAPS, review as scalar_gap


_V4_COMPLETE = frozenset('''
    clear concat copy fill from get insert max min mode new_bool new_box new_color new_float
    new_int new_label new_line new_string new_table pop push range remove reverse set shift
    size sum unshift
'''.split())
_V4_GAPS = {
    'avg': 'в v4 архив перечисляет два результата, OpenPine возвращает float и для массива int',
    'median': 'не определено округление дробной медианы для массива int',
    'variance': 'не определено округление дробной дисперсии для массива int',
    'stdev': 'не определено округление дробного отклонения для массива int',
    'sort': 'v4 допускает также строки, но порядок na и пустых строк не задан',
    'slice': 'архив v4 не определяет границы вложенного окна при сокращении родителя',
    'covariance': GAPS['covariance'],
    'standardize': GAPS['standardize'],
}


def gap(version, row):
    op = row['name'][6:]
    if op == 'join':
        return 'строковый предел 4096 символов, формат чисел и обработка na требуют сверки'
    if op in ('every', 'some'):
        return None
    if op in ('indexof', 'lastindexof', 'includes'):
        return core_gap(row, version)
    if version == 4:
        return None if op in _V4_COMPLETE else _V4_GAPS[op]
    if op in CORE:
        return core_gap(row, version)
    return scalar_gap(row, version)
