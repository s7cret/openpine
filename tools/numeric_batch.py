"""Pinned functions reviewed together, excluding previously closed overloads."""

_MATH = frozenset("""
    abs acos asin atan avg ceil cos exp floor log log10 max min pow random round
    round_to_mintick sign sin sqrt sum tan todegrees toradians
""".split())
_TA = frozenset("""
    alma atr barssince bb bbw cci change cmo cog correlation cross crossover crossunder
    cum dev dmi ema falling highest highestbars hma kc kcw linreg lowest lowestbars
    macd median mfi mode mom percentile_linear_interpolation percentile_nearest_rank
    percentrank pivothigh pivotlow range rising rma roc rsi sar sma stdev stoch
    supertrend swma tr tsi valuewhen variance vwap vwma wma wpr
""".split())
_MODERN_MATH = frozenset('avg max min random round_to_mintick sum'.split())
_MODERN_TA = frozenset("""
    alma bb bbw cci change cmo cog correlation cross crossover crossunder cum dev dmi
    falling highestbars hma kc kcw linreg lowestbars median mfi mom
    percentile_linear_interpolation pivot_point_levels pivothigh pivotlow rci rising
    roc rsi sar stoch supertrend tsi vwap vwma wpr
""".split())
_MODERN_ARRAY = frozenset("""
    avg binary_search binary_search_leftmost binary_search_rightmost covariance every
    from includes indexof join lastindexof max median min mode new<type> new_linefill
    percentile_linear_interpolation percentrank slice some sort sort_indices standardize
    stdev variance
""".split())


def family(version, row):
    """Select by pinned name AND overload. Methods and variables have distinct evidence."""
    if row['category'] != 'functions':
        return None
    name = row['name']
    if version < 5:
        if name in _MATH:
            return 'math'
        if name in _TA:
            return 'ta'
        return 'array' if version == 4 and name.startswith('array.') else None
    prefix, _, member = name.partition('.')
    suffix = row['entry_id'].partition(':overload:')[2]
    if prefix == 'math' and member in _MODERN_MATH:
        return 'math'
    if prefix == 'ta' and member in _MODERN_TA:
        if member == 'change' and suffix not in ('1', '4'):
            return None
        if member == 'median' and suffix != '1':
            return None
        return 'ta'
    if prefix == 'array' and member in _MODERN_ARRAY:
        if member == 'from' and suffix not in ('0', '2'):
            return None
        if member in ('avg', 'median', 'percentrank', 'stdev', 'variance') and suffix != '1':
            return None
        if version == 5 and member in ('max', 'min') and suffix not in ('2', '3'):
            return None
        if version == 6 and member in ('sort', 'sort_indices') and suffix != '1':
            return None
        return 'array'
    return None
