"""Independent fixtures for versioned casts, missing values and RGBA channels."""

import argparse
from itertools import batched

from packages.contracts.wire import canonical, read_json
from tools.scalar_color_contracts import CHANNELS, result_type, source_rows
from tools.specification import ROOT


DIRECTORY = 'conformance/scalar-colors'
CASES = DIRECTORY + '/cases.json'
TITLE = 'Scalar and color contracts'
LITERALS = {'int': '3', 'float': '-12.75', 'bool': 'true', 'color': '#12345680', 'string': '"pine"'}
ALTERNATES = {'int': '9', 'float': '9.5', 'bool': 'false', 'color': '#FEDCBA00', 'string': '"other"'}
VALUES = {'int': 3, 'float': -12.75, 'bool': 1, 'color': 1, 'string': 1}
CHANNEL_VALUES = {'color.r': 18., 'color.g': 52., 'color.b': 86., 'color.t': 100 * 127 / 255}
SETUP = ''.join(
    f'in_{base} = input.{base}({literal})\n'
    f'series_{base} = bar_index>=0 ? {literal} : {ALTERNATES[base]}\n'
    for base, literal in LITERALS.items()
) + ''.join(
    f'sparse_{base} = bar_index%2==0 ? na : series_{base}\n'
    for base in ('int', 'float', 'color')
)
V5_BOOL_SPARSE = 'sparse_bool = bar_index%2==0 ? na : series_bool\n'


def pine(version, body, setup=''):
    return f'//@version={version}\nindicator("{TITLE}")\n' + setup + body


def output(title, base, values):
    return {'title': title, 'type': base, 'values': values}


def checkpoint_body(version):
    red,rgba = (300,'#FF223380') if version == 6 else (17,'#11223380')
    return (
        f'paint = input.color(color.rgb({red},34,51,50))\n'
        'sample = bar_index%2==0 ? na : close\n'
        'tint = bar_index%2==0 ? na : paint\n'
        'plot(fixnan(source=sample),"last")\n'
        'plot(close,"shade",color=fixnan(source=tint))\n',
        [None,rgba,rgba,rgba],
    )


def witness(row, index, *, named, omit_default=False):
    """Choose one exact qualifier and a hand-computed result for an archive row."""
    name = row['name']
    qual, base = result_type(row).qualifier, result_type(row).base
    slot_type = ('float' if name == 'int' else 'int' if name in ('float', 'color.rgb') else
                 'color' if name in CHANNELS or name == 'color.new' else
                 'float' if name == 'na' else base)
    slot = {'const': LITERALS[slot_type], 'input': f'in_{slot_type}',
            'simple': 'sample', 'series': f'series_{slot_type}'}[qual]
    params = [p['name'] for p in row['parameters']]
    arguments = {'x': slot, 'source': slot, 'replacement': LITERALS[base], 'color': slot,
                 'red': slot, 'green': '52', 'blue': '86', 'transp': '0'}
    value = VALUES[base]
    goal = LITERALS.get(base)
    if name == 'int':
        value = -12
    elif name == 'float':
        value = 3.
    elif name == 'na':
        if qual == 'series':
            arguments['x'] = 'sparse_float'
        value = 0
    elif name in CHANNELS:
        value = CHANNEL_VALUES[name]
    elif name == 'color.new':
        goal = '#123456FF'
    elif name == 'color.rgb':
        goal = '#033456FF'
        if omit_default:
            params.remove('transp')
    elif name == 'color.from_gradient':
        arguments.update(value='close',bottom_value='10.',top_value='20.',
                         bottom_color='#12345680',top_color='#12345680')
    elif name in ('nz', 'fixnan'):
        if qual == 'series':
            arguments['source'] = f'sparse_{base}'
        if omit_default:
            params.remove('replacement')
    example_values = [value] * 4
    if qual == 'series' and name in ('na','nz','fixnan'):
        missing = 1 if name == 'na' else 0 if base in ('bool','color') or name == 'nz' else None
        if name == 'fixnan':
            example_values[0] = missing
        if name == 'na' or name == 'nz' and 'replacement' not in params:
            example_values[::2] = [missing] * 2
    if named:
        arguments_text = ','.join(f'{key}={arguments[key]}' for key in reversed(params))
    else:
        arguments_text = ','.join(arguments[key] for key in params)
    call = f'{name}({arguments_text})'
    label = name + '/' + row['entry_id'].rsplit(':',1)[-1]
    if omit_default:
        label += '/default'
    stem = f'probe_{index}'
    comparison = ' ? 1 : 0' if base == 'bool' else f' == {goal} ? 1 : 0' if base in ('color','string') else ''
    if qual == 'simple':
        body = (f'{stem}(simple {slot_type} sample) =>\n    result = {call}\n    result{comparison}\n'
                f'plot({stem}({LITERALS[slot_type]}),"{label}")\n')
    else:
        body = f'{stem} = {call}\nplot({stem}{comparison},"{label}")\n'
    plot_type = base if base in ('int','float') else 'int'
    if plot_type == 'float':
        example_values = [None if value is None else float(value) for value in example_values]
    return body, output(label, plot_type, example_values), qual


