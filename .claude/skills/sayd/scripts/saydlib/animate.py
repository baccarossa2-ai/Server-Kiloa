"""Animazioni sempre diverse: ogni clip nasce da un seme casuale, ma rispetta fisica e biologia.

Tutte le clip si ripetono senza scatti (inizio = fine). Con lo stesso seme si riottiene la stessa clip.
"""
import json
from pathlib import Path

import bpy
import numpy as np

from . import scene as S
from .science import biology as B
from .science import mathx as M


def rot(axis, ang):
    a = np.asarray(axis, float); a = a / np.linalg.norm(a)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(ang) * K + (1 - np.cos(ang)) * K @ K


def align(a, b):
    """Matrice della rotazione minima che porta a su b."""
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    c, v = a @ b, np.cross(a, b)
    if c < -.99999:
        return rot(np.cross(a, [1, 0, 0] if abs(a[0]) < .9 else [0, 1, 0]), np.pi)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)


class Rig:
    """Cinematica dello scheletro calcolata qui (senza passare dal grafo di Blender: molto piu' veloce)."""

    def __init__(self, arm):
        self.ob = arm
        self.names = [b.name for b in arm.data.bones]       # Blender li elenca con il padre prima dei figli
        self.rest = {b.name: np.array(b.matrix_local) for b in arm.data.bones}
        self.head = {b.name: np.array(b.head_local) for b in arm.data.bones}
        self.tail = {b.name: np.array(b.tail_local) for b in arm.data.bones}
        self.parent = {b.name: b.parent.name if b.parent else None for b in arm.data.bones}
        self.order = []
        while len(self.order) < len(self.names):
            self.order += [n for n in self.names if n not in self.order and (self.parent[n] is None or self.parent[n] in self.order)]
        self.fwd = np.array(arm.get("sayd_fronte", (0, -1, 0)), float)
        self.side = np.cross(self.fwd, [0, 0, 1.0])         # destra del soggetto
        self.begin()

    def has(self, *n):
        return all(x in self.rest for x in n)

    def begin(self):
        self.local, self.aim, self.move, self.scale, self.D, self.H = {}, {}, {}, {}, {}, {}

    def turn(self, bone, R):
        """Rotazione in piu' rispetto al padre, in assi del mondo."""
        self.local[bone] = R @ self.local.get(bone, np.eye(3))

    def solve_bone(self, n):
        if n in self.D:
            return
        p = self.parent[n]
        if p:
            self.solve_bone(p)
            Dp = self.D[p]
            self.H[n] = self.H[p] + Dp @ (self.head[n] - self.head[p])
        else:
            Dp = np.eye(3)
            self.H[n] = self.head[n].copy()
        self.H[n] = self.H[n] + self.move.get(n, 0)
        if n in self.aim:
            r = Dp @ (self.tail[n] - self.head[n])
            self.D[n] = align(r, self.aim[n]) @ Dp
        else:
            self.D[n] = Dp @ self.local.get(n, np.eye(3))

    def basis(self):
        """(quaternione, traslazione, scala) locali di ogni osso, pronti per i fotogrammi chiave."""
        from mathutils import Matrix
        out = {}
        for n in self.order:
            self.solve_bone(n)
            p = self.parent[n]
            Dp = self.D[p] if p else np.eye(3)
            R = self.rest[n][:3, :3]
            q = Matrix((R.T @ Dp.T @ self.D[n] @ R).tolist()).to_quaternion()
            out[n] = (np.array(q), R.T @ Dp.T @ np.broadcast_to(np.asarray(self.move.get(n, 0.0), float), 3), self.scale.get(n, 1.0))
        return out


