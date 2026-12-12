"""Render the nine abstract charms shown on the student screen.

A small NumPy ray marcher: each charm is a signed-distance sculpture that only
hints at its word, shaded as chrome, glass, velvet, stone or pearl, then given
film grain and a soft airbrushed edge.

    .venv_asl/bin/python render_charms.py                  # all, into web/charms/
    .venv_asl/bin/python render_charms.py HEATS --size 260  # quick draft of one
"""
import argparse
from pathlib import Path
import numpy as np
from PIL import Image

UP = np.array([0., 1., 0.])


def norm(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-9)


def col(hexcode):
    return np.array([int(hexcode[i:i + 2], 16) for i in (0, 2, 4)], float) / 255


def step(lo, hi, x):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return a + (b - a) * np.asarray(t)[..., None]


def rot(p, rx=0, ry=0, rz=0):
    """Rotate points into an object's local frame (degrees)."""
    for axis, angle in ((1, ry), (0, rx), (2, rz)):
        if not angle:
            continue
        a = np.radians(angle)
        c, s = np.cos(a), np.sin(a)
        i, j = [k for k in range(3) if k != axis]
        q = p.copy()
        q[:, i], q[:, j] = c * p[:, i] - s * p[:, j], s * p[:, i] + c * p[:, j]
        p = q
    return p


# ---- distance primitives -------------------------------------------------
def sphere(p, c, r):
    return np.linalg.norm(p - c, axis=1) - r


def ellipsoid(p, c, radii):
    q = p - c
    k0 = np.linalg.norm(q / radii, axis=1)
    k1 = np.linalg.norm(q / (np.asarray(radii) ** 2), axis=1)
    return k0 * (k0 - 1) / (k1 + 1e-9)


