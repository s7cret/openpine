"""Per-signature decisions for the legacy numeric and variadic batch."""


def operation(row):
    name = row['name'].removeprefix('math.')
    special = {'sum': 'signals.sum', 'random': 'script.random', 'round_to_mintick': 'environment.round_to_mintick'}
    return special.get(name, 'numeric.' + name)


def gap(version, row):
    name = row['name'].removeprefix('math.')
    if name == 'random':
        return 'собственный генератор OpenPine с фиксированным seed по умолчанию, архив не задаёт последовательность'
    if version < 4:
        if name == 'sum':
            return ('в архиве часть типов не восстановлена' if version < 3 else
                    'тип integer не уточняет доступность меняющейся длины')
        if name in ('min', 'max'):
            return 'архив задаёт два аргумента, OpenPine дополнительно допускает от 3 до 32'
        if name == 'round':
            return 'архив задаёт один аргумент, дополнительная форма OpenPine принимает точность от −15 до 15'
    if version in (3, 4):
        unknown = [p['name'] for p in row['parameters'] if not p['type_spellings'] and p['name'] != '...']
        if unknown:
            return 'в архиве нет типов параметров ' + ', '.join(unknown)
        if name == 'pow':
            return 'архив не уточняет доступность меняющейся степени, OpenPine принимает series'
    return None
