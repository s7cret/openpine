"""Pine bar buckets. No expansion of the market-data provider interval grammar."""

from datetime import UTC, datetime
from functools import lru_cache

from packages.contracts.calendar import UTC_DAY_MS, utc_datetime, utc_milliseconds
from packages.contracts.scalar_functions import _SECONDS


@lru_cache(maxsize=256)
def period_unit(period):
    if type(period) is not str or period not in _SECONDS:
        raise ValueError('Expected seconds, minutes, days, weeks or months.')
    unit = period[-1] if period[-1].isalpha() else ''
    return unit, _SECONDS[period] * 1000


def period_bounds(timestamp, period):
    """UTC 24x7 clock. Multiweek buckets start on Monday. Month lengths vary."""
    unit, width = period_unit(period)
    if unit == 'M':
        date = utc_datetime(timestamp)
        count = int(period[:-1] or '1')
        index = (date.year - 1970) * 12 + date.month - 1
        start = index - index % count

        def month(value):
            year, offset = divmod(value, 12)
            if year + 1970 == 10000 and offset == 0:
                return 253402300800000
            return utc_milliseconds(datetime(year + 1970, offset + 1, 1, tzinfo=UTC))

        return month(start), month(start + count)
    origin = -3 * UTC_DAY_MS if unit == 'W' else 0
    start = timestamp - (timestamp - origin) % width
    return start, start + width
