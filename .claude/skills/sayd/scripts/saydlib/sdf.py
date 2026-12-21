"""Forme come campi di distanza (SDF): si fondono senza cuciture ne' spigoli finti.

Unita': pixel della foto. Assi: u = destra, v = basso, w = verso chi guarda.
"""
import numpy as np


def rot_matrix(deg):
    rx, ry, rz = np.radians(np.asarray(deg, float))
    cx, sx, cy, sy, cz, sz = np.cos(rx), np.sin(rx), np.cos(ry), np.sin(ry), np.cos(rz), np.sin(rz)
    X = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Y = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Z = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return (Z @ Y @ X).astype(np.float32)


def ellipsoid(p, c, r, rot=(0, 0, 0)):
    q = (p - np.asarray(c, np.float32)) @ rot_matrix(rot)
    r = np.asarray(r, np.float32)
    k0 = np.sqrt(((q / r) ** 2).sum(-1))
    k1 = np.sqrt(((q / r ** 2) ** 2).sum(-1))
    return np.where(k0 < 1e-4, -r.min(), k0 * (k0 - 1) / np.maximum(k1, 1e-9))


def round_cone(p, a, b, ra, rb):
    a, b = np.asarray(a, np.float32), np.asarray(b, np.float32)
    ab = b - a
    t = np.clip(((p - a) @ ab) / max(float(ab @ ab), 1e-9), 0, 1)
    d = np.linalg.norm(p - a - t[..., None] * ab, axis=-1)
    return d - (ra + (rb - ra) * t)


def chain(p, pts, k=None):
    """Catena di sfere raccordate [u,v,w,raggio]: gambe, code, rami, cavi."""
    pts = np.asarray(pts, np.float32)
    d = None
    for a, b in zip(pts[:-1], pts[1:]):
        s = round_cone(p, a[:3], b[:3], a[3], b[3])
        d = s if d is None else smin(d, s, (k if k is not None else 0.35 * min(a[3], b[3])))
    return d


def rounded_box(p, c, half, radius=0.0, rot=(0, 0, 0)):
    q = np.abs((p - np.asarray(c, np.float32)) @ rot_matrix(rot)) - (np.asarray(half, np.float32) - radius)
    return np.linalg.norm(np.maximum(q, 0), axis=-1) + np.minimum(q.max(-1), 0) - radius


def lathe(p, c, profile, rot=(0, 0, 0)):
    """Solido di rivoluzione. profile = [[raggio, altezza], ...] lungo l'asse verticale (v)."""
    q = (p - np.asarray(c, np.float32)) @ rot_matrix(rot)
    x, y = np.hypot(q[..., 0], q[..., 2]), q[..., 1]
    poly = np.asarray([[0, profile[0][1]], *profile, [0, profile[-1][1]]], np.float32)
    d2 = np.full(x.shape, np.inf, np.float32)
    inside = np.zeros(x.shape, bool)
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        e = b - a
        wx, wy = x - a[0], y - a[1]
        t = np.clip((wx * e[0] + wy * e[1]) / max(float(e @ e), 1e-9), 0, 1)
        if not (a[0] == 0 and b[0] == 0):          # il lato sull'asse non e' superficie
            d2 = np.minimum(d2, (wx - e[0] * t) ** 2 + (wy - e[1] * t) ** 2)
        cross = (a[1] > y) != (b[1] > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            inside ^= cross & (x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0])
    d = np.sqrt(d2)
    return np.where(inside, -d, d)


def smin(a, b, k):
    if k <= 0:
        return np.minimum(a, b)
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h * h * h * k / 6


def smax(a, b, k):
    return -smin(-a, -b, k)


def part_sdf(p, part):
    s = part["shape"]
    rot = part.get("rot", (0, 0, 0))
    if s == "ellipsoid":
        return ellipsoid(p, part["c"], part["r"], rot)
    if s == "chain":
        return chain(p, part["pts"], part.get("k"))
    if s == "box":
        return rounded_box(p, part["c"], part["half"], part.get("round", 0), rot)
    if s == "lathe":
        return lathe(p, part["c"], part["profile"], rot)
    raise ValueError(f"forma sconosciuta: {s!r} (usa ellipsoid, chain, box, lathe)")


def part_bounds(part, pad):
    s = part["shape"]
    if s == "chain":
        q = np.asarray(part["pts"], float)
        return (q[:, :3] - q[:, 3:]).min(0) - pad, (q[:, :3] + q[:, 3:]).max(0) + pad
    c = np.asarray(part["c"], float)
    if s == "lathe":
        pr = np.abs(np.asarray(part["profile"], float))
        e = np.full(3, np.hypot(pr[:, 0].max(), pr[:, 1].max()))
    else:
        h = np.asarray(part["r"] if s == "ellipsoid" else part["half"], float)
        e = np.abs(rot_matrix(part.get("rot", (0, 0, 0)))) @ h
    return c - e - pad, c + e + pad


class Grid:
    """Griglia regolare di voxel in cui si accumulano le parti."""

    def __init__(self, lo, hi, step):
        self.lo = np.asarray(lo, np.float32)
        self.step = float(step)
        self.n = np.maximum(np.ceil((np.asarray(hi) - self.lo) / step).astype(int) + 1, 8)
        self.d = np.full(tuple(self.n), 1e3, np.float32)

    def axes(self):
        return [self.lo[i] + self.step * np.arange(self.n[i], dtype=np.float32) for i in range(3)]

    def add(self, part):
        k = float(part.get("blend", 0))
        lo, hi = part_bounds(part, k + 4 * self.step)
        i0 = np.clip(np.floor((lo - self.lo) / self.step).astype(int), 0, self.n)
        i1 = np.clip(np.ceil((hi - self.lo) / self.step).astype(int) + 1, 0, self.n)
        if (i1 <= i0).any():
            return
        ax = self.axes()
        sl = tuple(slice(a, b) for a, b in zip(i0, i1))
        p = np.stack(np.meshgrid(*[a[s] for a, s in zip(ax, sl)], indexing="ij"), -1)
        d = part_sdf(p, part).astype(np.float32)
        self.d[sl] = smax(self.d[sl], -d, k) if part.get("op") == "sub" else smin(self.d[sl], d, k)

    def mesh(self, smooth=0.0):
        from scipy.ndimage import gaussian_filter
        from skimage.measure import marching_cubes
        d = np.clip(self.d, -6 * self.step, 6 * self.step)
        if smooth:
            d = gaussian_filter(d, smooth)
        d = np.pad(d, 1, constant_values=6 * self.step)
        v, f, _, _ = marching_cubes(d, 0.0)
        return (v - 1) * self.step + self.lo, f.astype(np.int32)
