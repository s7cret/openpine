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
            parts.append(f'[Контракт](CONTRACTS_{doc}.md)')
            entries[i] = name, suffix, status, ' · '.join(parts)
    if value_sha(sorted(baseline)) != BASELINE or admitted != ADMITTED.keys():
        raise ValueError('Contract review requires the 70 original partial rows and their reasons')
