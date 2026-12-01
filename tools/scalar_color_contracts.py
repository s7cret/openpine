"""Pinned Pine v5/v6 casts, missing values and color overloads."""

from packages.contracts.model import ValueType


CASTS = frozenset(('bool', 'int', 'float', 'string', 'color'))
CHANNELS = frozenset(('color.r', 'color.g', 'color.b', 'color.t'))
BUILDERS = frozenset(('color.rgb', 'color.new', 'color.from_gradient'))
NAMES = CASTS | CHANNELS | BUILDERS | {'na', 'nz', 'fixnan'}


def source_rows(entries):
    return [row for row in entries if row['name'] in NAMES and row['category'] == 'functions']


def result_type(row):
    spelling, = row['result_type_spellings']
    qualifier, base = spelling.split()
    return ValueType(base, qualifier)


def operation(row):
    name = row['name']
    if name in ('bool', 'string'):
        return 'cast.' + name
    if name == 'fixnan':
        return 'series.fixnan'
    if name == 'nz' and result_type(row).base == 'color':
        return 'bands.nz'
    if name == 'color':
        return 'colors.cast'
    if name == 'color.from_gradient':
        return 'colors.gradient'
    if name in CHANNELS | BUILDERS:
        return 'colors.' + name.split('.')[1]
    return 'numeric.' + name


def gap(row, version):
    name = row['name']
    typ = result_type(row)
    if name == 'na' and typ.qualifier == 'series':
        if version == 5:
            return 'архив не перечисляет допустимые типы аргумента series na'
        return 'типизированные ID графических объектов из справочника пока не принимаются'
    if name == 'bool':
        if typ.qualifier == 'const':
            return 'архив допускает simple/input числа в форме с результатом const'
        if version == 5 and typ.qualifier == 'series':
            return 'архив не уточняет результат явного преобразования числового series na'
    if name == 'int':
        return 'архив не определяет результат усечения float вне диапазона int64'
    if name in ('color.rgb', 'color.new') and version == 5:
        return 'архив фиксирует диапазоны, поведение за их пределами не определено'
    if name == 'color.from_gradient':
        return 'архив не определяет результат при равных или обратных границах'
    return None
