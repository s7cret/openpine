"""Limits of the collection and text contracts reviewed from 9a63efca."""
from tools.all_batch import family
from tools import depth_coll


def gap(version, row):
    group = family(version, row)
    name = row['name']
    if group == 'str':
        if name == 'str.match':
            return 'нет обратных ссылок и опережающих или ретроспективных проверок'
        if name == 'str.format_time':
            return 'полное название zzzz для UTC и четырёх зон США, остальные выводятся по сокращению IANA'
        if name == 'alertcondition':
            if version == 2:
                return 'первый аргумент восстановлен из примера, подстановок нет'
            if version == 3:
                return 'только константные сообщения без подстановок'
            return 'подстановки через профиль replay, индекс графика только в начальной последовательности plot()'
        if name == 'alert':
            return 'события локального replay с тремя режимами частоты, сообщение до 4096 байт UTF-8'
        if name in ('str.format', 'str.pos', 'str.trim', 'str.substring', 'str.tonumber', 'tonumber'):
            return None
    if group == 'coll':
        if name in ('matrix.eigenvalues', 'matrix.eigenvectors', 'matrix.inv', 'matrix.pinv',
                    'matrix.rank', 'matrix.new<type>', 'matrix.is_stochastic'):
            return depth_coll.gap(version, row)
        if name in (
            'array.avg', 'array.binary_search', 'array.binary_search_leftmost',
            'array.binary_search_rightmost', 'array.covariance', 'array.includes',
            'array.indexof', 'array.join', 'array.lastindexof', 'array.median',
            'array.mode', 'array.new_linefill', 'array.percentile_linear_interpolation',
            'array.percentrank', 'array.slice', 'array.sort', 'array.sort_indices',
            'array.standardize', 'array.stdev', 'array.variance',
            'matrix.sum', 'matrix.diff', 'matrix.mult', 'matrix.pow', 'matrix.sort',
            'matrix.add_row', 'matrix.add_col', 'matrix.remove_row', 'matrix.remove_col',
            'matrix.avg', 'matrix.median',
        ):
            return None
    raise ValueError(row['entry_id'])
