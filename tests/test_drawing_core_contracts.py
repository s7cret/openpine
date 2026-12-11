"""Call and saved artifact witnesses for all pinned v5/v6 drawing overloads."""
from collections import Counter
from dataclasses import asdict
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError, ValueType
from packages.contracts.model import CallIR
from packages.execution.artifacts import export_program, import_program
from packages.execution.session import Session
from packages.marketdata import read_bars
from tools.drawing_core_contracts import source_rows
from tools.specification import ROOT


SETUP = """indicator("Drawing contract")
var line guide = line.new(0, 10, 3, 16)
var line other = line.new(0, 5, 3, 9)
var label tag = label.new(0, 4, "initial")
var linefill area = linefill.new(guide, other, color.blue)
chart.point a = chart.point.from_index(0, 10)
chart.point b = chart.point.from_index(3, 16)
"""
OBJECTS = {'line': 'guide', 'label': 'tag', 'linefill': 'area'}
VALUES = dict(x='2', y='8.0', x1='0', y1='8.0', x2='3', y2='12.0',
              first_point='a', second_point='b', point='b', line1='guide', line2='other',
              text='"summary"', tooltip='"hint"', xloc='xloc.bar_index', yloc='yloc.price',
              extend='extend.right', color='color.red', width='2', force_overlay='true',
              textcolor='color.white', size='size.small', textalign='text.align_right',
              text_font_family='font.family_monospace', text_formatting='text.format_bold + text.format_italic')


class DrawingCoreContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.bars = read_bars(ROOT / 'conformance/linefills/bars.json')

    def test_pinned_drawing_core_overloads_round_trip(self):
        session = self.session
        for version in (5, 6):
            rows = source_rows(session.snapshot.references[version]['entries'])
            self.assertEqual(Counter(row['name'].partition('.')[0] for row in rows),
                             {'line': 22, 'label': 21 if version == 5 else 22, 'linefill': 5})
            for form in ('positional', 'named', 'method'):
                sources, expected = [], []
                for row in rows:
                    family, _, name = row['name'].partition('.')
                    if form == 'method' and name == 'new':
                        continue
                    names = tuple(p['name'] for p in row['parameters'])
                    values = dict(VALUES, id=OBJECTS[family],
                                  style='line.style_dotted' if family == 'line' else 'label.style_label_left')
                    if form == 'method':
                        arguments = ', '.join(values[key] for key in names[1:])
                        source = f'{values["id"]}.{name}({arguments})'
                    else:
                        arguments = ', '.join(f'{key}={values[key]}' for key in reversed(names)) if form == 'named' else (
                            ', '.join(values[key] for key in names))
                        source = f'{row["name"]}({arguments})'
                    sources.append(source)
                    expected.append((row, names))
                program = session.compile(f'//@version={version}\n' + SETUP + '\n'.join(sources), 'drawing-core.pine')
                saved = import_program(export_program(program))
                session.validate_program(saved)
                for node, (row, names) in zip(saved.statements[-len(expected):], expected, strict=True):
                    with self.subTest(version=version, form=form, entry=row['entry_id']):
                        self.assertIsInstance(node, CallIR)
                        name = row['name']
                        self.assertEqual(node.operation, self.operation(name, names))
                        result, = row['result_type_spellings']
                        qualifier, _, base = result.partition(' ')
                        self.assertEqual(node.value_type, ValueType(base or result, qualifier if base else 'const'))
                        bound = tuple(arg.parameter_id.rsplit('.', 1)[-1] for arg in node.arguments)
                        self.assertEqual(bound, names)
                        self.assertEqual(tuple(bound[i] for i in node.evaluation_order),
                                         names[::-1] if form == 'named' else names)

    def test_drawing_constructor_and_setter_appearance_survives_copy(self):
        for version in (5, 6):
            with self.subTest(version=version):
                body = """indicator("Style witness")
var line segment = line.new(0, 5, 3, 7, xloc.bar_index, extend.none, color.red, line.style_dotted, 2, true)
var label tag = label.new(0, 5, "before", xloc.bar_index, yloc.price, color.red, label.style_label_left,
     color.white, size.small, text.align_center, "before", font.family_default, true)
var linefill area = linefill.new(segment, line.new(0, 1, 3, 1, force_overlay=true), color.blue)
if bar_index == 0
    segment.set_extend(extend.both)
    segment.set_style(line.style_arrow_right)
    segment.set_width(4)
    segment.set_color(#12345680)
    tag.set_style(label.style_label_up)
    tag.set_color(#34567880)
    tag.set_textcolor(#ABCDEF)
    tag.set_textalign(text.align_right)
    tag.set_text_font_family(font.family_monospace)
    tag.set_tooltip("after")
    tag.set_text("after")
    area.set_color(#2468AC80)
"""
                if version == 6:
                    body += '    tag.set_size(close > 8 ? 13 : 11)\n    tag.set_text_formatting(text.format_bold + text.format_italic)\n'
                else:
                    body += '    tag.set_size(size.large)\n'
                body += '    segment.copy()\n    tag.copy()\n'
                program = self.session.compile(f'//@version={version}\n' + body, 'drawing-style-core.pine')
                result = self.session.execute(import_program(export_program(program)), data=self.bars)
                expected_line = dict(x1=0, y1=5., x2=3, y2=7., extend='both', xloc='bar_index',
                                     color='#12345680', style='arrow_right', width=4, force_overlay=True)
                expected_label = dict(x=0, y=5., text='after', xloc='bar_index', color='#34567880', style='up',
                                      textcolor='#ABCDEFFF', size=13 if version == 6 else 'large', yloc='price',
                                      textalign='right', tooltip='after', text_font_family='monospace',
                                      text_formatting=3 if version == 6 else 0, force_overlay=True)
                self.assertEqual([asdict(result.lines[index]) for index in (0, 2)],
                                 [dict(id=identity, **expected_line) for identity in (1, 3)])
                self.assertEqual([asdict(label) for label in result.labels],
                                 [dict(id=identity, **expected_label) for identity in (1, 2)])
                self.assertEqual([asdict(fill) for fill in result.linefills],
                                 [dict(id=1, line1=1, line2=2, color='#2468AC80')])

    def test_dynamic_coordinate_mode_rejects_invalid_selected_value(self):
        for version in (5, 6):
            for expression in ('guide.set_xloc(0, 3, mode)', 'label.new(0, 4, xloc=mode)'):
                with self.subTest(version=version, expression=expression):
                    program = self.session.compile(f'//@version={version}\n' + SETUP
                        + 'string mode = bar_index == 0 ? xloc.bar_index : "invalid"\n' + expression)
                    with self.assertRaises(OpenPineError) as error:
                        self.session.execute(import_program(export_program(program)), data=self.bars)
                    self.assertEqual(error.exception.diagnostic.code, 'DRAWING_XLOC')

    @staticmethod
    def operation(name, names):
        if name == 'line.new':
            return 'line.new_points_overlay' if names[0] == 'first_point' else 'line.new_overlay'
        if name == 'label.new':
            return 'label.new_points_text' if names[0] == 'point' else 'label.new_text'
        return name
