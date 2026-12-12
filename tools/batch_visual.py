"""Boundaries for the archived visual and object overloads in the environment batch."""
from tools.drawing_core_contracts import GAPS as DRAWING_GAPS


_DRAWING = {
    **{key: value for key, value in DRAWING_GAPS.items() if key not in ('label.set_size', 'table.clear')},
    'label.new': 'шесть стилей меток, текст и подсказка до 4096 символов',
    'box.new': 'ширина рамки ограничена диапазоном 1–64 пикселя',
    'line.new': 'ширина линии ограничена диапазоном 1–64 пикселя',
    'table.new': 'не более 256 ячеек во всех активных таблицах',
    'polyline.new': 'только прямые отрезки, 2–512 вершин, замкнутый контур от трёх вершин',
}
_COLOR = {
    'color.from_gradient': 'требуются возрастающие границы, равные и обратные границы отклоняются',
    'color.new': 'за пределами прозрачности 0–100 возникает ошибка, архив не задаёт результат',
    'color.rgb': 'вне диапазонов RGB 0–255 и прозрачности 0–100 возникает ошибка, архив не задаёт результат',
}


def gap(version, row):
    name = row['name']
    if name in _COLOR:
        return _COLOR[name]
    if name == 'color' and version == 2:
        return 'версия восстановлена по примерам, сигнатура и квалификаторы не указаны'
    if name in ('plotbar', 'plotcandle') and version < 3:
        return 'архив не содержит сигнатуры, восстановлены четыре цены, заголовок и цвет'
    if name in ('plotshape', 'plotchar', 'plotarrow') and version < 3:
        return 'архив указывает результат plot, профиль выводит сигнал без ссылки для fill'
    if name == 'plot' and version < 3:
        return 'архивный параметр dataoffset не реализован'
    if name == 'fill' and version < 3:
        return 'нужен явный цвет, прозрачность принимает только целые значения'
    if name == 'bgcolor' and version < 3:
        return 'архив допускает пропуск цвета, профиль требует явный аргумент'
    if name == 'barcolor' and version == 2:
        return 'поддержан позиционный вызов по реконструкции v2, нет первичной сигнатуры'
    if name == 'hline' and version < 3:
        return 'стили заданы токенами, архивная числовая кодировка не реализована'
    if name.startswith('plot') or name in ('hline', 'fill', 'barcolor', 'bgcolor'):
        return 'параметр editable для управления редактированием на графике не поддержан'
    return _DRAWING.get(name)
