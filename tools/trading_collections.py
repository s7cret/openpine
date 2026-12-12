"""Remaining limits of the pinned collections rows in the trading batch."""

from tools.batch_array import gap as array_gap
from tools.matrix_contracts import gap as matrix_gap


def gap(version, row):
    namespace, op = row['name'].split('.', 1)
    result = row['result_type_spellings'][0]
    if namespace == 'map':
        if op == 'new<type,type>':
            return 'карты графических ID ограничены областью вне функций, varip для chart.point не поддержан'
        return None
    if op == 'new<type>' and version == 6:
        return ('графические коллекции в функциях и varip для chart.point не поддержаны'
                + (', каждое измерение ограничено 100 000' if namespace == 'matrix' else ''))
    if namespace == 'array':
        if op == 'join':
            return 'архив не уточняет строковое представление дробных чисел и пропусков'
        if op in ('min', 'max'):
            # nth denotes an existing zero-based rank. Missing ranks are
            # outside this domain and have separate diagnostic tests.
            return None
        if op.startswith('binary_search') and 'array<>' not in row['parameters'][0]['type_spellings']:
            if version == 5 and op != 'binary_search':
                return 'в v5 не заданы крайние позиции при промахе за пределами массива'
            # A missing needle/key has no defined ascending numeric order.
            return None
        return array_gap(version, row)
    if namespace != 'matrix':
        raise ValueError(row['name'])
    if op == 'det' or op == 'kron' or op == 'mult' and result == 'array<float>':
        # The all-int overload is strictly more specific than the mixed form.
        return None
    if op == 'rank':
        return 'профиль принимает только числа и применяет масштабный порог для float, архив задаёт matrix<>'
    if op in ('inv', 'pinv'):
        if result == 'matrix<int>':
            return 'целочисленный результат требует точной представимости всех элементов обратной матрицы'
        return 'для целочисленного входа с дробным результатом нет автоматического перехода к matrix<float>'
    if op in ('eigenvalues', 'eigenvectors'):
        return ('целочисленная форма требует целого спектра и представимого базиса'
                if '<int>' in result else 'только действительный спектр, для кратных корней действуют численные пороги')
    if op == 'pow':
        return 'архив не задаёт нулевую и отрицательную степени, профиль требует представимой обратной матрицы для отрицательной'
    reason = matrix_gap(row, version)
    if not reason:
        raise ValueError(row['entry_id'])
    return reason
