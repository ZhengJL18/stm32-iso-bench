"""Read only the two int16 tables. Independently integrate in x instead of time."""
import ast
import math
from pathlib import Path
import re

HEADER = Path(__file__).resolve().parents[1]/'modules/rm_ballistics_c18_lut_v2.h'
GRID = (5, 9, 12)
DRAG = 0.5 * 1.225 * 0.47 * math.pi * 0.02**2 / 0.0027


def table(text, name):
    expr = (r'\bstatic\s+const\s+int16_t\s+' + re.escape(name) +
            r'\s*\[\s*5\s*\]\s*\[\s*9\s*\]\s*\[\s*12\s*\]\s*=\s*(\{[0-9,\s{}+-]*\})\s*;')
    rows = re.findall(expr, text)
    if len(rows) != 1:
        raise ValueError(f'{name} missing, malformed or duplicated')
    grid = ast.literal_eval(rows[0].replace('{','[').replace('}',']'))

    def walk(node, shape):
        if not shape:
            if type(node) is not int or not -32768 <= node <= 32767:
                raise ValueError(f'{name} invalid int16')
            return [node]
        if not isinstance(node, list) or len(node) != shape[0]:
            raise ValueError(f'{name} wrong dimensions')
        return [x for row in node for x in walk(row, shape[1:])]

    return walk(grid, GRID)


def read(text=None):
    if text is None:
        text = HEADER.read_text(encoding='utf-8')
    p = table(text, 'RM_BAL2_PITCH_CDEG')
    t = table(text, 'RM_BAL2_TOF_0P1MS')
    if max(p) > 4500 or min(t) <= 0:
        raise ValueError('LUT exceeds +45 deg or contains invalid flight time')
    return p, t


def at_x(v0, angle_deg, x, k=DRAG, steps=96):
    """Quadratic drag without spin. State (horizontal speed u, slope p, height z, time t).
    du/dx = -k*u*sqrt(1+p^2), dp/dx = -g/u^2. No interpolation at the end.
    """
    def rhs(u, p):
        return -k*u*math.hypot(1., p), -9.80665/(u*u), p, 1./u
    a = math.radians(angle_deg)
    u, p, z, t = v0*math.cos(a), math.tan(a), 0., 0.
    h = x/steps
    for _ in range(steps):
        a1, b1, c1, d1 = rhs(u, p)
        a2, b2, c2, d2 = rhs(u+h*a1/2, p+h*b1/2)
        a3, b3, c3, d3 = rhs(u+h*a2/2, p+h*b2/2)
        a4, b4, c4, d4 = rhs(u+h*a3, p+h*b3)
        u += h*(a1+2*(a2+a3)+a4)/6
        p += h*(b1+2*(b2+b3)+b4)/6
        z += h*(c1+2*(c2+c3)+c4)/6
        t += h*(d1+2*(d2+d3)+d4)/6
    return z, t


def residuals():
    pitches, times = read()
    for i, (angle, tof) in enumerate(zip(pitches, times)):
        iv, rem = divmod(i, 108)
        ix, iz = divmod(rem, 12)
        v, x, dz = 13.0+1.5*iv, 1.5+0.1*ix, -0.15+0.1*iz
        z, t = at_x(v, angle/100, x)
        yield (v, x, dz, angle/100, tof/10000, (z-dz)*1000, (t-tof/10000)*1000)


if __name__ == '__main__':
    p, t = read()
    rows = list(residuals())
    print(len(p), 'grid nodes, pitch deg', min(p)/100, max(p)/100)
    for idx in (5,6):
        print('worst', max(rows, key=lambda r: abs(r[idx])))
