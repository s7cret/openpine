"""Separate acquisition limits from reading an already materialized footprint."""
from packages.contracts.footprint import REQUEST, SIGNATURES


def gap(version, row):
    name = row['name']
    if name == REQUEST:
        return 'один запрос по закрытым минутам, до 4096 уровней, объём агрегируется по цене закрытия'
    if name in SIGNATURES:
        return None
    if name == 'security':
        return 'выражение ограничено подтверждёнными числовыми и логическими рядами и их кортежами'
    if name in ('request.security', 'request.security_lower_tf'):
        return 'параметр calc_bars_count фиксируется при компиляции, снимки рынков выбираются до исполнения'
    if name in ('request.seed', 'quandl', 'request.quandl'):
        return 'дневные закреплённые снимки, источник и идентификатор ряда фиксированы'
    if name == 'request.currency_rate':
        return 'закреплённая валютная пара, без смены валют на каждом баре'
    if name == 'request.economic':
        return 'только US и пять полей GDP, GDPQQ, GDPYY, UR и INTR'
    if name in ('financial', 'request.financial'):
        return ('четыре показателя, периоды FQ, FY и для потоков TTM' if version == 4 else
                'девять показателей, идентификатор и период фиксированы при компиляции')
    if name.removeprefix('request.') in ('dividends', 'earnings', 'splits'):
        return 'фиксированный рынок и поле, флаги слияния не могут меняться в ходе исполнения'
    raise ValueError(row['entry_id'])
