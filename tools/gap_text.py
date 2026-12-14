"""Bounded expression and empty matrix contracts inherited from 111c2b56."""
from tools import finish_coll


def verdict(version, row):
    suffix = row['entry_id'].partition(':overload:')[2]
    if version not in (5,6) or (row['name'],suffix) not in (
            ('str.match','0'),('str.match','1'),('matrix.new<type>','0')):
        raise ValueError(row['entry_id'])
    prior = finish_coll.verdict(version,row)
    if not prior or prior[0] != 'IMPLEMENTATION_GAP':
        raise ValueError(row['entry_id'])
    return None
