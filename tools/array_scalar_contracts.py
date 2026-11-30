"""Project the reviewed Pine v5/v6 array overloads without widening generic types."""

from packages.contracts import array_operations, array_order, arrays


SUMMARY = ('abs','avg','covariance','max','min','sum',*arrays.DISPERSION,*arrays.RANKED_STATISTICS)
ORDER = (*array_order.SORT,*array_order.SEARCH)
LINEAR = array_operations.SEARCH
OPERATIONS = frozenset((*SUMMARY,*ORDER,*LINEAR))
INTEGER_FRACTION = ('avg','median','percentrank','stdev','variance')
GAPS = {
    'mode':'руководство и справочник по-разному описывают случай без повторов',
    'covariance':'источники не определяют обработку пар с na и разной длины',
    'standardize':'источники не определяют результат при нулевом разбросе и округление int',
    'percentile_linear_interpolation':'источники не задают точное соответствие процента соседним рангам',
}


def source_rows(entries):
    return [row for row in entries if row['category']=='functions'
            and row['name'].startswith('array.') and row['name'][6:] in OPERATIONS]


def review(row,version):
    op = row['name'][6:]
    params = row['parameters']
    result, = row['result_type_spellings']
    types = params[0]['type_spellings']
    if op in LINEAR:
        return 'общая перегрузка включает графические массивы и chart.point вне допуска поиска'
    if op in array_order.SEARCH:
        if 'array<>' in types:
            return 'текст описывает числовое поле, сигнатура включает строку, const-селекторы ограничены'
        if version==5 and op!='binary_search':
            return 'архив v5 не определяет поиск при na и крайние позиции на промахе'
        return 'источники не определяют поиск по na и в выборке с ключами na'
    if op in array_order.SORT:
        if 'array<>' in types:
            return 'свертка const-селекторов допускает ограниченный набор выражений'
        return 'архив v5 не определяет порядок na и пустых строк' if version==5 else None
    if op in array_order.RANK and len(params)>1:
        return 'источники не определяют результат для недоступного ранга nth'
    if result=='series int' and op in INTEGER_FRACTION:
        return 'источники не задают округление дробного результата для int'
    return GAPS.get(op)