def fixtures():
    files, cases = {}, []
    bars = (ROOT/'conformance/functions/fixed.json').read_bytes()
    files[f'{DIRECTORY}/bars.json'] = bars

    def case(version, name, body, expected, setup=''):
        filename = f'v{version}-{name}.pine'
        files[f'{DIRECTORY}/{filename}'] = pine(version, body, setup).encode()
        cases.append(dict(case_id=f'v{version}-{name}',language_version=version,source=filename,bars='bars.json',
                          expected=expected,numeric_tolerance={'absolute':1e-14,'relative':1e-14}))

    def executed(outputs, qualifiers):
        return dict(status='executed',title=TITLE,shorttitle='',overlay=False,
                    observation_count=4,qualifiers=qualifiers,outputs=outputs)

    snapshot = ROOT/read_json(ROOT/'spec/lock.json')['snapshot']
    for version in (5,6):
        rows = source_rows(read_json(snapshot/f'reference/v{version}.json')['entries'])
        probes = [witness(row,i,named=i%2==1) for i,row in enumerate(rows)]
        for i,row in enumerate(rows,len(probes)):
            if row['name'] == 'color.rgb' or version == 6 and row['name'] == 'nz':
                probes.append(witness(row,i,named=True,omit_default=True))
        for group, chunk in enumerate(batched(probes,18),1):
            case(version, f'overloads-{group}', ''.join(item[0] for item in chunk),
                 executed([item[1] for item in chunk],[item[2] for item in chunk]),
                 SETUP + (V5_BOOL_SPARSE if version == 5 else ''))
        body,colors = checkpoint_body(version)
        paint = dict(output('shade','float',[10.,20.,30.,40.]),colors=colors,linewidth=1,style='line')
        case(version,'fixnan-checkpoint',body,executed([
            output('last','float',[None,20.,20.,40.]),paint],['series','series']))
    for name in ('na','nz','fixnan'):
        code = 'NO_MATCHING_OVERLOAD' if name == 'fixnan' else 'ARGUMENT_TYPE'
        case(6, f'{name}-bool',f'plot({name}(close>open) ? 1 : 0)\n',
             dict(status='rejected',category='LANGUAGE_INVALID',code=code))
    corpus = dict(schema_version='openpine.conformance.cases.1',implementation_profile_id='openpine.historical-bars.1',
                  rule_refs=[],assertion_refs=[],cases=cases,oracle=dict(kind='independent_manual_expectations',
                  external_pine_execution=False,basis='Pinned scalar signatures, manual RGBA bytes, truth values and typed missing observations.'))
    files[CASES] = canonical(corpus) + b'\n'
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    check = parser.parse_args().check
    for name, value in fixtures().items():
        path = ROOT/name
        if check:
            assert path.read_bytes() == value, name
        else:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(value)
    print('Scalar and color conformance fixtures verified.')


if __name__ == '__main__':
    main()
