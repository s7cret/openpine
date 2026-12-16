"""Project the pinned Pine function overloads and OpenPine's historical ABI."""
import argparse
from collections import Counter, defaultdict
import re

from packages.contracts import HISTORICAL_PROFILE_ID, arrays, maps, matrices
from packages.contracts.colors import APPEARANCE_SUFFIX
from packages.contracts.chart_scale import TYPE as CHART_SCALE_TYPE
from packages.contracts.inputs import input_policy
from packages.contracts.markers import MARKER_KINDS
from packages.contracts.numeric_functions import ANGLE_OPERATIONS
from tools.math_scalar_contracts import checked_entries
from tools import batch_math, batch_ta, batch_array
from tools.numeric_batch import family as numeric_family
from tools.environment_batch import family as environment_family
from tools.trading_batch import family as trading_family
from tools.depth_batch import family as depth_family
from packages.contracts.tick_price import ROUND as TICK_ROUNDING
from packages.contracts.scopes import QUALIFIERS
from packages.contracts.visual_ohlc import KINDS as OHLC_KINDS
from packages.contracts.visual_display import DESTINATION_TYPE, DISPLAY_TYPE, FIELD as DISPLAY_FIELD
from packages.contracts.volume_indicators import apis as volume_apis
from packages.compiler.semantic.methods import drawing_method
from packages.execution.session import Session
from tools.specification import ROOT, read_json
from tools.array_scalar_contracts import review as review_array, source_rows as array_rows
from tools.string_scalar_contracts import V5_GAPS, checked_entries as checked_string_entries
from tools.ta_window_contracts import gap as ta_window_gap, source_rows as ta_window_rows
from tools.scalar_color_contracts import gap as scalar_color_gap, source_rows as scalar_color_rows
from tools.matrix_contracts import gap as matrix_gap, source_rows as matrix_rows
from tools.array_core_contracts import gap as array_core_gap, source_rows as array_core_rows
from tools.drawing_core_contracts import gap as drawing_core_gap, source_rows as drawing_core_rows


OUTPUT = ROOT / 'docs/PINE_FUNCTION_COVERAGE.md'
# Narrow reviews of the complete pinned signature and behavior. New admissions
# start as PARTIAL until the entire pinned overload has been reviewed.
FULL = {'chart.point.from_index': 'CHART_POINTS.md', 'chart.point.from_time': 'CHART_POINTS.md'}
LIMITS = {
    **{f'strategy.{group}.{field}':'исторические лоты, распределённые комиссии и границы OHLC · [Профиль](PERFORMANCE.md)'
       for group in ('opentrades','closedtrades')
       for field in ('profit_percent','max_runup','max_drawdown','max_runup_percent','max_drawdown_percent')},
    **{name:'[Версии, типы и пропуски](SCALAR_CASTS.md)' for name in ('bool','string','fixnan','nz')},
    **{f'strategy.{name}':'[Количество и валютные курсы](PERFORMANCE.md)' for name in
       ('default_entry_qty','convert_to_account','convert_to_symbol')},
    **{name:'[Границы исторического профиля](SCRIPT_OPERATIONS.md)' for name in
       ('max_bars_back','runtime.error','random','math.random','syminfo.prefix','syminfo.ticker')},
    'alert': 'локальные события replay, три режима частоты и ограниченное сообщение · [Профиль](ALERTS.md)',
    'str.match':'ограниченный синтаксис regex и бюджет поиска · [Профиль](STRING_MATCH.md)',
    **{name:'исторические бары, ограниченная обработка текста · [Формы чисел и пределы](PRICE_TEXT.md)'
       for name in ('tonumber','str.tonumber','str.trim','str.replace','str.repeat')},
    **{f'str.{name}': 'Unicode, до 4096 кодовых точек, общий бюджет вычисления · [Строки](STRING_SEARCH.md)'
       for name in ('lower','upper','startswith','endswith','pos')},
    'fill': 'однотипные ссылки, первые три аргумента позиционные',
    'box.new': 'индикаторы и стратегии, координаты по допущенным профилям xloc',
    'label.new': 'индикаторы и стратегии, координаты по допущенным профилям xloc и yloc',
    'line.new': 'индикаторы и стратегии, закрытые xloc и стили, ширина 1–64',
    'polyline.new': 'индикаторы и стратегии, только curved=false и прямые сегменты, ширина 1–64, лимит 512 вершин',
    'linefill.new': 'индикаторы и стратегии, заливка видна только в общей панели обеих линий',
    'table.merge_cells': 'прямоугольники без пересечений, сохранение диапазона при очистке',
    'table.cell': 'размеры 0–100% и типографика с границами по версии',
    'table.new': 'индикаторы и стратегии, девять позиций, 256 ячеек, именованные frame_color, frame_width, border_color, border_width',
    'plot': 'статические параметры оформления',
    'plotarrow': 'статический offset и высота 1–1000 пикселей',
    'plotbar': 'первые шесть аргументов позиционные',
    'plotcandle': 'граница позиционных аргументов зависит от версии',
    'pivothigh': 'подтверждение на правом плече, границы по версии · [Профиль](PIVOTS.md)',
    'pivotlow': 'подтверждение на правом плече, границы по версии · [Профиль](PIVOTS.md)',
    'ta.pivothigh': 'целые значения плеч, границы по версии · [Профиль](PIVOTS.md)',
    'ta.pivotlow': 'целые значения плеч, границы по версии · [Профиль](PIVOTS.md)',
    'timeframe.change': 'календарь UTC 24×7 · [Профиль](PIVOT_LEVELS.md)',
    'ta.pivot_point_levels': 'шесть формул по наблюдаемым OHLC · [Профиль](PIVOT_LEVELS.md)',
    'correlation': 'окно определённых пар, квалификатор длины по версии · [Профиль](CORRELATION.md)',
    **{name: 'версионные окна и правила пропусков · [Профиль](WEIGHTED_INDICATORS.md)'
       for base in ('alma', 'cog', 'hma') for name in (base, 'ta.' + base)},
    'ta.correlation': 'окно определённых пар · [Профиль](CORRELATION.md)',
    'ta.rci': 'фиксированная длина, средний ранг при равенстве · [Профиль](CORRELATION.md)',
    'ta.change': '[типизированный ряд и длина по умолчанию](CHANGE_VALUEWHEN.md)',
    **{name: '[окна и накопительные экстремумы](EXTREMA.md)'
       for name in ('range', 'ta.range', 'ta.max', 'ta.min')},
    'request.security': 'calc_bars_count по фактическим свечам, пересчёт цен по закреплённой валютной паре · [Профиль](SECURITY_CURRENCY.md)',
    'request.security_lower_tf': 'na-ссылка для неизвестного символа, пересчёт цены на закрытии каждой младшей свечи · [Профиль](SECURITY_CURRENCY.md)',
}
TYPE = re.compile(r'(?:((?:const|input|simple|series))\s+)?([\w.]+(?:<[^<>]+>)?)\Z')


