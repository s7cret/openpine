"""Library export and random launch gaps at 111c2b56."""
from tools import finish_num, finish_ui


def verdict(version, row):
    name = row['name']
    if (version, name) in {(5, 'library'), (6, 'library')}:
        prior = finish_ui.verdict(version, row)
    elif (version, name) in {(4, 'random'), (5, 'math.random'), (6, 'math.random')}:
        prior = finish_num.verdict(version, row)
    else:
        raise ValueError(row['entry_id'])
    if not prior or prior[0] != 'IMPLEMENTATION_GAP':
        raise ValueError(row['entry_id'])
    return None
