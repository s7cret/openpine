"""Review the pinned Pine v5/v6 line, label, and linefill functions."""

FAMILIES = ('line', 'label', 'linefill')
GAPS = {
    'line.get_price': 'архив не определяет результат для вертикали, отсутствующих координат и удалённого ID',
    'line.new': 'индексные пределы, графические вызовы в UDF и соответствие `force_overlay` на графике',
    'line.set_width': 'OpenPine принимает ширину от 1 до 64 пикселей, архив верхний предел не задаёт',
    'label.new': 'доступны шесть стилей, предел текста 4096 символов, точные значения цветов и графический `force_overlay` требуют сверки',
    'label.set_style': 'доступны шесть стилей OpenPine, остаются маркеры, диагональные выноски и обводка текста',
    'label.set_size': 'архив показывает размер среди обязательных аргументов и одновременно указывает подразумеваемое значение',
    'label.set_text': 'длина текста ограничена 4096 символами',
    'label.set_tooltip': 'длина подсказки ограничена 4096 символами',
    'label.set_text_formatting': 'архив одновременно указывает обязательность и значение text.format_none по умолчанию',
    'linefill.new': 'OpenPine считает переставленную пару той же заливкой, архив не определяет обратный порядок и смешанные панели',
}


def source_rows(entries):
    return [row for row in entries if row['category'] == 'functions'
            and '.' in row['name'] and row['name'].partition('.')[0] in FAMILIES]


def gap(row):
    return GAPS.get(row['name'])
