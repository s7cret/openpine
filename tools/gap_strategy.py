"""Evaluate strategy changes against the previous overload reviews."""
from tools import finish_trading


def verdict(version, row):
    prior = finish_trading.verdict(version, row)
    if not prior or prior[0] != 'IMPLEMENTATION_GAP':
        raise ValueError(row['entry_id'])
    if row['name'] == 'strategy':
        if version == 4:
            return None
        return ('IMPLEMENTATION_GAP', 'остаются нестандартные risk_free_rate и положительный calc_bars_count стратегии'
                + (', а также calc_on_every_history_tick' if version==6 else ''))
    if row['name'] not in ('strategy.close','strategy.close_all','strategy.exit'):
        raise ValueError(row['entry_id'])
    return None
