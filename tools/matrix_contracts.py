"""Review the closed batch of pinned matrix overloads for Pine v5/v6."""

from packages.contracts.matrices import ARITHMETIC, PREDICATES


COLLECTIONS = frozenset((
    'new<type>', 'get', 'set', 'fill', 'rows', 'columns', 'elements_count',
    'copy', 'row', 'col', 'add_row', 'add_col', 'remove_row', 'remove_col',
    'swap_rows', 'swap_columns', 'reshape', 'transpose', 'concat', 'reverse',
    'submatrix', 'sort',
))
REDUCTIONS = frozenset(('avg', 'min', 'max', 'median', 'mode', 'trace'))
NAMES = COLLECTIONS | REDUCTIONS | set(PREDICATES) | set(ARITHMETIC)


def source_rows(entries):
    return [row for row in entries if row['category'] == 'functions'
            and row['name'].removeprefix('matrix.') in NAMES and row['name'].startswith('matrix.')]


def gap(row, version):
    name = row['name'].removeprefix('matrix.')
    result, = row['result_type_spellings']
    if name == 'new<type>':
        if version == 6:
            return 'лимит каждого измерения, графические матрицы в UDF, типы footprint и volume_row, varip для chart.point'
        return 'лимит каждого измерения и графические матрицы в UDF'
    if name in ('add_row', 'add_col'):
        if version == 5:
            return 'архив расходится в описании позиции вставки и не определяет форму с нулевым измерением'
        return 'архив не поясняет, считается ли пустой форма 0×N или N×0'
    if name in ('remove_row', 'remove_col'):
        return 'архивный индекс по умолчанию равен размеру и выходит за границу'
    if name == 'sort':
        return 'архив не определяет порядок равных ключей и пропусков'
    if name == 'is_stochastic':
        return 'архив не задаёт направление нормирования и допуск суммы'
    if name == 'avg':
        return ('архив не определяет пропуски и округление дробного среднего'
                if result == 'series int' else 'архив не определяет обработку пропусков')
    if name == 'median' and result == 'series int':
        return 'архив не определяет округление дробной медианы'
    if name == 'pow':
        return 'архив не определяет нулевую и отрицательную степени и пересекает типы результата'
    if name in ('sum', 'diff', 'mult') and result in ('matrix<int>', 'matrix<float>'):
        return 'архив пересекает численные формы с разными типами результата'
    if name in ('kron', 'mult') and result in ('matrix<float>', 'array<float>'):
        return 'общая форма пересекается с целочисленной формой с другим типом результата'
    return None
