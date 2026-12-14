"""Monthly risk-adjusted returns from the immutable marks in the journal."""
from decimal import Decimal, localcontext
from math import isfinite

from packages.contracts.calendar import utc_datetime


def monthly_ratios(marks, initial_capital, annual_percent, first_bar):
    """Use the last observed equity in each UTC month, including partial months."""
    with localcontext() as precision:
        precision.prec = 64
        target = Decimal(str(annual_percent)) / 1200
        count = 0
        mean = squares = downside = Decimal(0)
        base = Decimal(initial_capital)
        month = equity = None

        def settle():
            nonlocal count, mean, squares, downside, base
            if base > 0:
                change = (equity - base) / base
                count += 1
                delta = change - mean
                mean += delta / count
                squares += delta * (change - mean)
                downside += min(Decimal(0), change) ** 2
            base = equity

        for event in marks:
            if event['bar_index'] < first_bar:
                continue
            stamp = utc_datetime(event['time'])
            key = stamp.year, stamp.month
            if month is not None and key != month:
                settle()
            month = key
            value = event['value']
            equity = Decimal(value.get('equity_exact', value['equity']))
        if month is not None:
            settle()

        def ratio(total):
            if total <= 0:
                return None
            result = float((mean - target) / (total / count).sqrt())
            return result if isfinite(result) else None

        return {'months':count, 'sharpe':ratio(squares), 'sortino':ratio(downside),
                'model':'utc_observed_months_population_zero_downside_target',
                'external_equivalence':False}
