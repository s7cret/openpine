"""Account for each prior partial by version, overload and original blocker."""
from tools.remainder import REASONS
from tools.specification import value_sha

BASELINE = '47c976f6afc4cdc057e130236f574c7615f45568b3d629c5f04df9a48b391d91'
ADMITTED = {
    **{(v, 'plot', '—'): ('plot.public_offset', 'публичный offset и editable без внутреннего dataoffset')
       for v in (1, 2)},
    **{(v, 'matrix.rank', '0'): ('rank.determinant', 'ранг по независимым векторам и минорам')
       for v in (5, 6)},
    **{(2, 'strategy.risk.' + rule, '—'): ('risk.loss_boundaries', 'восстановленные value и type, денежный и процентный пределы')
       for rule in ('max_drawdown', 'max_intraday_loss')},
}
# Desktop observations complement, but never mutate, the historical snapshot.
MATRIX_DESKTOP = {
    (v, 'matrix.' + op, o): detail
    for v in (5, 6)
    for op, o, detail in (
        ('inv', '1', 'обратная с дробными элементами для целого входа'),
        ('pinv', '1', 'псевдообратная с дробными элементами для целого входа'),
        ('eigenvalues', '1', 'действительные части спектра без округления до целых'),
        *(( 'eigenvectors', o, 'вещественные столбцы, сопряжённые пары и дефектные блоки, с точностью до выбора базиса')
          for o in ('0', '1')),
    )
}
# Desktop follow-up. Key the decision by overload, not just by constructor:
# v6 style-aware Kagi has a different outstanding input requirement.
SWINGS = {
    (v, 'ticker.kagi' if v >= 5 else 'kagi', o):
        'реверс по close с фиксированным шагом, time сегмента, выдача только после подтверждения'
    for v in range(1, 7) for o in (('—',) if v <= 2 else ('0', '1') if v == 6 else ('0',))
}
DESKTOP_CASTS = {(v, 'bool', '0') for v in (5, 6)}
FOLLOWUP = {
    **{k: 'числовое преобразование, явное объявление const и проверка зависимости в месте использования'
       for k in DESKTOP_CASTS},
    **{(v, 'strategy.exit', '—'): 'частичные выходы, распределение между входами, FIFO и сопровождение'
       for v in (1, 2)},
    **SWINGS,
    **{(2, n, '—'): 'девять позиционных аргументов, включая comment перед условием'
       for n in ('strategy.entry', 'strategy.order')},
}


def desktop_detail(key):
    v, name, suffix = key
    constructor = name.removeprefix('ticker.')
    if constructor in ('kagi', 'pointfigure'):
        return ('DATA_DEPENDENCY — неизвестен фиксированный порог Desktop для ATR и PercentageLTP'
                if v == 6 else 'DATA_DEPENDENCY — неизвестен фиксированный порог Desktop для ATR')
    if constructor == 'renko':
        return ('DATA_DEPENDENCY — фиксированный шаг ATR не следует однозначно из доступного ряда'
                + (', ретроспективное выравнивание зависит от следующего кирпича' if v >= 3 else ''))
    if name == 'strategy':
        return 'SPEC_GAP — видны 23 позиции, исторические имена и значения по умолчанию восстановлены не полностью'
    if name in ('mfi', 'wpr'):
        return 'SPEC_CONFLICT — редактор отклоняет v2 и v3, в v4 функция исполняется, сохранено расширение v2'
    if name == 'request.footprint':
        return 'DATA_DEPENDENCY — распределение по строкам и доступная детализация зависят от внутрисвечных данных'
    raise ValueError(f'Unreviewed Desktop row: {key}')


DESKTOP = {
    **FOLLOWUP,
    **MATRIX_DESKTOP,
    **{(v, n, '—'): 'явный и неявный ряд, дробные плечи, правый край плато'
       for v in (1, 2) for n in ('pivothigh', 'pivotlow')},
    **{(v, n, '—' if v == 1 else '0'): 'stop-limit по оставшейся части пути OHLC'
       for v in (1, 3, 4, 5, 6) for n in ('strategy.entry', 'strategy.order')},
    **{(2, 'strategy.risk.' + rule, '—'): 'целочисленный порог и фиксированный input'
       for rule in ('max_cons_loss_days', 'max_position_size')},
    **{(v, 'matrix.is_stochastic', '0'): 'прямоугольные матрицы и допуск суммы строк'
       for v in (5, 6)},
    **{(v, 'matrix.eigenvalues', '0'): 'действительные части сопряжённых корней в порядке блоков'
       for v in (5, 6)},
}