def spelling(text):
    if text.startswith('series[') and text.endswith(']'):
        text = 'series ' + text[7:-1]
    parsed = TYPE.fullmatch(text)
    if not parsed or parsed[2] in QUALIFIERS:
        return None
    qualifier, base = parsed.groups()
    base = {'integer': 'int', 'color_series': 'color', 'strategy_direction': 'string',
            'plot': 'plot_id', 'hline': 'hline_id'}.get(base, base)
    if base.startswith('array<'):
        base = 'array.' + base[6:-1]
    return base, qualifier


def catalog_calls(catalog):
    calls = {name: list(variants) for name, variants in catalog.signatures.items()}
    if hasattr(catalog, 'optional_security'):
        name = 'security' if catalog.language_version == 4 else 'request.security'
        signature, extended = catalog.optional_security
        calls[name].insert(0,(signature,catalog.contracts[extended.overload_id+'.primary.prepared']))
        calls[name].append(catalog.optional_security)
        if catalog.language_version >= 5:
            counted_signature,counted=catalog.counted_security
            calls[name].insert(0,(counted_signature,catalog.contracts[counted.overload_id+'.fx.dynamic']))
            signature, lower = calls['request.security_lower_tf'][0]
            dynamic = catalog.contracts[lower.overload_id+'.optional_symbol.fx.dynamic']
            calls['request.security_lower_tf'].insert(0,(signature,dynamic))
    plots=[('plot',prefix+suffix) for prefix in ('color_plot','band_plot')
           for suffix in ('','_overlay','_window','_appearance','_style_first')]
    for name, attribute in (*plots,('na', 'color_na')):
        pair = getattr(catalog, attribute, None)
        if pair is not None:
            calls.setdefault(name, []).append(pair)
    for name in ('plot','nz'):
        calls.setdefault(name, []).append(catalog.band_calls['bands.'+name])
    for variants in (catalog.signal_overlays, catalog.signal_windows):
        for name, pair in variants.items():
            calls.setdefault(name, []).append(pair)
    for name in ('partial_exits', 'pending_entries', 'order_groups', 'trailing'):
        for source, pair in getattr(catalog, name).items():
            calls.setdefault(source, []).append(pair)
    for name in ('lot_header', 'economics_header', 'intrabar_header', 'cycle_header', 'magnifier_header'):
        pair = getattr(catalog, name, None)
        if pair is not None:
            calls.setdefault('strategy', []).append(pair)
    for variants in (catalog.dynamic_windows, catalog.dynamic_signals):
        for name, pairs in calls.items():
            for signature, contract in tuple(pairs):
                selected = variants.get(contract.overload_id) if contract else None
                if selected:
                    calls[name].append((signature, selected[1]))
    for pairs in calls.values():
        pairs.extend(catalog.channel_windows[c.overload_id] for _, c in tuple(pairs)
                     if c and c.overload_id in catalog.channel_windows)
    for pairs in calls.values():
        base = tuple(pairs)
        for variants in (catalog.display_calls, catalog.destination_calls):
            pairs.extend(variants[contract.overload_id] for _, contract in base
                         if contract and contract.overload_id in variants)
        for _, contract in base:
            if contract:
                pairs.extend(catalog.fill_alert_calls.get(contract.overload_id, ()))
    from packages.compiler.semantic.number_format import extend
    for pairs in calls.values():
        pairs.extend(extend(catalog, signature, contract) for signature, contract in tuple(pairs)
                     if contract and contract.overload_id in catalog.format_contracts)
    from packages.compiler.semantic.chart_scale import extend as extend_scale
    for pairs in calls.values():
        pairs.extend(extend_scale(catalog, signature, contract) for signature, contract in tuple(pairs)
                     if contract and contract.overload_id in catalog.scale_contracts)
    from packages.compiler.semantic.visual_order import extend as extend_order
    for pairs in calls.values():
        pairs.extend(extend_order(catalog, signature, contract) for signature, contract in tuple(pairs)
                     if contract and contract.overload_id in catalog.visual_order_contracts)
    from packages.compiler.semantic.drawing_limits import extend as extend_limits
    for pairs in calls.values():
        pairs.extend(extend_limits(catalog, signature, contract) for signature, contract in tuple(pairs)
                     if contract and contract.overload_id in catalog.drawing_limit_contracts)
    return calls


def direct_form(name, version):
    from packages.contracts.script_operations import DRAWING_CASTS
    if name in DRAWING_CASTS and version >= DRAWING_CASTS[name]:
        return 'приведение na или ссылки того же вида', 'SCRIPT_OPERATIONS.md'
    if name=='offset' and version<=4:
        return 'индекс прошлого бара через буфер истории', 'SCRIPT_OPERATIONS.md'
    if (name == 'array.covariance' and version >= 4 or
            name in ('array.abs','array.some','array.every') and version >= 5):
        return 'парные наблюдения, абсолютные значения и условия в массивах','ARRAY_STATISTICS.md'
    if name.startswith('array.') and name[6:] in arrays.RANKED_STATISTICS and version >= arrays.ranked_since(name[6:]):
        return 'порядковые статистики int/float, тип результата и пропуски','ARRAY_STATISTICS.md'
    if version>=4 and name in {'array.'+op for op in arrays.DISPERSION}:
        return 'массивы int/float, пропуски и версионный делитель','ARRAY_STATISTICS.md'
    if version>=4 and name in ('str.split','array.join'):
        return 'массивы строк, объединение чисел, ограничения размера и работы','ARRAY_TEXT.md'
    if name == 'input.time' and version >= 5:
        return 'константная дата, параметры запуска и поле UTC', 'DATE_INPUTS.md'
    if name == 'input.session' and version >= 5:
        return 'глобальный параметр расписания', 'TRADING_SESSIONS.md'
    if name == 'input' and version == 3:
        return 'глобальное объявление, в том числе type=session', 'TRADING_SESSIONS.md'
    if name == 'input' and version == 4:
        return 'глобальное объявление · [type=input.session](TRADING_SESSIONS.md) · type=input.time', 'DATE_INPUTS.md'
    if name == 'input' or version >= 5 and name in {
            'input.' + kind for kind in (*input_policy(version)['types'], 'symbol', 'timeframe', 'color', 'enum', 'price', 'text_area')}:
        return 'прямое глобальное объявление, ограниченные defaults и метаданные', 'INPUTS.md'
    family, _, member = name.partition('.')
    if family == 'array' and version >= 4:
        typed = member.removeprefix('new_')
        if member == 'new_table' or member == 'new_linefill' and version >= 5:
            return 'изменяемый массив ссылок, независимые ячейки и восстановление','DRAWING_REFERENCE_ARRAYS.md'
        if member in ('new_line', 'new_label', 'new_box') or version >= 5 and member in ('first', 'last'):
            return 'массивы графических ID и действующие лимиты', 'DRAWING_ARRAYS.md'
        if member == 'new<type>' and version >= 5:
            return 'закрытый набор типов, в том числе графические ID', 'ARRAYS.md'
        if member.startswith('new_') and typed in (*arrays.ELEMENTS, 'color'):
            return 'закрытый набор типов элементов и лимиты массива', 'ARRAYS.md'
        if member in arrays.OPERATIONS and member not in ('new', 'is_na'):
            return 'закрытый набор типов элементов, операций и лимитов', 'ARRAYS.md'
    for namespace, module, page in (('map', maps, 'MAPS.md'), ('matrix', matrices, 'MATRICES.md')):
        operation = member.split('<', 1)[0]
        if family == namespace and version >= 5 and operation in module.OPERATIONS and operation != 'is_na':
            return 'закрытый набор типов и лимиты коллекции', page
    return None


