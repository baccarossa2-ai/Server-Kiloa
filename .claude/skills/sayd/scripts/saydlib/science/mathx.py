"""Matematica per 3D e animazione: rotazioni, molle, curve, integratori, IK, rumore."""
import numpy as np


# ---------------------------------------------------------------- quaternioni (w, x, y, z)
def quat_axis(axis, angle):
    """Quaternione (w, x, y, z) di una rotazione attorno a un asse, angolo in radianti."""
    axis = np.asarray(axis, float) / np.linalg.norm(axis)
    return np.r_[np.cos(angle / 2), np.sin(angle / 2) * axis]


def quat_mul(a, b):
    """Composizione di rotazioni: prima b, poi a."""
    w1, x1, y1, z1 = a
    w2, x2, y2, z2 = b
    return np.array([w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
                     w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2])


def quat_rotate(q, v):
    """Ruota un vettore con un quaternione."""
    u, v = np.asarray(q[1:]), np.asarray(v, float)
    t = 2 * np.cross(u, v)
    return v + q[0] * t + np.cross(u, t)


def quat_between(a, b):
    """Rotazione minima che porta la direzione a su b."""
    a, b = np.asarray(a, float) / np.linalg.norm(a), np.asarray(b, float) / np.linalg.norm(b)
    d = a @ b
    if d < -1 + 1e-9:
        p = np.cross(a, [1, 0, 0] if abs(a[0]) < .9 else [0, 1, 0])
        return quat_axis(p, np.pi)
    q = np.r_[1 + d, np.cross(a, b)]
    return q / np.linalg.norm(q)


def slerp(a, b, t):
    """Rotazione intermedia tra due orientamenti a velocita' angolare costante, t da 0 a 1."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = a @ b
    if d < 0:
        b, d = -b, -d
    if d > .9995:
        q = a + t * (b - a)
        return q / np.linalg.norm(q)
    th = np.arccos(d)
    return (np.sin((1 - t) * th) * a + np.sin(t * th) * b) / np.sin(th)


# ---------------------------------------------------------------- moto naturale
def min_jerk(t):
    """Profilo a jerk minimo (Flash & Hogan 1985): come si muove davvero un arto da A a B."""
    t = np.clip(t, 0, 1)
    return t ** 3 * (10 - 15 * t + 6 * t * t)


def spring(x, v, target, omega, zeta, dt):
    """Oscillatore smorzato, soluzione esatta: stabile con qualunque dt."""
    y = x - target
    if zeta < 1:
        wd = omega * np.sqrt(1 - zeta ** 2)
        e, c, s = np.exp(-zeta * omega * dt), np.cos(wd * dt), np.sin(wd * dt)
        b = (v + zeta * omega * y) / wd
        return target + e * (y * c + b * s), e * ((b * wd - zeta * omega * y) * c - (y * wd + zeta * omega * b) * s)
    if zeta == 1:
        b, e = v + omega * y, np.exp(-omega * dt)
        return target + (y + b * dt) * e, (v - b * omega * dt) * e
    r = omega * np.sqrt(zeta ** 2 - 1)
    r1, r2 = -zeta * omega + r, -zeta * omega - r
    b = (v - r1 * y) / (r2 - r1)
    a = y - b
    return target + a * np.exp(r1 * dt) + b * np.exp(r2 * dt), a * r1 * np.exp(r1 * dt) + b * r2 * np.exp(r2 * dt)


def catmull_rom(points, n=100, alpha=.5):
    """Curva che passa per tutti i punti senza cuspidi (parametrizzazione centripeta)."""
    p = np.asarray(points, float)
    p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    m = max(n // (len(p) - 3), 2)
    for i in range(len(p) - 3):
        q = p[i:i + 4]
        t = np.r_[0, np.cumsum(np.maximum(np.linalg.norm(np.diff(q, axis=0), axis=1), 1e-9) ** alpha)]
        s = np.linspace(t[1], t[2], m, endpoint=i == len(p) - 4)[:, None]
        L = lambda a, b, ta, tb: (tb - s) / (tb - ta) * a + (s - ta) / (tb - ta) * b
        a1, a2, a3 = L(q[0], q[1], t[0], t[1]), L(q[1], q[2], t[1], t[2]), L(q[2], q[3], t[2], t[3])
        b1, b2 = L(a1, a2, t[0], t[2]), L(a2, a3, t[1], t[3])
        out.append(L(b1, b2, t[1], t[2]))
    return np.concatenate(out)


def rk4(f, y, t, dt):
    """Un passo Runge-Kutta del 4o ordine per dy/dt = f(y, t)."""
    k1 = f(t, y); k2 = f(t + dt / 2, y + dt / 2 * k1); k3 = f(t + dt / 2, y + dt / 2 * k2); k4 = f(t + dt, y + dt * k3)
    return y + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)


def two_bone_ik(root, target, l1, l2, pole):
    """Ginocchio/gomito analitico. 'pole' = direzione verso cui si piega. Ritorna (giunto, estremita')."""
    root, target = np.asarray(root, float), np.asarray(target, float)
    d = target - root
    L = np.linalg.norm(d)
    u = d / max(L, 1e-9)
    L = np.clip(L, abs(l1 - l2) + 1e-6, (l1 + l2) * .9995)
    a = (l1 ** 2 - l2 ** 2 + L ** 2) / (2 * L)
    h = np.sqrt(max(l1 ** 2 - a ** 2, 0))
    p = np.asarray(pole, float) - (np.asarray(pole, float) @ u) * u
    p /= max(np.linalg.norm(p), 1e-9)
    return root + a * u + h * p, root + L * u


# ---------------------------------------------------------------- rumore
def _hash(ix, iy, iz, seed):
    h = (ix.astype(np.uint32) * np.uint32(374761393) + iy.astype(np.uint32) * np.uint32(668265263)
         + iz.astype(np.uint32) * np.uint32(2147483647) + np.uint32(seed & 0xffffffff) * np.uint32(144665))
    h = (h ^ (h >> np.uint32(13))) * np.uint32(1274126177)
    return h ^ (h >> np.uint32(16))


def noise3(p, seed=0):
    """Rumore di gradiente (Perlin) in 3D, circa -1..1."""
    p = np.asarray(p, np.float64)
    i = np.floor(p).astype(np.int64)
    f = p - i
    u = f * f * f * (f * (f * 6 - 15) + 10)
    out = np.zeros(p.shape[:-1])
    with np.errstate(over="ignore"):
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    h = _hash(i[..., 0] + dx, i[..., 1] + dy, i[..., 2] + dz, seed)
                    a = h.astype(np.float64) * (2 * np.pi / 2 ** 32)
                    z = ((h >> np.uint32(7)) & np.uint32(1023)).astype(np.float64) / 511.5 - 1
                    r = np.sqrt(np.maximum(1 - z * z, 0))
                    g = (np.cos(a) * r * (f[..., 0] - dx) + np.sin(a) * r * (f[..., 1] - dy) + z * (f[..., 2] - dz))
                    w = ((u[..., 0] if dx else 1 - u[..., 0]) * (u[..., 1] if dy else 1 - u[..., 1])
                         * (u[..., 2] if dz else 1 - u[..., 2]))
                    out += w * g
    return out * 1.5


def fbm(p, octaves=5, seed=0, gain=.5):
    """Rumore frattale: somma di ottave di Perlin (terreno, nuvole, sporco)."""
    s, a, tot = 0, 1.0, 0
    p = np.asarray(p, float)
    for o in range(octaves):
        s = s + a * noise3(p * 2 ** o, seed + 101 * o)
        tot += a
        a *= gain
    return s / tot