def bake(arm, name, frames, meta=None):
    """Scrive una clip. frames: lista di dizionari prodotti da Rig.basis()."""
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    if arm.animation_data is None:
        arm.animation_data_create()
    arm.animation_data.action = act
    n = len(frames)
    t = np.arange(1, n + 1, dtype=np.float32)
    for b in arm.pose.bones:
        b.rotation_mode = "QUATERNION"
        q = np.array([f[b.name][0] for f in frames])
        for i in range(1, n):                               # niente salti di segno: il quaternione fa la strada corta
            if q[i] @ q[i - 1] < 0:
                q[i] = -q[i]
        loc = np.array([f[b.name][1] for f in frames])
        sc = np.array([np.broadcast_to(f[b.name][2], 3) for f in frames], float)
        chans = [("rotation_quaternion", q, True), ("location", loc, np.abs(loc).max() > 1e-7), ("scale", sc, np.abs(sc - 1).max() > 1e-6)]
        for prop, val, needed in chans:
            if not needed:
                continue
            setattr(b, prop, val[0])
            b.keyframe_insert(prop, frame=1)
            path = f'pose.bones["{b.name}"].{prop}'
            for i in range(val.shape[1]):
                fc = find_curve(act, path, i)
                fc.keyframe_points.clear()
                fc.keyframe_points.add(n)
                co = np.stack([t, val[:, i].astype(np.float32)], 1)
                fc.keyframe_points.foreach_set("co", co.ravel())
                fc.keyframe_points.foreach_set("interpolation", np.ones(n, np.int32))     # lineare: un punto per fotogramma
                fc.update()
    act.use_frame_range = True
    act.frame_start, act.frame_end = 1, n
    act.use_cyclic = True
    for k, v in (meta or {}).items():
        act[k] = v
    return act


def curves(act):
    if hasattr(act, "fcurves"):
        return list(act.fcurves)
    return [fc for la in act.layers for st in la.strips for cb in st.channelbags for fc in cb.fcurves]


def find_curve(act, path, i):
    for fc in curves(act):
        if fc.array_index == i and fc.data_path == path:
            return fc
    raise RuntimeError(f"curva mancante: {path}[{i}]")


# ---------------------------------------------------------------- segnali periodici e casuali
def wobble(rng, t, T, fmax=1.2, slope=1.0):
    """Rumore dolce che si ripete esattamente ogni T secondi, ampiezza circa 1."""
    k = np.arange(1, max(int(fmax * T), 2) + 1)
    a = rng.normal(0, 1, len(k)) / k ** slope
    a /= np.sqrt((a ** 2).sum() / 2) + 1e-9
    return (a * np.sin(2 * np.pi * np.outer(t / T, k) + rng.uniform(0, 2 * np.pi, len(k)))).sum(1) * .6


def events(rng, T, rate, margin=.6, gap=.25):
    """Istanti casuali (processo di Poisson): nessuno sbatte le palpebre a ritmo di metronomo."""
    out, t = [], margin + rng.exponential(1 / max(rate, 1e-6))
    while t < T - margin:
        out.append(t)
        t += gap + rng.exponential(1 / rate)
    return out


def follow(target, dt, omega, zeta):
    """Insegue un bersaglio con inerzia (molla smorzata): accelera, arriva, si assesta."""
    x, v, out = float(target[0]), 0.0, []
    for g in target:
        x, v = M.spring(x, v, float(g), omega, zeta, dt)
        out.append(x)
    return np.array(out)


