"""Remaining 51 broker and 53 data overloads in the historical profile."""
from tools.all_trading import gap
from tools.finish_batch import family


def verdict(version, row):
    prior = gap(version, row)
    if prior is None:
        raise ValueError(row['entry_id'])
    name = row['name']
    if family(version,row) == 'strategy':
        if version <= 2:
            return 'SPEC_GAP', prior
        if name == 'strategy':
            if version == 3:
                return None
            return 'IMPLEMENTATION_GAP', 'проверка залога на экстремумах требует явной ставки, остаётся ограничение на совмещение настроек декларации'
        if name in ('strategy.close','strategy.close_all'):
            return 'IMPLEMENTATION_GAP', 'alert_message при исполнении поддерживает чистые выражения и сохранённые значения, исключает вызовы с изменением состояния'
        if name in ('strategy.entry','strategy.order'):
            return 'TV_VERIFICATION', 'после внутрисвечной активации stop-limit лимит доступен со следующей свечи, нужна сверка фазы исполнения'
        if name == 'strategy.exit':
            return 'IMPLEMENTATION_GAP', 'общий выход следует за первым фактическим входом, пересчёт трейлинг-стопа внутри одного шага отложен'
        raise ValueError(name)
    key = name.split('.')[-1]
    if key in ('security','security_lower_tf'):
        return 'IMPLEMENTATION_GAP', 'есть текст и цвет в v5–v6, сохраняются ограничения на возвращаемые коллекции и вложенные объекты'
    if key == 'tickerid':
        return 'SPEC_GAP', prior
    if key in ('dividends','earnings','splits','economic','financial','quandl'):
        return None
    if key == 'seed':
        return 'DATA_DEPENDENCY', 'дневные закреплённые снимки, переход между незагруженными версиями архива невозможен'
    if key == 'footprint':
        return 'DATA_DEPENDENCY', 'для минут без ленты объём относится к закрытию, предел 4096 уровней'
    if key in ('linebreak','renko','kagi','pointfigure'):
        if version == 2:
            return 'SPEC_GAP', 'форма выведена из совместимых версий, нет полной первичной сигнатуры v2'
        if key == 'linebreak':
            return None
        if key == 'kagi':
            return 'TV_VERIFICATION', 'открытая линия доступна отдельно, требуется сверка времени публикации разворота в security'
        if key == 'renko':
            return 'DATA_DEPENDENCY', 'порядок OHLC и тени без сделок моделируются по свече, максимум 4096 кирпичей за шаг'
        return 'TV_VERIFICATION', 'при отсутствии сделок для hl выбран приоритет продолжения, требуется сверка с архивом наблюдений'
    raise ValueError(row['entry_id'])
