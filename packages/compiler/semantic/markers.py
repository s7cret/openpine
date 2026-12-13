"""Install versioned declarative signal signatures."""
from packages.contracts.markers import apis,contracts,constants,admit,WINDOW_SUFFIX
from packages.contracts import visual_ohlc
from packages.contracts.visual_panes import ABI_SUFFIX
from .colors import signature
from .specification import ROOT,SpecError
from .visual_display import register_variant

def install(catalog):
    if 'close' not in catalog.references:return
    v=catalog.language_version
    try:
        admit(ROOT,catalog.snapshot,v)
        visual_ohlc.admit(ROOT,catalog.snapshot,v)
    except ValueError as e:raise SpecError('SPEC_EVIDENCE',str(e)) from e
    registered=contracts(v);catalog.color_constants.update(constants(v));catalog.signal_overlays={};catalog.signal_windows={}
    catalog.marker_handles = {}
    for a in apis(v):
        c=registered[a['id']];catalog.contracts[c.overload_id]=c
        if v <= 2 and a['name']=='bgcolor':
            from packages.contracts.legacy_colors import bind
            a,c = bind(a,c,catalog.language_version)
            catalog.contracts[c.overload_id] = c
        if v <= 2 and a['name'] in ('plotchar','plotshape','plotarrow'):
            from dataclasses import replace
            from packages.contracts.markers import REFERENCE_SUFFIX
            from packages.contracts.model import ValueType
            from packages.contracts.wire import digest
            oid = c.overload_id+REFERENCE_SUFFIX
            handle = replace(c, overload_id=oid, assertion_id=c.assertion_id+REFERENCE_SUFFIX,
                             signature_sha256=digest(dict(a,result='plot_id')),
                             parameter_ids=tuple(f'parameter.{oid}.{p["name"]}' for p in a['parameters']),
                             result_type=ValueType('plot_id'))
            catalog.contracts[oid] = handle
            catalog.marker_handles[a['name']] = (signature(a,handle),handle)
        pair=(signature(a,c),c)
        if register_variant(catalog,c,pair):continue
        if WINDOW_SUFFIX in a['id']:catalog.signal_windows[a['name']]=pair
        elif a['id'].endswith(ABI_SUFFIX):catalog.signal_overlays[a['name']]=pair
        else:catalog.signatures[a['name']]=[pair]
    ohlc_contracts=visual_ohlc.contracts(v)
    for api in visual_ohlc.apis(v):
        contract=ohlc_contracts[api['id']]
        catalog.contracts[contract.overload_id]=contract
        pair=(signature(api,contract),contract)
        if register_variant(catalog,contract,pair):continue
        if WINDOW_SUFFIX in api['id']:catalog.signal_windows[api['name']]=pair
        else:catalog.signatures[api['name']]=[pair]
