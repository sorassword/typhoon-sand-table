"""UFO puck that slides over the sand and climbs the 2 mm land steps of the printed map.

  python3 tools/ufo_puck.py --magnet 10x5x2 --angle 10      (block magnet L x W x H, mm)
  python3 tools/ufo_puck.py --magnet d8x3 --angle 8 10 12   (round magnet, one file per angle)

Shape (section, bottom up): flat centre pad carrying the magnet -> straight chamfer at ANGLE to the horizontal,
rising RISE mm -> short vertical rim -> flat top with the magnet pocket open on top.
Why straight: the land edge (2 mm, vertical in hardware/stl/japan_map_part*.stl) touches the chamfer somewhere between 0 and 2 mm
height; a straight chamfer keeps that contact angle as low as possible for the smallest diameter.
Climbing needs  side pull / down pull  >  tan(ANGLE + friction angle).

Print upside down (flat top on the bed): the chamfer then faces up, no supports. Use 0.1 mm layers or
ironing and sand the chamfer smooth, so the layer steps do not catch on the land edge.
Writes hardware/stl/ufo_puck_<magnet>_<angle>deg.stl
"""
import math, struct, sys
from pathlib import Path
import numpy as np

STEP = 2.0          # land height above the sea floor in hardware/stl/japan_map_part*.stl
RISE = 2.6          # chamfer height: step + margin for sand and print tolerance
RIM = 0.8           # vertical rim above the chamfer (a knife edge would break and print badly)
TOP_CHAMFER = 0.6   # 45 deg on the top edge (sits on the bed, avoids elephant foot)
SKIN = 0.6          # plastic under the magnet: thinner = stronger pull
CLEAR = 0.15        # pocket clearance per side; magnet should press in
WALL = 0.8          # flat pad beyond the pocket before the chamfer starts
SEG = 160           # segments around


def pocket_radius(kind, a, b, th):
    """Distance from centre to the pocket wall at angle th."""
    if kind == "round":
        return a
    c, s = abs(math.cos(th)), abs(math.sin(th))
    return min(a / c if c > 1e-12 else 1e9, b / s if s > 1e-12 else 1e9)


def build(kind, a, b, depth, angle):
    """kind 'rect': a, b = half sizes of the pocket; 'round': a = radius. Returns (triangles, info)."""
    r_pocket = math.hypot(a, b) if kind == "rect" else a
    r_flat = r_pocket + WALL
    run = RISE / math.tan(math.radians(angle))
    r_out = r_flat + run
    h = max(RISE + RIM + TOP_CHAMFER, SKIN + depth)
    depth = h - SKIN  # pocket always reaches down to SKIN: magnet as close to the floor as possible
    ths = {2 * math.pi * k / SEG for k in range(SEG)}
    if kind == "rect":  # pocket corners must be vertices
        c = math.atan2(b, a)
        ths |= {c, math.pi - c, math.pi + c, 2 * math.pi - c}
    ths = sorted(ths)
    profile = [(r_out - TOP_CHAMFER, h), (r_out, h - TOP_CHAMFER), (r_out, RISE), (r_flat, 0.0)]
    ring = lambda r, z: [(r * math.cos(t), r * math.sin(t), z) for t in ths]
    rings = [ring(r, z) for r, z in profile]
    pk = [(pocket_radius(kind, a, b, t) * math.cos(t), pocket_radius(kind, a, b, t) * math.sin(t)) for t in ths]
    top_in = [(x, y, h) for x, y in pk]
    floor = [(x, y, h - depth) for x, y in pk]
    n, tris = len(ths), []

    def strip(u, v):  # quads between two closed rings
        for i in range(n):
            j = (i + 1) % n
            tris.extend([(u[i], v[i], v[j]), (u[i], v[j], u[j])])

    strip(top_in, rings[0])                   # top face (annulus around the pocket)
    for k in range(len(rings) - 1):
        strip(rings[k], rings[k + 1])         # top chamfer, rim, bottom chamfer
    for i in range(n):                        # flat bottom pad
        tris.append(((0.0, 0.0, 0.0), rings[-1][(i + 1) % n], rings[-1][i]))
    strip(floor, top_in)                      # pocket wall
    for i in range(n):                        # pocket floor
        tris.append(((0.0, 0.0, h - depth), floor[i], floor[(i + 1) % n]))
    t = np.array(tris)
    vol = np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6
    if vol < 0:
        t = t[:, [0, 2, 1]]
    return t, {"diameter": 2 * r_out, "height": h, "skin": h - depth, "flat_pad": 2 * r_flat, "chamfer_run": run,
               "volume_cm3": abs(vol) / 1000}


def watertight(t):
    """Every edge used exactly twice, once in each direction."""
    key = lambda p: tuple(np.round(p, 5))
    edges = {}
    for tri in t:
        for i in range(3):
            e = (key(tri[i]), key(tri[(i + 1) % 3]))
            edges[e] = edges.get(e, 0) + 1
    return all(c == 1 and edges.get((e[1], e[0])) == 1 for e, c in edges.items())


def write_stl(path, t):
    with open(path, "wb") as f:
        f.write(b"ufo puck".ljust(80, b" ") + struct.pack("<I", len(t)))
        for tri in t:
            nrm = np.cross(tri[1] - tri[0], tri[2] - tri[0])
            nrm = nrm / (np.linalg.norm(nrm) or 1)
            f.write(struct.pack("<12fH", *nrm, *tri.ravel(), 0))


def parse_magnet(s):
    if s.startswith("d"):
        d, hgt = map(float, s[1:].split("x"))
        return "round", d / 2 + CLEAR, 0.0, hgt + CLEAR
    l, w, hgt = map(float, s.split("x"))
    return "rect", l / 2 + CLEAR, w / 2 + CLEAR, hgt + CLEAR


def main():
    args = sys.argv[1:]
    mag = args[args.index("--magnet") + 1]
    i = args.index("--angle") + 1
    angles = []
    while i < len(args) and not args[i].startswith("--"):
        angles.append(float(args[i])); i += 1
    kind, a, b, depth = parse_magnet(mag)
    out = Path(__file__).resolve().parent.parent / "hardware" / "stl"
    for ang in angles:
        t, info = build(kind, a, b, depth, ang)
        assert watertight(t), "mesh not closed"
        path = out / f"ufo_puck_{mag}_{ang:g}deg.stl"
        write_stl(path, t)
        fric = {name: math.tan(math.radians(ang + phi)) for name, phi in (("PLA", 17), ("sanded/PTFE", 8))}
        print(f"{path.name}: Ø {info['diameter']:.1f} mm, height {info['height']:.1f} mm, pad Ø {info['flat_pad']:.1f}, "
              f"chamfer {ang:g}° over {info['chamfer_run']:.1f} mm; needs side pull / down pull > "
              + ", ".join(f"{v:.2f} ({k})" for k, v in fric.items()))


if __name__ == "__main__":
    main()
