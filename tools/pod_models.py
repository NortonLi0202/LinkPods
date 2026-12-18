"""Regenerate LinkPods' original, textureless display meshes. Standard library only."""
from math import cos, sin, sqrt, pi, dist, radians
from pathlib import Path

RAW = Path(__file__).resolve().parents[1] / 'apps/android/res/raw'
WHITE, TIP, DARK, SILVER, LED = 'ceramic_white', 'silicone_tip', 'mesh_dark', 'metal_chrome', 'led_dot'


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return y*w-z*v, z*u-x*w, x*v-y*u


def unit(v):
    length = dist(v, (0, 0, 0))
    return tuple(x / length for x in v)


def direction(a, b):
    return unit(tuple(y-x for x, y in zip(a, b)))


class Model:
    def __init__(self):
        self.points = []
        self.normals = []
        self.faces = []

    def loft(self, name, rows, surface, count, material):
        """Rows run along the axis, columns around it. Bisect successive unit
        tangents so dense bevels don't bias the smooth normals towards long spans.
        A material change applies to the band leading into it.
        """
        base = len(self.points) + 1
        rings = [[surface(*row, cos(2*pi*i/count), sin(2*pi*i/count))
                  for i in range(count)] for row in rows]
        for j, ring in enumerate(rings):
            for i, p in enumerate(ring):
                self.points.append(p)
                around = direction(ring[i-1], ring[(i+1) % count])
                prev = direction(rings[j-1][i], p) if j else (0, 0, 0)
                after = direction(p, rings[j+1][i]) if j+1 < len(rows) else (0, 0, 0)
                along = tuple(a+b for a, b in zip(prev, after))
                self.normals.append(unit(cross(along, around)))
                if j:
                    a = base + (j-1)*count + i
                    b = base + (j-1)*count + (i+1) % count
                    mat = material(j) if callable(material) else material
                    self.faces.append((name, mat, (a, a+count, b)))
                    self.faces.append((name, mat, (b, a+count, b+count)))
        # Close the tiny terminal rings without duplicate pole vertices.
        for j, sign in [(0, 1), (len(rows)-1, -1)]:
            start = base + j*count
            mat = material(max(1, j)) if callable(material) else material
            for i in range(1, count-1):
                tri = (start, start+i, start+i+1)
                self.faces.append((name, mat, tri[::sign]))

    def mirror_pair(self, offset):
        for i, (x, y, z) in enumerate(self.points):
            self.points[i] = (x-offset, y, z)
        for arr in (self.points, self.normals):
            arr.extend([(-x, y, z) for x, y, z in arr])
        size = len(self.points)//2
        self.faces = [('left_'+n, m, f) for n, m, f in self.faces] + [
            ('right_'+n, m, tuple(i+size for i in reversed(f))) for n, m, f in self.faces]

    def fit_earbud(self):
        # Depth, height and width in mm, before turning the nozzles inwards.
        # https://support.apple.com/en-us/125135 (AirPods Pro 3)
        size = (27.0, 30.9, 19.2)
        scale = [mm/(max(axis)-min(axis)) for mm, axis in zip(size, zip(*self.points))]
        angle = radians(60)
        c, s = cos(angle), sin(angle)

        def turn(x, y, z):
            return c*x-s*z, y, s*x+c*z

        self.points = [turn(*(v*k for v, k in zip(p, scale))) for p in self.points]
        self.normals = [unit(turn(*(v/k for v, k in zip(n, scale)))) for n in self.normals]

    def export(self, name):
        center = tuple((min(a)+max(a))/2 for a in zip(*self.points))
        radius = max(dist(center, p) for p in self.points)
        lines = ['# LinkPods | +Y up, +Z front | one normal per vertex', 's 1']
        for point in self.points:
            lines.append('v ' + ' '.join(f'{(p-c)/radius:.6f}' for p, c in zip(point, center)))
        for normal in self.normals:
            lines.append('vn ' + ' '.join(f'{v:.6f}' for v in normal))
        obj = mat = None
        for part, kind, face in self.faces:
            if obj != part:
                obj = part
                lines.append('o ' + obj)
                mat = None
            if mat != kind:
                mat = kind
                lines.append('usemtl ' + mat)
            lines.append('f ' + ' '.join(f'{i}//{i}' for i in face))
        data = ('\n'.join(lines)+'\n').encode('ascii')
        assert 8000 <= len(self.faces) <= 25000 and len(data) < 1500000
        RAW.mkdir(parents=True, exist_ok=True)
        (RAW / (name+'.obj')).write_bytes(data)
        print(name, len(self.points), 'vertices,', len(self.faces), 'triangles,', len(data), 'bytes')


