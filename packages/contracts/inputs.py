"""Closed input schema and immutable execution settings, independent of adapters."""
from dataclasses import asdict,fields,is_dataclass,dataclass,field
import math
import re

from .model import BoxSnapshot,InputDefinition,InputIR,LabelSnapshot,LineFillRecord,LineSnapshot,PolylineSnapshot,RunResult,TableSnapshot,ValueType,Diagnostic,OpenPineError
from .date_input import VERSIONS as DATE_VERSIONS,input_profile as date_input_profile,valid_timestamp
from .trading_sessions import INPUT_VERSIONS as SESSION_VERSIONS,input_profile as session_input_profile,parse_session
from .script_strings import LEGACY_LENGTH, length_limit
from .wire import digest

SOURCES=('open','high','low','close','volume')
MAX_INPUTS=64
DERIVED_SOURCES = {'hl2': ('high', 'low'), 'hlc3': ('high', 'low', 'close'),
                   'ohlc4': ('open', 'high', 'low', 'close'), 'hlcc4': ('high', 'low', 'close', 'close')}


def source_slots(version):
    return (*SOURCES, *DERIVED_SOURCES) if version >= 5 else (*SOURCES, 'hl2', 'hlc3', 'ohlc4')


def source_value(frame, name):
    fields = DERIVED_SOURCES.get(name)
    if fields is None:
        return getattr(frame, name)
    values = tuple(getattr(frame, f) for f in fields)
    if None in values:
        return None
    total = sum(values)
    return total / len(values) if math.isfinite(total) else sum(v / len(values) for v in values)


def input_policy(version):
    return {'language_version':version,'profile_id':f'openpine.inputs.v{version}.1',
        'generic':'input','typed_functions':version>=5,'legacy_type_argument':version<5,
        'legacy_type_constants':'input.namespace' if version==4 else 'bare_or_literal' if version<4 else 'none',
        'types':['int','float','bool','string','source'],'scope':'direct_global_bar_declaration',
        'positional':'defval_title_and_legacy_type','constraints':'named_literal_min_max_step_or_options',
        'options':version>=3,'presentation':version>=4,'active':version==6,
        'source_slots':list(SOURCES),'numeric_qualifier':'input','source_qualifier':'series',
        'step':'positive_ui_increment_not_execution_grid','confirm':'false_only',
        'max_inputs':MAX_INPUTS,'max_options':64,'symbol_timeframe_requests':'literal_only'}


def invalid(message):raise OpenPineError(Diagnostic('INPUT_INVALID','INPUT_SETTINGS',message))


def input_value_type(kind):
    return ValueType({'source':'float','symbol':'string','timeframe':'string','time':'int','session':'string','price':'float','text_area':'string'}.get(kind,kind),
                     'series' if kind=='source' else 'input')


def scalar(kind,value,*,relative=False,version=4):
    from .enums import is_enum,valid_value
    if is_enum(kind):
        if value is None or not valid_value(value,kind):invalid('Input requires a member of its declared enum type.')
        return value
    if kind=='color':
        from .colors import literal
        try:return literal(value)
        except (TypeError,ValueError):invalid('Color input requires a six/eight-digit HEX color.')
    if kind=='time':
        if not valid_timestamp(value):invalid('Date input requires integer UTC milliseconds within years 0001 through 9999.')
        return value
    if kind=='price':kind='float'
    if kind=='text_area':kind='string'
    if kind=='float' and type(value) is int:
        try:value=float(value)
        except OverflowError:invalid('Input float exceeds its finite range.')
    expected={'int':int,'float':float,'bool':bool,'string':str,'source':str,'symbol':str,'timeframe':str,'session':str}.get(kind)
    limit = length_limit(version) if kind == 'string' else LEGACY_LENGTH
    if (expected is None or type(value) is not expected or type(value) is float and not math.isfinite(value)
            or type(value) is int and not -(2**63)<=value<2**63 or type(value) is str and len(value)>limit):
        invalid(f'Input value must be a finite {kind} within its supported range.')
    if kind=='source' and value not in source_slots(version):invalid('Input source must select a supported OHLCV field.')
    if kind=='session':
        try:parse_session(value)
        except ValueError as error:invalid(str(error))
    if kind in ('symbol','timeframe'):
        # Setting a display value does not admit it as an executable data request.
        from .scalar_functions import _SECONDS
        if version >= 5 and kind == 'timeframe' and (value in _SECONDS or
                version == 6 and value in ('1T', '10T', '100T', '1000T')):
            return value
        if version >= 5 and kind == 'symbol' and re.fullmatch(
                r'(?:[A-Za-z0-9._-]{1,32}:)?[A-Za-z0-9_][A-Za-z0-9_./!+-]{0,62}', value) and '..' not in value:
            return value
        if version >= 5 and kind == 'symbol' and value.count(':') == 2 and '..' not in value:
            # One explicit spread in a symbol setting, never an executable expression.
            leg = r'[A-Za-z0-9._-]{1,32}:[A-Za-z0-9_][A-Za-z0-9_.!]{0,62}'
            if re.fullmatch(leg + '[+*/-]' + leg, value):
                return value
        from .calendar import PINE_CALENDAR_ALIASES
        from .computed_targets import validate_text
        if relative and value=='':return value
        canonical = PINE_CALENDAR_ALIASES.get(value, value) if relative and kind == 'timeframe' else value
        try:validate_text(kind,canonical)
        except ValueError as error:invalid(str(error))
    return value


