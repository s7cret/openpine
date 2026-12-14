"""Reproduce the additive matrix profile from immutable Wiki reference records."""
import argparse
from tools.specification import ROOT
from packages.contracts.matrices import policy
from packages.contracts.wire import read_json,digest,canonical

def profile():
    lock=read_json(ROOT/'spec/lock.json');refs={v:read_json(ROOT/lock['snapshot']/f'reference/v{v}.json') for v in range(1,7)}
    return {'schema_version':'openpine.matrices-spec.1','release':'pine-matrices-20261214.1','source_lock_sha256':digest(lock),
        'versions':{str(v):{'policy':policy(v),'reference_sha256':digest(refs[v])} for v in refs},
        'evidence':{str(v):[{k:e[k] for k in ('entry_id','source_record_sha256','sources','parameters','result_type_spellings')} for e in refs[v]['entries'] if e['name'].startswith('matrix.')] for v in refs},
        'review':{'external_execution_verified':False,'primary_sources':['https://www.tradingview.com/pine-script-docs/v5/language/matrices/','https://www.tradingview.com/pine-script-docs/language/matrices/'],
            'decisions':['Matrices and methods require v5/v6; v1-v4 receive explicit MATRIX_VERSION diagnostics.',
                'Primitive int/float/bool/string/color, nominal enums, flat UDT, chart points and drawing IDs. Nested collections and matrix requests are outside scope.',
                'Numeric reductions select the element type except rank, which returns int. Mode picks the smallest tied value. Trace reads the square diagonal and propagates missing diagonal values.',
                'Arithmetic promotes mixed numeric operands to float; matrix times vector returns an array. All results use independent buffers.',
                'Square accepts any admitted matrix. Nine value predicates require numeric elements. Structural predicates require square shape except binary and zero.',
                'Stochastic requires a nonempty square matrix with each row nonnegative and summing to one after accurate float summation. Required missing values fail comparisons.',
                'Half-open submatrix creates independent slots; concat appends rows into id1 and returns its identity. Reverse rotates both axes.',
                'Sort reorders complete rows stably using the existing order tokens and missing-key bucket. V6 UDT sorting uses a closed field name/index, default zero.',
                'Kronecker products expand row-major blocks with numeric promotion. Square matrices use integer powers. Zero gives the identity. Negative powers require a nonempty matrix and a representable inverse.',
                'Binary exponentiation scans exponent bits from the most significant, rounding and range-checking each completed matrix product.',
                'Determinant and rank use partial pivoting except for the exact two-product difference for a 2x2 float determinant. Integer elimination uses exact divisions; float rank normalizes by the largest magnitude and discards pivots at or below max(rows,columns)*2^-52.',
                'Missing cells propagate to both results. The empty determinant is one; empty rank is zero. Only the determinant requires a square matrix.',
                'Inverse uses pivoted LU for float, exact elimination for int. Fractional int results and singular matrices receive distinct diagnostics. Missing cells fill the result with missing values.',
                'Float pseudoinverse uses scaled one-sided Jacobi SVD; cutoff is largest singular value times max dimension times machine epsilon. Full-rank squares reuse inverse.',
                'Integer pseudoinverse requires integral orthogonal projectors; invert the supported coordinate block exactly and scatter it into the transposed shape.',
                'Real eigensystems are sorted by increasing eigenvalue. Integer eigenvalues and primitive integer basis columns are exact. Complex spectra and incomplete eigenbases have explicit diagnostics.',
                'Dense row-major buffers share existing heap IDs and global quotas; the product cannot exceed 100000. Empty matrices retain their nonnegative signed int64 extents without allocating empty rows or columns.',
                'Only0x0 infers the opposite extent from an inserted array. Omitted vectors insert typed missing, bool false in v6.',
                'Remove defaults to the last valid index. Frozen Wiki v5 spells rows/columns, which would be out of bounds; see ADR0003.',
                'Row/col/copy/transpose have independent containers and shallow shared object or drawing references; remove returns an independent array. Drawing inventories can supply inserted values and remain read-only.',
                'Iteration snapshots shape/row count, reads an independent row immediately before each iteration, and fails next iteration after shape changes. This is a bounded interpretation.',
                'Mutations stage the whole buffer. Remove preflights the final buffer and returned vector together; existing work/memory/storage/cancellation limits apply.',
                'Matrix programs use typed-ir.18/runtime-state.11/array-heap.4 with packed UDT IDs; imported bundles and old program formats remain unchanged.'],
            'test_refs':['tests/test_matrices.py','tests/test_gap_text.py','tests/test_trading_collections.py','conformance/matrices/cases.json']}}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--check',action='store_true');a=p.parse_args(argv)
    path=ROOT/'spec/matrices-profile.json';raw=canonical(profile())+b'\n'
    if a.check:assert path.read_bytes()==raw,'Matrix profile differs.'
    else:path.write_bytes(raw)
    print('Additive matrices profile verified.')
if __name__=='__main__':main()
