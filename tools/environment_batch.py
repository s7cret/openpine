"""Inventory from 9ebec6e2. Suffixes denote overloads within the pinned release."""

_GROUPS = (
    ("calendar", (1, 2), """
        dayofmonth dayofweek hour minute month second time weekofyear year
    """),
    ("calendar", (2,), """
        timestamp
    """),
    ("calendar", (3, 4, 5, 6), """
        dayofmonth dayofweek hour minute month second time timestamp weekofyear year
    """),
    ("calendar", (4, 5, 6), """
        time_close
    """),
    ("calendar", (5,), """
        dayofmonth:1 dayofweek:1 hour:1 minute:1 month:1 second:1 time:2 time_close:2 weekofyear:1
        year:1
    """),
    ("calendar", (5, 6), """
        time:1 time_close:1 timeframe.change timeframe.from_seconds timeframe.from_seconds:1
        timeframe.in_seconds timeframe.in_seconds:1 timestamp:1 timestamp:2 timestamp:3 timestamp:4
    """),
    ("calendar", (6,), """
        timestamp:5
    """),
    ("inputs", (1, 2), """
        input study
    """),
    ("inputs", (3, 4), """
        study
    """),
    ("inputs", (3, 4, 5, 6), """
        input
    """),
    ("inputs", (4, 5, 6), """
        max_bars_back
    """),
    ("inputs", (5, 6), """
        indicator input.bool input.color input.enum input.float input.float:1 input.int input.int:1
        input.price input.session input.source input.string input.symbol input.text_area input.time
        input.timeframe input:1 input:2 input:3 input:4 input:5
    """),
    ("objects", (4,), """
        box.delete box.get_bottom box.get_left box.get_right box.get_top box.new box.set_bgcolor
        box.set_border_color box.set_border_style box.set_border_width box.set_bottom box.set_extend
        box.set_left box.set_lefttop box.set_right box.set_rightbottom box.set_top label.delete
        label.get_text label.get_x label.get_y label.new label.set_color label.set_size
        label.set_style label.set_text label.set_textalign label.set_textcolor label.set_tooltip
        label.set_x label.set_xloc label.set_xy label.set_y label.set_yloc line.delete line.get_price
        line.get_x1 line.get_x2 line.get_y1 line.get_y2 line.new line.set_color line.set_extend
        line.set_style line.set_width line.set_x1 line.set_x2 line.set_xloc line.set_xy1 line.set_xy2
        line.set_y1 line.set_y2 table.cell table.cell_set_bgcolor table.cell_set_height
        table.cell_set_text table.cell_set_text_color table.cell_set_text_halign
        table.cell_set_text_size table.cell_set_text_valign table.cell_set_width table.clear
        table.delete table.new table.set_bgcolor table.set_border_color table.set_border_width
        table.set_frame_color table.set_frame_width table.set_position
    """),
    ("objects", (4, 5, 6), """
        box label line table
    """),
    ("objects", (5, 6), """
        chart.point.copy chart.point.new chart.point.now linefill polyline.delete polyline.new
    """),
    ("scalar", (1, 2), """
        fixnan iff na nz offset
    """),
    ("scalar", (3, 4), """
        fixnan iff na nz offset
    """),
    ("scalar", (4,), """
        float string
    """),
    ("scalar", (4, 5, 6), """
        bool int
    """),
    ("scalar", (5,), """
        bool:3
    """),
    ("scalar", (5, 6), """
        int:1 int:2 int:3 na:1
    """),
    ("text", (1, 2), """
        tostring
    """),
    ("text", (2,), """
        alertcondition
    """),
    ("text", (3, 4), """
        tostring
    """),
    ("text", (3, 4, 5, 6), """
        alertcondition
    """),
    ("text", (4,), """
        str.length str.replace_all tonumber
    """),
    ("text", (4, 5, 6), """
        alert str.format str.split
    """),
    ("text", (5,), """
        str.pos str.pos:1 str.pos:2 str.substring str.substring:1 str.substring:2 str.substring:3
        str.substring:4 str.substring:5 str.tonumber str.tonumber:1 str.tonumber:2 str.tonumber:3
        str.tostring:2 str.trim str.trim:1 str.trim:2 str.trim:3
    """),
    ("text", (5, 6), """
        log.error log.error:1 log.info log.info:1 log.warning log.warning:1 runtime.error str.format:1
        str.format_time str.match str.match:1 str.tostring str.tostring:1 str.tostring:3
    """),
    ("text", (6,), """
        str.tostring:4
    """),
    ("ticker", (1, 2), """
        heikenashi kagi linebreak pointfigure renko
    """),
    ("ticker", (2,), """
        heikinashi tickerid
    """),
    ("ticker", (3, 4), """
        heikinashi kagi linebreak pointfigure renko tickerid
    """),
    ("ticker", (5, 6), """
        syminfo.prefix syminfo.prefix:1 syminfo.ticker syminfo.ticker:1 ticker.heikinashi
        ticker.inherit ticker.kagi ticker.linebreak ticker.modify ticker.new ticker.pointfigure
        ticker.renko ticker.standard
    """),
    ("ticker", (6,), """
        ticker.heikinashi:1 ticker.inherit:1 ticker.kagi:1 ticker.kagi:2 ticker.kagi:3
        ticker.linebreak:1 ticker.modify:1 ticker.new:1 ticker.pointfigure:1 ticker.renko:1
        ticker.standard:1
    """),
    ("visual", (1, 2), """
        barcolor bgcolor fill hline plot plotarrow plotbar plotcandle plotchar plotshape
    """),
    ("visual", (2,), """
        color
    """),
    ("visual", (3, 4), """
        color
    """),
    ("visual", (3, 4, 5, 6), """
        barcolor bgcolor fill hline plot plotarrow plotbar plotcandle plotchar plotshape
    """),
    ("visual", (4,), """
        color.b color.g color.r color.t
    """),
    ("visual", (4, 5), """
        color.new color.rgb
    """),
    ("visual", (4, 5, 6), """
        color.from_gradient
    """),
    ("visual", (5,), """
        color.new:1 color.new:2 color.new:3 color.rgb:1 color.rgb:2 color.rgb:3
    """),
    ("visual", (5, 6), """
        fill:1 fill:2
    """),
)
_SCOPE = {(version, token): group for group, versions, tokens in _GROUPS
          for version in versions for token in tokens.split()}


def family(version, row):
    if row['category'] != 'functions':
        return None
    suffix = row['entry_id'].partition(':overload:')[2]
    key = row['name'] + (':' + suffix if suffix not in ('', '0') else '')
    return _SCOPE.get((version, key))