INPUT_DESTINATIONS = ('status_line', 'data_window')


def active_value(tokens, values):
    """Evaluate the closed postfix form against earlier input values."""
    stack = []
    for token in tokens:
        if type(token) is not str:
            invalid('Invalid active token.')
        if token in ('true', 'false'):
            stack.append(token == 'true')
        elif token.startswith('input:') and type(values.get(token)) is bool:
            stack.append(values[token])
        elif token.startswith('bool:input:') and type(values.get(token[5:])) in (int, float):
            stack.append(bool(values[token[5:]]))
        elif token == 'not' and stack:
            stack[-1] = not stack[-1]
        elif token in ('and', 'or', '==', '!=') and len(stack) >= 2:
            right, left = stack.pop(), stack.pop()
            stack.append({'and': left and right, 'or': left or right,
                          '==': left == right, '!=': left != right}[token])
        else:
            invalid('Expected an earlier boolean input or logical operator.')
    if len(stack) != 1:
        invalid('Malformed active expression.')
    return stack[0]


def is_active(definition, values):
    tokens = getattr(definition, 'active_when', ())
    return active_value(tokens, values) if tokens else definition.active


def validate_definition(definition,version):
    d=definition
    from .enums import is_enum,PROFILE,token
    from .model import EnumInputDefinition
    enum=isinstance(d,EnumInputDefinition)
    from .computed_targets import input_profile
    from .primary_targets import input_profile as primary_input_profile,relative_input
    expected_profile=input_profile(version) if getattr(d,'input_type',None) in ('symbol','timeframe') and version>=5 else input_policy(version)['profile_id']
    if getattr(d,'input_type',None) in ('symbol','timeframe') and version>=5 and getattr(d,'profile_id',None)==primary_input_profile(version):expected_profile=primary_input_profile(version)
    if d.input_type=='color':
        if version<4:invalid('Color inputs require Pine v4 or later.')
        from .bands import PROFILE as BAND_PROFILE
        expected_profile=BAND_PROFILE
    if d.input_type=='time':
        if version not in DATE_VERSIONS:invalid('Date inputs require Pine v4 or later.')
        expected_profile=date_input_profile(version)
    if d.input_type=='session':
        if version not in SESSION_VERSIONS:invalid('Session inputs require Pine v3 or later.')
        expected_profile=session_input_profile(version)
    if enum:
        expected_profile=PROFILE
        if (version<5 or not is_enum(d.input_type) or type(d.enum_name) is not str or not re.fullmatch(r'[A-Za-z_]\w*',d.enum_name)
            or type(d.member_names) is not tuple or type(d.member_titles) is not tuple
            or len(d.member_names)!=int(d.input_type.rsplit(':',1)[1]) or len(d.member_names)!=len(d.member_titles)
            or len(set(d.member_names))!=len(d.member_names) or any(type(n) is not str or not re.fullmatch(r'[A-Za-z_]\w*',n) for n in d.member_names)
            or any(type(t) is not str or len(t)>4096 for t in d.member_titles)
            or type(d.options) is not tuple or not d.options or any(v not in tuple(token(d.input_type,i) for i in range(len(d.member_names))) for v in d.options)):
            invalid('Invalid closed enum input metadata.')
    elif is_enum(getattr(d,'input_type',None)):invalid('Enum inputs require their closed metadata record.')
    from .model import PresentedInputDefinition, PresentedEnumInputDefinition
    presented = PresentedEnumInputDefinition if enum else PresentedInputDefinition
    if type(d) is presented:
        if (type(d.confirm) is not bool or type(d.display) is not tuple
                or tuple(x for x in INPUT_DESTINATIONS if x in d.display) != d.display
                or version < 5 and (not d.confirm or d.display)
                or type(d.active_when) is not tuple or len(d.active_when) > 64
                or d.active_when and version != 6):
            invalid('Invalid input presentation.')
    if (type(d) not in (presented, EnumInputDefinition if enum else InputDefinition) or type(d.name) is not str or not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]{0,127}',d.name)
            or d.input_id!='input:'+d.name or d.profile_id!=expected_profile
            or any(type(getattr(d,k)) is not str or len(getattr(d,k))>4096 for k in ('title','tooltip','group','inline'))
            or type(d.active) is not bool or not d.active and version!=6 or type(d.options) is not tuple or len(d.options)>64):
        invalid('Invalid input definition identity, presentation or limits.')
    if version<4 and any(getattr(d,k) for k in ('tooltip','group','inline')):invalid('Presentation metadata is unavailable in this version.')
    if d.input_type in ('price','text_area') and (version<5 or d.options or d.input_type=='text_area' and d.inline):
        invalid('Invalid price or multi-line input definition.')
    default=scalar(d.input_type,d.default,relative=relative_input(d),version=version)
    if d.input_type=='color' and default!=d.default:invalid('Color input default must be canonical RGBA.')
    if type(default) is not type(d.default):invalid('Input default must have its normalized type.')
    for key in ('minimum','maximum','step'):
        value=getattr(d,key)
        if value is not None:
            if d.input_type not in ('int','float'):invalid('Only numeric inputs support numeric constraints.')
            scalar(d.input_type,value)
    if d.step is not None and d.step<=0:invalid('Input step must be positive.')
    if d.minimum is not None and d.maximum is not None and d.minimum>d.maximum:invalid('Input minimum exceeds maximum.')
    if d.input_type in ('symbol','timeframe') and version<5:invalid('Specialized target inputs require v5/v6.')
    if d.options and (version<3 or d.input_type in ('source','bool','symbol','color','time') or any(getattr(d,k) is not None for k in ('minimum','maximum','step'))):
        invalid('Input options cannot be combined with range constraints or this input type/version.')
    seen=set()
    for option in d.options:
        value=scalar(d.input_type,option,relative=relative_input(d),version=version)
        if type(value) is not type(option) or (type(value),value) in seen:invalid('Input options must be normalized and unique.')
        seen.add((type(value),value))
    validate_value(d,default,version=version)
    return d


