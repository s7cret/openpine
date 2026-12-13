"""Exact 630 PARTIAL entries from 9a63efca."""

_GROUPS = {
    ('coll', 4): """
        array.avg array.covariance array.includes array.indexof array.join array.lastindexof
        array.median array.slice array.sort array.standardize array.stdev array.variance
    """,
    ('coll', 5): """
        array.avg:1 array.binary_search_leftmost array.binary_search_rightmost array.covariance
        array.includes array.indexof array.join array.lastindexof array.median:1 array.mode
        array.mode:1 array.new_linefill array.percentile_linear_interpolation
        array.percentile_linear_interpolation:1 array.percentrank:1 array.slice array.sort
        array.sort_indices array.standardize array.standardize:1 array.stdev:1 array.variance:1
        matrix.add_col matrix.add_col:1 matrix.add_row matrix.add_row:1 matrix.avg matrix.avg:1
        matrix.diff matrix.eigenvalues matrix.eigenvalues:1 matrix.eigenvectors
        matrix.eigenvectors:1 matrix.inv:1 matrix.is_stochastic matrix.median:1 matrix.mult
        matrix.new<type> matrix.pinv:1 matrix.pow matrix.pow:1 matrix.rank matrix.remove_col
        matrix.remove_row matrix.sort matrix.sum
    """,
    ('coll', 6): """
        array.avg:1 array.binary_search:1 array.binary_search_leftmost:1
        array.binary_search_rightmost:1 array.covariance array.includes array.indexof array.join
        array.lastindexof array.median:1 array.mode array.mode:1 array.new_linefill
        array.percentile_linear_interpolation array.percentile_linear_interpolation:1
        array.percentrank:1 array.slice array.standardize array.standardize:1 array.stdev:1
        array.variance:1 matrix.add_col matrix.add_row matrix.avg matrix.avg:1 matrix.diff
        matrix.eigenvalues matrix.eigenvalues:1 matrix.eigenvectors matrix.eigenvectors:1
        matrix.inv:1 matrix.is_stochastic matrix.median:1 matrix.mult matrix.new<type>
        matrix.pinv:1 matrix.pow matrix.pow:1 matrix.rank matrix.remove_col matrix.remove_row
        matrix.sum
    """,
    ('data', 1): """
        heikenashi kagi linebreak pointfigure renko security
    """,
    ('data', 2): """
        heikenashi heikinashi kagi linebreak pointfigure renko security tickerid
    """,
    ('data', 3): """
        heikinashi kagi linebreak pointfigure renko security tickerid
    """,
    ('data', 4): """
        dividends earnings financial heikinashi kagi linebreak pointfigure quandl renko security
        splits tickerid
    """,
    ('data', 5): """
        request.currency_rate request.dividends request.earnings request.economic
        request.financial request.quandl request.security request.security_lower_tf request.seed
        request.splits ticker.heikinashi ticker.inherit ticker.kagi ticker.linebreak
        ticker.modify ticker.new ticker.pointfigure ticker.renko
    """,
    ('data', 6): """
        request.currency_rate request.dividends request.earnings request.economic
        request.financial request.footprint request.quandl request.security
        request.security_lower_tf request.seed request.splits ticker.heikinashi
        ticker.heikinashi:1 ticker.inherit ticker.inherit:1 ticker.kagi ticker.kagi:1
        ticker.kagi:2 ticker.kagi:3 ticker.linebreak ticker.linebreak:1 ticker.modify
        ticker.modify:1 ticker.new ticker.new:1 ticker.pointfigure ticker.pointfigure:1
        ticker.renko ticker.renko:1
    """,
    ('num', 1): """
        alma atr barssince cci change cog correlation cross crossover crossunder cum dev ema
        falling fixnan highest highestbars iff linreg lowest lowestbars macd max min mom na nz
        offset percentile_linear_interpolation percentile_nearest_rank percentrank pivothigh
        pivotlow rising rma roc round rsi sar sma stdev stoch sum swma tr tsi valuewhen variance
        vwap vwma wma
    """,
    ('num', 2): """
        alma atr barssince cci change cog correlation cross crossover crossunder cum dev ema
        falling fixnan highest highestbars iff linreg lowest lowestbars macd max mfi min mom na
        nz offset percentile_linear_interpolation percentile_nearest_rank percentrank pivothigh
        pivotlow rising rma roc round rsi sar sma stdev stoch sum swma tr tsi valuewhen variance
        vwap vwma wma wpr
    """,
    ('num', 3): """
        abs acos alma asin atan atr avg barssince cci ceil change cog correlation cross cum dev
        ema exp falling fixnan floor highest highestbars iff linreg log log10 lowest lowestbars
        macd max min mom na nz percentile_linear_interpolation percentile_nearest_rank
        percentrank pivothigh pivotlow pow rising rma roc round rsi sar sign sma sqrt stdev stoch
        sum swma tr tsi valuewhen variance vwap vwma wma
    """,
    ('num', 4): """
        correlation cum fixnan hma median mode na nz percentile_linear_interpolation pivothigh
        pivotlow pow random rsi valuewhen vwap vwma
    """,
    ('num', 5): """
        bool bool:3 math.random na:1 ta.correlation ta.cum ta.dev ta.hma ta.median:1
        ta.percentile_linear_interpolation ta.pivothigh ta.pivothigh:1 ta.pivotlow ta.pivotlow:1
        ta.rsi ta.vwap ta.vwap:2 ta.vwma
    """,
    ('num', 6): """
        bool math.random ta.correlation ta.cum ta.dev ta.hma ta.median:1
        ta.percentile_linear_interpolation ta.pivothigh ta.pivothigh:1 ta.pivotlow ta.pivotlow:1
        ta.rci ta.rsi ta.vwap:1 ta.vwma
    """,
    ('str', 2): """
        alertcondition
    """,
    ('str', 3): """
        alertcondition
    """,
    ('str', 4): """
        alert alertcondition str.format tonumber
    """,
    ('str', 5): """
        alert alertcondition str.format str.format:1 str.format_time str.match str.match:1
        str.pos str.pos:1 str.pos:2 str.substring str.substring:1 str.substring:2 str.substring:3
        str.substring:4 str.substring:5 str.tonumber str.tonumber:1 str.tonumber:2 str.tonumber:3
        str.trim str.trim:1 str.trim:2 str.trim:3
    """,
    ('str', 6): """
        alert alertcondition str.format str.format:1 str.format_time str.match str.match:1
    """,
    ('strategy', 1): """
        strategy strategy.cancel strategy.cancel_all strategy.close strategy.close_all
        strategy.entry strategy.exit strategy.order strategy.risk.allow_entry_in
        strategy.risk.max_cons_loss_days strategy.risk.max_drawdown
        strategy.risk.max_intraday_filled_orders strategy.risk.max_intraday_loss
        strategy.risk.max_position_size
    """,
    ('strategy', 2): """
        strategy strategy.cancel strategy.cancel_all strategy.close strategy.close_all
        strategy.entry strategy.exit strategy.order strategy.risk.allow_entry_in
        strategy.risk.max_cons_loss_days strategy.risk.max_drawdown
        strategy.risk.max_intraday_filled_orders strategy.risk.max_intraday_loss
        strategy.risk.max_position_size
    """,
    ('strategy', 3): """
        strategy strategy.entry strategy.exit strategy.order
    """,
    ('strategy', 4): """
        strategy strategy.close strategy.close_all strategy.entry strategy.exit strategy.order
    """,
    ('strategy', 5): """
        strategy strategy.close strategy.close_all strategy.close_all:1
        strategy.default_entry_qty strategy.entry strategy.exit strategy.order
    """,
    ('strategy', 6): """
        strategy strategy.close strategy.close_all strategy.default_entry_qty strategy.entry
        strategy.exit strategy.order
    """,
    ('time', 1): """
        dayofmonth dayofweek hour minute month second time weekofyear year
    """,
    ('time', 2): """
        dayofmonth dayofweek hour minute month second time timestamp weekofyear year
    """,
    ('time', 3): """
        dayofmonth dayofweek hour minute month second time timestamp weekofyear year
    """,
    ('time', 4): """
        time time_close timestamp weekofyear
    """,
    ('time', 5): """
        time time:1 time:2 time_close time_close:1 time_close:2 timeframe.from_seconds
        timeframe.from_seconds:1 timestamp timestamp:3 timestamp:4 weekofyear weekofyear:1
    """,
    ('time', 6): """
        time time:1 time_close time_close:1 timeframe.from_seconds timeframe.from_seconds:1
        timestamp timestamp:1 timestamp:4 timestamp:5 weekofyear
    """,
    ('ui', 1): """
        barcolor bgcolor fill hline input plot plotarrow plotbar plotcandle plotchar plotshape
        study
    """,
    ('ui', 2): """
        barcolor bgcolor color fill hline input plot plotarrow plotbar plotcandle plotchar
        plotshape study
    """,
    ('ui', 3): """
        hline input plot plotarrow plotchar plotshape study
    """,
    ('ui', 4): """
        color.from_gradient color.new color.rgb hline input label.new line.get_price
        max_bars_back study table.delete table.new
    """,
    ('ui', 5): """
        color.from_gradient color.new color.new:1 color.new:2 color.new:3 color.rgb color.rgb:1
        color.rgb:2 color.rgb:3 indicator input:5 input.session input.source input.symbol
        input.timeframe label.new label.new:1 library line.get_price linefill.new max_bars_back
        polyline.new table.clear table.delete table.merge_cells table.new
    """,
    ('ui', 6): """
        color.from_gradient indicator input:5 input.session input.source input.symbol
        input.timeframe label.new label.new:1 library line.get_price linefill.new max_bars_back
        polyline.new table.clear table.delete table.merge_cells table.new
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