def aggregate_limits(reference, names, contract, version):
    name = reference['name'].rsplit('.', 1)[-1]
    if contract.operation != 'numeric.' + name:
        return None
    average = name == 'avg'
    pinned = tuple(p['name'] for p in reference['parameters'])
    if version >= 5:
        if pinned != ('number0, number1, ...',):
            return None
        expected = tuple(f'number{i}' for i in range(32))
    elif version == 4:
        if pinned != ('x1', 'x2', '...'):
            return None
        expected = tuple(f'x{i}' if average else f'number{i-1}' for i in range(1, 33))
    elif average:
        if pinned != ('x', 'y', 'z', 'a', 'b', 'c'):
            return None
        expected = pinned
    else:
        if pinned != ('x', 'y'):
            return None
        expected = ('number0', 'number1')
    if tuple(names) != expected or any(set(types) != {'int', 'float'} for types in contract.parameter_types):
        return None
    rule = ('fixed_series' if version < 5 else 'scalar_simple') if average else 'common'
    if contract.result_rule != rule or any(q != 'series' for q in contract.qualifier_limits):
        return None
    if version < 4 and not average:
        scope = 'источник описывает 2 аргумента, 3–32 доступны для совместимости OpenPine'
    else:
        scope = f'2–{len(expected)} позиционных аргументов'
    return [scope + ' · [Профиль](NUMERIC_AGGREGATES.md)']


def candidate_limits(reference, signature, contract, version, allow_widening):
    """Return gaps for a matching slice, or None for a different overload."""
    parameters = reference['parameters']
    by_name = {p['name']: p for p in parameters}
    admitted = signature['parameters']
    names = [p['name'] for p in admitted]
    types, qualifiers = contract.parameter_types, contract.qualifier_limits
    name = reference['name']
    if name.startswith('log.') and contract.operation.startswith('diagnostic.log_') and tuple(by_name)==('formatString','arg0, arg1, ...'):
        if len(names)>1 and names[0]=='formatString':
            return ['позиционные скаляры и ограничение длины сообщения · [Профиль](SCRIPT_OPERATIONS.md)']
    if name in ('syminfo.prefix','syminfo.ticker') and contract.operation.startswith('ticker.'):
        if ('series string' in reference['result_type_spellings']) != (contract.result_type.qualifier=='series'):
            return None
    if version <= 2 and name in ('atr','tr','dayofmonth','dayofweek','hour','minute','month','second','year'):
        if len(names)==1 and tuple(by_name)==('x',) and contract.operation.startswith(('series.','environment.')):
            names = ['x']
    if version <= 2 and name in ('cum','sum','wma','vwma','rising','falling','highestbars','lowestbars','mom','roc'):
        if contract.operation in ('signals.'+name,'swindow.'+name,'window.'+name) and names:
            if len(names)==1 and name in ('highestbars','lowestbars'):
                return ['архивный позиционный вызов с неявным high/low · [Профиль](LEGACY_CORE.md)']
            names = ['x','y'][:len(names)]
    if version in (3,4) and name in ('cum','rsi') and contract.operation in ('signals.cum','series.rsi'):
        names = ['x','y'][:len(names)]
    if version == 2 and name in ('mfi','wpr') and not by_name and reference['basis']=='unverified':
        if contract.operation in ('volume.mfi','momentum.wpr'):
            return ['позиционная сигнатура восстановлена по поздней версии · [Профиль](LEGACY_CORE.md)']
    if (version == 5 and reference['name'] == 'ta.change' and contract.operation == 'series.change'
            and tuple(by_name) == ('source',) and names == ['source', 'length']
            and admitted[1]['default'] == {'kind': 'literal', 'value': 1}):
        names = names[:1]
        types, qualifiers = types[:1], qualifiers[:1]
    if version <= 2 and reference['name'] in ('highest', 'lowest') and tuple(by_name) == ('x', 'y'):
        if contract.operation == 'series.' + reference['name'] and names in (['source', 'length'], ['length']):
            return ['архивные позиционные формы с явным и неявным источником · [Профиль](EXTREMA.md)']
    if reference['name'] in ('avg', 'min', 'max', 'math.avg', 'math.min', 'math.max'):
        return aggregate_limits(reference, names, contract, version)
    if version < 3 and reference['name'] in OHLC_KINDS and not parameters:
        return ['базовая сигнатура реконструирована по историческим источникам']
    if version == 5 and reference['name'] == 'nz' and len(parameters) == 1 and len(admitted) == 2 and admitted[1]['requiredness']['state'] == 'optional':
        names, types, qualifiers = names[:1], types[:1], qualifiers[:1]
    if version == 2 and reference['name'] == 'strategy' and contract.operation == 'simulation.strategy':
        return ['архивная декларация с title, overlay, комиссиями и проскальзыванием']
    if version == 3 and reference['name'].startswith('strategy.risk.') and contract.operation.startswith('simulation.risk_'):
        if names[-1:] == ['alert_message'] and 'alert_message' not in by_name and admitted[-1]['requiredness']['state'] == 'optional':
            names, types, qualifiers = names[:-1], types[:-1], qualifiers[:-1]
    if version < 4 and reference['basis'] in ('unverified', 'version_example') and set(by_name) <= set(names):
        return ['параметры исторического источника восстановлены частично']
    if not set(names) <= by_name.keys() or not names and parameters:
        return None
    gaps = []
    # In v1–v4 the source can collect both endpoint kinds in one record.
    alternatives = {'plot1', 'plot2', 'hline1', 'hline2'} if reference['name'] == 'fill' else set()
    if version == 4 and reference['name'] == 'timestamp':
        alternatives.add('dateString')
    if version in (5, 6) and reference['name'] in ('indicator', 'strategy'):
        alternatives.add('dynamic_requests')
        gaps.append('dynamic_requests по имени и позиции, const bool · [Профиль](DYNAMIC_REQUESTS.md)')
    missing = [p['name'] for p in parameters if p['name'] not in names and p['name'] not in alternatives]
    if missing:
        gaps.append('параметры вне профиля ' + ', '.join(missing))
    pinned_order = [p['name'] for p in parameters if p['name'] in names]
    positional = (6 if contract.operation.startswith('bands.gradient_') else 3) if reference['name'] == 'fill' else len(names)
    if names[:positional] != pinned_order[:positional] and not signature['binding']['named']:
        if version>=3 or reference['name']!='plot' or APPEARANCE_SUFFIX not in contract.overload_id:
            return None
        syntax_orders = ([part.split(':',1)[0].strip() for part in s.split('(',1)[1].split(')',1)[0].split(',')]
                         for s in reference['syntax_spellings'] if s.startswith('plot('))
        if not any(order[:positional]==names for order in syntax_orders):
            return None
    for name, supported, limit in zip(names, types, qualifiers, strict=True):
        choices = [spelling(text) for text in by_name[name]['type_spellings']]
        known = [choice for choice in choices if choice is not None]
        accepted = set(supported)
        if version==6 and contract.operation=='scalar.tostring' and name=='value':
            accepted.add('enum')  # The enum binder handles nominal operands before scalar dispatch.
            gaps.append('подпись enum · [версионный контракт](ENUMS.md)')
        if version >= 5 and reference['name'] == 'request.security' and contract.operation == 'context.request' and name in ('gaps','lookahead') and accepted == {'string'}:
            accepted.add('barmerge_' + name)
        if version <= 4 and name == 'style' and 'plot_style' in accepted:
            accepted.add('int')  # Legacy reference spells the named styles as integers.
        if version <= 4 and contract.operation == 'bands.hline' and name == 'linestyle' and 'hline_style' in accepted:
            accepted.add('int')
            gaps.append('именованные стили горизонтальной линии · [Профиль](LEGACY_CORE.md)')
        if version <= 4 and contract.operation == 'legacy.iff' and name in ('x','condition'):
            accepted.update(('int','float'))
        if name == 'scale' and CHART_SCALE_TYPE in accepted:
            if version <= 4:
                accepted.add('int')
            gaps.append('scale.left/right/none, scale.none только с overlay')
        if name == DISPLAY_FIELD and DISPLAY_TYPE in accepted:
            if version == 4:
                accepted.add('int')  # The v4 reference uses integer for the two named modes.
            gaps.append('display ограничен display.all и display.none')
        if name == DISPLAY_FIELD and DESTINATION_TYPE in accepted:
            accepted.add(DISPLAY_TYPE)
            surfaces = ('панель, статус и окно данных' if reference['name'] in MARKER_KINDS
                        else 'четыре места вывода')
            gaps.append(surfaces + ', константы и выбор через булев input')
        if version in (3,4) and reference['name'].startswith('strategy.risk.') and name == 'count' and 'int' in accepted:
            accepted.add('float')
            gaps.append('исторический порог принимает только целые значения')
        if allow_widening and 'float' in accepted:
            accepted.add('int')
        overlap = [base in accepted for base, _ in known]
        if known and len(known) == len(choices) and not any(overlap):
            return None
        if not choices or len(known) != len(choices):
            gaps.append(f'тип {name} в источнике описан неполно')
        elif not all(overlap):
            gaps.append(f'часть типов {name} вне профиля')
        if any(base in accepted and qualifier and QUALIFIERS.index(qualifier) > QUALIFIERS.index(limit)
               for base, qualifier in known):
            gaps.append(f'{name} ограничен {limit}')
    if reference['name'] in FULL:
        result = getattr(contract.result_type, 'base', None), getattr(contract.result_type, 'qualifier', None)
        if not any(value and value[0] == result[0] and value[1] in (None, result[1])
                   for value in map(spelling, reference['result_type_spellings'])):
            gaps.append('результат отличается от закреплённого')
        if not signature['binding']['named'] or any(p['requiredness']['state'] != 'required' for p in signature['parameters']):
            gaps.append('режим связывания аргументов отличается')
    return gaps


