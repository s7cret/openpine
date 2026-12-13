"""Reassess the 53 presentation and calendar entries pending at 844e6572."""
from tools.all_ui import gap


def verdict(version, row):
    prior = gap(version, row)
    if prior is None:
        raise ValueError(row['entry_id'])
    name = row['name']
    if version <= 2 and name in ('color','plot','plotbar','plotcandle','timestamp'):
        return 'SPEC_GAP', prior
    if version <= 2 and name in ('bgcolor','fill'):
        return 'SPEC_GAP', prior
    if name == 'library':
        return 'IMPLEMENTATION_GAP', 'Экспорт функций, UDT и их методов работает. Нет экспорта перечислений и методов встроенных типов.'
    if name in ('indicator','study'):
        return ('IMPLEMENTATION_GAP', 'Отдельный период реализован для прямых plot с фиксированным оформлением. '
                'Нет общего переноса состояния и динамического оформления на другой период.')
    if name in ('input','input.source','input.symbol','linefill.new','table.merge_cells','table.clear',
                'weekofyear','time','time_close','timestamp'):
        return None
    raise ValueError(row['entry_id'])