# ---------------------------------------------------------------- clip: fermo ma vivo
def idle(arm, seed, seconds=10.0, mass=4.0, energy=1.0, fps=30):
    """Respiro, sguardo, orecchie, coda, palpebre, peso che si sposta."""
    rng, r = np.random.default_rng(seed), Rig(arm)
    n = int(seconds * fps)
    t = np.arange(n + 1) / fps
    T, dt = n / fps, 1 / fps
    breaths = max(int(round(B.vitals(mass)["respiri_min"] / 60 * T * rng.uniform(.85, 1.15))), 1)
    ph = (t * breaths / T + .03 * wobble(rng, t, T)) % 1
    br = np.where(ph < .42, M.min_jerk(ph / .42), 1 - M.min_jerk((ph - .42) / .58))       # inspira piu' in fretta di quanto espiri
    yaw_t, pit_t, rol_t = np.zeros(n + 1), np.zeros(n + 1), np.zeros(n + 1)
    for e in events(rng, T, .42 * energy, margin=.8, gap=.9):                             # sguardi
        k = t >= e
        yaw_t[k] = rng.normal(0, .38) * energy
        pit_t[k] = rng.normal(-.02, .14)
        rol_t[k] = rng.normal(0, .07)
    home = t > T - 1.6
    yaw_t[home] = pit_t[home] = rol_t[home] = 0
    yaw_t, pit_t = np.clip(yaw_t, -.8, .8), np.clip(pit_t, -.3, .28)
    w = 60 / 9 * mass ** -.06 * rng.uniform(.8, 1.1)
    yaw, pit, rol = follow(yaw_t, dt, w, .82), follow(pit_t, dt, w, .85), follow(rol_t, dt, w * .8, .9)
    micro = .012 * np.stack([wobble(rng, t, T, 2.5, .7) for _ in range(3)], 1)
    eye_y = np.clip(follow(yaw_t, dt, 45, 1.0) - yaw, -.35, .35) + .02 * np.sign(wobble(rng, t, T, 1.5))   # gli occhi partono prima
    eye_p = np.clip(follow(pit_t, dt, 45, 1.0) - pit, -.25, .25)
    ears = []
    for _ in range(2):
        x = .10 * wobble(rng, t, T, .5)
        for e in events(rng, T, .35 * energy):
            q = np.clip((t - e) / .32, 0, 1)
            x = x + rng.choice([-1, 1]) * rng.uniform(.25, .6) * np.sin(np.pi * q) * np.exp(-2 * q) * np.cos(9 * q)
        ears.append(x)
    lid = np.zeros(n + 1)
    for e in events(rng, T, .16, margin=.4):
        slow = rng.random() < .3
        c, h, o = (.35, .30, .5) if slow else (.07, .04, .16)
        lid = np.maximum(lid, np.where(t < e + c, M.min_jerk((t - e) / c), 1 - M.min_jerk((t - e - c - h) / o)) * (t >= e))
    tail = sorted(x for x in r.names if x.startswith("coda"))
    ta, tp = .18 * (1 + .8 * wobble(rng, t, T, .4)) * energy, rng.integers(2, 5)
    sway = [wobble(rng, t, T, .4) for _ in range(3)]
    X, Z = np.array([1., 0, 0]), np.array([0, 0, 1.])
    frames = []
    for i in range(n + 1):
        r.begin()
        if r.has("busto"):
            r.scale["busto"] = np.array([1 + .022 * br[i], 1 + .004 * br[i], 1 + .026 * br[i]])
            r.turn("busto", rot(r.side, .006 * br[i]) @ rot(Z, .008 * sway[0][i]) @ rot(r.fwd, .008 * sway[1][i]))
        h = lambda f: rot(Z, f * (yaw[i] + micro[i, 0])) @ rot(r.side, f * (pit[i] + micro[i, 1])) @ rot(r.fwd, f * (rol[i] + micro[i, 2]))
        if r.has("collo"):
            r.turn("collo", h(.35))
        if r.has("testa"):
            r.turn("testa", h(.65 if r.has("collo") else 1))
        for j in (1, 2):
            if r.has(f"orecchio_{j}"):
                r.turn(f"orecchio_{j}", rot(Z, ears[j - 1][i]) @ rot(r.fwd, .4 * ears[j - 1][i]))
            if r.has(f"occhio_{j}"):
                r.turn(f"occhio_{j}", rot(Z, eye_y[i]) @ rot(X, eye_p[i]))
            if r.has(f"palpebra_{j}"):
                r.turn(f"palpebra_{j}", rot(r.side * -1, np.radians(-LID_CLOSE) * -lid[i]))
        for k, b in enumerate(tail):
            r.turn(b, rot(Z, ta[i] * (k + 1) / len(tail) * np.sin(2 * np.pi * tp * t[i] / T - .9 * k)) @ rot(X, .03 * sway[2][i] * k))
        for k, b in enumerate(("bl_su", "br_su")):          # braccia rilassate
            if r.has(b):
                r.turn(b, rot(r.side, .03 * sway[k][i] + .012 * br[i]))
        frames.append(r.basis())
    return bake(arm, f"fermo_{seed}", frames, {"seme": seed, "tipo": "fermo", "velocita_ms": 0.0})