def earbuds():
    model = Model()
    # Asymmetric rings along the stem, shoulder and crown. Units are millimetres.
    profile = [
        (-22.25, -5.7, .15, .15), (-22.25, -5.7, 1.52, 1.52),
        (-22.15, -5.7, 2.14, 2.14), (-21.92, -5.7, 2.58, 2.58),
        (-21.6, -5.7, 2.83, 2.83), (-21.05, -5.7, 2.92, 2.92),
        (-20.98, -5.7, 2.88, 2.88), (-20.9, -5.7, 3.03, 3.03),
        (-20.7, -5.7, 3.08, 3.08), (-16, -5.7, 3.09, 3.11),
        (-12, -5.7, 3.11, 3.16), (-10.35, -5.7, 3.12, 3.19),
        (-9.65, -5.61, 3.22, 3.23), (-9.28, -5.11, 3.71, 3.36),
        (-9.08, -3.54, 5.12, 3.83), (-8.7, -1.85, 6.52, 4.43),
        (-8.14, -.65, 7.71, 5.14), (-7.3, .20, 8.66, 6.10),
        (-6, .64, 9.48, 7.37), (-4.4, .75, 10.17, 8.36),
        (-2.5, .72, 10.58, 8.96), (-.6, .28, 10.45, 9.14),
        (1.1, -.20, 10.08, 8.94), (2.7, -.74, 9.44, 8.56),
        (4.24, -1.21, 8.57, 7.83), (5.58, -1.72, 7.47, 6.97),
        (6.78, -2.11, 6.05, 5.70), (7.69, -2.41, 4.50, 4.28),
        (8.27, -2.66, 2.86, 2.74), (8.56, -2.75, 1.38, 1.33),
        (8.65, -2.78, .2, .19)]

    def shift(y):
        return -1.23 * min(1, max(0, (-y-1)/9))

    model.loft('shell', profile, lambda y, x, w, d, c, s: (x+w*c, y, d*s+shift(y)),
               48, lambda j: SILVER if j <= 6 else WHITE)

    # Rolled silicone lip and recessed acoustic screen on an oblique nozzle.
    axis = unit((1, -.305, -.13))
    u = unit(cross(axis, (0, 1, 0)))
    v = cross(u, axis)

    def nozzle(h, r, c, s):
        return tuple((h+2.7)*a+1.055*r*(.90*c*b+s*d) for a, b, d in zip(axis, u, v))

    model.loft('cushion', [(5.5, .25), (5.7, 4.3), (6.8, 5.05), (7.8, 5.28),
               (8.3, 5.65), (8.52, 6.17), (8.85, 6.39), (9.45, 6.41),
               (10.45, 6.24), (11.45, 5.88), (12.42, 5.34), (13.12, 4.73),
               (13.55, 4.12), (13.71, 3.56), (13.62, 3.13), (13.3, 2.81),
               (12.86, 2.62), (12.17, 2.5), (11.98, 2.41), (12.08, 1.6),
               (12.15, .14)], nozzle, 48, lambda j: DARK if j >= 19 else TIP)

    # Follow the shell curvature, including around the back of each earpiece.
    def vent(name, x0, y0, width, height, angle, side, wrapped=False):
        def patch(scale, lift, c, s):
            x = x0 + scale*(width*c*cos(angle)-height*s*sin(angle))
            y = y0 + scale*(width*c*sin(angle)+height*s*cos(angle))
            lo, hi = next((a, b) for a, b in zip(profile, profile[1:]) if a[0] < y <= b[0])
            k = (y-lo[0])/(hi[0]-lo[0])
            dx, w, d = (a+(b-a)*k for a, b in zip(lo[1:], hi[1:]))
            if wrapped:
                theta = -2.50 + x/9.0
                return dx+(w+lift)*cos(theta), y, shift(y)+(d+lift)*sin(theta)
            return x, y, shift(y)+side*(d*sqrt(1-((x-dx)/w)**2)+lift)
        rings = [(.08, -.45), (.85, -.4), (1, -.09), (1, .03), (.93, .10),
                 (.85, .115), (.77, .10), (.48, .10), (.09, .10)]
        model.loft(name, rings, lambda r, h, c, s: patch(r, h, c, -side*s), 32, DARK)

    vent('vent', 4.18, 3.62, 1.94, 1.33, .14, 1)
    vent('sensor', 6.25, -5.56, 1.04, 1.27, 0, -1)
    vent('grille', 0, 2.15, 4.64, 1.29, 2.24, -1, wrapped=True)
    vent('mic', -5.7, -19.45, .45, .47, 0, -1)
    model.fit_earbud()
    model.mirror_pair(15.2)
    return model


