"""Contract decisions for the 102 text and strategy rows in the depth review."""
from tools import batch_inputs, trading_strategy
from tools.depth_batch import family


def gap(version, row):
    group = family(version, row)
    name = row['name']
    if group == 'strategy':
        if name.startswith('strategy.risk.'):
            return None
        if name == 'strategy':
            return ('нет max_bars_back' + (', margin_long и margin_short' if version >= 4 else ''))
        if name == 'strategy.exit':
            return 'выход без from_entry сопровождает позицию до закрытия, не моделируется конкуренция разнонаправленных отложенных входов'
        if name in ('strategy.entry', 'strategy.order'):
            return 'несколько уровней OHLC у лотов требуют ненулевой очереди, иначе после открытия исполняется один вход'
        if name == 'strategy.default_entry_qty':
            return 'множитель pointvalue, отличный от единицы, доступен только в расчёте без исполнения заявок'
        return trading_strategy.gap(version, row)
    if group != 'strings':
        raise ValueError(row['entry_id'])
    if name.startswith('log.') or name in ('str.tostring','tostring'):
        return None
    if name == 'str.format':
        return 'number, date и time с ограниченным набором пользовательских масок'
    if name == 'str.match':
        return 'есть счётные повторы и классы, нет групп и альтернатив'
    return batch_inputs.gap(version, row)