def classify(reference, calls, version, allow_widening):
    name = reference['name']
    from packages.contracts.legacy_data import PARAMETERS as ARCHIVE_PARAMETERS, supported as archive_supported
    arguments = tuple(parameter['name'] for parameter in reference['parameters'])
    if name == 'library' and version in (5,6) and arguments == ('title','overlay','dynamic_requests'):
        return 'PARTIAL', 'локальный импорт типизированных функций · [Профиль](LIBRARY_ARCHIVES.md)'
    if archive_supported(name,version) and arguments == ARCHIVE_PARAMETERS[name]:
        return 'PARTIAL', 'дневные закреплённые снимки · [Профиль](LIBRARY_ARCHIVES.md)'
    if name == 'tickerid' and version == 1:
        arities = {len(contract.parameter_ids) for _, contract in calls.get(name, ())
                   if contract and contract.operation == 'ticker.new'}
        if arities != {2, 3}:
            raise ValueError('Missing August 2015 tickerid constructors')
        return 'FULL', 'архивные формы tickerid'
    from packages.contracts.footprint import SIGNATURES as FOOTPRINT_SIGNATURES
    if version == 6 and name in FOOTPRINT_SIGNATURES and any(
            contract and contract.operation == name for _, contract in calls.get(name,())):
        return 'PARTIAL', 'подтверждённый объём по минутным свечам · [Профиль](FOOTPRINT.md)'
    if (version==6 and name=='str.tostring' and reference['result_type_spellings']==['const string']
            and [(p['name'],p['type_spellings']) for p in reference['parameters']]==[('value',['const enum'])]):
        from packages.contracts.enums import operation_type
        from packages.contracts import ValueType
        if operation_type('title',ValueType('enum:1:1:1','const'),version)==ValueType('string','const'):
            return 'FULL','подпись константного члена enum · [Версии и квалификаторы](ENUMS.md)'
    if any(c and c.operation.startswith('corporate.') for _, c in calls.get(name, ())):
        if name in ('financial', 'request.financial'):
            return 'PARTIAL', 'четыре показателя отчётности · [периоды и публикации](FINANCIAL.md)'
        if name == 'request.economic':
            return 'PARTIAL', 'US/GDP и US/GDPQQ по публикациям · [макроданные](ECONOMIC_DATA.md)'
        if name == 'request.currency_rate':
            return 'PARTIAL', 'фиксированная пара · [дневные курсы](CURRENCY_RATES.md)'
        if name in ('request.earnings', 'request.dividends'):
            return 'PARTIAL', 'фиксированный рынок, пересчёт по закреплённой паре · [дневные курсы](CURRENCY_RATES.md)'
        if name == 'earnings':
            return 'PARTIAL', 'фиксированный рынок и исходная валюта · [EPS](EARNINGS.md)'
        return 'PARTIAL', 'фиксированный рынок · [корпоративные события](CORPORATE_ACTIONS.md)'
    from packages.contracts.tickers import names as ticker_names
    if name in ticker_names(version) and any(c and c.operation == ticker_names(version)[name] for _, c in calls.get(name, ())):
        if 'series string' in reference['result_type_spellings']:
            if not any(c and c.result_type.qualifier == 'series' for _, c in calls[name]):
                return 'MISSING', 'динамический тикер'
            return 'PARTIAL', 'конечный выбор подготовленных рынков · [Профиль](SYNTHETIC_TICKERS.md)'
        return 'PARTIAL', 'фиксированный идентификатор рынка · [профиль](MARKET_TICKERS.md)'
    from packages.contracts.heikin_ashi import OPERATION as HA_TICKER, public_name as ha_name
    if name in (ha_name(version), 'heikenashi') and any(c and c.operation == HA_TICKER for _, c in calls.get(name, ())):
        if 'series string' in reference['result_type_spellings']:
            if not any(c and c.result_type.qualifier == 'series' for _, c in calls[name]):
                return 'MISSING', 'динамический тикер · [Профиль](HEIKIN_ASHI.md)'
            return 'PARTIAL', 'привязка Heikin Ashi к подготовленным рынкам · [Профиль](SYNTHETIC_TICKERS.md)'
        scope = 'архивная позиционная форма, исторический security' if version <= 2 else 'фиксированный тикер, исторический security'
        return 'PARTIAL', f'{scope} · [Профиль](HEIKIN_ASHI.md)'
    if any(c and c.operation.startswith('synthetic.') and c.result_type.qualifier == (
            'series' if 'series string' in reference['result_type_spellings'] else 'simple')
            and set(p['name'] for p in s['parameters']) == set(p['name'] for p in reference['parameters'])
            for s, c in calls.get(name, ())):
        return 'PARTIAL', 'исторические ряды по подтверждённым свечам · [Профиль](SYNTHETIC_TICKERS.md)'
    from packages.contracts.calendar_zones import TIMESTAMP as ZONED_TIMESTAMP, WEEK, ZONED_PARTS
    parameters = {p['name'] for p in reference['parameters']}
    calendar_ops = {ZONED_PARTS.get(name)} if 'timezone' in parameters else set()
    if name == WEEK:
        calendar_ops.add('environment.' + WEEK)
    if name == 'timestamp' and 'timezone' in parameters:
        calendar_ops.add(ZONED_TIMESTAMP)
    if calendar_ops and any(contract and contract.operation in calendar_ops for _, contract in calls.get(name, ())):
        detail = 'закреплённые часовые пояса и календарные границы · [Профиль](CALENDAR_ZONES.md)'
        if name == 'timestamp' and 'dateString' in parameters:
            detail += ' · [Константная дата](DATE_INPUTS.md)'
        return 'PARTIAL', detail
    from packages.contracts.trading_sessions import OPERATIONS as SESSION_CALLS, public_parameters
    if name in SESSION_CALLS and any(contract and contract.operation == SESSION_CALLS[name]
                                    for _, contract in calls.get(name, ())):
        parameters = tuple(p['name'] for p in reference['parameters']
                           if p['name'] not in ('bars_back', 'timeframe_bars_back'))
        if parameters and public_parameters(version)[:len(parameters)] == parameters:
            detail = ('текущий бар и [старшие периоды UTC](HIGHER_TIMEFRAMES.md) · '
                      '[Торговые сессии](TRADING_SESSIONS.md)')
            if version >= 5:
                detail += ' · [Смещения времени](TIME_OFFSETS.md)'
            return 'PARTIAL', detail
    if name == 'timestamp' and version >= 5 and 'const int' in reference['result_type_spellings']:
        return 'PARTIAL', 'константная дата и фиксированные смещения · [Профиль](DATE_INPUTS.md)'
    if name == 'str.format':
        from packages.contracts.string_format import OPERATION
        if any(contract and contract.operation == OPERATION for _, contract in calls.get(name, ())):
            return 'PARTIAL', '`strings.format` · скаляры и числовые форматы · [Профиль](STRING_FORMAT.md)'
    candidates = []
    for signature, contract in calls.get(name, ()):
        if contract is not None:
            gaps = candidate_limits(reference, signature, contract, version, allow_widening)
            if gaps is not None:
                candidates.append((len(signature['parameters']), gaps, contract.operation))
    if candidates:
        _, gaps, operation = min(candidates, key=lambda candidate: (-candidate[0], len(candidate[1])))
        if not gaps and name in FULL and version >= 5:
            return 'FULL', f'[{operation}]({FULL[name]})'
        if operation.startswith('bands.gradient_'):
            gaps = [*gaps,'маска из двух plot, первые шесть аргументов позиционные']
        elif name in LIMITS:
            gaps = [*gaps, LIMITS[name]]
            if version >= 5 and name in ('request.security', 'request.security_lower_tf'):
                gaps.append('до 32 рынков, вложенный выбор по свечам вызывающего рынка, первое обращение на истории · [Профиль](DYNAMIC_REQUESTS.md)')
            if version >= 5 and name == 'request.security':
                gaps.append('локальные массивы и плоский UDT внутри скалярной функции · [Примеры](CONTEXT_GRAPH.md)')
        if name == 'change' and version < 4:
            gaps.append('динамическая длина в профиле OpenPine · [История версии](CHANGE_VALUEWHEN.md)')
        if name == 'ta.valuewhen' and reference['result_type_spellings'] == ['series color']:
            gaps.append('[цвет события и checkpoint](CHANGE_VALUEWHEN.md)')
        if name == 'alertcondition':
            scope = 'архивные формы и буквальное сообщение' if version < 4 else 'журнал replay, подстановки в отдельном профиле'
            gaps.append(f'глобальные условия, {scope} · [Профиль](ALERTS.md)')
        if operation.startswith('indicator_window.'):
            length = 'четыре отсчёта' if name.removeprefix('ta.') == 'swma' else (
                'постоянная длина 1–100 000' if version < 4 else 'длина series int 1–100 000')
            gaps.append(f'{length}, [границы модели](WINDOW_INDICATORS.md)')
        if operation.startswith('channel.'):
            length = 'длина simple int' if operation in ('channel.kc', 'channel.kcw') else 'длина series int'
            gaps.append(f'{length} 1–100 000 · [профиль](CHANNEL_INDICATORS.md)')
        if operation.startswith('trend.'):
            gaps.append('[прогрев, развороты и допуски](TREND_INDICATORS.md)')
        if operation.startswith('momentum.'):
            gaps.append('[версии, длины и правила прогрева](MOMENTUM.md)')
        if operation in ANGLE_OPERATIONS:
            gaps.append('[числовой профиль углов](TRIGONOMETRY.md)')
        if operation == TICK_ROUNDING:
            gaps.append('[шаг из снимка инструмента](TICK_PRICE.md)')
        if operation == 'strings.format_time':
            gaps.append('календарные маски и закреплённые пояса · [Профиль](TIME_FORMAT.md)')
        if name == 'timestamp' and version == 4:
            gaps.append('константная дата · [Профиль](DATE_INPUTS.md)')
        if version >= 4 and operation == 'scalar.tostring.format':
            gaps.append('[форматирование по шагу инструмента](TICK_PRICE.md)')
        if operation.startswith('volume.'):
            gaps.append('[правила объёма и якоря](VOLUME_INDICATORS.md)')
        if operation.startswith('statistics.'):
            gaps.append('[ранги, длины и пропуски](WINDOW_STATISTICS.md)')
        if name=='plot':
            gaps.append('статический offset в пределах ±10 000')
            if version<3:
                gaps.append('архивные позиционные формы')
        operations = sorted({operation for _, _, operation in candidates}) if name == 'fill' else [operation]
        return 'PARTIAL', ' / '.join(f'`{op}`' for op in operations) + ' · ' + (' · '.join(gaps) or 'полный контракт не подтверждён')
    special = direct_form(name, version)
    if special:
        scope, page = special
        return 'PARTIAL', f'[{scope}]({page})'
    return 'MISSING', 'нет совпадающего допуска для перегрузки'


