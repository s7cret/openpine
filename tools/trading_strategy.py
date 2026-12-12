"""Boundaries of the selected strategy rows under the historical ledger contract."""

from tools.trading_batch import family


def gap(version, row):
    if family(version, row) != 'strategy':
        raise ValueError(row['entry_id'])
    name = row['name']
    if version < 3:
        return 'архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели'
    if name == 'strategy':
        return ('нет проверки очереди лимитных заявок backtest_fill_limits_assumption и настройки max_bars_back'
                + (', расчёт маржи margin_long и margin_short не реализован' if version >= 4 else ''))
    if name.startswith('strategy.risk.'):
        return 'только глобальное объявление с литералами, значения из input и вычисляемые параметры недоступны'
    if name in ('strategy.cancel', 'strategy.cancel_all'):
        return None
    if name in ('strategy.close', 'strategy.close_all'):
        if version == 3:
            return None
        return 'alert_message при исполнении ограничен чистыми выражениями над полями бара, input и глобальными переменными'
    if name == 'strategy.exit':
        return 'обязателен from_entry, нет выхода по всем текущим и будущим входам без привязки к ID'
    if name in ('strategy.entry', 'strategy.order'):
        return ('на одном баре внутри диапазона OHLC исполняется только одна заявка входа после открытия'
                + (', направление допускает константы и тернарный выбор между ними' if version >= 5 else ''))
    if name.startswith(('strategy.opentrades.', 'strategy.closedtrades.')):
        return None
    if name == 'strategy.default_entry_qty':
        return 'расчёт количества ограничен инструментами с pointvalue=1'
    if name in ('strategy.convert_to_account', 'strategy.convert_to_symbol'):
        return None
    raise ValueError(name)
