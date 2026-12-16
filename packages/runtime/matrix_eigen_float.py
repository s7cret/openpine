"""Real eigenvalues of scaled matrices via orthogonal similarity transformations."""
from math import copysign, fsum, hypot, sqrt
from sys import float_info

EPS = float_info.epsilon
MAX_STEPS = 96


def reflector(values):
    length = hypot(*values)
    if length == 0:
        return None
    v = [x/length for x in values]
    v[0] += copysign(1.,v[0])
    norm = hypot(*v)
    return [x/norm for x in v]


def left(a, k, v):
    for j in range(len(a)):
        dot = 2*fsum(x*a[k+i][j] for i,x in enumerate(v))
        for i,x in enumerate(v):
            a[k+i][j] -= dot*x


def right(a, k, v):
    for row in a:
        dot = 2*fsum(x*row[k+i] for i,x in enumerate(v))
        for i,x in enumerate(v):
            row[k+i] -= dot*x


def hessenberg(a,work,q=None):
    n = len(a)
    for k in range(n-2):
        work(4*n*(n-k))
        v = reflector([a[i][k] for i in range(k+1,n)])
        if v:
            left(a,k+1,v)
            right(a,k+1,v)
            if q is not None:
                right(q,k+1,v)
        for i in range(k+2,n):
            a[i][k] = 0.


def ql(d,e,work,fail):
    """Implicit QL on a symmetric tridiagonal, with a Wilkinson shift."""
    n = len(d)
    for start in range(n):
        for _ in range(MAX_STEPS):
            work(n-start)
            end = start
            while end < n-1 and abs(e[end]) > EPS*(abs(d[end])+abs(d[end+1])):
                end += 1
            if end==start:
                break
            g = (d[start+1]-d[start])/(2*e[start])
            g = d[end]-d[start]+e[start]/(g+copysign(hypot(g,1),g))
            s = c = 1.
            p = 0.
            for i in range(end-1,start-1,-1):
                f = s*e[i]
                b = c*e[i]
                r = hypot(f,g)
                e[i+1] = r
                if r==0:
                    d[i+1] -= p
                    e[end] = 0.
                    break
                s,c = f/r,g/r
                g = d[i+1]-p
                r = (d[i]-g)*s+2*c*b
                p = s*r
                d[i+1] = g+p
                g = c*r-b
            else:
                d[start] -= p
                e[start] = g
                e[end] = 0.
        else:
            fail('MATRIX_CONVERGENCE','Symmetric QL iteration limit exceeded.')
    return d


def symmetric_roots(a,work,fail):
    h = [row.copy() for row in a]
    hessenberg(h,work)
    d = [row[i] for i,row in enumerate(h)]
    e = [h[i][i+1] for i in range(len(h)-1)]+[0.]
    return sorted(ql(d,e,work,fail),reverse=True)