def _environment_contract(group, version, entry, scope):
    from tools import batch_calendar, batch_inputs, batch_visual

    if group in ('ticker', 'calendar'):
        reviewer = batch_calendar
    elif group in ('visual', 'objects'):
        reviewer = batch_visual
    else:
        reviewer = batch_inputs
    gap = reviewer.gap(version, entry)
    if gap is not None and (not isinstance(gap, str) or not gap.strip()):
        raise ValueError(entry['entry_id'])
    # Keep ABI names and cross-references, replace the earlier generic limitations.
    parts = [piece for piece in scope.split(' · ')
             if piece.startswith('`') or '](' in piece or 'реконструирована' in piece]
    if entry['name'] == 'table.new':
        parts.append('frame_color, frame_width, border_color, border_width')
    elif entry['name'] == 'polyline.new':
        parts.append('curved=false')
    if gap is not None:
        parts.append(gap)
    parts.append('[Проверка](ENVIRONMENT_BATCH.md)')
    return ('FULL' if gap is None else 'PARTIAL'), ' · '.join(parts)


def _gap_contract(group, version, entry, scope):
    from tools import gap_strategy, gap_random, gap_text, gap_context
    reviewer = {'strategy':gap_strategy,'context':gap_context,'random':gap_random,'text':gap_text}[group]
    decision = reviewer.verdict(version, entry)
    pieces = scope.split(' · ')
    stale = {'часть типов expression вне профиля','локальные массивы и плоский UDT внутри скалярной функции'}
    if sum(s.startswith('IMPLEMENTATION_GAP — ') for s in pieces) != 1:
        raise ValueError(entry['entry_id'])
    parts = []
    for item in pieces:
        if item.startswith('IMPLEMENTATION_GAP — '):
            if decision is not None:
                code, reason = decision
                if code != 'IMPLEMENTATION_GAP' or not reason.strip():
                    raise ValueError(entry['entry_id'])
                parts.append(f'{code} — {reason}')
        elif item not in stale:
            parts.append(item)
    return ('FULL' if decision is None else 'PARTIAL'), ' · '.join((*parts,'[Проверка](GAP_BATCH.md)'))


