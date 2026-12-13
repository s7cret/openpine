"""Residual limits for the 133 selected trading and context rows."""
from tools.all_batch import family


def gap(version, row):
    name = row['name']
    if family(version, row) == 'strategy':
        if version <= 2:
            return 'архив содержит только название или примеры, полный набор параметров восстановлен предположительно'
        if name == 'strategy':
            return ('нет max_bars_back у стратегии' +
                    (', проверка залога только на открытии и закрытии при явном задании маржи' if version >= 4 else ''))
        if name in ('strategy.entry', 'strategy.order'):
            return 'без проверки очереди несколько входов внутри свечи доступны только для независимых уровней на одной стороне в маржинальном профиле'
        if name == 'strategy.exit':
            return 'нет разрешения конкуренции разнонаправленных отложенных входов для выхода из будущей позиции'
        if name == 'strategy.default_entry_qty':
            return None
        return 'alert_message при исполнении допускает чистые выражения, без произвольных функций с состоянием'
    key = name.split('.')[-1]
    if key in ('security', 'security_lower_tf'):
        return 'параметр calc_bars_count фиксируется при компиляции, снимки рынков выбираются до исполнения'
    if key in ('heikinashi', 'heikenashi', 'new', 'modify', 'inherit', 'currency_rate'):
        return None
    if key == 'tickerid':
        return 'в архиве v2 есть только пример без параметров сессии' if version == 2 else None
    if key in ('dividends', 'earnings', 'splits'):
        return 'рынок и поле фиксированы при компиляции' if version == 4 else None
    if key == 'financial':
        return 'четыре показателя v4' if version == 4 else '27 финансовых показателей с ограничениями по отчётному периоду'
    return {
        'economic': 'закреплённый каталог 17 стран и 12 полей',
        'seed': 'дневные закреплённые снимки, источник и инструмент фиксированы',
        'quandl': 'дневные закреплённые снимки, индекс столбца фиксирован',
        'footprint': 'до 4096 уровней, объём минутной свечи попадает в один ценовой интервал по закрытию',
        'kagi': 'публикуются подтверждённые развороты без проекции открытой линии',
        'renko': 'до 4096 кирпичей из одной свечи, реконструкция без тиков',
        'linebreak': 'до 1000 линий, только подтверждённые свечи',
        'pointfigure': 'разворот ограничен 1000 клетками, без внутрисвечной последовательности тиков',
    }[key]
