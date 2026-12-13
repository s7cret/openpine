"""Individual decisions for the 32 collection and string rows at 844e6572."""


def verdict(version, row):
    from tools.all_coll import gap
    if gap(version, row) is None:
        raise ValueError(row['entry_id'])
    name = row['name']
    if name == 'alertcondition' and version == 2:
        return 'SPEC_GAP', 'в архиве нет полного описания аргумента condition, форма восстановлена из примера'
    if name == 'alertcondition' and 3 <= version <= 6:
        return None
    if name == 'alert' and 4 <= version <= 6:
        return None
    if version not in (5, 6):
        raise ValueError(row['entry_id'])
    if name == 'str.format_time':
        return None
    if name == 'str.match':
        return 'IMPLEMENTATION_GAP', 'есть группы, обратные ссылки и проверки контекста, нет категорий Unicode и встроенных переключателей режима'
    if name == 'matrix.new<type>':
        return 'IMPLEMENTATION_GAP', 'профиль ограничивает каждую ось 100 000 даже при нулевой длине второй оси'
    if name == 'matrix.rank':
        return 'SPEC_CONFLICT', 'для ненулевой постоянной матрицы замечание справочника даёт 0, определение ранга даёт 1, доступны int и float'
    if name == 'matrix.is_stochastic':
        return 'TV_VERIFICATION', 'нужно сверить выбор строк или столбцов и допуск равенства суммы единице'
    if name in ('matrix.inv', 'matrix.pinv'):
        return 'SPEC_GAP', 'контракт matrix<int> не задаёт поведение при дробных элементах результата, профиль требует точного представления'
    if name in ('matrix.eigenvalues', 'matrix.eigenvectors'):
        if 'int' in row['result_type_spellings'][0]:
            return 'SPEC_GAP', 'тип int не задаёт правила для иррационального спектра, профиль требует целых собственных значений'
        if name == 'matrix.eigenvalues':
            return 'TV_VERIFICATION', 'для комплексной пары возвращается MATRIX_COMPLEX, требуется сверка поведения Pine'
        return 'TV_VERIFICATION', 'требуется сверка для неполного вещественного базиса и комплексного спектра'
    raise ValueError(row['entry_id'])
