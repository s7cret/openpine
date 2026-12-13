"""Limits of the second review of collection contracts from 59886433."""

from tools.depth_batch import family
from tools.trading_collections import gap as earlier_gap


def gap(version, row):
    if family(version, row) != 'coll':
        raise ValueError(row['entry_id'])
    namespace, op = row['name'].split('.', 1)
    result = row['result_type_spellings'][0]
    if namespace == 'map' or namespace == 'array' and op == 'new<type>':
        return None
    if op == 'new<type>':
        return 'каждая размерность ограничена 100 000, в том числе при нулевой длине второй оси'
    if namespace == 'array':
        if op == 'from':
            return None
        if version == 6:
            if op in ('sort', 'sort_indices'):
                return None
            if op.startswith('binary_search'):
                return 'описание поиска требует числового поля, в сигнатуре допускается также строка'
            if op == 'slice':
                return 'разделы руководства расходятся о сокращении корня, окно остаётся фиксированным'
        return earlier_gap(version, row)
    if op in ('sum', 'diff', 'mult'):
        if result == 'matrix<float>':
            return None
        return 'сигнатура matrix<int> включает скаляр float, OpenPine повышает смешанные операции до float'
    if op in ('pinv', 'inv') and result == 'matrix<float>':
        return None
    if op == 'sort' and version == 6:
        return None
    return earlier_gap(version, row)