def _finish_contract(group, version, entry, scope):
    from tools import finish_coll, finish_num, finish_trading, finish_ui, all_trading
    reviewer = {'coll': finish_coll, 'str': finish_coll, 'num': finish_num, 'strategy': finish_trading,
                'data': finish_trading, 'ui': finish_ui, 'time': finish_ui}[group]
    decision = reviewer.verdict(version, entry)
    pieces = scope.split(' · ')
    checks = [s for s in pieces if s.startswith('[Проверка]')]
    parts = [s for s in pieces if s not in checks and (s.startswith('`') or '](' in s)]
    if entry['name'] in ('security', 'request.security', 'request.security_lower_tf'):
        parts = [s for s in pieces if s not in checks and s != all_trading.gap(version,entry)
                 and s != 'calc_bars_count ограничен const']
        if version >= 5:
            parts.append('calc_bars_count из настроек запуска')
    if decision is not None:
        code, reason = decision
        if code not in ('IMPLEMENTATION_GAP','SPEC_GAP','SPEC_CONFLICT','DATA_DEPENDENCY','TV_VERIFICATION') or not reason.strip():
            raise ValueError(entry['entry_id'])
        parts.append(f'{code} — {reason}')
    return ('FULL' if decision is None else 'PARTIAL'), ' · '.join((*parts,*checks,'[Проверка](FINISH_BATCH.md)'))


def _all_contract(group, version, entry, scope):
    from tools import all_coll, all_num, all_trading, all_ui
    reviewer = {'coll': all_coll, 'str': all_coll, 'num': all_num, 'strategy': all_trading,
                'data': all_trading, 'ui': all_ui, 'time': all_ui}[group]
    gap = reviewer.gap(version, entry)
    if gap is not None and (not isinstance(gap, str) or not gap.strip()):
        raise ValueError(entry['entry_id'])
    pieces = scope.split(' · ')
    security = entry['name'] in ('security', 'request.security', 'request.security_lower_tf')
    parts = [s for s in pieces if not s.startswith('[Проверка]') and s != gap
             and (security or s.startswith('`') or '](' in s)]
    if gap:
        parts.append(gap)
    if entry['name'] == 'table.new' and version == 4:
        parts = [s for s in parts if not s.startswith('`table.new_styled_overlay`')]
    parts.extend(sorted((s for s in pieces if s.startswith('[Проверка]')), key=lambda s: 'TRADING_BATCH.md' not in s))
    parts.append('[Проверка](ALL_BATCH.md)')
    return ('FULL' if gap is None else 'PARTIAL'), ' · '.join(parts)


def _depth_contract(group, version, entry, scope):
    from tools import depth_coll, depth_num, depth_trading, depth_ui
    reviewer = {'coll': depth_coll, 'time': depth_num, 'num': depth_num,
                'draw': depth_ui, 'visual': depth_ui, 'strings': depth_trading, 'strategy': depth_trading}[group]
    gap = reviewer.gap(version, entry)
    pieces = scope.split(' · ')
    parts = [('[' + s if s.startswith('type=input.time]') else s)
             for s in pieces if s != gap and not s.startswith('[Проверка]') and
             (s.startswith('`') or '](' in s or 'реконструирована' in s)]
    if entry['name'] in ('tostring','str.tostring'):
        operation = 'scalar.tostring.format' if len(entry['parameters']) > 1 else 'scalar.tostring'
        if '`strings.collection`' in parts:
            parts.insert(0, f'`{operation}`')
        if version == 6 and operation == 'scalar.tostring':
            parts.append('[версионный контракт](ENUMS.md)')
    if gap is not None:
        if not isinstance(gap, str) or not gap.strip():
            raise ValueError(entry['entry_id'])
        parts.append(gap)
    links = [s for s in pieces if s.startswith('[Проверка]')]
    parts.extend(sorted(links, key=lambda s: 'TRADING_BATCH.md' not in s))
    parts.append('[Проверка](DEPTH_BATCH.md)')
    return ('FULL' if gap is None else 'PARTIAL'), ' · '.join(parts)


