"""Closed header matching; selection never inspects or evaluates a function body."""
from dataclasses import dataclass
from .wire import read_json,digest


def base(annotation):
    return 'array.'+annotation[6:-1] if annotation and annotation.startswith('array<') else annotation


@dataclass(frozen=True)
class Header:
    function_id: str
    names: tuple[str,...]
    types: tuple[str|None,...]
    qualifiers: tuple[str|None,...]
    required: tuple[bool,...]


def signature(header, version):
    from .objects import is_reference
    positions=tuple(range(len(header.names))) if version==5 else tuple(i for i,r in enumerate(header.required) if r)
    return tuple((header.types[i], 'series' if is_reference(header.types[i]) else header.qualifiers[i] or 'series') for i in positions)


def validate_headers(headers, version):
    from .objects import is_reference
    if version<5:raise ValueError('FUNCTION_OVERLOAD_VERSION')
    for index,left in enumerate(headers):
        if (any(len(x)!=len(left.names) for x in (left.required,left.types,left.qualifiers)) or any(type(r) is not bool for r in left.required)
                or any(q not in (None,'simple','series') for q in left.qualifiers)):
            raise ValueError('FUNCTION_OVERLOAD_TYPE')
        if any(is_reference(t) and q=='simple' for t,q in zip(left.types,left.qualifiers)):
            raise ValueError('FUNCTION_OVERLOAD_TYPE')
        for right in headers[:index]:
            a,b=signature(left,version),signature(right,version)
            if len(a)!=len(b):continue
            if any(t is None for t,q in (*a,*b)):
                raise ValueError('FUNCTION_OVERLOAD_TYPE')
            if a==b:raise ValueError('FUNCTION_OVERLOAD_DUPLICATE')


def bind_positions(header, names):
    supplied={};named=False;positions={name:i for i,name in enumerate(header.names)}
    for index,name in enumerate(names):
        if name is not None:
            named=True
            if name not in positions:return None,'UNKNOWN_ARGUMENT'
            position=positions[name]
        else:
            if named:return None,'POSITIONAL_AFTER_NAMED'
            position=index
        if position>=len(header.names):return None,'TOO_MANY_ARGUMENTS'
        if position in supplied:return None,'DUPLICATE_ARGUMENT'
        supplied[position]=index
    if any(required and i not in supplied for i,required in enumerate(header.required)):
        return None,'MISSING_ARGUMENT'
    return supplied,None


def choose(headers, names, types, version=6):
    from .objects import is_reference
    from .enums import is_enum
    from .drawings import MUTABLE_ARRAY_PREFIX
    from .matrices import element as matrix_element, matches_argument as matrix_argument_matches
    candidates=[];errors=[]
    for h in headers:
        supplied,error=bind_positions(h,names)
        if error:errors.append(error);continue
        cost=0
        for position,index in supplied.items():
            actual=types[index];expected=h.types[position];q=h.qualifiers[position]
            if actual is None:cost=None;break
            if actual.base in ('void','tuple') or actual.base=='na' and expected is None and not h.function_id.startswith('builtin.array.binary_search'):break
            if expected is None or expected==actual.base:pass
            elif (h.function_id in ('builtin.matrix.add_row', 'builtin.matrix.add_col')
                  and expected.startswith(MUTABLE_ARRAY_PREFIX)
                  and matrix_argument_matches('array', matrix_element(h.types[0]), actual.base)):pass
            elif expected=='float' and actual.base=='int':cost+=1
            elif actual.base=='na' and (expected in ('int','float','color') or is_reference(expected) or expected=='bool' and version<6
                or h.function_id.startswith('builtin.array.') and (expected=='string' or is_enum(expected))):pass
            else:break
            if q=='simple' and actual.qualifier=='series':break
        else:
            candidates.append((cost,h,supplied));continue
        # Unknown abstract types are used only by the conservative static graph.
        if cost is None:continue
    if not candidates:
        if errors and len(errors)==len(headers) and len(set(errors))==1:raise ValueError(errors[0])
        raise ValueError('FUNCTION_OVERLOAD_NO_MATCH')
    best=min(row[0] for row in candidates);matches=[row for row in candidates if row[0]==best]
    if len(matches)!=1:raise ValueError('FUNCTION_OVERLOAD_AMBIGUOUS')
    return matches[0][1],matches[0][2]


def policy(version):
    return {'language_version':version,'available':version>=5,
        'definition_signature':'all_parameters' if version==5 else 'required_parameters',
        'same_signature_arity':'explicit_types_required','optional_parameters_distinguish':version==5,
        'selection':'shape_then_exact_types_then_int_to_float_ambiguous_ties',
        'qualifiers':'existing_simple_series_admission_no_qualifier_tie_break',
        'same_name_calls':'earlier_overloads_or_self_for_recursion_diagnostic',
        'state':'written_call_chain_selected_definition','max_definitions':64,'max_group':16,
        'unused_bodies':'structural_checks_and_definite_edges_type_dependent_edges_at_specialization',
        'external_execution_verified':False}


def admit(root,snapshot,version):
    value=read_json(root/'spec/function-overloads-profile.json')
    if (value.get('schema_version')!='openpine.function-overloads-spec.1'
            or value['source_lock_sha256']!=digest(snapshot.lock)
            or value['versions'][str(version)]!={'policy':policy(version),'reference_sha256':digest(snapshot.references[version])}):
        raise ValueError('Function overload profile differs from pinned evidence.')