def validate_value(definition,value,*,version=4):
    from .primary_targets import relative_input
    if definition.input_type == 'source' and type(value) is str and re.fullmatch(r'@plot:[0-9a-f]{64}', value):
        return value
    d=definition;value=scalar(d.input_type,value,relative=relative_input(d),version=version)
    if d.minimum is not None and value<d.minimum or d.maximum is not None and value>d.maximum:invalid(f'Input {d.name} is outside its range.')
    if d.options and value not in d.options:invalid(f'Input {d.name} must select one of its options.')
    return value


def definitions(program, *, random_sites=None):
    from .model import CallIR
    from .script_operations import RANDOM
    found=[]
    def walk(value):
        if (random_sites is not None and isinstance(value, CallIR) and value.operation == RANDOM
                and len(value.arguments)==3 and value.arguments[2].origin=='default'):
            random_sites.append(value.call_site_id)
        if isinstance(value,InputIR):found.append(validate_definition(value.definition,program.identity.language_version));return
        if is_dataclass(value):
            for f in fields(value):walk(getattr(value,f.name))
        elif type(value) is tuple:
            for child in value:walk(child)
    walk(program.statements)
    if len(found)>MAX_INPUTS or len({d.input_id for d in found})!=len(found):invalid('Input definitions must have unique identities, maximum 64.')
    defaults = {}
    for definition in found:
        if is_active(definition, defaults) != definition.active:
            invalid('Default activation differs from input dependencies.')
        defaults[definition.input_id] = definition.default
    return tuple(found)


