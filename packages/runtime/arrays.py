"""Run-local, bounded heap with reference roots and copy-on-write previews.

References contain a closed integer identity, never a Python container.
Arrays may point to flat scalar records; recursive edges are not admitted.
"""

from collections import Counter
from dataclasses import dataclass

from packages.contracts import ArrayIR, Diagnostic, ForInIR, OpenPineError
from packages.contracts.arrays import RANKED_STATISTICS, DISPERSION, MAX_LENGTH, MAX_OBJECTS, MAX_CELLS, MAX_STRING_BYTES
from packages.contracts.drawing_objects import READ_OPERATIONS


@dataclass(frozen=True)
class ArrayRef:
    object_id: int
    element: str
    historical: bool = False

    def remap(self, key):
        return ArrayRef(key, self.element, self.historical)


@dataclass
class ArrayObject:
    element: str
    items: list
    string_bytes: int


@dataclass(frozen=True, slots=True)
class DrawingSnapshot:
    element: str
    items: tuple[int, ...]
    string_bytes = 0


@dataclass(frozen=True)
class ObjectRef:
    object_id: int
    type_id: str


@dataclass
class RecordObject(ArrayObject):
    initial_items: tuple = ()


def is_reference(value):
    if value is None or type(value) in (int,float,bool,str,tuple):return False
    from .maps import MapRef
    from .matrices import MatrixRef
    return type(value) in (ArrayRef,ObjectRef,MapRef,MatrixRef)


def string_bytes(value):
    return len(value.encode('utf-8')) if type(value) is str else 0