def _trading_contract(group, version, entry, scope):
    from tools import trading_collections, trading_data, trading_interface, trading_strategy

    reviewer = {'strategy': trading_strategy, 'visual': trading_interface, 'inputs': trading_interface,
                'data': trading_data}.get(group, trading_collections)
    gap = reviewer.gap(version, entry)
    if gap is not None and (not isinstance(gap, str) or not gap.strip()):
        raise ValueError(entry['entry_id'])
    # Keep the original operation and provenance. Older residual descriptions can
    # refer to pre-batch restrictions and must not survive as current verdicts.
    if entry['name'] in ('request.security', 'request.security_lower_tf'):
        parts = [scope]
    else:
        parts = [piece for piece in scope.split(' · ') if piece.startswith('`') or '](' in piece
                 or 'реконструирована' in piece]
        if group == 'inputs':
            parts = [('[Настройки](INPUTS.md)' if '(INPUTS.md)' in p else p) for p in parts]
    if gap is not None:
        parts.append(gap)
    parts.append('[Проверка](TRADING_BATCH.md)')
    return ('FULL' if gap is None else 'PARTIAL'), ' · '.join(parts)


def matrix():
    session = Session(profile_id=HISTORICAL_PROFILE_ID)
    rows, availability = {}, defaultdict(set)
    reviews = {'math': batch_math, 'ta': batch_ta, 'array': batch_array}
    for version, reference in sorted(session.snapshot.references.items()):
        catalog = session.catalog_for(version)
        calls = catalog_calls(catalog)
        numeric_full = checked_entries(reference['entries'],calls) if version in (5,6) else {}
        string_contracts = checked_string_entries(reference['entries'],calls) if version in (5,6) else {}
        array_contracts = {row['entry_id'] for row in array_rows(reference['entries'])} if version in (5,6) else set()
        ta_contracts = {row['entry_id'] for row in ta_window_rows(reference['entries'])} if version in (5,6) else set()
        scalar_color_contracts = {row['entry_id'] for row in scalar_color_rows(reference['entries'])} if version in (5,6) else set()
        matrix_contracts = {row['entry_id'] for row in matrix_rows(reference['entries'])} if version in (5,6) else set()
        array_core_contracts = {row['entry_id'] for row in array_core_rows(reference['entries'])} if version in (5,6) else set()
        drawing_core_contracts = {row['entry_id'] for row in drawing_core_rows(reference['entries'])} if version in (5,6) else set()
        allow_widening = ['int', 'float'] in catalog.rules['rule.types']['implicit_conversions']
        rows[version] = []
        for entry in sorted(reference['entries'], key=lambda item: (item['name'], item['entry_id'])):
            if entry['category'] != 'functions':
                continue
            availability[entry['name']].add(version)
            if group := numeric_family(version, entry):
                # Array operations bind as ArrayIR outside the scalar call catalog.
                review = reviews[group]
                if group != 'array' and not any(contract for _, contract in calls.get(entry['name'], ())):
                    raise ValueError(f"Missing numeric signature for {entry['entry_id']}")
                gap = review.gap(version, entry)
                label = batch_math.operation(entry) if group == 'math' else entry['name']
                scope = f'`{label}` · ' + (f'{gap} · ' if gap else '') + '[Профиль](NUMERIC_BATCH.md)'
                status = 'FULL' if gap is None else 'PARTIAL'
            elif operation := numeric_full.get(entry['entry_id']):
                status, scope = 'FULL', f'[{operation}](MATH_SCALARS.md)'
            elif operation := string_contracts.get(entry['entry_id']):
                gap = V5_GAPS.get(entry['name']) if version == 5 else None
                status, scope = ('PARTIAL', f'{gap} · [Профиль](STRING_SCALARS.md)') if gap else (
                    'FULL', f'[{operation}](STRING_SCALARS.md)')
            elif entry['entry_id'] in array_core_contracts:
                gap = array_core_gap(entry, version)
                status, scope = ('PARTIAL', f'{gap} · [Профиль](ARRAYS.md)') if gap else (
                    'FULL', f'[{entry["name"]}](ARRAYS.md)')
            elif entry['entry_id'] in drawing_core_contracts:
                gap = drawing_core_gap(entry)
                status, scope = ('PARTIAL', f'{gap} · [Профиль](DRAWING_CORE.md)') if gap else (
                    'FULL', f'[{entry["name"]}](DRAWING_CORE.md)')
            elif entry['entry_id'] in array_contracts:
                gap = review_array(entry,version)
                status, scope = ('PARTIAL', f'{gap} · [Профиль](ARRAY_SCALARS.md)') if gap else (
                    'FULL', f'[{entry["name"]}](ARRAY_SCALARS.md)')
            elif entry['entry_id'] in ta_contracts:
                gap = ta_window_gap(entry)
                status, scope = ('PARTIAL', f'{gap} · [Профиль](TA_WINDOWS.md)') if gap else (
                    'FULL', f'[{entry["name"]}](TA_WINDOWS.md)')
            elif entry['entry_id'] in scalar_color_contracts:
                gap = scalar_color_gap(entry,version)
                status, scope = ('PARTIAL', f'{gap} · [Профиль](SCALAR_COLORS.md)') if gap else (
                    'FULL', f'[{entry["name"]}](SCALAR_COLORS.md)')
            elif entry['entry_id'] in matrix_contracts:
                gap = matrix_gap(entry, version)
                status, scope = ('PARTIAL', f'{gap} · [Профиль](MATRICES.md)') if gap else (
                    'FULL', f'[{entry["name"]}](MATRICES.md)')
            else:
                status, scope = classify(entry, calls, version, allow_widening)
            group = environment_family(version, entry)
            if group and status != 'MISSING':
                status, scope = _environment_contract(group, version, entry, scope)
            group = trading_family(version, entry)
            if group and status != 'MISSING':
                status, scope = _trading_contract(group, version, entry, scope)
            group = depth_family(version, entry)
            if group and status != 'MISSING':
                status, scope = _depth_contract(group, version, entry, scope)
            from tools.all_batch import family as all_family
            group = all_family(version, entry)
            if group and status != 'MISSING':
                status, scope = _all_contract(group, version, entry, scope)
            from tools.finish_batch import family as finish_family
            if selected := finish_family(version,entry):
                if status != 'PARTIAL' or selected != group:
                    raise ValueError(entry['entry_id'])
                status, scope = _finish_contract(selected,version,entry,scope)
            from tools.gap_batch import family as gap_family
            if selected := gap_family(version,entry):
                if status != 'PARTIAL':
                    raise ValueError(entry['entry_id'])
                status, scope = _gap_contract(selected,version,entry,scope)
            receiver, _, member = entry['name'].partition('.')
            if status != 'MISSING' and drawing_method(catalog, receiver, member):
                scope += ' · вызов через объект'
            suffix = entry['entry_id'].partition(':overload:')[2]
            rows[version].append((entry['name'], suffix or '—', status, scope))
    from tools import remainder, wiki_review
    from tools.historical_review import review
    evidence = wiki_review.verify()
    remainder.apply(rows, evidence.copy())
    review(rows, evidence)
    from tools import contract_review
    contract_review.review(rows, evidence)
    return rows, availability


