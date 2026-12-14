"""Typed boundaries for detached results from a private market evaluation."""
from .objects import is_reference
from .model import TupleType

REFERENCE = 'requested-reference'


def supported(base, version):
    if base in ('int','float','bool'):
        return True
    if base == 'color':
        return version >= 3
    if base == 'string':
        return version >= 4
    if not is_reference(base):
        return False
    if version == 4:
        return base in ('array.int','array.float','array.string','array.bool','array.color')
    return version >= 5 and base.startswith(('udt:', 'array.', 'matrix.', 'map<'))


def graph(typ):
    return any(is_reference(t.base) for t in typ.elements) if isinstance(typ,TupleType) else is_reference(typ.base)

def packet_cost(value):
    # Charge one cell per slot plus one per 16 bytes of UTF-8 text.
    # The packet has already been checked or produced by the private runtime.
    if type(value) is not dict or value.get('market_graph')!=1:
        return 0
    return sum(1 + len(items) + sum((len(x.encode('utf8'))+15)//16
                                    for x in items if type(x) is str)
               for _,_,items in value['rows'])
