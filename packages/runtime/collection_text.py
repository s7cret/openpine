"""Bounded text snapshots of scalar collections at the point of observation."""
from packages.contracts.scalar_functions import ScalarError, invoke
from packages.contracts.script_strings import length_limit
from .matrices import MatrixRef, object as matrix_object


def snapshot(evaluation, node, ref, *mask):
    if ref is None:
        return 'NaN'
    heap = evaluation.heap
    budget = evaluation.scalar_budget
    matrix = isinstance(ref, MatrixRef)
    obj = matrix_object(heap, ref, node) if matrix else heap.object(ref, node)
    rows, cols = (obj.rows, obj.columns) if matrix else (1, len(obj.items))
    limit = length_limit(heap.version)
    heap.charge(rows + len(obj.items), evaluation, node)
    try:
        # Reserve separators before materialising even an empty N x 0 matrix.
        size = max(0, rows - 1) + rows * (2 + 2 * max(0, cols - 1))
        budget.output(size, limit=limit)
        lines = []
        for i in range(rows):
            cells = []
            for j in range(cols):
                value = obj.items[i * cols + j]
                if mask == ('format.mintick',) and value is not None:
                    from .environment import rounded_price
                    if evaluation.environment is None or evaluation.environment.instrument is None:
                        heap.error('ENVIRONMENT_METADATA', 'Tick formatting requires pinned instrument metadata.',node)
                    text = format(rounded_price(value,evaluation.environment.instrument.mintick),'f')
                else:
                    text = (value if type(value) is str else
                            invoke('scalar.tostring.format' if mask else 'scalar.tostring',
                                   (value, *mask), budget, heap.version,script=True))
                size += len(text)
                if size > limit:
                    raise ScalarError('Collection text exceeds the string budget.')
                budget.charge(len(text))
                cells.append(text)
            lines.append('[' + ', '.join(cells) + ']')
        return '\n'.join(lines) or '[]'
    except ScalarError as error:
        heap.error('SCALAR_LIMIT', str(error), node)