LID_CLOSE = 118


# ---------------------------------------------------------------- clip: camminare, trottare, correre
def legs_of(r):
    four = [k for k in ("al", "ar", "pl", "pr") if r.has(f"{k}_su", f"{k}_giu")]
    return four if len(four) == 4 else [k for k in ("l", "r") if r.has(f"{k}_su", f"{k}_giu")]


def gait(arm, seed, speed=None, mass=20.0, cycles=4, fps=30):
    """Andatura naturale: lunghezza del passo (Alexander), cambio passo/trotto/galoppo (Froude), piedi fermi a terra (IK)."""
    rng, r = np.random.default_rng(seed), Rig(arm)
    legs = legs_of(r)
    if not legs:
        raise SystemExit("Per camminare servono le gambe: ossa al_su, al_giu, al_piede, ar_, pl_, pr_ (oppure l_, r_). Vedi references/copy.md, sezione Ossa.")
    foot = {k: r.tail[f"{k}_piede"] if r.has(f"{k}_piede") else r.tail[f"{k}_giu"] for k in legs}
    ankle = {k: r.tail[f"{k}_giu"] for k in legs}
    ground = min(f[2] for f in foot.values())
    hip = float(np.mean([r.head[f"{k}_su"][2] for k in legs])) - float(ground)
    if speed is None:
        speed = .55 * B.walk_speed_limit(hip) * rng.uniform(.85, 1.15)
    kind = B.gait_for(speed, hip, len(legs))
    g = B.GAITS[kind]
    stride = B.stride_length(speed, hip)
    period = stride / speed
    n = max(int(round(cycles * period * fps)), 8)
    t = np.arange(n + 1) / n * cycles                       # tempo in cicli
    run = kind in ("trotto", "galoppo", "corsa2")
    duty = float(np.clip(g["duty"] + rng.normal(0, .015), .2, .75))
    # la gamba non puo' allungarsi: se il passo e' troppo lungo si accorcia l'appoggio (corsa) o il passo (camminata)
    two = len(legs) == 2
    drop_max = hip * (.09 if run else .065)
    F = r.fwd
    heel = {k: np.array([*(ankle[k] - F * .35 * np.linalg.norm(foot[k][:2] - ankle[k][:2]))[:2], ground]) for k in legs}
    roll_on, roll_off = (-.30, .75) if two else (-.12, .43)     # tallone all'arrivo, punta alla spinta
    glide = {k: .3 if k in ("al", "ar") else 0.0 for k in legs}  # scapola: scorre sul torace e allunga il passo
    ahead, behind = {}, {}
    for k in legs:
        L = (np.linalg.norm(r.tail[f"{k}_su"] - r.head[f"{k}_su"]) + np.linalg.norm(r.tail[f"{k}_giu"] - r.head[f"{k}_giu"])) * .995
        for roll, sign, out in ((roll_on, 1, ahead), (roll_off, -1, behind)):
            piv = heel[k] if two and roll < 0 else foot[k]
            q = piv + rot(r.side, -roll) @ (ankle[k] - piv)
            h = r.head[f"{k}_su"]
            span = np.sqrt(max(L ** 2 - (h[2] - drop_max - q[2]) ** 2, 1e-9))
            out[k] = max((span - sign * ((q - h) @ F)) / (1 - glide[k]), .05 * hip)
    reach_max = float(min(ahead[k] + behind[k] for k in legs))
    if stride * duty > reach_max:
        if run:
            duty = max(reach_max / stride, .16)
        stride = min(stride, reach_max / duty)
        period = stride / speed
        n = max(int(round(cycles * period * fps)), 8)
        t = np.arange(n + 1) / n * cycles
    stride, period, reach = float(stride), float(period), float(stride * duty)
    front = {k: reach * ahead[k] / (ahead[k] + behind[k]) for k in legs}
    #                                  # il piede a terra arretra esattamente quanto avanza il corpo
    lift = hip * (.16 if run else .09) * rng.uniform(.85, 1.2)
    bob = hip * (.035 if run else .018)
    style = rng.normal(0, 1, 8)
    T = float(cycles)
    noise = [wobble(rng, t, T, 1.5) for _ in range(6)]
    per = {k: rng.normal(0, 1, (cycles, 3)) for k in legs}  # ogni passo e' leggermente diverso dal precedente
    Z = np.array([0, 0, 1.])
    root = r.order[0]
    pole = {}
    for k in legs:
        a, kn, c = r.head[f"{k}_su"], r.tail[f"{k}_su"], ankle[k]
        u = (c - a) / np.linalg.norm(c - a)
        p = (kn - a) - ((kn - a) @ u) * u
        pole[k] = p if np.linalg.norm(p) > 1e-3 * hip else F * (1 if k in ("l", "r", "pl", "pr") else -1)
    tail = sorted(x for x in r.names if x.startswith("coda"))
    drop = np.zeros(n + 1)

    def pose(i):
        c = t[i]
        r.begin()
        beat = 2 * np.pi * c * (1 if kind == "galoppo" else 2)
        up = bob * (np.cos(beat + (np.pi if run else 0)) + .15 * noise[0][i]) - bob - drop[i]
        r.move[root] = Z * up + r.side * hip * (.012 + .004 * style[0]) * np.sin(2 * np.pi * c) * (1 if two else .5)
        pitch = (.10 if kind == "galoppo" else .012) * np.sin(beat + .6) + (-.06 if kind == "corsa2" else 0)
        r.turn(root, rot(r.side, pitch + .006 * noise[1][i]) @ rot(F, (.03 + .006 * style[1]) * np.sin(2 * np.pi * c)) @ rot(Z, .03 * np.sin(2 * np.pi * c + .5)))
        if r.has("busto"):
            r.turn("busto", rot(Z, -(.05 + .01 * style[2]) * np.sin(2 * np.pi * c + .5)) @ rot(r.side, (-.16 if kind == "galoppo" else -.01) * np.sin(beat)))
        for b, f in (("collo", .5), ("testa", .5)):          # la testa resta stabile, come negli animali veri
            if r.has(b):
                r.turn(b, rot(r.side, -f * pitch * .9 + .02 * noise[2][i]) @ rot(Z, .025 * noise[3][i]) @ rot(r.side, .02 * np.sin(beat - .8)))
        for j, b in enumerate(tail):
            r.turn(b, rot(Z, (.07 + .03 * abs(style[3])) * np.sin(2 * np.pi * c - .7 * j)) @ rot(r.side, (.10 if run else .02) * np.sin(beat - .8 * j) / (j + 1)))
        need, slip = -1.0, 0.0
        for k in legs:
            ph = c - g["fasi"][k]
            s, q = int(np.floor(ph + 1e-9)) % cycles, (ph + 1e-9) % 1
            v = per[k]
            on = q < duty
            if on:                                          # appoggio: fermo rispetto al suolo; tallone, pianta, punta
                p = q / duty
                x, z = front[k] - reach * p, 0.0
                roll = (roll_off * M.min_jerk((p - .5) / .5) + roll_on * (1 - M.min_jerk(p / .18))) if two else roll_on + (roll_off - roll_on) * M.min_jerk(p)
                side = r.side * hip * .008 * v[s][0]
            else:                                           # volo: traiettoria a jerk minimo, senza strappi
                w = (q - duty) / (1 - duty)
                x = front[k] - reach + reach * M.min_jerk(w)
                z = lift * (1 + .12 * v[s][1]) * np.sin(np.pi * w ** .85) ** 1.3
                roll = roll_off + (roll_on - roll_off) * M.min_jerk(w) + (0 if two else .45 * np.sin(np.pi * w) ** 2)
                side = r.side * hip * .008 * (v[s][0] * (1 - M.min_jerk(w)) + v[(s + 1) % cycles][0] * M.min_jerk(w))
            piv = heel[k] if two and roll < 0 else foot[k]
            R = rot(r.side, -roll)
            ank = piv + F * x + Z * z + side + R @ (ankle[k] - piv)
            su, giu = f"{k}_su", f"{k}_giu"
            pa = r.parent[su]
            if glide[k]:
                r.move[su] = F * x * glide[k]
            if pa:
                r.solve_bone(pa)
            h = (r.H[pa] + r.D[pa] @ (r.head[su] - r.head[pa]) if pa else r.head[su]) + r.move.get(su, 0)
            l1, l2 = np.linalg.norm(r.tail[su] - r.head[su]), np.linalg.norm(r.tail[giu] - r.head[giu])
            if on:
                flat = np.linalg.norm((h - ank)[:2])
                need = max(need, (h - ank)[2] - np.sqrt(max((.995 * (l1 + l2)) ** 2 - flat ** 2, 0)))
            kn, an = M.two_bone_ik(h, ank, l1, l2, pole[k])
            r.aim[su], r.aim[giu] = kn - h, an - kn
            if r.has(f"{k}_piede"):
                r.aim[f"{k}_piede"] = R @ (r.tail[f"{k}_piede"] - r.head[f"{k}_piede"])
            if on:
                slip = max(slip, float(np.linalg.norm(an - ank)))
        for b, ph in (("bl", 0.0), ("br", np.pi)):           # braccia opposte alle gambe
            if r.has(f"{b}_su"):
                a = (.55 if run else .32) * (1 + .1 * style[4])
                r.turn(f"{b}_su", rot(r.side, a * np.sin(2 * np.pi * c + ph + .3)))
                if r.has(f"{b}_giu"):
                    r.turn(f"{b}_giu", rot(r.side, (1.25 if run else .22) + .18 * np.sin(2 * np.pi * c + ph)))
        return need, slip

    from scipy.ndimage import gaussian_filter1d, maximum_filter1d
    wid = max(n / cycles * .05, 1)
    for _ in range(4):                                      # il bacino scende quanto basta perche' i piedi arrivino a terra
        need = np.array([pose(i)[0] for i in range(n + 1)])
        if need.max() < 1e-4 * hip:
            break
        add = maximum_filter1d(np.maximum(need[:-1], 0), int(4 * wid) | 1, mode="wrap")
        add = gaussian_filter1d(add, wid, mode="wrap") * 1.02
        drop = drop + np.r_[add, add[0]]
    frames, slip = [], 0.0
    for i in range(n + 1):
        slip = max(slip, pose(i)[1])
        frames.append(r.basis())
    act = bake(arm, f"{kind.rstrip('2')}_{seed}", frames, {"seme": seed, "tipo": kind.rstrip("2"), "velocita_ms": float(speed)})
    info = dict(clip=act.name, andatura=kind.rstrip("2"), velocita_ms=round(float(speed), 3), passo_m=round(float(stride), 3), passi_al_secondo=round(float(1 / period), 2),
                appoggio=round(float(duty), 2), abbassamento_bacino_mm=round(float(drop.max()) * 1000, 1), froude=round(float(speed ** 2 / (9.80665 * hip)), 3), scivolamento_piedi_mm=round(slip * 1000, 2))
    return act, info


def turntable(seconds=6, fps=30, objects=None):
    """Camera che gira attorno al soggetto a velocita' costante."""
    obs = objects or [o for o in bpy.context.scene.objects if o.type in ("MESH", "POINTCLOUD") and o.name != "Piano"]
    lo, hi = S.bounds(obs)
    c, rad = (lo + hi) / 2, np.linalg.norm(hi - lo) / 2
    piv = S.link(bpy.data.objects.new("Perno camera", None))
    piv.location = c
    cam = S.camera("Camera giro", 70)
    d = rad / np.sin(np.arctan(18 / 70)) * 1.05
    S.look_at(cam, c + np.array([0, -d * .97, d * .24]), c)
    cam.parent = piv
    cam.matrix_parent_inverse = piv.matrix_world.inverted()
    bpy.context.view_layer.update()
    cam.parent = piv
    n = int(seconds * fps)
    piv.rotation_euler = (0, 0, 0); piv.keyframe_insert("rotation_euler", frame=1)
    piv.rotation_euler = (0, 0, 2 * np.pi); piv.keyframe_insert("rotation_euler", frame=n + 1)
    for fc in curves(piv.animation_data.action):
        for k in fc.keyframe_points:
            k.interpolation = "LINEAR"
    return cam, n
