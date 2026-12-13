"""Drawing and visual calls reviewed in the PARTIAL depth batch."""
from tools.depth_batch import family
from tools.drawing_core_contracts import gap as drawing_gap
from tools.trading_interface import gap as interface_gap


def gap(version, row):
    group = family(version, row)
    name = row['name']
    if group == 'draw':
        if name.startswith('color.'):
            return interface_gap(version, row)
        if name == 'polyline.new':
            return 'прямая или сглаженная ломаная, до 512 точек на ID и 8192 живых точек, curved задаётся константой'
        if name == 'label.new':
            return 'доступны все стили, но цвет по умолчанию и переменный yloc требуют сверки'
        if name in ('linefill.new', 'line.get_price', 'table.merge_cells', 'table.clear', 'table.delete', 'table.new'):
            return drawing_gap(row)
        if name in ('box.new', 'box.set_text', 'box.set_text_formatting', 'box.set_border_width',
                    'line.new', 'line.set_width', 'label.set_style', 'label.set_size', 'label.set_text',
                    'label.set_tooltip', 'label.set_text_formatting', 'table.cell', 'table.cell_set_height',
                    'table.cell_set_width', 'table.cell_set_text', 'table.cell_set_tooltip',
                    'table.cell_set_text_size', 'table.cell_set_text_formatting', 'table.set_border_width',
                    'table.set_frame_width'):
            return None
    if group == 'visual':
        if name in ('input.price', 'input.time', 'barcolor', 'bgcolor', 'plot', 'plotarrow', 'plotchar', 'plotshape'):
            return None
        if name == 'hline' and version >= 5:
            return None
        if name == 'input' and version >= 5:
            if 'series float' not in row['result_type_spellings']:
                return None
            name = 'input.source'
        if name == 'input.source':
            return 'источник OHLCV, hl2, hlc3, ohlc4 или hlcc4, без рядов другого скрипта'
        if name == 'max_bars_back' and version >= 5:
            return ('требуется именованный series, архив также перечисляет const, input и simple'
                    if version == 5 else 'числа, bool, цвета и графические ID, без коллекций и пользовательских типов')
        return interface_gap(version, row)
    raise ValueError(row['entry_id'])