def input_schema(program):
    rows=[asdict(d) for d in definitions(program)]
    sha=digest(rows)
    for row in rows:
        row['default_text']=str(row['default'])
        row['options_text']=[str(value) for value in row['options']]
        if row['input_type'] == 'source':
            row['source_slots'] = list(source_slots(program.identity.language_version))
        from .enums import is_enum,index
        if is_enum(row['input_type']):
            row['default_text']=row['member_titles'][index(row['default'],row['input_type'])]
            row['options_text']=[row['member_titles'][index(v,row['input_type'])] for v in row['options']]
        from .primary_targets import input_profile as primary_input_profile
        if row['profile_id'] in (primary_input_profile(5),primary_input_profile(6)):row['inherits_primary']=True
    return {'schema_version':'openpine.input-schema.1','sha256':sha,'definitions':rows}


def transport_values(values):
    """Preserve int64 values across JavaScript JSON parsers without changing settings."""
    return {key:{'$int':str(value)} if type(value) is int and abs(value)>2**53-1 else value for key,value in values.items()}


def enum_input_labels(program,*,values=None):
    """Presentation projection; immutable settings retain nominal member tokens."""
    from .enums import is_enum,index
    selected=None if values is None else {}
    if selected is not None:
        for row in values:
            for key,value in row.items():
                if type(value) is str:selected.setdefault(key,set()).add(value)
    return {d.input_id:{v:d.member_titles[index(v,d.input_type)] for v in d.options if selected is None or v in selected.get(d.input_id,())}
        for d in definitions(program) if is_enum(d.input_type) and (selected is None or d.input_id in selected)}


def input_display(program, settings):
    """Project frozen values, preserving int64 digits and user-facing enum titles."""
    if not settings:
        return []
    from .enums import is_enum, index
    result = []
    for definition in definitions(program):
        if not getattr(definition, 'display', ()):
            continue
        value = settings['values'][definition.input_id]
        if is_enum(definition.input_type):
            text = definition.member_titles[index(value, definition.input_type)]
        elif type(value) is bool:
            text = 'true' if value else 'false'
        else:
            text = str(value)
        result.append(dict(input_id=definition.input_id, title=definition.title or definition.name,
                           display=list(definition.display), input_text=text))
    return result


def settings_for(program,overrides=None,*,random_seed=None):
    """Freeze a fresh launch stream, or reconstruct the settings for a saved run."""
    random_sites=[]
    rows=definitions(program,random_sites=random_sites)
    if random_sites:
        if random_seed is None:
            from secrets import token_hex
            random_seed=token_hex(16)
        if type(random_seed) is not str or not re.fullmatch('[0-9a-f]{32}',random_seed):
            invalid('Expected a canonical 128-bit launch seed.')
    elif random_seed is not None:
        invalid('Launch seed requires a random() call with omitted seed.')
    if overrides is None:overrides={}
    if type(overrides) is not dict or len(overrides)>MAX_INPUTS:invalid('Input overrides require an object with at most 64 values.')
    if not rows:
        if overrides:invalid('This program declares no configurable inputs.')
        if not random_sites:return None
    known={d.input_id:d for d in rows};aliases={d.name:d.input_id for d in rows};supplied={}
    for key,value in overrides.items():
        identifier=key if key in known else aliases.get(key)
        if identifier is None or identifier in supplied:invalid('Unknown or duplicate input override: '+str(key))
        supplied[identifier]=value
    def selected(d):
        value=supplied.get(d.input_id,d.default)
        if type(value) is dict and d.input_type in ('int','time') and value.keys()=={'$int'}:
            raw=value['$int']
            if type(raw) is not str or not re.fullmatch(r'0|-?[1-9][0-9]{0,18}',raw):invalid('Use a canonical decimal int64 string in $int.')
            value=int(raw)
        return validate_value(d,value,version=program.identity.language_version)
    values={d.input_id:selected(d) for d in rows}
    payload={'schema_version':'openpine.execution-settings.1','input_schema_sha256':input_schema(program)['sha256'],'values':values}
    if random_sites:
        payload.update(schema_version='openpine.execution-settings.2',random_seed=random_seed)
    return {**payload,'sha256':digest(payload)}


