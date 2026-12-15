"""Rebuild one historic chart window from a target and its dataoffset column.

The archive describes a chart operation, not a public Pine parameter. The
caller must supply both columns explicitly. Both input rows and output indexes
are zero-based from the start of the complete chart, never viewport-relative.
"""

import math


def dataoffset_window(rows, target, offsets, count, start=0, limit=2000):
    """Project ordered (index, time, output_id, scalar) rows using O(limit) space.

    The caller can stream series_rows(..., presentation=False). A late sample
    can erase a previously written point anywhere in the requested window, so
    the entire source, including the prefix and suffix, must be supplied.
    """
    if (type(count) is not int or count < 0 or type(start) is not int or start < 0
            or type(limit) is not int or not 1 <= limit <= 5000 or target == offsets):
        raise ValueError('Invalid dataoffset window or columns.')
    end = min(start + limit, count)
    result = [None] * max(0, end - start)
    previous = anchor = None
    pair = {}
    expected = 0
    for index, _, site, value in rows:
        if site not in (target, offsets):
            continue
        if (type(index) is not int or index != expected or index >= count or site in pair
                or value is not None and (type(value) not in (int, float) or not math.isfinite(value))):
            raise ValueError('Invalid dataoffset source row.')
        pair[site] = value
        if len(pair) < 2:
            continue
        sample, shift = pair[target], pair[offsets]
        pair.clear()
        expected += 1
        if shift is None or shift >= -0.5:
            continue
        # Math.round ties go toward positive infinity, unlike Python round().
        low = math.floor(shift)
        pos = index + low + int(shift - low >= 0.5)
        if previous is not None:
            last, middle = previous
            if pos == last:
                continue
            if start <= pos < end:
                result[pos - start] = sample
            # The JS comparison coerces null to 0, but stores the original
            # value (including null) in the target column.
            current = sample if sample is not None else 0
            if anchor is not None and (anchor <= middle <= current or anchor >= middle >= current):
                if start <= last < end:
                    result[last - start] = None
            else:
                anchor = middle
        previous = (pos, sample if sample is not None else 0)
    if expected != count or pair:
        raise ValueError('Incomplete dataoffset columns.')
    return tuple(result)
