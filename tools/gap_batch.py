"""Exact implementation gaps of the 111c2b56 matrix."""

SCOPE = {
    (1, 'security', '—'): 'context',
    (2, 'security', '—'): 'context',
    (3, 'security', '0'): 'context',
    (3, 'strategy.exit', '0'): 'strategy',
    (4, 'random', '0'): 'random',
    (4, 'security', '0'): 'context',
    (4, 'strategy', '0'): 'strategy',
    (4, 'strategy.close', '0'): 'strategy',
    (4, 'strategy.close_all', '0'): 'strategy',
    (4, 'strategy.exit', '0'): 'strategy',
    (4, 'study', '0'): 'context',
    (5, 'indicator', '0'): 'context',
    (5, 'library', '0'): 'random',
    (5, 'math.random', '0'): 'random',
    (5, 'matrix.new<type>', '0'): 'text',
    (5, 'request.security', '0'): 'context',
    (5, 'request.security_lower_tf', '0'): 'context',
    (5, 'str.match', '0'): 'text',
    (5, 'str.match', '1'): 'text',
    (5, 'strategy', '0'): 'strategy',
    (5, 'strategy.close', '0'): 'strategy',
    (5, 'strategy.close_all', '0'): 'strategy',
    (5, 'strategy.close_all', '1'): 'strategy',
    (5, 'strategy.exit', '0'): 'strategy',
    (6, 'indicator', '0'): 'context',
    (6, 'library', '0'): 'random',
    (6, 'math.random', '0'): 'random',
    (6, 'matrix.new<type>', '0'): 'text',
    (6, 'request.security', '0'): 'context',
    (6, 'request.security_lower_tf', '0'): 'context',
    (6, 'str.match', '0'): 'text',
    (6, 'str.match', '1'): 'text',
    (6, 'strategy', '0'): 'strategy',
    (6, 'strategy.close', '0'): 'strategy',
    (6, 'strategy.close_all', '0'): 'strategy',
    (6, 'strategy.exit', '0'): 'strategy',
}


def family(version, row):
    if row['category'] == 'functions':
        suffix = row['entry_id'].partition(':overload:')[2] or '—'
        return SCOPE.get((version, row['name'], suffix))
