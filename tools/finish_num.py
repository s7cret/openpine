"""Reassess the 65 pending mathematics, scalar and TA entries at 844e6572."""
from tools.all_num import gap


def verdict(version, row):
    prior = gap(version, row)
    if prior is None:
        raise ValueError(row['entry_id'])
    if row['basis'] == 'unverified':
        return 'SPEC_GAP', prior
    name = row['name'].removeprefix('ta.').removeprefix('math.')
    if name == 'random':
        return ('IMPLEMENTATION_GAP', 'Без явного seed OpenPine повторяет поток при каждом запуске. '
                'Архив требует новый поток. Для восстановления нужен seed запуска в плане задания.')
    if name == 'bool':
        if row['result_type_spellings'] == ['const bool']:
            return 'SPEC_CONFLICT', prior
        if version == 5 and row['result_type_spellings'] == ['series bool']:
            return None
    if name in {'min', 'max', 'pow', 'round', 'na', 'cum', 'median', 'vwma',
                'percentile_linear_interpolation', 'pivothigh', 'pivotlow', 'vwap'}:
        return None
    raise ValueError(row['entry_id'])
