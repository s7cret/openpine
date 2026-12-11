"""Review the pinned Pine v5/v6 array constructors and sequence operations."""

CONSTRUCTORS = frozenset((
    'from', 'new<type>', 'new_bool', 'new_box', 'new_color', 'new_float',
    'new_int', 'new_label', 'new_line', 'new_linefill', 'new_string', 'new_table',
))
SEQUENCE = frozenset((
    'clear', 'concat', 'copy', 'fill', 'first', 'get', 'insert', 'last', 'pop',
    'push', 'remove', 'reverse', 'set', 'shift', 'size', 'slice', 'unshift',
))
SEARCH = frozenset(('includes', 'indexof', 'lastindexof'))
OPERATIONS = CONSTRUCTORS | SEQUENCE | SEARCH


def source_rows(entries):
    return [row for row in entries if row['category'] == 'functions'
            and row['name'].startswith('array.') and row['name'][6:] in OPERATIONS]


def gap(row, version):
    name = row['name'][6:]
    result, = row['result_type_spellings']
    if name == 'new<type>':
        return ('открытый набор типов, включая ограничения графических массивов в UDF'
                + (', footprint и varip для chart.point' if version == 6 else ''))
    if name == 'new_linefill':
        return 'архив не задаёт значения по умолчанию для size и initial_value'
    if name == 'from':
        if result == 'array<type>':
            return 'границы открытого набора типов и вывод типа при отсутствии определённого аргумента'
        if result == 'array<float>':
            return 'архив пересекает формы с int на входе и разными типами результата'
    if name == 'slice':
        if version == 6:
            return 'архив расходится в правилах сокращения родителя и ограничивает запись через исторический срез'
        return 'граничные случаи вложенных окон и сокращения родителя требуют сверки'
    if name in SEARCH:
        return 'архив не определяет совпадение пропусков и равенство ссылочных элементов'
    return None