def render():
    from tools.wiki_review import summary
    rows, availability = matrix()
    lines = ['# Покрытие функций Pine в OpenPine', '',
             'Статическая матрица исторического профиля. Источник строк — [закреплённый bundle](../spec/lock.json).',
             'Номер перегрузки берётся из её ID внутри версии, `—` обозначает запись без отдельного номера.',
             '`FULL` означает проверенный полный контракт по закреплённому описанию, `PARTIAL` — реализованный срез,',
             '`MISSING` — отсутствие совпадающего допуска, `N/A` — отсутствие функции в закреплённой версии.',
             'Актуальная приёмка и её SHA указаны в [матрице семантики](SEMANTIC_COVERAGE.md).',
             'Сверка с исполнением TradingView учитывается отдельно.',
             'Пометка «вызов через объект» указывает на [методную форму графической операции](METHODS.md#методы-графических-объектов).', '',
             summary(rows), '',
             '| Pine | FULL | PARTIAL | MISSING |', '| --- | ---: | ---: | ---: |']
    for version, entries in rows.items():
        counts = Counter(row[2] for row in entries)
        lines.append(f"| v{version} | {counts['FULL']} | {counts['PARTIAL']} | {counts['MISSING']} |")
    for version, entries in rows.items():
        lines.extend(('', f'## Pine v{version}', '', '| Функция | Перегрузка | Статус | Граница |', '| --- | ---: | --- | --- |'))
        lines.extend(f'| `{name}` | {overload} | {status} | {scope} |' for name, overload, status, scope in entries)
    lines.extend(('', '## Недоступность по версиям', '', '| Функция | N/A |', '| --- | --- |'))
    for name, versions in sorted(availability.items()):
        absent = set(rows) - versions
        if absent:
            lines.append(f'| `{name}` | ' + ', '.join(f'v{version}' for version in sorted(absent)) + ' |')
    lines.extend(('', '## Дополнительные сигнатуры', '',
                  'В v5–v6 также допущен вертикальный градиент между двумя `hline`.',
                  'Эта сигнатура подтверждена материалами TradingView и учитывается отдельно от строк закреплённого справочника.',
                  '[ADR 0032](adr/0032-gradient-fill.md)'))
    from packages.contracts.drawing_objects import ALL_KINDS
    lines.extend(('', '## Переменные графических объектов', '',
                  '| Переменная | v1–v4 | v5–v6 | Граница |',
                  '| --- | --- | --- | --- |'))
    for name in sorted(ALL_KINDS):
        lines.append(f'| `{name}` | N/A | PARTIAL | [Снимок живых ID, чтение и перебор](DRAWING_OBJECTS.md) |')
    lines.extend(('', '## Встроенные переменные объёма', '',
                  '| Переменная | Pine | Статус | Граница |', '| --- | --- | --- | --- |'))
    for version in rows:
        for name, _, is_reference in volume_apis(version):
            if is_reference:
                prefix = 'ta.' if version >= 5 else ''
                lines.append(f'| `{prefix}{name}` | v{version} | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |')
    from packages.contracts.chart_clock import VERSIONS as CHART_CLOCK_VERSIONS
    lines.extend(('', '## Встроенные переменные границ графика', '',
                  '| Переменная | Pine | Статус | Граница |',
                  '| --- | --- | --- | --- |'))
    for name, since in sorted(CHART_CLOCK_VERSIONS.items()):
        lines.append(f'| `{name}` | v{since}–v6 | PARTIAL | [Профиль](CHART_CLOCK.md) |')
        lines.append(f'| `{name}` | v1–v{since - 1} | N/A | — |')
    from packages.contracts.session_flags import VERSIONS as SESSION_FLAG_VERSIONS
    lines.extend(('', '## Флаги торговой сессии инструмента', '',
                  '| Переменная | Pine | Статус | Граница |', '| --- | --- | --- | --- |'))
    for name, since in sorted(SESSION_FLAG_VERSIONS.items()):
        lines.append(f'| `{name}` | v{since}–v6 | PARTIAL | [Профиль UTC 24×7](SESSION_FLAGS.md) |')
        lines.append(f'| `{name}` | v1–v{since - 1} | N/A | — |')
    from packages.contracts.execution_time import SINCE, TIMENOW
    lines.extend(('', '## Время исполнения', '',
                  '| Переменная | Pine | Статус | Граница |', '| --- | --- | --- | --- |',
                  f'| `{TIMENOW}` | v{SINCE}–v6 | PARTIAL | [Закреплённые часы истории и события replay](EXECUTION_TIME.md) |',
                  f'| `{TIMENOW}` | v1–v{SINCE - 1} | N/A | — |'))
    from packages.contracts.visible_range import FIELDS as VISIBLE_RANGE_FIELDS, SINCE as VISIBLE_RANGE_SINCE
    lines.extend(('', '## Видимый диапазон графика', '',
                  '| Переменная | Pine | Статус | Граница |', '| --- | --- | --- | --- |'))
    for name in VISIBLE_RANGE_FIELDS:
        lines.append(f'| `{name}` | v{VISIBLE_RANGE_SINCE}–v6 | PARTIAL | [Исторический снимок](VISIBLE_RANGE.md) |')
        lines.append(f'| `{name}` | v1–v{VISIBLE_RANGE_SINCE - 1} | N/A | — |')
    lines.extend(('', '## Инвентарь сценариев', '', 'Здесь указаны ожидаемые исходы по файлам сценариев.', '',
                  '| Профиль | Исполнения | Ожидаемые отказы |', '| --- | ---: | ---: |'))
    for path in sorted((ROOT/'conformance').glob('*/cases.json')):
        counts = Counter(case['expected']['status'] for case in read_json(path)['cases'])
        link = path.relative_to(ROOT).as_posix()
        lines.append(f"| [{path.parent.name}](../{link}) | {counts['executed']} | {counts['rejected']} |")
    return ('\n'.join(lines) + '\n').encode('utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args(argv)
    raw = render()
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_bytes() != raw:
            raise SystemExit('Static function coverage is stale. Run python -m tools.semantic_matrix.')
    else:
        OUTPUT.write_bytes(raw)
    print('Static function coverage verified.')


if __name__ == '__main__':
    main()
