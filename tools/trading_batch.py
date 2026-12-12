"""Inventory from 27c16b46. Suffixes denote overloads within the pinned release."""

_GROUPS = (
    ("array", (4,), """
        array.avg array.median array.stdev array.variance
    """),
    ("array", (4, 5), """
        array.sort
    """),
    ("array", (4, 5, 6), """
        array.covariance array.includes array.indexof array.join array.lastindexof array.slice
        array.standardize
    """),
    ("array", (5,), """
        array.max:2 array.max:3 array.min:2 array.min:3 array.sort_indices
    """),
    ("array", (5, 6), """
        array.avg:1 array.binary_search array.binary_search_leftmost array.binary_search_rightmost
        array.from array.from:2 array.median:1 array.mode array.mode:1 array.new<type>
        array.new_linefill array.percentile_linear_interpolation
        array.percentile_linear_interpolation:1 array.percentrank:1 array.standardize:1 array.stdev:1
        array.variance:1
    """),
    ("array", (6,), """
        array.binary_search:1 array.binary_search_leftmost:1 array.binary_search_rightmost:1 array.max
        array.max:1 array.min array.min:1 array.sort:1 array.sort_indices:1
    """),
    ("data", (1, 2, 3, 4), """
        security
    """),
    ("data", (4,), """
        dividends earnings financial quandl splits
    """),
    ("data", (5, 6), """
        request.currency_rate request.dividends request.earnings request.economic request.financial
        request.quandl request.security request.security_lower_tf request.seed request.splits
    """),
    ("data", (6,), """
        footprint.buy_volume footprint.delta footprint.get_row_by_price footprint.poc footprint.rows
        footprint.sell_volume footprint.total_volume footprint.vah footprint.val request.footprint
        volume_row.buy_volume volume_row.delta volume_row.down_price volume_row.has_buy_imbalance
        volume_row.has_sell_imbalance volume_row.sell_volume volume_row.total_volume
        volume_row.up_price
    """),
    ("inputs", (1, 2, 3, 4), """
        study
    """),
    ("inputs", (1, 2, 3, 4, 5, 6), """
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
    ("map", (5, 6), """
        map.clear map.contains map.copy map.get map.keys map.new<type,type> map.put map.put_all
        map.remove map.size map.values
    """),
    ("matrix", (5,), """
        matrix.add_col:1 matrix.add_row:1
    """),
    ("matrix", (5, 6), """
        matrix.add_col matrix.add_row matrix.avg matrix.avg:1 matrix.det matrix.det:1 matrix.diff
        matrix.diff:1 matrix.eigenvalues matrix.eigenvalues:1 matrix.eigenvectors
        matrix.eigenvectors:1 matrix.inv matrix.inv:1 matrix.is_stochastic matrix.kron matrix.median:1
        matrix.mult matrix.mult:1 matrix.mult:3 matrix.new<type> matrix.pinv matrix.pinv:1 matrix.pow
        matrix.pow:1 matrix.rank matrix.remove_col matrix.remove_row matrix.sort matrix.sum
        matrix.sum:1
    """),
    ("matrix", (6,), """
        matrix.sort:1
    """),
    ("strategy", (1, 2, 3, 4, 5, 6), """
        strategy strategy.cancel strategy.cancel_all strategy.close strategy.close_all strategy.entry
        strategy.exit strategy.order strategy.risk.allow_entry_in strategy.risk.max_cons_loss_days
        strategy.risk.max_drawdown strategy.risk.max_intraday_filled_orders
        strategy.risk.max_intraday_loss strategy.risk.max_position_size
    """),
    ("strategy", (5,), """
        strategy.close_all:1
    """),
    ("strategy", (5, 6), """
        strategy.closedtrades.commission strategy.closedtrades.entry_bar_index
        strategy.closedtrades.entry_comment strategy.closedtrades.entry_id
        strategy.closedtrades.entry_price strategy.closedtrades.entry_time
        strategy.closedtrades.exit_bar_index strategy.closedtrades.exit_comment
        strategy.closedtrades.exit_id strategy.closedtrades.exit_price strategy.closedtrades.exit_time
        strategy.closedtrades.max_drawdown strategy.closedtrades.max_drawdown_percent
        strategy.closedtrades.max_runup strategy.closedtrades.max_runup_percent
        strategy.closedtrades.profit strategy.closedtrades.profit_percent strategy.closedtrades.size
        strategy.convert_to_account strategy.convert_to_symbol strategy.default_entry_qty
        strategy.opentrades.commission strategy.opentrades.entry_bar_index
        strategy.opentrades.entry_comment strategy.opentrades.entry_id strategy.opentrades.entry_price
        strategy.opentrades.entry_time strategy.opentrades.max_drawdown
        strategy.opentrades.max_drawdown_percent strategy.opentrades.max_runup
        strategy.opentrades.max_runup_percent strategy.opentrades.profit
        strategy.opentrades.profit_percent strategy.opentrades.size
    """),
    ("visual", (1, 2, 3, 4, 5, 6), """
        barcolor bgcolor fill hline plot plotarrow plotbar plotcandle plotchar plotshape
    """),
    ("visual", (2,), """
        color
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
