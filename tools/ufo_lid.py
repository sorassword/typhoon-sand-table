"""Decorative lid for the UFO puck: typhoon seen from a satellite .

  python3 tools/ufo_lid.py

Flat disc with an open eye (shows the magnet) + 4 raised cloud bands that wind counter-clockwise inward,
like a northern-hemisphere typhoon. Print flat side down, no supports; glue onto the puck top,
centred by looking at the magnet through the eye.
Writes hardware/stl/ufo_lid_satellite.stl
"""
import math
from pathlib import Path
import numpy as np
from ufo_puck import watertight, write_stl

R = 22.45          # = puck diameter 44.9 mm (hardware/stl/ufo_puck_9.5x9.5x7_10deg.stl)
DISC = 1.2         # disc thickness
BAND = 3.0         # cloud band height above the disc
EYE = 4.0          # eye radius; the 9.5 mm magnet shows through it
ARMS, TWIST = 4, 0.9
R_IN, W_IN, W_OUT = 5.8, 6.0, 1.2   # band starts at R_IN with width W_IN, tapers to W_OUT at the rim
SEG = 160


def prism(bottom, top_z, z0):
    """Closed ribbon solid from a band outline given as left/right edge lists."""
    left, right = bottom
    n, tris = len(left), []
    L0 = [(x, y, z0) for x, y in left]; R0 = [(x, y, z0) for x, y in right]
    L1 = [(x, y, top_z) for x, y in left]; R1 = [(x, y, top_z) for x, y in right]
    for i in range(n - 1):
        tris += [(L1[i], R1[i], R1[i + 1]), (L1[i], R1[i + 1], L1[i + 1])]      # top
        tris += [(L0[i], R0[i + 1], R0[i]), (L0[i], L0[i + 1], R0[i + 1])]      # bottom
        tris += [(L0[i], L1[i], L1[i + 1]), (L0[i], L1[i + 1], L0[i + 1])]      # left side
        tris += [(R0[i], R0[i + 1], R1[i + 1]), (R0[i], R1[i + 1], R1[i])]      # right side
    for a, b, c, d in ((L0[0], R0[0], R1[0], L1[0]), (R0[-1], L0[-1], L1[-1], R1[-1])):  # end caps
        tris += [(a, b, c), (a, c, d)]
    return tris


def band(k):
    r = np.linspace(R_IN, R - 0.8, 60)
    th = k * 2 * math.pi / ARMS + TWIST * np.log((R - 0.8) / r)   # angle grows inward = counter-clockwise inflow
    c = np.c_[r * np.cos(th), r * np.sin(th)]
    d = np.gradient(c, axis=0); nrm = np.c_[-d[:, 1], d[:, 0]]; nrm /= np.linalg.norm(nrm, axis=1)[:, None]
    w = np.linspace(W_IN, W_OUT, len(r))[:, None] / 2
    left, right = c + nrm * w, c - nrm * w
    assert np.hypot(*np.vstack([left, right]).T).min() > EYE + 0.3, "band would hang over the eye"
    assert np.hypot(*np.vstack([left, right]).T).max() < R, "band sticks out of the disc"
    return left, right


def disc():
    t = np.linspace(0, 2 * math.pi, SEG, endpoint=False)
    rings = {(r, z): [(r * math.cos(a), r * math.sin(a), z) for a in t] for r in (EYE, R) for z in (0.0, DISC)}
    tris = []
    for i in range(SEG):
        j = (i + 1) % SEG
        o0, o1, e0, e1 = rings[R, 0.0], rings[R, DISC], rings[EYE, 0.0], rings[EYE, DISC]
        tris += [(e1[i], o1[i], o1[j]), (e1[i], o1[j], e1[j])]      # top annulus
        tris += [(e0[i], o0[j], o0[i]), (e0[i], e0[j], o0[j])]      # bottom annulus
        tris += [(o0[i], o0[j], o1[j]), (o0[i], o1[j], o1[i])]      # outer wall
        tris += [(e0[i], e1[j], e0[j]), (e0[i], e1[i], e1[j])]      # eye wall
    return tris


def fix(tris):
    t = np.array(tris, float)
    if np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() < 0:
        t = t[:, [0, 2, 1]]
    return t


def main():
    parts = [fix(disc())] + [fix(prism(band(k), DISC + BAND, DISC - 0.2)) for k in range(ARMS)]  # bands sink 0.2 into the disc
    assert all(watertight(p) for p in parts), "mesh not closed"
    vol = sum(abs(np.einsum("ij,ij->i", p[:, 0], np.cross(p[:, 1], p[:, 2])).sum()) / 6 for p in parts)
    out = Path(__file__).resolve().parent.parent / "hardware" / "stl" / "ufo_lid_satellite.stl"
    write_stl(out, np.vstack(parts))
    print(f"{out.name}: Ø {2 * R:.1f} mm, height {DISC + BAND:.1f} mm, eye Ø {2 * EYE:.0f} mm, ~{vol / 1000:.1f} cm³ "
          f"(~{vol / 1000 * 1.24:.0f} g PLA)")


if __name__ == "__main__":
    main()