class ArrayHeap:
    def __init__(self, version, account=None,object_types=(),*,allow_views=False,allow_maps=False,allow_matrices=False,allow_graphs=False):
        self.allow_graphs=allow_graphs;self.version = version;self.allow_views=allow_views;self.allow_maps=allow_maps;self.allow_matrices=allow_matrices
        self.account=account;self.allocations={};self.borrowed={};self.owner='arrays';self.metadata=None
        self.objects, self.references, self.roots = {}, {}, Counter()
        self.garbage, self.owned = set(), set()
        self.next_id, self.cells, self.bytes = 1, 0, 0
        self.object_types={t.type_id:t for t in object_types}
        self.intrabar_dirty=set()
        self.initial_records=set()
        self.origins={};self.origin_allocations={};self.borrowed_origins={}

    def error(self, code, message, node):
        raise OpenPineError(Diagnostic('RUNTIME_ERROR', code, message, getattr(node, 'span', None),
            'rule.arrays', self.version))

    def charge(self, count, evaluation, node):
        for _ in range(count):evaluation.work.charge(node, evaluation.cancelled)

    def capacity(self, objects, cells, size, byte_count, node):
        if size > MAX_LENGTH or objects > MAX_OBJECTS or cells > MAX_CELLS or byte_count > MAX_STRING_BYTES:
            self.error('ARRAY_STORAGE', 'Array object/element/string storage budget exceeded.', node)

    def sync(self,key,size,byte_count,initial=None,*,element=None,record_type=None):
        if self.account is None:return
        from packages.contracts.memory import charge
        from packages.runtime.history_memory import Allocation
        label=self.owner+' / object '+str(key)
        allocation=self.allocations.get(key)
        if initial is None:initial=getattr(self.objects.get(key),'initial_items',())
        extra_bytes=sum(map(string_bytes,initial))
        from packages.contracts.objects import is_object
        existing=self.objects.get(key)
        if self.allow_graphs and (record_type is not None or type(existing) is RecordObject):
            from packages.contracts.objects import is_reference as reference_type
            layout=self.object_types[record_type or existing.element]
            refs=sum(reference_type(f.base) for f in layout.fields)*(2 if initial else 1)
            cells=size+len(initial)-refs
            total=charge('array_object')+charge('reference',refs)+charge('array_cell',cells)+4*(byte_count+extra_bytes)
            self.account.check(max(0,total-(allocation.bytes[0] if allocation else 0)),label,'object graph')
            if allocation is None:allocation=self.allocations[key]=Allocation(self.account);allocation.label=label
            label=allocation.label
            allocation.resize(1,label,'array_object');allocation.resize(refs,label,'reference');allocation.resize(cells,label,'array_cell')
            allocation.resize(4*(byte_count+extra_bytes),label,'byte')
            return
        cell_kind='reference' if is_object(element) or type(existing) is ArrayObject and is_object(existing.element) else 'array_cell'
        total=charge('array_object')+charge(cell_kind,size)+charge('array_cell',len(initial))+4*(byte_count+extra_bytes)
        self.account.check(max(0,total-(allocation.bytes[0] if allocation else 0)),label,'array')
        if allocation is None:
            allocation=self.allocations[key]=Allocation(self.account);allocation.label=label
        label=allocation.label
        allocation.resize(1,label,'array_object')
        if cell_kind=='reference':allocation.resize(size,label,'reference');allocation.resize(len(initial),label,'array_cell')
        else:allocation.resize(size+len(initial),label,'array_cell')
        allocation.resize(4*(byte_count+extra_bytes),label,'byte')

    def close(self):
        for allocation in self.origin_allocations.values():allocation.close()
        self.origin_allocations.clear();self.borrowed_origins.clear();self.origins.clear()
        for allocation in self.allocations.values():allocation.close()
        self.allocations.clear()
        self.borrowed.clear()
        if self.metadata:self.metadata.close()

    def create(self, element, items, byte_count, evaluation, node):
        self.capacity(len(self.objects) + 1, self.cells + len(items), len(items), self.bytes + byte_count, node)
        if self.next_id >= 2**63:self.error('ARRAY_STORAGE', 'Array identity space exhausted.', node)
        from packages.contracts.objects import is_object
        if is_object(element):
            for value in items:
                if value is not None and (type(value) is not ObjectRef or value.type_id!=element):self.error('ARRAY_REFERENCE','Array element nominal type differs.',node)
                if value is not None:self.record(value,node)
        self.sync(self.next_id,len(items),byte_count,element=element)
        key = self.next_id;self.next_id += 1
        self.objects[key] = ArrayObject(element, items, byte_count)
        if is_object(element):
            for value in items:
                self.retain(value)
        self.references[key] = 0;self.garbage.add(key);self.owned.add(key)
        self.cells += len(items);self.bytes += byte_count
        if self.allow_graphs:
            from .graph_baselines import remember
            remember(self,key,self.objects[key])
        return ArrayRef(key, element)

    def object(self, reference, node):
        if reference is None:self.error('ARRAY_NA', 'Cannot use a missing array reference.', node)
        if type(reference) is DrawingSnapshot:
            if isinstance(node, ForInIR) or isinstance(node, ArrayIR) and node.operation in READ_OPERATIONS:
                return reference
            self.error('DRAWING_ARRAY_READ_ONLY', 'Drawing inventories are read-only.', node)
        if type(reference) is not ArrayRef or reference.object_id not in self.objects:
            self.error('ARRAY_REFERENCE', 'Array reference does not belong to this evaluation.', node)
        result = self.objects[reference.object_id]
        from .array_slice import SliceObject,window
        if type(result) is SliceObject and self.allow_views and result.element==reference.element:return window(self,result,node)
        if type(result) is not ArrayObject or result.element != reference.element:self.error('ARRAY_REFERENCE', 'Array element type differs.', node)
        return result

    def create_record(self,type_id,items,evaluation,node):
        byte_count=sum(map(string_bytes,items))
        self.capacity(len(self.objects)+1,self.cells+len(items),len(items),self.bytes+byte_count,node)
        if type_id not in self.object_types or len(items)!=len(self.object_types[type_id].fields):
            self.error('UDT_TYPE','Object layout differs from its declared type.',node)
        if self.allow_graphs:
            from packages.contracts import ValueType
            for value,field in zip(items,self.object_types[type_id].fields,strict=True):
                if not evaluation.matches(value,ValueType(field.base,'series')):self.error('UDT_REFERENCE','Object field value/backing type differs.',node)
        if self.next_id>=2**63:self.error('UDT_STORAGE','Object identity space exhausted.',node)
        initial=tuple(items)
        self.sync(self.next_id,len(items),byte_count,initial,record_type=type_id);key=self.next_id;self.next_id+=1
        self.objects[key]=RecordObject(type_id,items,byte_count,initial);self.references[key]=0
        self.initial_records.add(key)
        self.garbage.add(key);self.owned.add(key);self.cells+=len(items);self.bytes+=byte_count
        if self.allow_graphs:
            from .reference_graph import children
            for ref in children(self.objects[key]):self.retain(ref)
        return ObjectRef(key,type_id)

    def record(self,reference,node):
        if reference is None:self.error('UDT_NA','Cannot access fields of a missing object.',node)
        obj=self.objects.get(getattr(reference,'object_id',None))
        if type(reference) is not ObjectRef or type(obj) is not RecordObject or obj.element!=reference.type_id:
            self.error('UDT_REFERENCE','Object reference does not belong to this evaluation/type.',node)
        return obj

    def writable(self, reference, evaluation, node):
        result = self.record(reference,node) if type(reference) is ObjectRef else self.object(reference, node)
        baseline=self.allow_graphs and self.origins.get(reference.object_id) is result
        if reference.object_id not in self.owned or baseline:
            self.charge(len(result.items), evaluation, node)
            if baseline:
                from .graph_baselines import protect
                protect(self,reference.object_id)
            self.sync(reference.object_id,len(result.items),result.string_bytes)
            result = (RecordObject(result.element,result.items.copy(),result.string_bytes,result.initial_items)
                if type(result) is RecordObject else ArrayObject(result.element,result.items.copy(),result.string_bytes))
            self.objects[reference.object_id] = result;self.owned.add(reference.object_id)
            self.borrowed.pop(reference.object_id,None)
        return result

    def retain(self, value):
        if is_reference(value):
            if value.object_id not in self.objects:raise ValueError('Dangling array history/root.')
            self.references[value.object_id] += 1;self.garbage.discard(value.object_id)

    def release(self, value):
        if is_reference(value):
            key = value.object_id
            if self.references.get(key, 0) <= 0:raise ValueError('Invalid array reference count.')
            self.references[key] -= 1
            if self.references[key] == 0:self.garbage.add(key)

    def collect(self, persistent, evaluation, node):
        if self.allow_graphs:
            from .reference_graph import collect
            return collect(self,persistent,evaluation,node)
        roots = Counter(v for v in persistent.values() if is_reference(v))
        for value, count in (roots - self.roots).items():
            for _ in range(count):self.retain(value)
        for value, count in (self.roots - roots).items():
            for _ in range(count):self.release(value)
        self.roots = roots
        pending=list(self.garbage);seen=set()
        while pending:
            key=pending.pop()
            if key not in self.garbage or key in seen:continue
            seen.add(key)
            obj = self.objects[key]
            if evaluation.is_preview and key in self.intrabar_dirty:continue
            self.charge(len(obj.items) + 1, evaluation, node)
            self.cells -= len(obj.items);self.bytes -= obj.string_bytes
            allocation=self.allocations.pop(key,None)
            if allocation:allocation.close()
            from .reference_graph import children
            for ref in children(obj):
                self.release(ref)
                if ref is not None and ref.object_id in self.garbage:pending.append(ref.object_id)
            del self.objects[key], self.references[key]
            self.owned.discard(key);self.garbage.remove(key)
            self.borrowed.pop(key,None)
            self.initial_records.discard(key)

    def confirm_records(self):
        if self.allow_graphs:
            from .graph_baselines import discard
            for key in tuple(self.origins):discard(self,key)
        for key in self.initial_records:
            obj=self.objects.get(key)
            if type(obj) is RecordObject and obj.initial_items:
                if self.allow_graphs:
                    for ref in obj.initial_items:self.release(ref)
                obj.initial_items=();self.sync(key,len(obj.items),obj.string_bytes)
        self.initial_records.clear()
        self.intrabar_dirty.clear()

    def fork(self):
        other = ArrayHeap(self.version,self.account,tuple(self.object_types.values()),allow_views=self.allow_views,allow_maps=self.allow_maps,allow_matrices=self.allow_matrices,allow_graphs=self.allow_graphs);other.owner=self.owner+' preview'
        other.borrowed={key:self.allocations.get(key,self.borrowed.get(key)) for key in self.objects}
        if self.account:
            from packages.runtime.history_memory import Allocation
            other.metadata=Allocation(self.account);other.metadata.reserve(len(self.objects),other.owner+' root maps','array_object')
        other.objects = self.objects.copy();other.references = self.references.copy()
        other.origins=self.origins.copy()
        other.borrowed_origins={key:self.origin_allocations.get(key,self.borrowed_origins.get(key)) for key in self.origins}
        other.initial_records=self.initial_records.copy()
        other.roots = self.roots.copy();other.garbage = self.garbage.copy()
        other.next_id, other.cells, other.bytes = self.next_id, self.cells, self.bytes
        return other

    def index(self, value, obj, node):
        if type(value) is not int:self.error('ARRAY_INDEX', 'Array index must be a defined integer.', node)
        if value < 0 and self.version == 6:value += len(obj.items)
        if not 0 <= value < len(obj.items):self.error('ARRAY_INDEX', 'Array index is out of bounds.', node)
        return value

    def evaluate(self, evaluation, node):
        self.owner=evaluation.storage_owner+' / arrays / '+str(evaluation.context_id)
        args = [None] * len(node.arguments)
        for position in node.evaluation_order:args[position] = evaluation.evaluate(node.arguments[position].expression)
        op, element = node.operation, node.element
        if op=='split':
            from .array_text import split
            return split(self,evaluation,node,*args)
        if op=='join':
            from .array_text import join
            return join(self,evaluation,node,*args)
        if op == 'is_na':return args[0] is None
        if op == 'new':
            size, value = args
            if type(size) is not int or size < 0:self.error('ARRAY_SIZE', 'Array size must be a defined nonnegative integer.', node)
            byte_count = size * string_bytes(value)
            self.capacity(len(self.objects) + 1, self.cells + size, size, self.bytes + byte_count, node)
            self.charge(size, evaluation, node)
            return self.create(element, [value] * size, byte_count, evaluation, node)
        if op == 'from':
            return self.create(element, args, sum(map(string_bytes, args)), evaluation, node)
        reference = args[0];obj = self.object(reference, node)
        if type(reference) is ArrayRef and reference.historical and op in (
                'set','push','pop','unshift','shift','clear','insert','remove','reverse','fill','concat','sort'):
            self.error('ARRAY_HISTORY_WRITE', 'Copy a historical array or slice before modifying it.', node)
        if op == 'covariance':
            from .array_statistics import covariance
            other = self.object(args[1], node)
            return covariance(self, evaluation, node, obj.items, other.items, args[2] if len(args)==3 else True)
        if op in ('every','some'):
            self.charge(len(obj.items), evaluation, node)
            return all(obj.items) if op == 'every' else any(obj.items)
        if op == 'abs':
            from .array_statistics import checked_integer
            size = len(obj.items)
            self.capacity(len(self.objects)+1, self.cells+size, size, self.bytes, node)
            self.charge(size, evaluation, node)
            values = [None if x is None else abs(x) for x in obj.items]
            if element == 'int':
                for x in values:
                    if x is not None:checked_integer(x, self, node)
            return self.create(element, values, 0, evaluation, node)
        if op in RANKED_STATISTICS:
            from .array_statistics import ranked
            return ranked(self, evaluation, node, obj, args, require_repetition=self.version>=5)
        if op in DISPERSION:
            from .array_statistics import evaluate
            return evaluate(self,evaluation,node,obj.items,args[1] if len(args)==2 else True)
        from .array_slice import ArrayWindow,create,mutate
        if op=='slice':return create(self,reference,obj,args[1],args[2],evaluation,node)
        if type(obj) is ArrayWindow and op in ('set','push','unshift','pop','shift','clear'):
            return mutate(self,evaluation,node,args,reference,obj)
        from packages.contracts.array_order import OPERATIONS as ORDER
        if op in ORDER or op in ('min','max') and len(args)>1:
            from .array_order import evaluate
            return evaluate(self,evaluation,node,args,reference,obj)
        from packages.contracts.array_operations import OPERATIONS as ADDITIONAL
        if op in ADDITIONAL:
            from .array_operations import evaluate
            return evaluate(self,evaluation,node,args,reference,obj)
        if op == 'size':return len(obj.items)
        if op == 'get':return obj.items[self.index(args[1], obj, node)]
        if op in ('first', 'last'):
            if not obj.items:self.error('ARRAY_EMPTY', 'Cannot read an element from an empty array.', node)
            return obj.items[0 if op == 'first' else -1]
        if op == 'copy':
            self.capacity(len(self.objects) + 1, self.cells + len(obj.items), len(obj.items), self.bytes + obj.string_bytes, node)
            self.charge(len(obj.items), evaluation, node)
            items = list(obj.items) if isinstance(obj, DrawingSnapshot) else obj.items.copy()
            return self.create(element, items, obj.string_bytes, evaluation, node)
        if op in ('sum', 'avg', 'min', 'max'):
            from .array_statistics import aggregate
            return aggregate(self,evaluation,node,obj.items)
        if op == 'set':
            index = self.index(args[1], obj, node)
            delta = string_bytes(args[2]) - string_bytes(obj.items[index])
            self.capacity(len(self.objects), self.cells, len(obj.items), self.bytes + delta, node)
            obj = self.writable(reference, evaluation, node)
            self.sync(reference.object_id,len(obj.items),obj.string_bytes+delta)
            from packages.contracts.objects import is_object
            if is_object(element):self.retain(args[2]);self.release(obj.items[index])
            obj.items[index] = args[2];obj.string_bytes += delta;self.bytes += delta
        elif op in ('push', 'unshift'):
            delta = string_bytes(args[1])
            self.capacity(len(self.objects), self.cells + 1, len(obj.items) + 1, self.bytes + delta, node)
            if op == 'unshift':self.charge(len(obj.items), evaluation, node)
            obj = self.writable(reference, evaluation, node)
            self.sync(reference.object_id,len(obj.items)+1,obj.string_bytes+delta)
            from packages.contracts.objects import is_object
            if is_object(element):self.retain(args[1])
            if op == 'push':obj.items.append(args[1])
            else:obj.items.insert(0, args[1])
            obj.string_bytes += delta;self.bytes += delta;self.cells += 1
        elif op in ('pop', 'shift'):
            if not obj.items:self.error('ARRAY_EMPTY', 'Cannot remove an element from an empty array.', node)
            if op == 'shift':self.charge(len(obj.items), evaluation, node)
            obj = self.writable(reference, evaluation, node)
            value = obj.items.pop() if op == 'pop' else obj.items.pop(0)
            from packages.contracts.objects import is_object
            if is_object(element):self.release(value)
            delta = string_bytes(value);self.cells -= 1;self.bytes -= delta;obj.string_bytes -= delta
            self.sync(reference.object_id,len(obj.items),obj.string_bytes)
            return value
        elif op == 'clear':
            self.charge(len(obj.items), evaluation, node)
            obj = self.writable(reference, evaluation, node)
            self.cells -= len(obj.items);self.bytes -= obj.string_bytes
            from .reference_graph import children
            for ref in children(obj):self.release(ref)
            obj.items.clear();obj.string_bytes = 0
            self.sync(reference.object_id,0,0)
        return None