def drop(p, a, b, r1, r2):
    """Round cone from a (radius r1) to b (radius r2)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    ba = b - a
    l2 = ba @ ba
    rr = r1 - r2
    a2 = l2 - rr * rr
    il2 = 1 / l2
    pa = p - a
    y = pa @ ba
    z = y - l2
    x2 = np.sum((pa * l2 - ba * y[:, None]) ** 2, axis=1)
    y2, z2 = y * y * l2, z * z * l2
    k = np.sign(rr) * rr * rr * x2
    return np.where(np.sign(z) * a2 * z2 > k, np.sqrt(x2 + z2) * il2 - r2,
                    np.where(np.sign(y) * a2 * y2 < k, np.sqrt(x2 + y2) * il2 - r1,
                             (np.sqrt(np.maximum(x2 * a2 * il2, 0)) + y * rr) * il2 - r1))


def soft_union(a, b, k):
    h = np.clip(.5 + .5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def soft_cut(a, b, k):
    """a with b carved out."""
    return -soft_union(-a, b, k)


def spots(p, centres, radius, sharp=2.):
    """Soft airbrushed spots in object space, 0..1."""
    m = np.zeros(len(p))
    for c in centres:
        m = np.maximum(m, np.exp(-(np.linalg.norm(p - c, axis=1) / radius) ** (2 * sharp)))
    return m


def speckle(p, scale):
    h = np.sin(np.floor(p * scale) @ np.array([127.1, 311.7, 74.7])) * 43758.5453
    return h - np.floor(h)


# ---- light -----------------------------------------------------------------
KEY = norm(np.array([-.55, .7, .62]))
BACK = norm(np.array([.75, .25, -.35]))
VIEW = np.array([0., 0., 1.])


def studio(r):
    """Procedural studio environment: two soft boxes, a thin strip, warm floor."""
    x, y = r[:, 0], r[:, 1]
    base = .05 + .30 * step(-.35, .9, y)
    out = np.repeat(base[:, None], 3, axis=1) * col('dfe6f2')
    box = step(-.88, -.62, x) * (1 - step(-.42, -.16, x)) * step(-.45, -.1, y) * (1 - step(.75, .98, y))
    out += box[:, None] * .92
    out += (step(.62, .9, y))[:, None] * .58
    strip = step(.52, .6, x) * (1 - step(.66, .76, x)) * step(-.6, -.2, y)
    out += strip[:, None] * .8 * col('f2f6ff')
    out += (step(-.2, -.85, y) * (1 - step(-.9, -1.0, y)))[:, None] * .42 * col('ffb25c')
    return out


def shade(kind, colour, p, n, ao):
    ndv = np.clip(n @ VIEW, 0, 1)
    fres = (1 - ndv) ** 2.2
    reflect = norm(2 * ndv[:, None] * n - VIEW)
    ndl = n @ KEY
    half = norm(KEY + VIEW)
    tight = np.clip(n @ half, 0, 1) ** 160
    broad = np.clip(n @ half, 0, 1) ** 20
    rim = np.clip(n @ BACK, 0, 1) ** 2 * (1 - ndv)
    env = studio(reflect)
    if kind == 'chrome':
        c = env * mix(colour, np.ones(3), fres * .6) * 1.05 + tight[:, None] * .6
    elif kind == 'glass':
        inner = colour * (.30 + .95 * ndv[:, None] ** 1.6)
        through = np.clip(-n @ KEY, 0, 1)[:, None] * .55 + step(.1, -.8, n[:, 1])[:, None] * .45
        c = inner + colour * through + env * (.07 + .75 * fres)[:, None] + tight[:, None] * 1.1 + broad[:, None] * .12
    elif kind == 'pearl':
        tint = mix(colour, col('b9d4ff'), step(.1, .75, fres))
        tint = mix(tint, col('ffd3e4'), step(.35, .95, np.abs(n[:, 0])) * .6)
        wrap = np.clip((ndl + .6) / 1.6, 0, 1)
        c = tint * (.42 + .62 * wrap[:, None]) + env * (.10 + .3 * fres)[:, None] + tight[:, None] * .8
    elif kind == 'stone':
        wrap = np.clip((ndl + .25) / 1.25, 0, 1)
        grit = .75 + .5 * speckle(p, 38)
        c = colour * (.2 + .85 * wrap[:, None]) * grit[:, None] + broad[:, None] * .12 + rim[:, None] * .35
    else:  # velvet: airbrushed matte with a pale bloom at the edge
        wrap = np.clip((ndl + .55) / 1.55, 0, 1)
        c = colour * (.2 + .88 * wrap[:, None] ** 1.25)
        c += mix(colour, np.ones(3), .45) * (fres * (.25 + .5 * np.clip(n @ KEY + .6, 0, 1)))[:, None] * .55
        c += broad[:, None] * .2 + tight[:, None] * .45 + rim[:, None] * .3 * col('cfd8ff')
    return c * (.42 + .58 * ao[:, None])


# ---- the sculptures ----------------------------------------------------------
# Each returns a list of parts: (distance, material, colour function).
def flat(hexcode):
    c = col(hexcode)
    return lambda p: np.repeat(c[None], len(p), axis=0)


def heats(p):
    """Warmth: a drop of liquid silver holding molten amber."""
    q = rot(p, rz=-4)
    d = drop(q, (0, -.36, 0), (0, .98, 0), .60, .012)
    level = lambda s: s[:, 1] - (-.12 + .05 * np.sin(s[:, 0] * 7) + (speckle(s, 30) - .5) * .09)

    def amber(s):
        c = mix(col('ffd36a'), col('c4520f'), step(-.75, -.2, s[:, 1]))
        return mix(c, col('fff3c0'), spots(s, [(.02, -.66, .5), (-.18, -.5, .5)], .2, 1.))
    liquid = level(q)
    return [(np.maximum(d, liquid), 'glass', amber),
            (np.maximum(d, -liquid), 'chrome', flat('e9e4da'))]


def mother(p):
    """Holding: one soft form hollowed to cradle a small pearl."""
    q = rot(p, rz=8)
    shell = soft_cut(ellipsoid(q, (0, -.04, 0), (.86, .80, .70)), sphere(q, (.26, .30, .60), .60), .12)

    def rose(s):
        c = mix(col('b84f63'), col('f2b7b2'), step(-.6, .7, s[:, 1]))
        c = mix(c, col('fbe3c8'), spots(s, [(-.5, .38, .45)], .30, 1.))
        return mix(c, col('5d2033'), spots(s, [(-.42, -.30, .52), (.55, -.52, .30)], .17, 1.3) * .85)
    return [(shell, 'velvet', rose), (sphere(q, (.20, .22, .36), .31), 'pearl', flat('fff2ea'))]


def hamlet(p):
    """A little settlement: soft domes huddled together."""
    q = rot(p, rx=8, ry=-14)
    domes = [((-.06, -.14, 0), .47, 'velvet', '93b878', 'f0e79a'),
             ((-.62, -.30, .02), .32, 'velvet', 'ecd77c', '4a4a30'),
             ((.55, -.24, .06), .36, 'glass', 'd8604f', 'ffc9a8'),
             ((-.30, .42, .02), .29, 'velvet', 'a9c3e6', 'f4f6ff'),
             ((.30, .37, .16), .22, 'chrome', 'f2dfae', 'f2dfae'),
             ((.12, -.62, .30), .22, 'velvet', 'e8b4b0', '8c2f45'),
             ((-.05, .72, -.04), .12, 'glass', 'f5c65a', 'fff0b8')]
    parts = []
    for centre, r, kind, base, dot in domes:
        c, a, b = np.array(centre), col(base), col(dot)
        marks = [c + r * norm(np.array(v, float)) for v in ((-.5, .4, .75), (.55, -.2, .8), (.1, .9, .4))]
        paint = (lambda a, b, marks, r: lambda s: mix(a, b, spots(s, marks, r * .30, 1.4) * .9))(a, b, marks, r)
        parts.append((sphere(q, c, r), kind, paint))
    return parts


def master(p):
    """Mastery: two strands woven into one endless knot."""
    q = rot(p, rx=-62, ry=0, rz=-14)
    ang = np.arctan2(q[:, 2], q[:, 0])
    u, v = np.hypot(q[:, 0], q[:, 2]) - .62, q[:, 1]
    a = ang * 1.5
    x, y = np.cos(a) * u - np.sin(a) * v, np.sin(a) * u + np.cos(a) * v
    one = np.hypot(x - .165, y) - .145
    two = np.hypot(x + .165, y) - .145
    return [(one * .8, 'chrome', flat('ffc45a')), (two * .8, 'chrome', flat('dfe6f0'))]


def alerts(p):
    """A signal going out in every direction: a glass burr tipped with gems."""
    q = rot(p, rx=18, ry=-24)
    g = (1 + 5 ** .5) / 2
    dirs = [norm(np.array(v, float)) for v in
            [(0, 1, g), (0, -1, g), (0, 1, -g), (0, -1, -g), (1, g, 0), (-1, g, 0),
             (1, -g, 0), (-1, -g, 0), (g, 0, 1), (-g, 0, 1), (g, 0, -1), (-g, 0, -1)]]
    body = sphere(q, (0, 0, 0), .50)
    for d in dirs:
        body = soft_union(body, drop(q, d * .34, d * .80, .17, .05), .13)

    def jade(s):
        c = mix(col('1f6a4a'), col('b9dc6a'), step(-.6, .6, s[:, 1]))
        return mix(c, col('f4f59a'), spots(s, [(-.2, .2, .45), (.3, -.28, .42)], .20, 1.) * .8)
    parts = [(body, 'glass', jade)]
    for tone, material, group in (('e0463f', 'glass', dirs[0::3]), ('4f9ee8', 'glass', dirs[1::3]),
                                  ('f4f1e6', 'chrome', dirs[2::3])):
        gems = np.min([sphere(q, d * .86, .095) for d in group], axis=0)
        parts.append((gems, material, flat(tone)))
    return parts


def earths(p):
    """A world: airbrushed strata with one small companion."""
    q = rot(p, rx=14, rz=-18)

    def strata(s):
        h = s[:, 1] + .07 * np.sin(s[:, 0] * 5 + 1) + .04 * np.sin(s[:, 2] * 9)
        c = np.repeat(col('21463c')[None], len(s), axis=0)
        for edge, tone in ((-.50, '5f9a72'), (-.28, 'e9e08e'), (-.06, '7ea7dd'), (.20, 'cfe3f4'),
                           (.38, '9cc27f'), (.55, 'f1c9bd')):
            c = mix(c, col(tone), step(edge - .07, edge + .07, h))
        return mix(c, col('17302b'), spots(s, [(-.30, .06, .66), (.38, -.36, .54)], .15, 1.2) * .8)
    return [(ellipsoid(q, (-.06, -.04, 0), (.76, .73, .73)), 'velvet', strata),
            (sphere(p, (.70, .62, .28), .15), 'pearl', flat('fdf6e6'))]


def mortal(p):
    """Passing time: two drops meeting tip to tip."""
    q = rot(p, rz=11)
    top = drop(q, (0, .66, 0), (0, .03, 0), .34, .018)
    bottom = drop(q, (0, -.66, 0), (0, -.03, 0), .34, .018)
    sand = lambda s: s[:, 1] - (.56 + (speckle(s, 34) - .5) * .09)

    def ice(s):
        return mix(col('3d6fae'), col('c9e6ff'), step(.0, .9, s[:, 1]))

    def honey(s):
        c = mix(col('c9670f'), col('ffd45e'), step(-1.0, -.25, s[:, 1]))
        return mix(c, col('fff4c8'), spots(s, [(-.05, -.80, .28)], .15, 1.))
    low = sand(q)
    ang = np.hypot(np.hypot(q[:, 0], q[:, 2]) - .10, q[:, 1]) - .036
    return [(np.maximum(top, low), 'glass', ice),
            (np.maximum(top, -low), 'chrome', flat('dce8f6')),
            (bottom, 'glass', honey),
            (ang, 'chrome', flat('ffcf6e'))]


def trials(p):
    """A test of balance: three pebbles that should not stay up."""
    q = rot(p, ry=-18, rx=6)
    base = ellipsoid(q, (0, -.56, 0), (.70, .33, .50))
    studs_at = [(-.46, -.42, .30), (-.18, -.34, .43), (.16, -.40, .45), (.46, -.48, .32),
                (-.32, -.64, .42), (.10, -.70, .43), (.55, -.64, .24), (-.08, -.27, .26)]
    studs = np.min([sphere(q, np.array(c), .062) for c in studs_at], axis=0)
    middle = ellipsoid(rot(q - np.array([.12, -.03, 0]), rz=14), (0, 0, 0), (.50, .25, .38))
    upper = sphere(q, (-.05, .44, .02), .235)
    crown = sphere(q, (.06, .78, .04), .105)

    def blush(s):
        c = mix(col('c55a66'), col('f3c4b6'), step(-.25, .22, s[:, 1]))
        return mix(c, col('4a1826'), spots(s, [(-.14, .02, .34), (.34, -.06, .33)], .11, 1.3) * .9)
    return [(base, 'stone', flat('56565c')), (studs, 'chrome', flat('e8ecf2')),
            (middle, 'velvet', blush), (upper, 'chrome', flat('e6ebf3')),
            (crown, 'glass', flat('d8e65a'))]


def hotels(p):
    """A lit window in the night: a satin diamond with a glowing stone."""
    q = rot(p, ry=-20, rz=-7)
    k = np.array([.70, 1.04, .46])
    gem = (np.sum(np.abs(q) / k, axis=1) - 1) / np.linalg.norm(1 / k) - .035

    def satin(s):
        c = mix(col('55708c'), col('d9e8f4'), step(-.8, .8, s[:, 1]))
        warm = spots(s, [(0, 0, .45)], .42, 1.)
        return mix(c, col('ffe2b4'), warm * .9)
    light = ellipsoid(q, (0, .0, .40), (.215, .235, .15))
    collar = np.hypot(np.hypot(q[:, 0], q[:, 1]) - .235, q[:, 2] - .385) - .035
    dark = np.min([sphere(q, np.array(c), .060) for c in
                   ((0, .44, .27), (-.34, 0, .27), (.34, 0, .27))], axis=0)
    coral = sphere(q, (0, -.58, .22), .090)
    return [(gem, 'velvet', satin),
            (light, 'glass', lambda s: mix(col('e8701c'), col('ffd77a'), spots(s, [(-.05, -.07, .52)], .13, 1.))),
            (collar, 'chrome', flat('f2e3c0')), (dark, 'stone', flat('34506a')),
            (coral, 'glass', flat('e4533c'))]


CHARMS = {'HEATS': heats, 'MOTHER': mother, 'HAMLET': hamlet, 'MASTER': master, 'ALERTS': alerts,
          'EARTHS': earths, 'MORTAL': mortal, 'TRIALS': trials, 'HOTELS': hotels}


# ---- renderer ------------------------------------------------------------------
def render(scene, size, ss, seed):
    n = size * ss
    span = 1.18
    axis = (np.arange(n) + .5) / n * 2 * span - span
    gx, gy = np.meshgrid(axis, -axis)
    origins = np.stack([gx.ravel(), gy.ravel(), np.full(n * n, 2.2)], axis=1)
    dist = lambda pts: np.min([part[0] for part in scene(pts)], axis=0)

    pos = origins.copy()
    active = np.flatnonzero(np.hypot(pos[:, 0], pos[:, 1]) < 1.35)
    hit = np.zeros(len(pos), bool)
    for _ in range(170):
        if not len(active):
            break
        d = dist(pos[active])
        done = d < .0016
        hit[active[done]] = True
        keep = ~done
        active, d = active[keep], d[keep]
        pos[active, 2] -= np.maximum(d * .85, .0012)
        active = active[pos[active, 2] > -1.8]

    rgb = np.zeros((len(pos), 3))
    idx = np.flatnonzero(hit)
    p = pos[idx]
    e = .0025
    normal = norm(np.stack([dist(p + o) - dist(p - o) for o in np.eye(3) * e], axis=1))
    ao = np.ones(len(p))
    for h, w in ((.05, .5), (.12, .3), (.24, .2)):
        ao -= w * np.clip((h - dist(p + normal * h)) / h, 0, 1)
    parts = scene(p)
    owner = np.argmin([part[0] for part in parts], axis=0)
    for i, (_, kind, paint) in enumerate(parts):
        mine = owner == i
        if mine.any():
            # Colours are painted in each sculpture's own rotated frame.
            local = local_frame(scene, p[mine])
            rgb[idx[mine]] = shade(kind, paint(local), local, normal[mine], ao[mine])

    rgb = np.clip(rgb, 0, None)
    over = np.maximum(rgb - .70, 0)
    rgb = np.minimum(rgb, .70) + over / (1 + over * 3.6)  # soft highlight shoulder
    alpha = hit.astype(float)
    img = np.concatenate([rgb * alpha[:, None], alpha[:, None]], axis=1)
    img = img.reshape(size, ss, size, ss, 4).mean(axis=(1, 3))

    # Airbrushed edge: scatter pixels near the silhouette, then add film grain.
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size]
    reach = size / 340
    jy = np.clip(np.rint(yy + rng.normal(0, reach, yy.shape)), 0, size - 1).astype(int)
    jx = np.clip(np.rint(xx + rng.normal(0, reach, xx.shape)), 0, size - 1).astype(int)
    img = img * .35 + img[jy, jx] * .65
    a = img[..., 3]
    colour = img[..., :3] / np.maximum(a, 1e-4)[..., None]
    grain = rng.normal(0, 1, (size, size))
    colour = np.clip(colour * (1 + grain[..., None] * .058) + grain[..., None] * .010, 0, 1)
    return Image.fromarray(np.rint(np.dstack([colour, np.clip(a, 0, 1)]) * 255).astype(np.uint8), 'RGBA')


def local_frame(scene, pts):
    """Colour functions receive the same frame the sculpture was modelled in."""
    spec = {'heats': dict(rz=-4), 'mother': dict(rz=8), 'hamlet': dict(rx=8, ry=-14),
            'master': dict(rx=-62, rz=-14), 'alerts': dict(rx=18, ry=-24), 'earths': dict(rx=14, rz=-18),
            'mortal': dict(rz=11), 'trials': dict(ry=-18, rx=6), 'hotels': dict(ry=-20, rz=-7)}
    return rot(pts, **spec[scene.__name__])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('words', nargs='*', default=[])
    parser.add_argument('--size', type=int, default=520)
    parser.add_argument('--supersample', type=int, default=2)
    parser.add_argument('--out', default=str(Path(__file__).parent / 'web' / 'charms'))
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for seed, (word, scene) in enumerate(CHARMS.items()):
        if args.words and word not in args.words:
            continue
        render(scene, args.size, args.supersample, seed).save(out / f'{word.lower()}.webp', quality=88, method=6)
        print('rendered', word, flush=True)


if __name__ == '__main__':
    main()
