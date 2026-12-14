"""Detach a market result before collecting the private heap.

Rows follow their dependencies. Local row numbers only live inside a packet.
Allocation goes through the destination heap, preserving shared descendants.
"""
from itertools import repeat
from types import SimpleNamespace

from packages.contracts import TupleType, ValueType
from packages.contracts.arrays import MAX_CELLS, MAX_LENGTH, MAX_OBJECTS, MAX_STRING_BYTES, is_array
from packages.contracts.maps import parts
from packages.contracts.matrices import is_matrix
from packages.contracts.objects import is_reference
from packages.contracts.request_results import graph, supported
from . import maps, matrices
from .arrays import string_bytes


def freeze(evaluation, node, value):
    typ = node.value_type
    if not graph(typ):
        return value
    heap = evaluation.heap
    rows, ids, active = [], {}, set()
    cells = size = 0

    def visit(base, item):
        nonlocal cells, size
        if item is None or not is_reference(base):
            return item
        key = item.object_id
        if key in ids:
            return ids[key]
        if key in active or len(active) >= 64:
            heap.error('REQUEST_GRAPH','Cyclic or deeply nested requested object.',node)
        active.add(key)
        shape = []
        if is_array(base):
            obj = heap.object(item,node)
            kinds = repeat(item.element,len(obj.items))
        elif is_matrix(base):
            obj = matrices.object(heap,item,node)
            shape = [obj.rows,obj.columns]
            kinds = repeat(item.element,len(obj.items))
        elif pair := parts(base):
            obj = maps.object(heap,item,node)
            kinds = (pair[i%2] for i in range(len(obj.items)))
        else:
            obj = heap.record(item,node)
            kinds = (f.base for f in heap.object_types[base].fields)
        cells += len(obj.items)
        size += sum(map(string_bytes,obj.items))
        heap.capacity(len(rows)+len(active),cells,len(obj.items),size,node)
        heap.charge(1+len(obj.items),evaluation,node)
        children = [visit(kind,x) for kind,x in zip(kinds,obj.items,strict=True)]
        index = ids[key] = len(rows)
        rows.append([base,shape,children])
        active.remove(key)
        return index

    roots = ([visit(t.base,x) for t,x in zip(typ.elements,value,strict=True)]
             if isinstance(typ,TupleType) else [visit(typ.base,value)])
    return {'market_graph':1, 'rows':rows, 'roots':roots}


def require(condition):
    if not condition:
        raise ValueError('Invalid requested value graph.')


def transfer(evaluation, packet, typ, node=None):
    """Validate checkpoint packets without allocation, or copy into the chart."""
    if not graph(typ):
        require(evaluation.matches(packet,typ))
        return packet
    if type(packet) is not dict:
        # Unavailable market, outside the visible range or a gap.
        require(evaluation.matches(packet,typ))
        return packet
    require(packet.keys()=={'market_graph','rows','roots'} and type(packet['market_graph']) is int
            and packet['market_graph']==1)
    rows,roots = packet['rows'],packet['roots']
    types = typ.elements if isinstance(typ,TupleType) else (typ,)
    require(type(rows) is list and len(rows)<=MAX_OBJECTS and type(roots) is list and len(roots)==len(types))
    heap = evaluation.heap
    version = evaluation.program.identity.language_version
    built, used, depths = [], set(), []
    cells = size = 0

    def read(base, item):
        nonlocal depth
        if not is_reference(base):
            require(evaluation.matches(item,ValueType(base,'series')))
            return item
        if item is None:
            return None
        require(type(item) is int and 0 <= item < len(built) and rows[item][0]==base)
        used.add(item)
        depth=max(depth,1+depths[item])
        return built[item]

    for row in rows:
        require(type(row) is list and len(row)==3)
        base,shape,values = row
        require(type(base) is str and supported(base,version) and is_reference(base)
                and type(shape) is list and type(values) is list and len(values)<=MAX_LENGTH)
        length = len(values)
        cells += length
        byte_count = sum(map(string_bytes,values))
        size += byte_count
        require(cells<=MAX_CELLS and size<=MAX_STRING_BYTES)
        pair = parts(base)
        if is_matrix(base):
            require(len(shape)==2 and matrices.shape(*shape) and shape[0]*shape[1]==length)
            element = base.removeprefix('matrix.')
            kinds = repeat(element,length)
        else:
            require(not shape)
            if pair:
                require(length%2==0)
                kinds = (pair[i%2] for i in range(length))
            elif is_array(base):
                element = base.removeprefix('array.')
                kinds = repeat(element,length)
            else:
                require(base in heap.object_types and len(heap.object_types[base].fields)==length)
                kinds = (f.base for f in heap.object_types[base].fields)
        depth = 1
        items = [read(kind,x) for kind,x in zip(kinds,values,strict=True)]
        require(depth<=64)
        depths.append(depth)
        if pair:
            require(len({maps.token(x) for x in items[::2]})==length//2)
        result = None
        if node is not None:
            if shape:
                result=matrices.publish(evaluation,node,None,*shape,byte_count,lambda:items,result_element=element)
            elif pair:
                proxy=SimpleNamespace(key_type=pair[0],element=pair[1],span=node.span)
                result=maps.publish(heap,evaluation,proxy,None,None,length,byte_count,lambda:items)
            else:
                heap.charge(1+length,evaluation,node)
                result=(heap.create(element,items,byte_count,evaluation,node) if is_array(base)
                        else heap.create_record(base,items,evaluation,node))
        built.append(result)
    depth = 0
    values=tuple(read(t.base,x) for t,x in zip(types,roots,strict=True))
    require(len(used)==len(rows))
    return values if isinstance(typ,TupleType) else values[0]


def matches(evaluation, value, typ):
    if type(value) is not dict:
        return evaluation.matches(value,typ)
    try:
        transfer(evaluation,value,typ)
        return True
    except (ValueError,TypeError,AttributeError,KeyError,OverflowError):
        return False
