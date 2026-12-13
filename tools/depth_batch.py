"""Reviewed PARTIAL contracts from 59886433, indexed by pinned Pine version."""

_GROUPS = {
    ('coll', 4): """
        array.avg array.covariance array.includes array.indexof array.join array.lastindexof
        array.median array.slice array.sort array.standardize array.stdev array.variance
    """,
    ('coll', 5): """
        array.avg:1 array.binary_search_leftmost array.binary_search_rightmost array.covariance
        array.from array.from:2 array.includes array.indexof array.join array.lastindexof
        array.median:1 array.mode array.mode:1 array.new<type> array.new_linefill
        array.percentile_linear_interpolation array.percentile_linear_interpolation:1
        array.percentrank:1 array.slice array.sort array.sort_indices array.standardize
        array.standardize:1 array.stdev:1 array.variance:1 map.new<type,type> matrix.add_col
        matrix.add_col:1 matrix.add_row matrix.add_row:1 matrix.avg matrix.avg:1 matrix.diff
        matrix.diff:1 matrix.eigenvalues matrix.eigenvalues:1 matrix.eigenvectors
        matrix.eigenvectors:1 matrix.inv matrix.inv:1 matrix.is_stochastic matrix.median:1
        matrix.mult matrix.mult:1 matrix.new<type> matrix.pinv matrix.pinv:1 matrix.pow matrix.pow:1
        matrix.rank matrix.remove_col matrix.remove_row matrix.sort matrix.sum matrix.sum:1
    """,
    ('coll', 6): """
        array.avg:1 array.binary_search:1 array.binary_search_leftmost:1
        array.binary_search_rightmost:1 array.covariance array.from array.from:2 array.includes
        array.indexof array.join array.lastindexof array.median:1 array.mode array.mode:1
        array.new<type> array.new_linefill array.percentile_linear_interpolation
        array.percentile_linear_interpolation:1 array.percentrank:1 array.slice array.sort:1
        array.sort_indices:1 array.standardize array.standardize:1 array.stdev:1 array.variance:1
        map.new<type,type> matrix.add_col matrix.add_row matrix.avg matrix.avg:1 matrix.diff
        matrix.diff:1 matrix.eigenvalues matrix.eigenvalues:1 matrix.eigenvectors
        matrix.eigenvectors:1 matrix.inv matrix.inv:1 matrix.is_stochastic matrix.median:1
        matrix.mult matrix.mult:1 matrix.new<type> matrix.pinv matrix.pinv:1 matrix.pow matrix.pow:1
        matrix.rank matrix.remove_col matrix.remove_row matrix.sort matrix.sort:1 matrix.sum
        matrix.sum:1
    """,
    ('draw', 4): """
        box.new box.set_border_width color.from_gradient color.new color.rgb label.new
        label.set_style label.set_text label.set_tooltip line.get_price line.new line.set_width
        table.cell table.cell_set_height table.cell_set_text table.cell_set_width table.delete
        table.new table.set_border_width table.set_frame_width
    """,
    ('draw', 5): """
        box.new box.new:1 box.set_border_width box.set_text color.from_gradient color.new
        color.new:1 color.new:2 color.new:3 color.rgb color.rgb:1 color.rgb:2 color.rgb:3 label.new
        label.new:1 label.set_size label.set_style label.set_text label.set_tooltip line.get_price
        line.new line.new:1 line.set_width linefill.new polyline.new table.cell
        table.cell_set_height table.cell_set_text table.cell_set_tooltip table.cell_set_width
        table.clear table.delete table.merge_cells table.new table.set_border_width
        table.set_frame_width
    """,
    ('draw', 6): """
        box.new box.new:1 box.set_border_width box.set_text box.set_text_formatting
        color.from_gradient label.new label.new:1 label.set_size label.set_style label.set_text
        label.set_text_formatting label.set_tooltip line.get_price line.new line.new:1
        line.set_width linefill.new polyline.new table.cell table.cell_set_height
        table.cell_set_text table.cell_set_text_formatting table.cell_set_text_size
        table.cell_set_tooltip table.cell_set_width table.clear table.delete table.merge_cells
        table.new table.set_border_width table.set_frame_width
    """,
    ('num', 3): """
        pivothigh pivotlow
    """,
    ('num', 4): """
        abs acos asin atan avg barssince bool ceil correlation cross cum ema exp fixnan float floor
        highestbars hma iff int kc kcw log log10 lowestbars macd max median min mode na nz
        percentile_linear_interpolation pivothigh pivotlow pow random range rma round rsi sign sqrt
        string supertrend swma tsi valuewhen vwap vwma
    """,
    ('num', 5): """
        bool bool:3 math.random na:1 ta.bb ta.bbw ta.change:1 ta.change:4 ta.correlation ta.cum
        ta.dev ta.highestbars ta.highestbars:1 ta.hma ta.lowestbars ta.lowestbars:1 ta.median:1
        ta.percentile_linear_interpolation ta.pivothigh ta.pivothigh:1 ta.pivotlow ta.pivotlow:1
        ta.rsi ta.vwap ta.vwap:2 ta.vwma
    """,
    ('num', 6): """
        bool math.random ta.bb ta.bbw ta.change:1 ta.correlation ta.cum ta.dev ta.highestbars ta.hma
        ta.lowestbars ta.median:1 ta.percentile_linear_interpolation ta.pivothigh ta.pivothigh:1
        ta.pivotlow ta.pivotlow:1 ta.rci ta.rsi ta.vwap:1 ta.vwma
    """,
    ('strategy', 3): """
        strategy strategy.entry strategy.exit strategy.order strategy.risk.allow_entry_in
        strategy.risk.max_cons_loss_days strategy.risk.max_drawdown
        strategy.risk.max_intraday_filled_orders strategy.risk.max_intraday_loss
        strategy.risk.max_position_size
    """,
    ('strategy', 4): """
        strategy strategy.close strategy.close_all strategy.entry strategy.exit strategy.order
        strategy.risk.allow_entry_in strategy.risk.max_cons_loss_days strategy.risk.max_drawdown
        strategy.risk.max_intraday_filled_orders strategy.risk.max_intraday_loss
        strategy.risk.max_position_size
    """,
    ('strategy', 5): """
        strategy strategy.close strategy.close_all strategy.close_all:1 strategy.default_entry_qty
        strategy.entry strategy.exit strategy.order strategy.risk.allow_entry_in
        strategy.risk.max_cons_loss_days strategy.risk.max_drawdown
        strategy.risk.max_intraday_filled_orders strategy.risk.max_intraday_loss
        strategy.risk.max_position_size
    """,
    ('strategy', 6): """
        strategy strategy.close strategy.close_all strategy.default_entry_qty strategy.entry
        strategy.exit strategy.order strategy.risk.allow_entry_in strategy.risk.max_cons_loss_days
        strategy.risk.max_drawdown strategy.risk.max_intraday_filled_orders
        strategy.risk.max_intraday_loss strategy.risk.max_position_size
    """,
    ('strings', 1): """
        tostring
    """,
    ('strings', 2): """
        alertcondition tostring
    """,
    ('strings', 3): """
        alertcondition tostring
    """,
    ('strings', 4): """
        alert alertcondition str.format tonumber tostring
    """,
    ('strings', 5): """
        alert alertcondition log.error:1 log.info:1 log.warning:1 str.format str.format:1
        str.format_time str.match str.match:1 str.pos str.pos:1 str.pos:2 str.substring
        str.substring:1 str.substring:2 str.substring:3 str.substring:4 str.substring:5 str.tonumber
        str.tonumber:1 str.tonumber:2 str.tonumber:3 str.tostring str.tostring:2 str.tostring:3
        str.trim str.trim:1 str.trim:2 str.trim:3
    """,
    ('strings', 6): """
        alert alertcondition log.error:1 log.info:1 log.warning:1 str.format str.format:1
        str.format_time str.match str.match:1 str.tostring str.tostring:3 str.tostring:4
    """,
    ('time', 4): """
        time time_close timestamp weekofyear
    """,
    ('time', 5): """
        time time:1 time:2 time_close time_close:1 time_close:2 timeframe.change
        timeframe.from_seconds timeframe.from_seconds:1 timestamp timestamp:1 timestamp:2
        timestamp:3 timestamp:4 weekofyear weekofyear:1
    """,
    ('time', 6): """
        time time:1 time_close time_close:1 timeframe.change timeframe.from_seconds
        timeframe.from_seconds:1 timestamp timestamp:1 timestamp:2 timestamp:3 timestamp:4
        timestamp:5 weekofyear
    """,
    ('visual', 4): """
        hline input max_bars_back plot plotarrow plotchar plotshape study
    """,
    ('visual', 5): """
        barcolor bgcolor hline indicator input input:1 input:2 input:3 input:4 input:5 input.price
        input.session input.source input.symbol input.time input.timeframe max_bars_back plot
        plotarrow plotchar plotshape
    """,
    ('visual', 6): """
        barcolor bgcolor hline indicator input input:1 input:2 input:3 input:4 input:5 input.price
        input.session input.source input.symbol input.time input.timeframe max_bars_back plot
        plotarrow plotchar plotshape
    """,
}
_SCOPE = {(version, token): group for (group, version), tokens in _GROUPS.items()
          for token in tokens.split()}


def family(version, row):
    if row['category'] != 'functions':
        return None
    suffix = row['entry_id'].partition(':overload:')[2]
    key = row['name'] + (':' + suffix if suffix not in ('', '0') else '')
    return _SCOPE.get((version, key))
