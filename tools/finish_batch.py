"""Exact remainder of the 844e6572 historical matrix."""

_GROUPS = {
    ('coll', 5): """
        matrix.eigenvalues:0 matrix.eigenvalues:1 matrix.eigenvectors:0 matrix.eigenvectors:1
        matrix.inv:1 matrix.is_stochastic:0 matrix.new<type>:0 matrix.pinv:1 matrix.rank:0
    """,
    ('coll', 6): """
        matrix.eigenvalues:0 matrix.eigenvalues:1 matrix.eigenvectors:0 matrix.eigenvectors:1
        matrix.inv:1 matrix.is_stochastic:0 matrix.new<type>:0 matrix.pinv:1 matrix.rank:0
    """,
    ('data', 1): """
        kagi linebreak pointfigure renko security
    """,
    ('data', 2): """
        kagi linebreak pointfigure renko security tickerid
    """,
    ('data', 3): """
        kagi:0 linebreak:0 pointfigure:0 renko:0 security:0
    """,
    ('data', 4): """
        dividends:0 earnings:0 financial:0 kagi:0 linebreak:0 pointfigure:0 quandl:0 renko:0 security:0
        splits:0
    """,
    ('data', 5): """
        request.economic:0 request.financial:0 request.quandl:0 request.security:0
        request.security_lower_tf:0 request.seed:0 ticker.kagi:0 ticker.linebreak:0
        ticker.pointfigure:0 ticker.renko:0
    """,
    ('data', 6): """
        request.economic:0 request.financial:0 request.footprint:0 request.quandl:0 request.security:0
        request.security_lower_tf:0 request.seed:0 ticker.kagi:0 ticker.kagi:1 ticker.kagi:2
        ticker.kagi:3 ticker.linebreak:0 ticker.linebreak:1 ticker.pointfigure:0 ticker.pointfigure:1
        ticker.renko:0 ticker.renko:1
    """,
    ('num', 1): """
        crossover crossunder cum max min na percentile_linear_interpolation pivothigh pivotlow round
        vwma
    """,
    ('num', 2): """
        crossover crossunder cum max mfi min na percentile_linear_interpolation pivothigh pivotlow
        round vwma wpr
    """,
    ('num', 3): """
        cum:0 max:0 min:0 na:0 percentile_linear_interpolation:0 pivothigh:0 pivotlow:0 pow:0 round:0
        vwma:0
    """,
    ('num', 4): """
        cum:0 median:0 na:0 percentile_linear_interpolation:0 pivothigh:0 pivotlow:0 pow:0 random:0
        vwma:0
    """,
    ('num', 5): """
        bool:0 bool:3 math.random:0 na:1 ta.cum:0 ta.median:1 ta.percentile_linear_interpolation:0
        ta.pivothigh:0 ta.pivothigh:1 ta.pivotlow:0 ta.pivotlow:1 ta.vwap:2
    """,
    ('num', 6): """
        bool:0 math.random:0 ta.cum:0 ta.median:1 ta.percentile_linear_interpolation:0 ta.pivothigh:0
        ta.pivothigh:1 ta.pivotlow:0 ta.pivotlow:1 ta.vwap:1
    """,
    ('str', 2): """
        alertcondition
    """,
    ('str', 3): """
        alertcondition:0
    """,
    ('str', 4): """
        alert:0 alertcondition:0
    """,
    ('str', 5): """
        alert:0 alertcondition:0 str.format_time:0 str.match:0 str.match:1
    """,
    ('str', 6): """
        alert:0 alertcondition:0 str.format_time:0 str.match:0 str.match:1
    """,
    ('strategy', 1): """
        strategy strategy.cancel strategy.cancel_all strategy.close strategy.close_all strategy.entry
        strategy.exit strategy.order strategy.risk.allow_entry_in strategy.risk.max_cons_loss_days
        strategy.risk.max_drawdown strategy.risk.max_intraday_filled_orders
        strategy.risk.max_intraday_loss strategy.risk.max_position_size
    """,
    ('strategy', 2): """
        strategy strategy.cancel strategy.cancel_all strategy.close strategy.close_all strategy.entry
        strategy.exit strategy.order strategy.risk.allow_entry_in strategy.risk.max_cons_loss_days
        strategy.risk.max_drawdown strategy.risk.max_intraday_filled_orders
        strategy.risk.max_intraday_loss strategy.risk.max_position_size
    """,
    ('strategy', 3): """
        strategy:0 strategy.entry:0 strategy.exit:0 strategy.order:0
    """,
    ('strategy', 4): """
        strategy:0 strategy.close:0 strategy.close_all:0 strategy.entry:0 strategy.exit:0
        strategy.order:0
    """,
    ('strategy', 5): """
        strategy:0 strategy.close:0 strategy.close_all:0 strategy.close_all:1 strategy.entry:0
        strategy.exit:0 strategy.order:0
    """,
    ('strategy', 6): """
        strategy:0 strategy.close:0 strategy.close_all:0 strategy.entry:0 strategy.exit:0
        strategy.order:0
    """,
    ('time', 1): """
        weekofyear
    """,
    ('time', 2): """
        timestamp weekofyear
    """,
    ('time', 3): """
        timestamp:0 weekofyear:0
    """,
    ('time', 4): """
        timestamp:0 weekofyear:0
    """,
    ('time', 5): """
        timestamp:0 timestamp:3 timestamp:4 weekofyear:0 weekofyear:1
    """,
    ('time', 6): """
        time:0 time:1 time_close:0 time_close:1 timestamp:0 timestamp:1 timestamp:4 timestamp:5
        weekofyear:0
    """,
    ('ui', 1): """
        bgcolor fill input plot plotbar plotcandle
    """,
    ('ui', 2): """
        bgcolor color fill input plot plotbar plotcandle
    """,
    ('ui', 3): """
        input:0
    """,
    ('ui', 4): """
        input:0 study:0
    """,
    ('ui', 5): """
        indicator:0 input:5 input.source:0 input.symbol:0 library:0 linefill.new:0 table.clear:0
        table.merge_cells:0
    """,
    ('ui', 6): """
        indicator:0 input:5 input.source:0 input.symbol:0 library:0 linefill.new:0 table.clear:0
        table.merge_cells:0
    """,
}
_SCOPE = {(v, token): group for (group, v), tokens in _GROUPS.items() for token in tokens.split()}


def family(version, row):
    if row['category'] != 'functions':
        return None
    suffix = row['entry_id'].partition(':overload:')[2]
    return _SCOPE.get((version, row['name'] + (':' + suffix if suffix else '')))