def case():
    model = Model()
    # Separate softly rolled shell edges around a recessed, continuous lid seam.
    def section(y, inset, c, s):
        edge = max(0, abs(y)-8.3)/14.0
        w = 30.3 - 15.6*(1-sqrt(1-edge**2)) - inset
        d = 10.85*sqrt(1-edge**2) - inset
        x = w*c
        scoop = max(0, min(1, (10.5-abs(x))/2)) if s > 0 else 0
        lip = max(0, 1-abs(y-9.3)/1.65)
        return x, y, d*s*sqrt(1+c*c) - .88*scoop*lip

    shoulder = [(8.3+14*sin(i*pi/42), 0) for i in range(1, 21)]
    rows = [(-y, r) for y, r in reversed(shoulder)]
    rows += [(-8.3, 0), (0, 0), (7.55, 0), (7.95, 0), (8.35, 0),
             (8.85, 0), (9.01, .035), (9.10, .14), (9.16, .31),
             (9.44, .31), (9.5, .14), (9.59, .035), (9.75, 0), (10.18, 0), (10.66, 0)]
    rows += [(y, r) for y, r in shoulder if y > 10.95]
    model.loft('enclosure', rows, section, 76, lambda j: DARK if rows[j][0] == 9.44 else WHITE)

    def badge(name, width, height, y, side, material, square=False):
        def patch(scale, h, c, s):
            if square:
                c, s = (a*(1+.48*(1-a*a)) for a in (c, s))
            x = scale*width*c
            z = 10.85*sqrt(1-(x/30.3)**4)
            return x, y-side*scale*height*s, side*(z+h)
        model.loft(name, [(.08, -.72), (.97, -.63), (1, -.11), (1, .01),
                   (.96, .07), (.89, .106), (.72, .11), (.08, .11)], patch, 40, material)

    badge('indicator', .86, .86, 3.8, 1, lambda j: LED if j >= 6 else SILVER)
    badge('hinge', 12.8, 1.81, 8.7, -1, SILVER, True)
    badge('pair_button', 3.4, 3.4, -3.5, -1, lambda j: SILVER if j in (4, 5) else WHITE)

    def port(scale, h, c, s):
        return 4.38*scale*c, -22.3-h, -1.54*scale*s*sqrt(1+c*c)

    model.loft('charge_port', [(.1, -.68), (.94, -.61), (1, -.22), (1, .01),
               (.91, .055), (.83, .04), (.06, .04)], port, 32, lambda j: DARK if j == 6 else SILVER)
    return model


if __name__ == '__main__':
    earbuds().export('earbuds')
    case().export('case')