# The v2 constructor is reconstructed. The outstanding issue is the same as v1/v3.
CHARTS = {
    'kagi': 'момент публикации подтверждённого разворота в security',
    'pointfigure': 'выбор экстремума при достижении двух порогов за бар HL',
    'renko': 'начальная сетка и округление ATR',
}
REFINED = {
    'strategy.risk.max_cons_loss_days': 'count меняется с Integer на float, правило дробных дней v2 неизвестно',
    'strategy.risk.max_position_size': 'contracts меняется с Integer на float, дробный размер v2 не установлен',
    'pivotlow': 'найден явный источник close и целые input, остаются дробные плечи и равные минимумы',
    'pivothigh': 'для v2 не подтверждены явный источник, дробные плечи и равные максимумы',
}


def review(rows, evidence):
    baseline, admitted = [], set()
    desktop = set()
    for version, entries in rows.items():
        for i, (name, suffix, status, scope) in enumerate(entries):
            if status != 'PARTIAL':
                continue
            key = version, name, suffix
            source = evidence[key]
            rules = {r['rule'] for r in source['rules']}
            parts = scope.split(' · ')
            slot, = [j for j, p in enumerate(parts) if p.partition(' — ')[0] in REASONS]
            reason = parts[slot].partition(' — ')[0]
            baseline.append((*key, reason))
            if name.startswith('strategy'):
                doc = 'STRATEGY'
            elif name == 'bool' or name.startswith('matrix.'):
                doc = 'MATH'
            elif name in ('mfi', 'wpr', 'pivothigh', 'pivotlow', 'plot'):
                doc = 'HISTORY'
            else:
                doc = 'CHARTS'
            if key in ADMITTED:
                required, parts[slot] = ADMITTED[key]
                if (reason not in ('SPEC_GAP', 'SPEC_CONFLICT') or source['conflict']
                        or required not in rules or source['status'] == 'UNKNOWN'):
                    raise ValueError(f'Unsupported admission: {key}')
                admitted.add(key)
                status = 'FULL'
            elif version == 2 and name in CHARTS:
                if 'audit.early_' + name not in rules:
                    raise ValueError(f'No early signature: {key}')
                parts[slot] = 'TV_VERIFICATION — ' + CHARTS[name]
            elif version == 2 and name in REFINED:
                parts[slot] = 'SPEC_GAP — ' + REFINED[name]
            if key not in ADMITTED:
                if key in DESKTOP:
                    if key in DESKTOP_CASTS:
                        # Keep the immutable archive contradiction visible. Desktop resolves
                        # this exact conversion only within the tested consumer contexts.
                        if (not source['conflict'] or reason != 'SPEC_CONFLICT'
                                or 'bool.numeric_qualifier' not in rules):
                            raise ValueError(f'Unexpected numeric cast evidence: {key}')
                    elif source['conflict'] or not rules or reason not in ('SPEC_GAP', 'TV_VERIFICATION'):
                        raise ValueError(f'Unsupported Desktop decision: {key}')
                    status = 'FULL'
                    parts[slot] = DESKTOP[key]
                    desktop.add(key)
                else:
                    parts[slot] = desktop_detail(key)
                if key in FOLLOWUP or status == 'PARTIAL':
                    parts.append('[Desktop](DESKTOP_34.md)')
                elif key in MATRIX_DESKTOP:
                    parts.append('[Desktop](DESKTOP_MATRICES.md)')
                else:
                    parts.append('[Desktop](DESKTOP_64.md)')
            parts.append(f'[Контракт](CONTRACTS_{doc}.md)')
            entries[i] = name, suffix, status, ' · '.join(parts)
    if desktop != DESKTOP.keys():
        raise ValueError(f'Desktop review inventory differs: {desktop ^ DESKTOP.keys()}')
    if value_sha(sorted(baseline)) != BASELINE or admitted != ADMITTED.keys():
        raise ValueError('Contract review requires the 70 original partial rows and their reasons')
