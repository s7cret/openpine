"""Review the pinned Pine v5/v6 drawing and table functions."""

FAMILIES = ('line', 'label', 'linefill', 'box', 'table')
GAPS = {
    'box.set_text_formatting': 'архив указывает text.format_none по умолчанию, профиль требует явный аргумент',
    'table.cell_set_text_formatting': 'архив указывает text.format_none по умолчанию, профиль требует явный аргумент',
    'box.new': 'пределы координат и ширины рамки, 4096 символов текста, графическое отображение force_overlay требует сверки',
    'box.set_border_width': 'ширина ограничена диапазоном 1–64 пикселя',
    'box.set_text': 'длина текста ограничена 4096 символами',
    'table.new': '`table.new_styled_overlay` поддерживает frame_color, frame_width, border_color, border_width, но действует лимит 256 ячеек',
    'table.cell': 'предел текста 512 символов, подсказки 4096, размеры 0–100 процентов',
    'table.cell_set_text': 'длина текста ограничена 512 символами',
    'table.cell_set_tooltip': 'длина подсказки ограничена 4096 символами',
    'table.cell_set_height': 'высота ограничена диапазоном 0–100 процентов',
    'table.cell_set_width': 'ширина ограничена диапазоном 0–100 процентов',
    'table.set_border_width': 'ширина ограничена диапазоном 0–64 пикселя',
    'table.set_frame_width': 'ширина ограничена диапазоном 0–64 пикселя',
    'table.delete': 'устаревший ID игнорируется, преобразование всех ссылок в na не подтверждено',
    'table.clear': 'OpenPine сохраняет объединения при очистке, архив не определяет эту комбинацию',
    'table.merge_cells': 'очистка и частичное пересечение объединённых диапазонов требуют сверки',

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
    if row['name'] == 'table.cell_set_text_size' and 'series int' in row['parameters'][-1]['type_spellings']:
        return 'числовой размер ограничен диапазоном 0–256 пунктов'
    return GAPS.get(row['name'])
