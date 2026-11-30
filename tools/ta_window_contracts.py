"""Review the pinned Pine v5/v6 signal and window overloads."""

GROUPS = (
    'change valuewhen barssince cross crossover crossunder cum',
    'sma ema rma wma swma vwma rsi tr atr macd',
    'highest lowest highestbars lowestbars max min range',
    'median mode percentile_linear_interpolation percentile_nearest_rank percentrank stdev variance',
)
NAMES = frozenset('ta.'+name for group in GROUPS for name in group.split())
GAPS = {
    'cum':'справочник не уточняет накопление при последовательности na',
    'cross':'целочисленные аргументы приводятся к float и теряют точность за пределами точного диапазона float',
    'crossover':'целочисленные аргументы приводятся к float и теряют точность за пределами точного диапазона float',
    'crossunder':'целочисленные аргументы приводятся к float и теряют точность за пределами точного диапазона float',
    'highestbars':'архив не уточняет выбор смещения при равных экстремумах',
    'lowestbars':'архив не уточняет выбор смещения при равных экстремумах',
    'vwma':'формула с двумя SMA и краткое примечание об игнорировании na допускают разное выравнивание окон',
    'rsi':'источник не задаёт результат при нулевых средних росте и снижении',
    'percentile_linear_interpolation':'архив не задаёт точное отображение процента между соседними отсчётами',
}


def source_rows(entries):
    return [row for row in entries if row['category']=='functions' and row['name'] in NAMES]


def gap(row):
    name = row['name'][3:]
    if name=='median' and row['result_type_spellings']==['series int']:
        return 'архив не задаёт округление дробной медианы для int'
    if name=='change' and row['result_type_spellings']==['series bool']:
        return 'архив не уточняет булевый результат при недостающей истории'
    return GAPS.get(name)


def result_type(row):
    from packages.contracts.model import TupleType, ValueType

    spelling, = row['result_type_spellings']
    if spelling.startswith('['):
        return TupleType(tuple(
            ValueType(base,qualifier) for qualifier,base in
            (part.strip().split() for part in spelling[1:-1].split(','))))
    qualifier,base = spelling.split()
    return ValueType(base,qualifier)