def uses_overloads(program):
    from .model import OverloadedFunctionContract
    return any(isinstance(f,OverloadedFunctionContract) for f in program.functions)


def execution_schema(program):
    from .lines import IR_SCHEMA as LINE_IR
    from .boxes import IR_SCHEMA as BOX_IR
    from .tables import IR_SCHEMA as TABLE_IR
    from .linefills import IR_SCHEMA as LINEFILL_IR
    from .drawing_xloc import IR_SCHEMA as XLOC_IR
    from .chart_points import IR_SCHEMA as POINT_IR
    from .polylines import IR_SCHEMA as POLYLINE_IR
    if program.schema_version in (LINE_IR, BOX_IR, TABLE_IR, LINEFILL_IR, XLOC_IR, POINT_IR, POLYLINE_IR):
        from .prepared_requests import base_schema
        return base_schema(program)
    from .markers import uses_visual_signals
    if uses_visual_signals(program):
        from .prepared_requests import base_schema
        return base_schema(program)
    from .bands import uses_bands
    if uses_bands(program):
        from .prepared_requests import base_schema
        return base_schema(program)
    from .colors import uses_colors
    if uses_colors(program):
        from .prepared_requests import base_schema
        return base_schema(program)
    from .product_results import uses_product_results
    if uses_product_results(program):
        from .prepared_requests import base_schema
        return base_schema(program)
    from .object_graphs import uses_object_graphs
    if uses_object_graphs(program):
        from .prepared_requests import base_schema
        return base_schema(program)
    from .matrices import uses_matrices
    if uses_matrices(program):
        from .prepared_requests import base_schema
        return base_schema(program)
    from .maps import uses_maps
    if uses_maps(program):
        from .prepared_requests import base_schema
        return base_schema(program)
    if program.schema_version not in ('openpine.typed-ir.12','openpine.typed-ir.13','openpine.typed-ir.14','openpine.typed-ir.15','openpine.typed-ir.16'):return program.schema_version
    from .prepared_requests import base_schema
    return base_schema(program)


def seal_schema(program):
    from .polylines import IR_SCHEMA as POLYLINE_IR, uses_polylines
    if uses_polylines(program):
        from dataclasses import replace
        return replace(program, schema_version=POLYLINE_IR)
    from .chart_points import IR_SCHEMA as POINT_IR, uses_points
    if uses_points(program):
        from dataclasses import replace
        return replace(program, schema_version=POINT_IR)
    from .drawing_xloc import IR_SCHEMA as XLOC_IR, uses_xloc
    if uses_xloc(program):
        from dataclasses import replace
        return replace(program, schema_version=XLOC_IR)
    from .linefills import IR_SCHEMA as LINEFILL_IR, uses_linefills
    if uses_linefills(program):
        from dataclasses import replace
        return replace(program, schema_version=LINEFILL_IR)
    from .tables import IR_SCHEMA as TABLE_IR, uses_tables
    if uses_tables(program):
        from dataclasses import replace
        return replace(program, schema_version=TABLE_IR)
    from .boxes import IR_SCHEMA as BOX_IR, uses_boxes
    if uses_boxes(program):
        from dataclasses import replace
        return replace(program, schema_version=BOX_IR)
    from .lines import IR_SCHEMA as LINE_IR, uses_lines
    if uses_lines(program):
        from dataclasses import replace
        return replace(program, schema_version=LINE_IR)
    from .labels import IR_SCHEMA, uses_labels
    if uses_labels(program):
        from dataclasses import replace
        return replace(program, schema_version=IR_SCHEMA)
    from .markers import uses_visual_signals
    if uses_visual_signals(program):
        from dataclasses import replace
        return replace(program,schema_version='openpine.typed-ir.23')
    from .bands import uses_bands
    if uses_bands(program):
        from dataclasses import replace
        return replace(program,schema_version='openpine.typed-ir.22')
    from .colors import uses_colors
    if uses_colors(program):
        from dataclasses import replace
        return replace(program,schema_version='openpine.typed-ir.21')
    from .product_results import uses_product_results
    if uses_product_results(program):
        from dataclasses import replace
        return replace(program,schema_version="openpine.typed-ir.20")
    from .object_graphs import uses_object_graphs
    if uses_object_graphs(program):
        from dataclasses import replace
        return replace(program,schema_version='openpine.typed-ir.19')
    from .matrices import uses_matrices
    if uses_matrices(program):
        from dataclasses import replace
        return replace(program,schema_version="openpine.typed-ir.18")
    from .maps import uses_maps
    if uses_maps(program):
        from dataclasses import replace
        return replace(program,schema_version='openpine.typed-ir.17')
    from .model import EnumProgramIR
    if isinstance(program,EnumProgramIR):
        from dataclasses import replace
        return replace(program,schema_version='openpine.typed-ir.16')
    from .model import ObjectProgramIR
    if isinstance(program,ObjectProgramIR):
        from dataclasses import replace
        from .object_arrays import uses_object_arrays
        return replace(program,schema_version='openpine.typed-ir.15' if uses_object_arrays(program) else 'openpine.typed-ir.14')
    from .methods import uses_methods
    if uses_methods(program):
        from dataclasses import replace
        return replace(program,schema_version='openpine.typed-ir.13')
    if uses_overloads(program):
        from dataclasses import replace
        return replace(program,schema_version='openpine.typed-ir.12')
    return program
