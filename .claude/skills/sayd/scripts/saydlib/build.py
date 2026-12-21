"""Copy, passo 2: dalla scheda del soggetto (spec) al modello 3D con pelo, occhi e materiali.

Coordinate della spec: pixel della foto (u destra, v basso) + w = profondita' verso chi guarda, sempre in pixel.
Mondo Blender: X = u, Y = -w, Z = -v, in metri veri (serve "altezza_reale_m").
"""
import json
from pathlib import Path

import bpy
import cv2
import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

from . import analyze as A
from . import rig as R
from . import scene as S
from .science import physics
from .sdf import Grid, part_sdf, smax, smin


def smoothstep(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


class Subject:
    def __init__(self, spec, base="."):
        self.spec = spec
        self.base = Path(base)
        self.rng = np.random.default_rng(spec.get("seed", 1))
        self.parts = spec.get("parts", [])
        self.solid = [p for p in self.parts if p.get("op") != "sub"]
        self.has_photo = bool(spec.get("image"))
        if self.has_photo:
            p = Path(spec["image"])
            rgb, alpha = A.load(p if p.is_absolute() else self.base / p)
            self.rgb = rgb
            self.mask = A.segment(rgb, alpha, spec.get("segmentation", {}))
            self.ori = A.orientation(rgb, self.mask)
            ys, xs = np.where(self.mask)
            self.box = np.array([xs.min(), ys.min(), xs.max(), ys.max()], float)
            # colori estesi oltre il bordo, cosi' lo sfondo non sporca il modello
            core = cv2.erode(self.mask, np.ones((3, 3), np.uint8), iterations=2)
            if core.sum() < 50:
                core = self.mask
            idx = distance_transform_edt(core == 0, return_distances=False, return_indices=True)
            self.albedo = S.srgb_to_linear(rgb[idx[0], idx[1]] / 255.0)
            self.photo = self.albedo.copy()
            self.seen = np.median(self.albedo[self.mask > 0], 0)           # colore tipico come lo vede l'occhio nella foto
        else:
            from .sdf import part_bounds
            lo = np.min([part_bounds(p, 0)[0] for p in self.solid], 0)
            hi = np.max([part_bounds(p, 0)[1] for p in self.solid], 0)
            self.box = np.array([lo[0], lo[1], hi[0], hi[1]], float)
        px_h = self.box[3] - self.box[1]
        self.scale = float(spec.get("altezza_reale_m", 1.0)) / px_h      # metri per pixel
        self.u0 = (self.box[0] + self.box[2]) / 2
        self.v0 = float(spec.get("suolo_v", self.box[3]))

    # ------------------------------------------------------------ coordinate
    def world(self, p):
        p = np.asarray(p, float)
        return np.stack([(p[..., 0] - self.u0), -p[..., 2], (self.v0 - p[..., 1])], -1) * self.scale

    def world_dir(self, d):
        d = np.asarray(d, float)
        return np.stack([d[..., 0], -d[..., 2], -d[..., 1]], -1)

    # ------------------------------------------------------------ volume
    def volume(self):
        x0, y0, x1, y1 = self.box
        from .sdf import part_bounds
        lo, hi = np.array([x0, y0, 0.]), np.array([x1, y1, 0.])
        for p in self.solid:
            a, b = part_bounds(p, 0)
            lo[2], hi[2] = min(lo[2], a[2]), max(hi[2], b[2])
            if not self.has_photo:
                lo, hi = np.minimum(lo, a), np.maximum(hi, b)
        inflate = self.spec.get("gonfia", 1.0 if not self.solid else 0.35)
        if self.has_photo:
            edt = cv2.distanceTransform(self.mask, cv2.DIST_L2, 5)
            t = edt.max() * inflate
            lo[2], hi[2] = min(lo[2], -t), max(hi[2], t)
        step = float(self.spec.get("voxel", max((hi - lo).max() / 330, .6)))
        g = Grid(lo - 5 * step, hi + 5 * step, step)
        for p in self.solid:
            g.add(p)
        for p in self.parts:
            if p.get("op") == "sub":
                g.add(p)
        if self.has_photo:
            self._fit_to_mask(g, edt, inflate)
        for e in self.spec.get("occhi", []):
            self._socket(g, e)
        self.grid = g
        v, f = g.mesh(self.spec.get("liscia", 0.7))
        v, f = self._largest(v, f)
        self.v, self.f = v, f
        return v, f

    def _socket(self, g, e):
        """Apre le palpebre (ellisse 'apertura') e appoggia il bulbo appena sotto la pelle."""
        au, av, aw = g.axes()
        a, b = e.get("apertura", [e["r"] * .85, e["r"] * .66])
        an = np.radians(e.get("angolo", 0))
        uu, vv = np.meshgrid(au - e["c"][0], av - e["c"][1], indexing="ij")
        x, y = uu * np.cos(an) + vv * np.sin(an), -uu * np.sin(an) + vv * np.cos(an)
        y = y / (1 - .35 * np.clip(np.abs(x) / a, 0, 1) ** 2)      # estremita' a mandorla
        q = np.hypot(x / a, y / b)
        inside = g.d < 0
        top = np.where(inside.any(2), aw[g.n[2] - 1 - inside[:, :, ::-1].argmax(2)], np.nan)
        ring = (q > .9) & (q < 1.25) & np.isfinite(top)
        if not ring.any():
            raise SystemExit(f"L'occhio in {e['c'][:2]} e' fuori dal soggetto: controlla le coordinate.")
        m = min((a + b) / 2, .97 * e["r"])
        cw = float(np.median(top[ring])) - np.sqrt(e["r"] ** 2 - m ** 2) + e.get("sporge", 0.0)
        e["c"] = [e["c"][0], e["c"][1], cw]
        hole = np.maximum(((q - 1) * min(a, b))[..., None], (cw - .5 * e["r"]) - aw)
        g.d = smax(g.d, -hole.astype(np.float32), 1.5 * g.step)
        self.spec.setdefault("zone_nude", []).append({"c": e["c"][:2], "r": [a * 1.12, b * 1.15], "angolo": e.get("angolo", 0)})

    def _fit_to_mask(self, g, edt, inflate):
        """Riempie cio' che le parti non coprono e taglia cio' che esce: la sagoma combacia con la foto."""
        au, av, aw = g.axes()
        uu, vv = np.meshgrid(au, av, indexing="ij")
        smp = lambda im, o=1: map_coordinates(im.astype(np.float32), [vv, uu], order=o, mode="nearest")
        sd = smp(cv2.GaussianBlur(A.signed_distance(self.mask), (0, 0), 1.0))
        if inflate > 0:
            covered = g.d.min(2) < 0
            half = inflate * np.sqrt(np.maximum(smp(edt) * (2 * edt.max() - smp(edt)), 0))
            if covered.any():
                mid = (np.where(g.d < 0, aw, np.nan))
                with np.errstate(all="ignore"):
                    import warnings
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        wc = np.nanmean(mid, axis=2)
                wt = gaussian_filter(covered.astype(np.float32), 6) + 1e-6
                near = distance_transform_edt(~covered, return_distances=False, return_indices=True)
                wc = np.where(covered, wc, wc[near[0], near[1]])
                wc = gaussian_filter(np.nan_to_num(wc), 6)
                near_edge = smoothstep(distance_transform_edt(~covered) * g.step, 0, 6)
                half = half * np.where(covered, 0, .25 + .75 * near_edge)
                half = np.where(covered, -4 * g.step, half)
            else:
                wc = np.zeros_like(half)
            for k, w in enumerate(aw):
                g.d[:, :, k] = smin(g.d[:, :, k], np.abs(w - wc) - half, 3 * g.step)
        g.d = smax(g.d, sd[..., None] + self._fur_standoff(), 3 * g.step)

    def _fur_standoff(self):
        """Il pelo sporge dalla pelle: il corpo va rientrato di altrettanto, o la sagoma ingrassa."""
        fs = self.spec.get("pelo")
        if not fs or not self.solid:
            return 0.0
        mm = np.median([q.get("pelo", {}).get("lunghezza_mm", fs.get("lunghezza_mm", 12)) for q in self.solid])
        return .6 * mm * 1e-3 / self.scale * np.sin(np.radians(fs.get("alzata_gradi", 22)))

    @staticmethod
    def _largest(v, f):
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        e = np.r_[f[:, :2], f[:, 1:]]
        n, lab = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (len(v), len(v))), False)
        if n > 1:
            size = np.bincount(lab)
            keep = size[lab] > 0.01 * size.max()
            f = f[keep[f].all(1)]
            new = np.cumsum(keep) - 1
            v, f = v[keep], new[f].astype(np.int32)
        return v, f

    def normals(self, v, f):
        fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
        n = np.zeros_like(v)
        for i in range(3):
            np.add.at(n, f[:, i], fn)
        n = unit(n)
        # verso fuori: il gradiente della distanza punta all'esterno
        c = self.sample_sdf(v + n * 2 * self.grid.step) - self.sample_sdf(v - n * 2 * self.grid.step)
        if np.median(c) < 0:
            n, self.flip = -n, True
        else:
            self.flip = False
        return n

    def sample_sdf(self, p):
        q = (p - self.grid.lo) / self.grid.step
        return map_coordinates(self.grid.d, q.T, order=1, mode="nearest")

    # ------------------------------------------------------------ colore
    def prepare_color(self):
        """Mappa di profondita' (chi e' visibile nella foto) + tessuto sintetico per i lati nascosti."""
        if not self.has_photo:
            return
        g = self.grid
        au, av, aw = g.axes()
        inside = g.d < 0
        top = np.where(inside.any(2), aw[g.n[2] - 1 - inside[:, :, ::-1].argmax(2)], -1e6)
        self.depth = top.astype(np.float32)
        self.tile = self._quilt()

    def _quilt(self, size=512, patch=48, over=12):
        """Texture synthesis (image quilting, Efros & Freeman 2001) da una zona 'pulita' della foto."""
        reg = self.spec.get("tessuto_dietro")
        m = np.zeros(self.mask.shape, np.uint8)
        if reg:
            cv2.fillPoly(m, [np.asarray(reg, np.int32)], 1)
        m &= cv2.erode(self.mask, np.ones((5, 5), np.uint8))
        if m.sum() < patch * patch:
            m = cv2.erode(self.mask, np.ones((5, 5), np.uint8))
        while True:
            ok = cv2.erode(m, np.ones((patch, patch), np.uint8), anchor=(0, 0), borderValue=0)
            ys, xs = np.where(ok)
            h, w = m.shape
            sel = (ys + patch <= h) & (xs + patch <= w)
            ys, xs = ys[sel], xs[sel]
            if len(ys) > 20 or patch <= 8:
                break
            patch, over = patch // 2, max(over // 2, 2)
        if len(ys) == 0:
            return np.broadcast_to(self.albedo[self.mask > 0].mean(0), (size, size, 3)).copy()
        src = self.albedo.astype(np.float32)
        low = cv2.GaussianBlur(src, (0, 0), 30)          # toglie l'ombreggiatura larga
        src = np.clip(src * (src[m > 0].mean(0) / np.maximum(low, 1e-3)) ** .7, 0, 1)
        step = patch - over
        n = size // step + 2
        out = np.zeros((n * step + over, n * step + over, 3), np.float32)
        for i in range(n):
            for j in range(n):
                y, x = i * step, j * step
                pick = self.rng.integers(0, len(ys), 40)
                best, be = 0, np.inf
                if i or j:
                    cur = out[y:y + patch, x:x + patch]
                    for c in pick:
                        b = src[ys[c]:ys[c] + patch, xs[c]:xs[c] + patch]
                        e = (((b - cur)[:, :over] ** 2).sum() if j else 0) + (((b - cur)[:over] ** 2).sum() if i else 0)
                        if e < be:
                            best, be = c, e
                else:
                    best = pick[0]
                b = src[ys[best]:ys[best] + patch, xs[best]:xs[best] + patch]
                a = np.ones((patch, patch), np.float32)
                ramp = np.linspace(0, 1, over)
                if j:
                    a[:, :over] *= ramp
                if i:
                    a[:over] *= ramp[:, None]
                cur = out[y:y + patch, x:x + patch]
                cur[:] = cur * (1 - a[..., None]) + b * a[..., None]
        out = out[:size, :size]
        k = 48                                             # bordi che combaciano
        r = np.linspace(0, 1, k)[:, None, None]
        out[-k:] = out[-k:] * (1 - r) + out[:k][::-1] * r
        r = np.linspace(0, 1, k)[None, :, None]
        out[:, -k:] = out[:, -k:] * (1 - r) + out[:, :k][:, ::-1] * r
        return out

    @staticmethod
    def _bilinear(im, u, v, wrap=False):
        return np.stack([map_coordinates(im[..., c], [v, u], order=1, mode="grid-wrap" if wrap else "nearest")
                         for c in range(im.shape[2])], -1)

    def frontness(self, p, n):
        """1 = la foto vede questo punto, 0 = nascosto o girato."""
        q = np.clip(np.round((p[:, :2] - self.grid.lo[:2]) / self.grid.step).astype(int), 0, self.grid.n[:2] - 1)
        hidden = self.depth[q[:, 0], q[:, 1]] - p[:, 2]
        return smoothstep(n[:, 2], .02, .30) * (1 - smoothstep(hidden, 4 * self.grid.step, 12 * self.grid.step))

    def fill_color(self, p, n):
        """Colore dei lati nascosti: tessuto sintetico proiettato sui tre assi."""
        w = np.abs(n) ** 4
        w /= w.sum(1, keepdims=True) + 1e-9
        s = self.tile.shape[0]
        t = lambda a, b: self._bilinear(self.tile, a % s, b % s, True)
        c = w[:, 2:3] * t(p[:, 0], p[:, 1]) + w[:, 0:1] * t(p[:, 2] + 137, p[:, 1]) + w[:, 1:2] * t(p[:, 0], p[:, 2] + 71)
        if self.spec.get("mantello"):                       # disegno del manto dove la foto non arriva: solo rapporto chiaro/scuro, cosi' la taratura vale ancora
            from .science import biology
            c = c * biology.coat(p * self.scale, np.tile(self.seen, (len(p), 1)), self.spec["mantello"], self.spec.get("seed", 1)) / np.maximum(self.seen, 1e-4)
        return c

    def color(self, p, n, sample_at=None):
        if not self.has_photo:
            return self.part_color(p)
        q = p if sample_at is None else sample_at
        fr = self.frontness(p, n)[:, None]
        return self._bilinear(self.albedo, q[:, 0], q[:, 1]) * fr + self.fill_color(p, n) * (1 - fr)

    def part_color(self, p):
        w = self.weights(p, self.spec.get("sfuma_colori", 6))
        cols = np.stack([S.hex_linear(q.get("colore", "#8a7f72")) for q in self.solid])
        c = w @ cols
        pat = self.spec.get("mantello")
        if pat:
            from .science import biology
            c = biology.coat(p * self.scale, c, pat, self.spec.get("seed", 1))
        return c

    # ------------------------------------------------------------ parti e zone
    def weights(self, p, sigma=8.0):
        """Quanto ogni punto appartiene a ogni parte (somma = 1)."""
        d = np.stack([part_sdf(p.astype(np.float32), q) for q in self.solid], 1)
        w = np.exp(-np.maximum(d - d.min(1, keepdims=True), 0) / sigma)
        return w / w.sum(1, keepdims=True)

    def zone(self, p, z):
        """Zone senza pelo o speciali: ellisse nella foto (c, r) con angolo, limitata alla faccia davanti."""
        a = np.radians(z.get("angolo", 0))
        d = p[:, :2] - np.asarray(z["c"][:2], float)
        x = (d[:, 0] * np.cos(a) + d[:, 1] * np.sin(a)) / z["r"][0]
        y = (-d[:, 0] * np.sin(a) + d[:, 1] * np.cos(a)) / z["r"][1]
        inside = 1 - smoothstep(np.hypot(x, y), .85, 1.1)
        if len(z["c"]) > 2:
            inside = inside * (np.abs(p[:, 2] - z["c"][2]) < z.get("prof", 40))
        return inside

    # ------------------------------------------------------------ pelo
    def fur(self):
        fs = self.spec.get("pelo")
        if not fs or not self.solid:
            return None
        rng = self.rng
        v, f, vn = self.v, self.f, self.vn
        a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
        cen = (a + b + c) / 3
        ar = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2
        wp = self.weights(cen, 10)
        dens = wp @ np.array([q.get("pelo", {}).get("densita", 1.0) for q in self.solid])
        for z in self.spec.get("zone_nude", []):
            dens = dens * (1 - self.zone(cen, z))
        for z in self.spec.get("zone_pelo", []):           # sopracciglia, barba, criniera: pelo in piu' in un punto preciso
            k = self.zone(cen, z)
            dens = dens * (1 - k) + z.get("densita", 1.0) * k
        ar = ar * dens
        n = int(fs.get("ciocche", 200000))
        tri = rng.choice(len(f), n, p=ar / ar.sum())
        r1, r2 = np.sqrt(rng.random(n)), rng.random(n)
        bary = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], 1)
        root = (bary[:, :, None] * v[f[tri]]).sum(1)
        nor = unit((bary[:, :, None] * vn[f[tri]]).sum(1))
        w = self.weights(root, 12)

        def per_part(key, default):
            return w @ np.array([q.get("pelo", {}).get(key, fs.get(key, default)) for q in self.solid], float)
        mm = 1e-3 / self.scale
        length = per_part("lunghezza_mm", 12) * mm
        lift = np.radians(per_part("alzata_gradi", 22))
        for z in self.spec.get("zone_corte", []):
            length = length * (1 - .8 * self.zone(root, z))
        extra = [(z, self.zone(root, z)) for z in self.spec.get("zone_pelo", [])]
        for z, k in extra:
            length = length * (1 - k) + z.get("lunghezza_mm", 12) * mm * k
            lift = lift * (1 - k) + np.radians(z.get("alzata_gradi", 22)) * k
        # verso di crescita: guida per parte (flusso o "da un punto"), poi corretto con la foto
        guide = np.zeros((n, 3))
        for i, q in enumerate(self.solid):
            h = q.get("pelo", {})
            if "da" in h:
                g = unit(root - np.asarray(h["da"], float))
            else:
                g = np.broadcast_to(unit(np.asarray(h.get("verso", fs.get("verso", [0, 1, 0])), float)), (n, 3))
            guide += w[:, i:i + 1] * g
        for z, k in extra:
            if "verso" in z:
                guide = guide * (1 - k[:, None]) + unit(np.asarray(z["verso"], float)) * k[:, None]
        tan = lambda d: unit(d - (d * nor).sum(1, keepdims=True) * nor)
        t = tan(guide + 1e-6)
        fr = self.frontness(root, nor) if self.has_photo else np.zeros(n)
        if self.has_photo and fs.get("segui_foto", 1) > 0:
            o = self._bilinear(self.ori, root[:, 0], root[:, 1])
            od = tan(np.c_[o[:, :2], np.zeros(n)])
            sgn = np.sign((od * t).sum(1, keepdims=True))
            agree = np.abs((od * t).sum(1))
            k = (fr * np.clip(o[:, 2] * 1.6, 0, 1) * smoothstep(agree, .15, .7) * .75 * fs.get("segui_foto", 1))[:, None]
            t = tan(t * (1 - k) + od * sgn * k)
        jit = fs.get("disordine", .22)
        t = tan(t + rng.normal(0, jit, (n, 3)))
        lift = np.clip(lift * rng.lognormal(0, .3, n), .05, 1.4)
        guard = rng.random(n) < .12                        # peli di giarra: piu' lunghi e robusti
        length = length * rng.lognormal(-.03, .22, n) * np.where(guard, 1.3, 1)

        K = int(fs.get("punti", 6))
        s = np.linspace(0, 1, K)
        d0 = nor * np.sin(lift)[:, None] + t * np.cos(lift)[:, None]
        pts = np.empty((n, K, 3))
        pts[:, 0] = root - nor * .6 * self.grid.step
        curl = fs.get("riccio", 0.0)
        side = np.cross(nor, t)
        ph = rng.uniform(0, 2 * np.pi, n)[:, None]
        down = np.array([0, 1., 0]) * fs.get("gravita", .12)
        for i in range(1, K):
            u = s[i]
            d = unit(d0 * (1 - .45 * u) + t * .45 * u + down * u * u)
            if curl:
                d = unit(d + curl * (side * np.cos(6 * u + ph) + nor * .5 * np.sin(6 * u + ph)))
            pts[:, i] = pts[:, i - 1] + d * (length / (K - 1))[:, None]
        # ciuffi: le punte vicine si attirano
        cl = fs.get("ciuffi", .45)
        if cl > 0:
            m = max(n // int(fs.get("peli_per_ciuffo", 28)), 1)
            cid = rng.choice(n, m, replace=False)
            _, near = cKDTree(root[cid]).query(root)
            lead = cid[near]
            tip = root[lead][:, None] + (pts[lead] - pts[lead][:, :1]) * (length / length[lead])[:, None, None]
            k = (cl * rng.uniform(.5, 1, n)[:, None] * s ** 1.6)[..., None]
            pts = pts * (1 - k) + tip * k
        # vento: la foto (o la richiesta) da' direzione e velocita', la fisica da' la piega
        wind = self.spec.get("vento") or {}
        spd = float(wind.get("velocita_ms", 0))
        dia = float(fs.get("diametro_um", 60)) * 1e-6
        bend = physics.hair_bend(length * self.scale, dia, spd)
        if spd > 0:
            wd = unit(np.asarray(wind.get("verso", [1, 0, 0]), float))
            shelter = .35 + .65 * np.clip((-wd * nor).sum(1) * .5 + .5, 0, 1)     # il lato sottovento e' riparato
            off = (bend * shelter * length * rng.uniform(.7, 1.3, n))[:, None, None] * (s ** 2)[None, :, None] * wd
            new = pts + off
            seg = np.diff(new, axis=1)                     # riporta ogni pelo alla sua lunghezza
            seg = unit(seg) * np.linalg.norm(np.diff(pts, axis=1), axis=2, keepdims=True)
            pts = np.concatenate([pts[:, :1], pts[:, :1] + np.cumsum(seg, 1)], 1)
        # niente peli che rientrano nel corpo
        q = pts[:, 1:].reshape(-1, 3)
        sd = self.sample_sdf(q)
        push = np.clip(.4 * self.grid.step - sd, 0, 6 * self.grid.step)
        q += np.repeat(nor, K - 1, 0) * push[:, None]
        pts[:, 1:] = q.reshape(n, K - 1, 3)

        real = self.spec.get("pelo", {}).get("densita_reale_cm2")
        cover = float(fs.get("spessore", 1.0))
        area_px = ar.sum()
        rad = cover * np.sqrt(area_px / n) * .16           # meno ciocche = piu' spesse, stessa copertura
        radius = rad * np.where(guard, 1.25, 1)[:, None] * (1 - .85 * s ** 2.2)[None]
        self.hair = dict(pts=pts, radius=radius, root=root, nor=nor, tri=tri, bary=bary, guard=guard, s=s,
                         mid=pts[:, int(K * .6)], jitter=rng.lognormal(0, .12, n), length=length)
        self.hair_info = {"ciocche": n, "spessore_mm": round(2e3 * rad * self.scale, 3),
                          "piega_vento_media": round(float(np.mean(bend)), 3)}
        if real:
            self.hair_info["peli_reali_stimati"] = int(real * 1e4 * area_px * self.scale ** 2)
        return self.hair

    def hair_colors(self):
        h = self.hair
        tint = self.spec["pelo"].get("colore")
        base = np.tile(S.hex_linear(tint), (len(h["root"]), 1)) if tint else self.color(h["root"], h["nor"], sample_at=h["mid"])
        base = base * h["jitter"][:, None]
        k = np.interp(h["s"], [0, .35, .75, 1], [.55, .95, 1.12, 1.0])
        band = np.where(h["guard"][:, None], np.interp(h["s"], [0, .7, .85, 1], [1, 1, .8, .55]), 1)   # agouti
        return np.clip(base[:, None] * (k[None] * band)[..., None], .002, .98)


# -------------------------------------------------------------------- oggetti Blender
def skin_material(sub):
    m, n = S.material("SayD Superficie")
    mt = sub.spec.get("materiale", {})
    col = n("ShaderNodeAttribute", _={"attribute_name": "Col"}).outputs["Color"]
    if sub.has_photo:
        im = S.image_from_array("SayD Foto", S.linear_to_srgb(sub.albedo))
        uv = n("ShaderNodeUVMap", _={"uv_map": "foto"})
        tex = n("ShaderNodeTexImage", Vector=uv, _={"image": im, "extension": "EXTEND", "interpolation": "Cubic"})
        fr = n("ShaderNodeAttribute", _={"attribute_name": "davanti"}).outputs["Fac"]
        mix = n("ShaderNodeMix", _={"data_type": "RGBA"}, i0=fr)
        n.plug(mix.inputs[6], col)
        n.plug(mix.inputs[7], tex.outputs["Color"])
        col = mix.outputs[2]
    if sub.hair is not None:                               # sotto il pelo la pelle e' in ombra
        nude = n("ShaderNodeAttribute", _={"attribute_name": "nudo"}).outputs["Fac"]
        dark = n("ShaderNodeMix", _={"data_type": "RGBA", "blend_type": "MULTIPLY"}, i0=1.0)
        n.plug(dark.inputs[6], col)
        ramp = n("ShaderNodeMapRange", Value=nude)
        ramp.inputs["To Min"].default_value, ramp.inputs["To Max"].default_value = .55, 1.0
        n.plug(dark.inputs[7], ramp.outputs[0])
        col = dark.outputs[2]
    spec_level = 0.5
    if sub.hair is not None:
        k = n("ShaderNodeMath", _={"operation": "MULTIPLY"}, i0=nude, i1=.5)
        spec_level = k.outputs[0]
    b = n("ShaderNodeBsdfPrincipled", Base_Color=col, Specular_IOR_Level=spec_level, Roughness=mt.get("rugosita", .55), Metallic=mt.get("metallo", 0.0),
          IOR=mt.get("ior", 1.45))
    b.inputs["Coat Weight"].default_value = mt.get("lucido", 0.0)
    b.inputs["Coat Roughness"].default_value = .05
    b.inputs["Transmission Weight"].default_value = mt.get("trasparenza", 0.0)
    b.inputs["Subsurface Weight"].default_value = mt.get("carne", 0.0)
    b.inputs["Subsurface Radius"].default_value = (1.0, .35, .18)
    b.inputs["Subsurface Scale"].default_value = mt.get("carne_mm", 3) * 1e-3
    if mt.get("rilievo", 0):
        if sub.has_photo:
            g = cv2.cvtColor(sub.rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
            hp = np.clip(.5 + 1.2 * (g - cv2.GaussianBlur(g, (0, 0), 6)), 0, 1)
            him = S.image_from_array("SayD Rilievo", np.repeat(hp[..., None], 3, 2), "Non-Color")
            hgt = n("ShaderNodeTexImage", Vector=uv, _={"image": him, "extension": "EXTEND"}).outputs["Color"]
        else:
            hgt = n("ShaderNodeTexNoise", Scale=120 / float(sub.spec.get("altezza_reale_m", 1)), Detail=10.0).outputs[0]
        bump = n("ShaderNodeBump", Height=hgt, Strength=mt["rilievo"], Distance=2 * sub.scale)
        n.plug(b.inputs["Normal"], bump.outputs[0])
    n("ShaderNodeOutputMaterial", Surface=b)
    return m


def hair_material(rough=.32):
    m, n = S.material("SayD Pelo")
    a = n("ShaderNodeAttribute", _={"attribute_name": "Col"})
    h = n("ShaderNodeBsdfHairPrincipled", _={"parametrization": "COLOR"}, Color=a.outputs["Color"], Roughness=rough)
    h.inputs["Radial Roughness"].default_value = .4
    h.inputs["IOR"].default_value = 1.55                   # cheratina
    n("ShaderNodeOutputMaterial", Surface=h)
    return m


def eye(sub, e, idx):
    """Occhio vero: bulbo, iride incavata con fibre, pupilla (tonda o a fessura), cornea che rifrange."""
    R = float(e["r"])
    N = 512
    y, x = np.mgrid[-1:1:N * 1j, -1:1:N * 1j]
    rr, th = np.hypot(x, y), np.arctan2(y, x)
    ir = float(e.get("iride", .8))
    rng = np.random.default_rng(sub.spec.get("seed", 1) * 31 + 5)
    c0, c1 = S.hex_linear(e.get("colore", "#7fa65a")), S.hex_linear(e.get("colore_interno", e.get("colore", "#7fa65a")))
    q = rr / ir
    fib = np.zeros_like(rr)
    for k in range(5, 90, 3):                              # fibre radiali del collagene
        fib += np.sin(k * th + rng.uniform(0, 6.28) + 2.5 * q * rng.normal()) / k ** .55
    fib = 1 + .16 * fib / np.abs(fib).max() * 2
    img = (c1 * (1 - smoothstep(q, .25, .85))[..., None] + c0 * smoothstep(q, .25, .85)[..., None]) * fib[..., None]
    img *= (1 - .85 * smoothstep(q, .82, 1.0))[..., None]  # anello limbare scuro
    sclera = S.hex_linear(e.get("sclera", "#3a2a22"))      # negli animali si vede quasi solo il bordo scuro
    img = np.where((q > 1)[..., None], sclera * (.15 + .85 * smoothstep(q, 1, 1.12))[..., None], img)
    pw, ph = e.get("pupilla", [.32, .32])
    if pw < ph * .8:                                       # fessura: intersezione di due cerchi
        k = (ph * ph - pw * pw) / (2 * pw)
        d = np.hypot(np.abs(x) + k, y) - (k + pw)
    else:
        d = np.hypot(x / pw, y / ph) * pw - pw
    img *= smoothstep(d, -.012, .02)[..., None]
    im = S.image_from_array(f"SayD Iride {idx}", S.linear_to_srgb(np.clip(img, 0, 1)))
    e["_img"], e["_nome"] = np.clip(img, 0, 1), im.name

    def dome(r, zf, seg=64, rings=48):
        t = np.linspace(0, np.pi, rings)
        p = np.linspace(0, 2 * np.pi, seg, endpoint=False)
        T, P = np.meshgrid(t, p, indexing="ij")
        loc = np.stack([np.sin(T) * np.cos(P), np.sin(T) * np.sin(P), np.cos(T)], -1) * r
        loc[..., 2] = zf(np.sin(T), loc[..., 2])
        i = np.arange(rings - 1)[:, None] * seg + np.arange(seg)
        j = np.arange(rings - 1)[:, None] * seg + (np.arange(seg) + 1) % seg
        return loc.reshape(-1, 3), np.stack([j, j + seg, i + seg, i], -1).reshape(-1, 4)   # normali verso fuori
    look = np.asarray(e.get("guarda", [0, 0]), float)
    fw = unit(np.array([look[0], look[1], 1.0]))
    right = unit(np.cross([0, 1, 0], fw))
    M = np.stack([right, np.cross(fw, right), fw], 0)
    # iride: disco incavato; cornea: calotta sporgente (raggio di curvatura minore del bulbo)
    flat = lambda s, z: np.where((s < ir) & (z > 0), R * (np.sqrt(1 - ir ** 2) - .10 * (1 - (s / ir) ** 2)), z)
    bulge = lambda s, z: np.where((s < ir) & (z > 0), z + R * .10 * np.maximum(1 - (s / ir) ** 2, 0), z)
    obs = []
    for name, r, fn in (("Bulbo", R, flat), ("Cornea", R * .997, bulge)):
        loc, f = dome(r, fn)
        if name == "Cornea":                               # solo la calotta davanti all'iride
            f = f[((np.hypot(loc[f, 0], loc[f, 1]) < R * ir * 1.02) & (loc[f, 2] > 0)).all(1)]
        w = sub.world(loc @ M + np.asarray(e["c"], float))
        ob = S.mesh_object(f"{name} {idx}", w, f)
        if name == "Bulbo":
            uv = ob.data.uv_layers.new(name="iride")
            vi = np.empty(len(ob.data.loops), np.int32)
            ob.data.loops.foreach_get("vertex_index", vi)
            c = loc[vi, :2] / R * .5 + .5
            uv.data.foreach_set("uv", np.c_[c[:, 0], 1 - c[:, 1]].astype(np.float32).ravel())
            m, n = S.material(f"SayD Iride {idx}")
            tex = n("ShaderNodeTexImage", _={"image": im})
            b = n("ShaderNodeBsdfPrincipled", Base_Color=tex.outputs["Color"], Roughness=.35)
            b.inputs["Emission Color"].default_value = (*c0, 1)
            n("ShaderNodeOutputMaterial", Surface=b)
        else:
            m, n = S.material(f"SayD Cornea {idx}")
            n("ShaderNodeOutputMaterial", Surface=n("ShaderNodeBsdfGlass", Color=(1, 1, 1, 1), Roughness=0.0, IOR=1.376))
            ob.visible_shadow = ob.visible_diffuse = False
        ob.data.materials.append(m)
        ob["sayd_ruolo"] = "occhio"
        obs.append(ob)
    return obs


def whiskers(sub, spec):
    rng = np.random.default_rng(sub.spec.get("seed", 1) + 99)
    pts, rad, K = [], [], 14
    s = np.linspace(0, 1, K)
    for g in spec:
        for i in range(int(g.get("n", 10))):
            c = np.asarray(g["c"], float) + rng.normal(0, 1, 3) * np.asarray(g.get("sparsi", [10, 6, 3]), float)
            d = unit(np.asarray(g["verso"], float) + rng.normal(0, g.get("apertura", .22), 3))
            L = g.get("lunghezza", 90) * rng.uniform(.55, 1.1)
            droop = np.array([0, g.get("caduta", .25) * rng.uniform(.4, 1.4), -.1])
            pts.append(c + d * (L * s)[:, None] + droop * (L * s ** 2)[:, None])
            rad.append(g.get("spessore", .55) * (1 - .9 * s))
    m, n = S.material("SayD Baffi")
    h = n("ShaderNodeBsdfHairPrincipled", _={"parametrization": "COLOR"}, Color=(.93, .9, .86, 1), Roughness=.2)
    n("ShaderNodeOutputMaterial", Surface=h)
    ob = S.curves_object("Baffi", sub.world(np.array(pts)), np.array(rad) * sub.scale, m)
    ob["sayd_ruolo"] = "baffi"
    return ob


def lights(sub):
    """Luci ricavate dalla foto (o dalla spec). 'verso' va dal soggetto alla luce, in assi u, v, w."""
    l = sub.spec.get("luce", {})
    d = np.asarray(l.get("verso", [-.5, -.7, .6]), float)
    d[2] = max(d[2], .15)
    S.sun(sub.world_dir(d), l.get("forza", 3.5), l.get("morbidezza_gradi", 4), tuple(l.get("colore", (1, .94, .85))))
    S.world(l.get("cielo", "#d3d9e0"), l.get("terra", "#8a8078"), l.get("ambiente", .8))


def build(spec, base=".", log=print):
    S.reset()
    sub = Subject(spec, base)
    sub.hair = None
    v, f = sub.volume()
    sub.vn = sub.normals(v, f)
    if not sub.flip:                                       # da foto a mondo gli assi si specchiano: le facce vanno girate
        f = sub.f = f[:, ::-1].copy()
    log(f"  volume: {len(v)} vertici, 1 pixel = {sub.scale * 1000:.3f} mm")
    sub.prepare_color()
    body = S.mesh_object(spec.get("nome", "Soggetto"), sub.world(v), f)
    body["sayd_ruolo"] = "corpo"
    body["sayd_scala"], body["sayd_u0"], body["sayd_v0"] = sub.scale, sub.u0, sub.v0
    me = body.data
    if sub.has_photo:
        h, w = sub.mask.shape
        uv = me.uv_layers.new(name="foto")
        vi = np.empty(len(me.loops), np.int32)
        me.loops.foreach_get("vertex_index", vi)
        uv.data.foreach_set("uv", np.c_[(v[vi, 0] + .5) / w, 1 - (v[vi, 1] + .5) / h].astype(np.float32).ravel())
        S.set_attr(me, "davanti", sub.frontness(v, sub.vn))
        S.set_attr(me, "Col", np.clip(sub.fill_color(v, sub.vn), 0, 1), "FLOAT_COLOR")
    else:
        S.set_attr(me, "Col", np.clip(sub.part_color(v), 0, 1), "FLOAT_COLOR")
    nude = np.zeros(len(v))
    for z in spec.get("zone_nude", []):
        nude = np.maximum(nude, sub.zone(v, z))
    for z in spec.get("zone_pelo", []):
        nude = nude * (1 - sub.zone(v, z))
    S.set_attr(me, "nudo", nude)
    if sub.fur() is not None:
        h = sub.hair
        ob = S.curves_object("Pelo", sub.world(h["pts"]), h["radius"] * sub.scale, hair_material(spec["pelo"].get("rugosita", .32)))
        ob["sayd_ruolo"] = "pelo"
        S.set_attr(ob.data, "Col", sub.hair_colors().reshape(-1, 3), "FLOAT_COLOR")
        S.set_attr(ob.data, "lunghezza", h["length"] * sub.scale, "FLOAT", "CURVE")
        sub.hair_ob = ob
        sub.body = body
        R.attach_hair(sub, *R.attach_uv(me, f))
        w = spec.get("vento") or {}
        R.wind_nodes(ob, sub.world_dir(w.get("verso", [1, 0, 0])), 0.0, float(np.median(h["length"])) * sub.scale,
                     spec["pelo"].get("diametro_um", 60) * 1e-6)
        log("  pelo:", json.dumps(sub.hair_info, ensure_ascii=False))
    me.materials.append(skin_material(sub))
    for i, e in enumerate(spec.get("occhi", [])):
        eye(sub, e, i + 1)
    if spec.get("baffi"):
        whiskers(sub, spec["baffi"])
    lights(sub)
    sub.body = body
    if spec.get("ossa"):
        R.rig(sub, log)
    return sub


def compare(sub, png):
    """Confronto numerico render/foto: sagoma (IoU) e colore (Delta E 2000 medio, 0 = identico)."""
    from skimage.color import deltaE_ciede2000, rgb2lab
    im = cv2.imread(str(png), cv2.IMREAD_UNCHANGED)[..., [2, 1, 0, 3]].astype(np.float32) / 255
    h, w = im.shape[:2]
    m = cv2.resize(sub.mask, (w, h), interpolation=cv2.INTER_NEAREST) > 0
    ph = cv2.resize(sub.rgb, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    a = im[..., 3] > .5
    core = cv2.erode((m & a).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    k = max(1.0, h / 260)
    b = lambda x: cv2.GaussianBlur(x, (0, 0), k)
    de = deltaE_ciede2000(rgb2lab(b(im[..., :3])), rgb2lab(b(ph)))[core]
    return {"sagoma_iou": round(float((m & a).sum() / (m | a).sum()), 4), "colore_deltaE": round(float(de.mean()), 2)}, im, ph, m


def refine(sub, out, rounds=4, log=print, long_side=460):
    """Analisi-per-sintesi: renderizza, confronta con la foto e corregge i colori finche' coincidono."""
    cam, (w, h) = photo_camera(sub)
    k = min(1.0, long_side / max(w, h))
    size = (max(int(w * k), 16), max(int(h * k), 16))
    hist = []
    for i in range(rounds + 1):
        png = S.render(Path(out) / "_calibra.png", size, 20, True, "Standard")
        res, im, ph, m = compare(sub, png)
        hist.append(res)
        log(f"  calibrazione {i}: sagoma {res['sagoma_iou'] * 100:.1f}%  colore dE {res['colore_deltaE']}")
        if i == rounds:
            break
        a = np.clip(im[..., 3:4], 0, 1) * m[..., None]
        sg = max(1.0, (6, 5, 3, 2, 1.5)[min(i, 4)] * k)      # dal grande al fine
        blur = lambda x: cv2.GaussianBlur(x, (0, 0), sg).reshape(size[1], size[0], -1)
        den = blur(a.astype(np.float32)) + 1e-4
        R, P = blur(S.srgb_to_linear(im[..., :3]) * a) / den, blur(S.srgb_to_linear(ph) * a) / den
        lum = np.array([.2126, .7152, .0722], np.float32)
        lp, lr = (P @ lum)[..., None] + .004, (R @ lum)[..., None] + .004
        if i == 0:                                         # prima l'esposizione, poi i colori
            gain = float(np.clip(np.percentile((lp / lr)[den > .5], 75) * 1.05, .3, 6))
            for ob in bpy.context.scene.objects:
                if ob.type == "LIGHT":
                    ob.data.energy *= gain
            for nd in bpy.context.scene.world.node_tree.nodes:
                if nd.type == "BACKGROUND":
                    nd.inputs["Strength"].default_value *= gain
            log(f"  esposizione x{gain:.2f}")
            continue
        chroma = np.clip(((P + .004) / lp) / ((R + .004) / lr), .5, 2.0)
        ratio = np.where(den > .05, np.clip(lp / lr, .3, 2.8) * chroma, 1.0).astype(np.float32)
        near = distance_transform_edt(den[..., 0] <= .05, return_distances=False, return_indices=True)
        ratio = cv2.resize(ratio[near[0], near[1]], (w, h), interpolation=cv2.INTER_LINEAR)
        old = sub.albedo
        new = np.maximum(old * ratio, .002)
        sub.albedo = (new / np.maximum(new.max(-1, keepdims=True) / .88, 1)).astype(np.float32)    # conserva la tinta
        inside = sub.mask > 0
        sub.tile = np.clip(sub.tile * (np.median(sub.albedo[inside], 0) / np.median(old[inside], 0)), .002, .97).astype(np.float32)
        for e in sub.spec.get("occhi", []):                # l'iride prende luce e tinta dalla foto
            c, r = np.asarray(e["c"][:2]) * k, e.get("apertura", [e["r"] * .8, e["r"] * .6])[1] * .75 * k
            yy, xx = np.mgrid[:size[1], :size[0]]
            z = np.hypot(xx - c[0], yy - c[1]) < max(r, 1.5)
            g = np.clip(S.srgb_to_linear(ph[z]).mean(0) / (S.srgb_to_linear(im[..., :3][z]).mean(0) + .002), .2, 3)
            e["_img"] = np.clip(e["_img"] * g, 0, .95)
            S.image_from_array(e["_nome"], S.linear_to_srgb(e["_img"]))
        recolor(sub)
    (Path(out) / "_calibra.png").unlink(missing_ok=True)
    return hist


def recolor(sub):
    S.image_from_array("SayD Foto", S.linear_to_srgb(sub.albedo))
    S.set_attr(sub.body.data, "Col", np.clip(sub.fill_color(sub.v, sub.vn), 0, 1), "FLOAT_COLOR")
    sub.body.data.update()
    if sub.hair is not None:
        S.set_attr(sub.hair_ob.data, "Col", sub.hair_colors().reshape(-1, 3), "FLOAT_COLOR")
        if not sub.spec["pelo"].get("colore"):
            S.image_from_array("SayD Vista", S.linear_to_srgb(sub.photo)).use_fake_user = True      # la foto com'e', per giochi e web
        sub.hair_ob["sayd_visivo"] = [float(x) for x in sub.seen / np.maximum(np.median(sub.albedo[sub.mask > 0], 0), 1e-4)]     # da colore della fibra a colore visto
        sub.hair_ob.data.update_tag()


def photo_camera(sub, margin=0.0):
    """Camera che inquadra esattamente come la foto (proiezione ortografica sullo stesso piano)."""
    h, w = sub.mask.shape if sub.has_photo else (sub.box[3] * 1.05, sub.box[2] * 1.05)
    ob = S.camera("Camera foto", ortho=max(h, w) * sub.scale)
    c = sub.world([w / 2 - .5, h / 2 - .5, 0])
    ob.location = (c[0], -50 * float(sub.spec.get("altezza_reale_m", 1)), c[2])
    ob.rotation_euler = (np.pi / 2, 0, 0)
    ob.data.clip_end = 1000 * float(sub.spec.get("altezza_reale_m", 1))
    return ob, (int(w), int(h))
