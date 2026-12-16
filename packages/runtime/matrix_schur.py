"""Real Schur blocks with accumulated transformations and column back substitution."""
from math import fsum, hypot, isfinite
from .matrix_eigen_float import EPS, MAX_STEPS, hessenberg, left, right, reflector


def rotate(rows, k, x, y):
    for row in rows:
        a, b = row[k:k+2]
        row[k], row[k+1] = x*a+y*b, x*b-y*a


def reduce(h, q, pair, work, fail):
    n = len(h)
    hessenberg(h, work, q)
    end = n-1
    steps = 0
    roots = [None]*n
    while end >= 0:
        work(n)
        start = end
        while start and h[start][start-1] != 0:
            small = EPS*(abs(h[start][start])+abs(h[start-1][start-1]))
            # Never deflate a nonzero, isolated two-by-two block by scale alone.
            if ((start < end or start > 1 and h[start-1][start-2]) and abs(h[start][start-1]) < small):
                h[start][start-1] = 0.
                break
            start -= 1
        if start == end:
            roots[end] = h[end][end]
            end -= 1
            steps = 0
            continue
        a,b = h[end-1][end-1:end+1]
        c,d = h[end][end-1:end+1]
        if start == end-1:
            r,s = pair((a,b,c,d))
            roots[start:end+1] = r,s
            if not isinstance(r, complex):
                z = r-d
                norm = hypot(z,c)
                x,y = z/norm,c/norm
                work(12*n)
                rotate(h,start,x,y)
                rotate(q,start,x,y)
                first,second = h[start:end+1]
                for i in range(n):
                    first[i],second[i] = x*first[i]+y*second[i], x*second[i]-y*first[i]
                h[start][start],h[end][end],h[end][start] = r,s,0.
            end -= 2
            steps = 0
            continue
        if steps == MAX_STEPS:
            fail('MATRIX_CONVERGENCE','Real Schur iteration limit exceeded.')
        steps += 1
        if steps % 16 == 0:
            a = d = d+abs(c)
            b = 0.
        # First column of the double-shift polynomial. Chase the resulting
        # bulge with short orthogonal reflections, retaining the full basis.
        t,u = h[start][start],h[start+1][start]
        col = [(t-a)*(t-d)-b*c+h[start][start+1]*u,
               (t+h[start+1][start+1]-a-d)*u, h[start+2][start+1]*u]
        for k in range(start,end):
            work(18*n)
            stop = min(k+3,end+1)
            if k != start:
                col = [h[i][k-1] for i in range(k,stop)]
            v = reflector(col)
            if v:
                left(h,k,v)
                right(h,k,v)
                right(q,k,v)
            if k != start:
                for i in range(k+1,stop):
                    h[i][k-1] = 0.
    return roots


def columns(h, q, roots, work, fail):
    n = len(h)
    tiny = EPS*fsum(abs(x) for row in h for x in row) / 2
    result = []
    for j,r in enumerate(roots):
        if isinstance(r, complex) and r.imag < 0:
            continue
        work(n*n)
        v = [0j]*n
        v[j] = 1.
        if isinstance(r, complex):
            # Real and imaginary components occupy adjacent output columns.
            v[j] = complex(-r.imag, r.real-h[j+1][j+1])/h[j+1][j]
            v[j+1] = 1j
        i = j-1
        while i >= 0:
            work(2*n)
            def rhs(row):
                return -sum(h[row][k]*v[k] for k in range(i+1,n))
            if i and h[i][i-1]:
                a,b = h[i-1][i-1]-r,h[i-1][i]
                c,d = h[i][i-1],h[i][i]-r
                det = a*d-b*c or tiny
                x,y = rhs(i-1),rhs(i)
                v[i-1],v[i] = (d*x-b*y)/det,(a*y-c*x)/det
                i -= 2
            else:
                v[i] = rhs(i)/(h[i][i]-r or tiny)
                i -= 1
            size = max(map(abs,v))
            if size > 1/EPS**.5:
                v = [x/size for x in v]
        work(n*n)
        vector = [sum(x*y for x,y in zip(row,v)) for row in q]
        result.append([x.real for x in vector])
        if isinstance(r,complex):
            result.append([x.imag for x in vector])
    return result


def solve(a, pair, work, fail, values_only):
    n = len(a)
    h = [row.copy() for row in a]
    q = [[float(i==j) for j in range(n)] for i in range(n)]
    roots = reduce(h,q,pair,work,fail)
    if values_only:
        return [r.real for r in roots]
    vectors = columns(h,q,roots,work,fail)
    for j,r in enumerate(roots):
        work(n*n)
        col = vectors[j]
        other = vectors[j+1 if r.imag>0 else j-1] if r.imag else col
        residual = max(abs(fsum(x*y for x,y in zip(row,col))-r.real*col[i]+r.imag*other[i])
                       for i,row in enumerate(a))
        if not isfinite(residual) or residual > 512*n*EPS*max(1.,*map(abs,col),*map(abs,other)):
            fail('MATRIX_CONVERGENCE','Schur residual exceeds the scaled tolerance.')
    return [v[row] for row in range(n) for v in vectors]
