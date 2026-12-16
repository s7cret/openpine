"""Budgeted fraction-free integer and floating-point pivoted elimination."""
from math import frexp, isfinite, ldexp
from sys import float_info

from .history_memory import Allocation


def pivot_row(a, start, column):
    return max(range(start,len(a)),key=lambda i:abs(a[i][column]))


def eliminate(e, node, matrix):
    rows, cols = matrix.rows, matrix.columns
    determinant = node.operation == 'det'
    integer = matrix.element == 'int'
    if determinant and rows != cols:
        e.heap.error('MATRIX_SHAPE', 'Determinant requires a square matrix.', node)
    charge = lambda n: e.work.charge(node, e.cancelled, n)
    charge(1)
    if not rows or not cols:
        return (1 if integer else 1.0) if determinant else 0

    count = rows * cols
    charge(count)
    if None in matrix.items:
        return None
    scratch = Allocation(e.heap.account) if e.heap.account is not None else None
    label = e.heap.owner + ' / elimination'
    try:
        if scratch:
            scratch.reserve(count, label, 'array_cell')
            scratch.reserve(rows, label, 'array_object')
        if not integer and rows == cols == 2:
            # One exact difference avoids cancellation in the rounded pivot
            # ratio. Binary64 products have bounded numerator/denominator sizes.
            from fractions import Fraction
            charge(8)
            if scratch:
                scratch.reserve(8192, label, 'byte')
            a, b, c, d = map(Fraction, matrix.items)
            difference = a*d - b*c
            if not determinant:
                # Preserve the numerical rank threshold independently of
                # row/column scaling. Compare exact products to avoid overflow.
                scale = max(abs(a*d),abs(b*c))
                tolerance = Fraction(2*float_info.epsilon) * scale
                return 2 if abs(difference) > tolerance else int(any(matrix.items))
            try:
                return float(difference)
            except OverflowError:
                e.heap.error('MATRIX_NUMERIC','Determinant exceeds the floating-point range.',node)
        a = [matrix.items[i:i+cols] for i in range(0,count,cols)]
        threshold = 0
        if not integer and not determinant:
            # Equilibrate independent rows and columns before comparing
            # pivots. A single global scale can erase a small unit axis.
            charge(4*count)
            if scratch:
                scratch.reserve(rows, label, 'array_cell')
            scales = [max(map(abs, row)) for row in a]
            for j in range(cols):
                # The smaller column of [[1e200,1e-200],[1e200,0]]
                # disappears if divided by the row maximum in binary64.
                # Compare exponents first and apply a shared column shift.
                shift = None
                for row, scale in zip(a, scales):
                    if row[j]:
                        exp = frexp(row[j])[1] - frexp(scale)[1]
                        shift = exp if shift is None else max(exp, shift)
                if shift is None:
                    continue
                for row, scale in zip(a, scales):
                    if row[j]:
                        x, exp = frexp(row[j])
                        y, base = frexp(scale)
                        row[j] = ldexp(x/y, exp-base-shift)
                maximum = max(abs(row[j]) for row in a)
                for row in a:
                    row[j] /= maximum
            threshold = max(rows,cols) * float_info.epsilon

        rank, sign, previous = 0, 1, 1
        mantissa, exponent = 1.0, 0
        bits = 64
        reserved_width = 0
        for col in range(cols):
            if not integer and not determinant:
                # A tiny leading column can amplify earlier rounding errors
                # into a spurious final pivot. Rank permits column swaps.
                charge((rows-rank)*(cols-col))
                selected, column = max(((i,j) for i in range(rank,rows)
                                        for j in range(col,cols)),
                                       key=lambda ij: abs(a[ij[0]][ij[1]]))
                if abs(a[selected][column]) <= threshold:
                    break
                if column != col:
                    charge(rows-rank)
                    for i in range(rank,rows):
                        row = a[i]
                        row[col], row[column] = row[column], row[col]
            else:
                charge(rows-rank)
                selected = pivot_row(a,rank,col)
            pivot = a[selected][col]
            if abs(pivot) <= threshold:
                if determinant:
                    return 0 if integer else 0.0
                continue
            if selected != rank:
                a[rank], a[selected] = a[selected], a[rank]
                sign = -sign
            if determinant and not integer:
                fraction, shift = frexp(pivot)
                mantissa, adjust = frexp(mantissa * fraction)
                exponent += shift + adjust
            # At this stage, integer coefficients occupy at most 'bits' bits.
            # Reserve space for retained coefficients and the wide multiply/subtract
            # temporaries before performing any big-integer operation.
            limbs = (bits+29)//30
            if integer and scratch and rank+1 < rows and col+1 < cols:
                width = (2*bits+8)//8
                if width > reserved_width:
                    scratch.resize((count+4)*width,label,'byte')
                    reserved_width = width
            next_bits = 1
            for i in range(rank+1,rows):
                row = a[i]
                factor = row[col] if integer else row[col]/pivot
                row[col] = 0
                charge(1 + (cols-col-1)*(limbs*limbs if integer else 1))
                for j in range(col+1,cols):
                    if integer:
                        row[j] = (pivot*row[j] - factor*a[rank][j]) // previous
                        next_bits = max(next_bits,row[j].bit_length())
                    else:
                        row[j] -= factor*a[rank][j]
                        if not isfinite(row[j]):
                            e.heap.error('MATRIX_NUMERIC','Nonfinite elimination intermediate.',node)
            previous = pivot
            bits = max(next_bits,previous.bit_length()) if integer else 0
            rank += 1
            if rank == rows:
                break
        if not determinant:
            return rank
        if integer:
            value = sign * previous
            if not -(2**63) <= value < 2**63:
                e.heap.error('MATRIX_NUMERIC','Determinant exceeds signed int64.',node)
            return value
        try:
            return ldexp(sign * mantissa,exponent)
        except OverflowError:
            e.heap.error('MATRIX_NUMERIC','Determinant exceeds the floating-point range.',node)
    finally:
        if scratch:
            scratch.close()