def validate_settings(value):
    seeded = type(value) is dict and value.get('schema_version') == 'openpine.execution-settings.2'
    keys = {'schema_version','input_schema_sha256','values','sha256'}
    if seeded:
        keys.add('random_seed')
        seed = value.get('random_seed')
        if type(seed) is not str or not re.fullmatch('[0-9a-f]{32}',seed):
            invalid('Invalid frozen launch seed.')
    if (type(value) is not dict or value.keys()!=keys
            or (not seeded and value['schema_version']!='openpine.execution-settings.1') or type(value['values']) is not dict
            or not (0 if seeded else 1)<=len(value['values'])<=MAX_INPUTS or any(type(k) is not str or not k.startswith('input:') for k in value['values'])
            or any(type(value[k]) is not str or not re.fullmatch('[0-9a-f]{64}',value[k]) for k in ('input_schema_sha256','sha256'))
            or digest({k:v for k,v in value.items() if k!='sha256'})!=value['sha256']):invalid('Invalid frozen execution settings.')
    for item in value['values'].values():
        if type(item) not in (str,int,float,bool):invalid('Execution settings contain a non-scalar value.')
        scalar({str:'string',int:'int',float:'float',bool:'bool'}[type(item)],item,version=6)
    return value


def admitted_settings(program,settings=None):
    if settings is not None:
        validate_settings(settings)
        expected=settings_for(program,settings['values'],random_seed=settings.get('random_seed'))
        if expected!=settings:invalid('Execution settings differ from this program input schema.')
        return expected
    return settings_for(program)


@dataclass(frozen=True,kw_only=True)
class ConfiguredRunResult(RunResult):
    settings: dict
    primary_context: object = None
    contexts: tuple = ()
    requests: tuple = ()
    simulation: object = None
    schema_version: str = field(default='openpine.run-result.5',init=False)


@dataclass(frozen=True, kw_only=True)
class ConfiguredLabelRunResult(ConfiguredRunResult):
    labels: tuple[LabelSnapshot, ...]


@dataclass(frozen=True, kw_only=True)
class ConfiguredLineRunResult(ConfiguredLabelRunResult):
    lines: tuple[LineSnapshot, ...]


@dataclass(frozen=True, kw_only=True)
class ConfiguredBoxRunResult(ConfiguredLineRunResult):
    boxes: tuple[BoxSnapshot, ...]


@dataclass(frozen=True, kw_only=True)
class ConfiguredTableRunResult(ConfiguredBoxRunResult):
    tables: tuple[TableSnapshot, ...]


@dataclass(frozen=True, kw_only=True)
class ConfiguredLineFillRunResult(ConfiguredTableRunResult):
    linefills: tuple[LineFillRecord, ...]


@dataclass(frozen=True, kw_only=True)
class ConfiguredPolylineRunResult(ConfiguredLineFillRunResult):
    polylines: tuple[PolylineSnapshot, ...]


def configured_result(result,settings):
    if settings is None:return result
    values={f.name:getattr(result,f.name) for f in fields(result) if f.init}
    if 'polylines' in values:
        result_type = ConfiguredPolylineRunResult
    elif 'linefills' in values:
        result_type = ConfiguredLineFillRunResult
    elif 'tables' in values:
        result_type = ConfiguredTableRunResult
    elif 'boxes' in values:
        result_type = ConfiguredBoxRunResult
    elif 'lines' in values:
        result_type = ConfiguredLineRunResult
    elif 'labels' in values:
        result_type = ConfiguredLabelRunResult
    else:
        result_type = ConfiguredRunResult
    return result_type(**values,settings=settings)
