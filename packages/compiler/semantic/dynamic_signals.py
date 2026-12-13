"""Choose changing signals after the one shared argument-binding pass."""
from copy import deepcopy
from dataclasses import asdict,replace
from packages.contracts.dynamic_signals import BASE_OPERATIONS,INTEGER_SOURCE_SUFFIX,contract,admit_profile
from packages.contracts.wire import digest
from .specification import ROOT,read_json,SpecError

def install(catalog):
 catalog.dynamic_signals={}
 catalog.integer_signals={}
 if 'close' not in catalog.references:return
 v=catalog.language_version
 try:admit_profile(ROOT,catalog.snapshot,v)
 except ValueError as e:raise SpecError('SPEC_EVIDENCE',str(e)) from e
 expected={r['contract']['overload_id']:r for r in read_json(ROOT/'spec/dynamic-signals-legacy-abi.json')['versions'][str(v)]};actual=set()
 for name,candidates in catalog.signatures.items():
  for sig,base in candidates:
   if not base or base.operation not in BASE_OPERATIONS:continue
   actual.add(base.overload_id);row=expected.get(base.overload_id);item=catalog.signals.get(base.overload_id)
   if not row or not item or digest(asdict(base))!=digest(row['contract']) or sig!=row['signature'] or digest(asdict(item[1]))!=digest(row['intrinsic']):raise SpecError('SPEC_EVIDENCE','Fixed signal ABI differs.')
   new=contract(base,v);signature=deepcopy(sig)
   for p,pid in zip(signature['parameters'],new.parameter_ids,strict=True):p['parameter_id']=pid
   catalog.dynamic_signals[base.overload_id]=(signature,new)
   api,intrinsic=item;intrinsic=contract(intrinsic,v);catalog.contracts[intrinsic.overload_id]=intrinsic
   catalog.signals[new.overload_id]=({**api,'operation':intrinsic.operation},intrinsic)
 if actual!=expected.keys():raise SpecError('SPEC_EVIDENCE','Signal ABI inventory differs.')

 if v in (3,4):
  from packages.contracts.dynamic_signals import RATIO_SUFFIX
  for oid,(api,base) in tuple(catalog.signals.items()):
   if base.operation not in ('signals.vwma','swindow.vwma'):
    continue
   # Only new calls lower to the ratio ABI. Old intrinsic IDs remain admitted.
   lowered = replace(base, overload_id=base.overload_id+RATIO_SUFFIX,
                     assertion_id=base.assertion_id+RATIO_SUFFIX,
                     signature_sha256=digest({'base':asdict(base),'formula':'sma(x*volume,n)/sma(volume,n)'}),
                     parameter_ids=tuple(pid.replace(base.overload_id,base.overload_id+RATIO_SUFFIX)
                                         for pid in base.parameter_ids))
   catalog.signals[oid] = (api,lowered)
   catalog.contracts[lowered.overload_id] = lowered

 if v<5:
  for signature,base in catalog.signatures['cum']:
   _integer_source(catalog,signature,base)

 # The frozen fixed/dynamic contracts still admit floats and implicit high/low.
 # Keep separate explicit int source identities for the typed modern rows.
 if v>=5:
  for candidates in catalog.signatures.values():
   for signature,base in candidates:
    if base and base.operation == 'series.rsi':
     _integer_source(catalog, signature, base, technical=True)
    if base and base.operation == 'signals.cum':
     _integer_source(catalog, signature, base)
    if base and base.overload_id in catalog.dynamic_signals and base.operation!='signals.vwma' and len(signature['parameters'])==2:
     _integer_source(catalog,signature,base)
     _integer_source(catalog,*catalog.dynamic_signals[base.overload_id])


def _integer_source(catalog, signature, public, *, technical=False):
    registry = catalog.technical if technical else catalog.signals
    api, intrinsic = registry[public.overload_id]

    def specialized(base):
        suffix = INTEGER_SOURCE_SUFFIX
        return replace(base, overload_id=base.overload_id + suffix, assertion_id=base.assertion_id + suffix,
                       signature_sha256=digest({'base': asdict(base), 'source': 'int'}),
                       parameter_types=(('int',), *base.parameter_types[1:]),
                       parameter_ids=tuple(p + suffix for p in base.parameter_ids))

    integer = specialized(public)
    lowered = specialized(intrinsic)
    typed = deepcopy(signature)
    for parameter, pid in zip(typed['parameters'], integer.parameter_ids, strict=True):
        parameter['parameter_id'] = pid
    catalog.integer_signals[public.overload_id] = (typed, integer)
    registry[integer.overload_id] = (api, lowered)
    catalog.contracts[lowered.overload_id] = lowered


def select(catalog,call,expressions,signature,base):
 candidate=catalog.dynamic_signals.get(base.overload_id)
 if not candidate and base.overload_id not in catalog.integer_signals:return signature,base
 position=len(signature['parameters'])-1;name=signature['parameters'][position]['name']
 for i,(a,e) in enumerate(zip(call.arguments,expressions,strict=True)):
  if candidate and (a.name==name or a.name is None and i==position) and e.value_type.qualifier=='series':
   signature,base=candidate
   break
 integer=catalog.integer_signals.get(base.overload_id)
 if integer and any((a.name=='source' or a.name is None and i==0) and e.value_type.base=='int'
                    for i,(a,e) in enumerate(zip(call.arguments,expressions,strict=True))):
  return integer
 return signature,base
