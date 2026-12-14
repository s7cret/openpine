"""Reassess the eight market result and three indicator clock gaps at 111c2b56."""
from tools import finish_trading, finish_ui


def verdict(version, row):
    name = row['name']
    if name == ('security' if version <= 4 else 'request.security') or (
            version in (5, 6) and name == 'request.security_lower_tf'):
        prior = finish_trading.verdict(version, row)
    elif (version, name) in {(4,'study'), (5,'indicator'), (6,'indicator')}:
        prior = finish_ui.verdict(version, row)
    else:
        raise ValueError(row['entry_id'])
    if not prior or prior[0] != 'IMPLEMENTATION_GAP':
        raise ValueError(row['entry_id'])
    return None
