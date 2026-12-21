"""Add: costruisce un oggetto dalla materia, non dai triangoli.

Scala vera: un atomo -> cella cristallina/molecole -> nanocristallo -> grani -> particelle -> oggetto.
Un gatto contiene ~4e26 atomi: nessun computer li puo' memorizzare tutti. Percio' ai livelli atomici gli atomi
sono quelli veri, uno a uno; al livello dell'oggetto ogni particella rappresenta un numero noto di atomi veri.
Cycles disegna le particelle come sfere matematiche perfette: nessun triangolo, nessuna sfaccettatura.
"""
import json
import re
from pathlib import Path

import bpy
import numpy as np
from scipy.spatial import cKDTree

from . import scene as S
from .science import chemistry as C
from .science.mathx import fbm


VIEW = "Khronos PBR Neutral"      # conserva i colori veri dei materiali


# ---------------------------------------------------------------- superficie di partenza
def source_mesh(path=None, shape=None, size=.1):
    """Triangoli del modello di partenza (.blend/.glb/.obj/.ply/.stl) o di una forma semplice, in metri."""
    if path:
        p = Path(path)
        ext = p.suffix.lower()
        if ext == ".blend":
            S.open_blend(p)
        else:
            S.reset()
            with S.quiet():
                {".glb": lambda: bpy.ops.import_scene.gltf(filepath=str(p)), ".gltf": lambda: bpy.ops.import_scene.gltf(filepath=str(p)),
                 ".obj": lambda: bpy.ops.wm.obj_import(filepath=str(p)), ".ply": lambda: bpy.ops.wm.ply_import(filepath=str(p)),
                 ".stl": lambda: bpy.ops.wm.stl_import(filepath=str(p))}[ext]()
        obs = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.get("sayd_ruolo", "corpo") in ("corpo", "vetro") and not o.name.startswith(("Pavimento", "Piano"))]
        obs = [o for o in obs if not re.search(r"_LOD[1-9]", o.name)]       # dei livelli di dettaglio basta il piu' fine
        if not obs:
            raise SystemExit(f"Nessuna mesh in {p}")
        V, F, K, base = [], [], [], 0
        for o in obs:
            v = S.coords(o.data)
            M = np.array(o.matrix_world)
            V.append(v @ M[:3, :3].T + M[:3, 3])
            F.append(S.triangles(o.data) + base)
            K.append(vertex_colors(o))
            base += len(v)
        col = None if all(k is None for k in K) else np.concatenate(
            [k if k is not None else np.full((len(v), 3), .5) for k, v in zip(K, V)])
        return np.concatenate(V), np.concatenate(F), col
    from .sdf import Grid
    r = size / 2
    parts = {"sfera": {"shape": "ellipsoid", "c": [0, 0, 0], "r": [r, r, r]},
             "cubo": {"shape": "box", "c": [0, 0, 0], "half": [r, r, r], "round": r * .12},
             "goccia": {"shape": "lathe", "c": [0, 0, 0], "profile": drop_profile(r)},
             "lingotto": {"shape": "box", "c": [0, 0, 0], "half": [r, r * .3, r * .45], "round": r * .08},
             "vaso": {"shape": "lathe", "c": [0, 0, 0], "profile": vase_profile(r)}}
    if shape not in parts:
        raise SystemExit(f"Forma sconosciuta: {shape}. Usa {', '.join(parts)} oppure --da modello.glb")
    g = Grid([-r * 1.1] * 3, [r * 1.1] * 3, size / 150)
    g.add(parts[shape])
    v, f = g.mesh(.6)
    v = np.stack([v[:, 0], -v[:, 2], -v[:, 1]], 1)
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    if (n * v[f[:, 0]]).sum() < 0:
        f = f[:, ::-1]
    return v, f, None


def drop_profile(r):
    """Goccia: punta in alto, pancia tonda in basso, senza spigoli."""
    t = np.linspace(0, np.pi, 70)
    return np.c_[np.sin(t) * np.sin(t / 2) ** 1.6 * r * .82, -np.cos(t) * r].tolist()


def vase_profile(r):
    from .science.mathx import catmull_rom
    out = catmull_rom([[.36, 1.0], [.50, .72], [.64, .25], [.56, -.22], [.32, -.58], [.30, -.80], [.40, -1.0]], 60)
    inn = catmull_rom([[.35, -1.0], [.25, -.80], [.27, -.56], [.50, -.20], [.58, .25], [.44, .70], [.30, .90]], 60)
    return (np.vstack([out, inn]) * r).tolist()


def vertex_colors(ob):
    """Colore per vertice: attributo 'Col', mescolato con la foto proiettata se il modello viene da Copy."""
    me = ob.data
    if "Col" not in me.attributes:
        for m in me.materials:
            if m and m.node_tree:
                for n in m.node_tree.nodes:
                    if n.type == "BSDF_PRINCIPLED" and not n.inputs["Base Color"].is_linked:
                        return np.tile(np.array(n.inputs["Base Color"].default_value[:3]), (len(me.vertices), 1))
        return None
    c = S.get_attr(me, "Col", 4)[:, :3] if me.attributes["Col"].domain == "POINT" else None
    im = bpy.data.images.get("SayD Foto")
    if c is not None and im and "davanti" in me.attributes and "foto" in me.uv_layers:
        w, h = im.size
        px = np.empty(w * h * 4, np.float32)
        im.pixels.foreach_get(px)
        px = px.reshape(h, w, 4)[..., :3]
        uv = np.empty(len(me.loops) * 2, np.float32)
        me.uv_layers["foto"].data.foreach_get("uv", uv)
        vi = np.empty(len(me.loops), np.int32)
        me.loops.foreach_get("vertex_index", vi)
        p = np.zeros((len(me.vertices), 2)); p[vi] = uv.reshape(-1, 2)
        x = np.clip((p[:, 0] * w).astype(int), 0, w - 1); y = np.clip((p[:, 1] * h).astype(int), 0, h - 1)
        fr = S.get_attr(me, "davanti")[:, None]
        c = S.srgb_to_linear(px[y, x]) * fr + c * (1 - fr)
    return c


def mesh_volume(v, f):
    v = np.asarray(v, float)
    return float(abs(np.einsum("ij,ij->i", v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum()) / 6)


# ---------------------------------------------------------------- particelle
def fill(v, f, col, n, rng):
    """n particelle: pelle densa e uniforme (blue noise) + interno su reticolo compatto."""
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    cr = np.cross(b - a, c - a)
    ar = np.linalg.norm(cr, axis=1) / 2
    fn = cr / np.maximum(2 * ar[:, None], 1e-20)
    vn = np.zeros_like(v)
    for i in range(3):
        np.add.at(vn, f[:, i], cr)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-20)
    ns = int(n * .8)
    over = int(ns * 1.6)
    tri = rng.choice(len(f), over, p=ar / ar.sum())
    r1, r2 = np.sqrt(rng.random(over)), rng.random(over)
    w = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], 1)
    p = np.einsum("ni,nij->nj", w, v[f[tri]])
    nr = np.einsum("ni,nij->nj", w, vn[f[tri]])
    nr /= np.maximum(np.linalg.norm(nr, axis=1, keepdims=True), 1e-20)
    # blue noise: via chi ha il vicino piu' vicino, finche' ne restano ns
    d = cKDTree(p).query(p, 2, workers=-1)[0][:, 1]
    keep = np.sort(np.argpartition(-d, ns - 1)[:ns])
    p, nr, w, tri = p[keep], nr[keep], w[keep], tri[keep]
    kc = np.einsum("ni,nij->nj", w, col[f[tri]]) if col is not None else None
    spacing = np.sqrt(ar.sum() / ns)
    vol = mesh_volume(v, f)
    ni = n - ns
    h = (vol / max(ni, 1) * np.sqrt(2)) ** (1 / 3)          # impacchettamento cubico a facce centrate
    lo, hi = v.min(0), v.max(0)
    h = max(h, (4 * np.prod(hi - lo) / 2e7) ** (1 / 3) / np.sqrt(2))      # modelli molto sottili o aperti: mai piu' di 20 milioni di prove
    g = np.stack(np.meshgrid(*[np.arange(l, u + h, h * np.sqrt(2)) for l, u in zip(lo, hi)], indexing="ij"), -1).reshape(-1, 3)
    g = np.concatenate([g + np.array(o) * h * np.sqrt(2) for o in C._FCC])
    # celle grandi: quelle lontane dalla superficie sono tutte dentro o tutte fuori, la ricerca fine serve solo alle altre
    tree, H = cKDTree(p), 8 * h
    cell = ((g - lo) / H).astype(int)
    dim = cell.max(0) + 1
    k = np.ravel_multi_index(cell.T, dim)
    mid = lo + (np.stack(np.unravel_index(np.arange(np.prod(dim)), dim), 1) + .5) * H
    dist, near = (x[k] for x in tree.query(mid, workers=-1))
    side = ((mid[k] - p[near]) * nr[near]).sum(1)
    thin = dist < H * np.sqrt(3) / 2 + .5 * h
    dist[thin], near[thin] = tree.query(g[thin], workers=-1)
    side[thin] = ((g[thin] - p[near[thin]]) * nr[near[thin]]).sum(1)
    inside = (side < 0) & (dist > .5 * h)
    g, near = g[inside], near[inside]
    return dict(p=np.r_[p, g], n=np.r_[nr, nr[near]], col=None if kc is None else np.r_[kc, kc[near]],
                skin=np.r_[np.ones(len(p), bool), np.zeros(len(g), bool)], spacing=spacing, inner=h, volume=vol, area=ar.sum())


def fidelity(q, rad, v, f, rng):
    """Errore geometrico misurato: scarto massimo tra la superficie originale e l'involucro delle particelle."""
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    ar = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    t = rng.choice(len(f), 20000, p=ar / ar.sum())
    r1, r2 = np.sqrt(rng.random((20000, 1))), rng.random((20000, 1))
    s = a[t] * (1 - r1) + b[t] * r1 * (1 - r2) + c[t] * r1 * r2
    k = q["skin"]
    d, _ = cKDTree(q["p"][k]).query(s, 8, workers=-1)
    return float(np.abs(d - rad).min(1).max())


def points_object(name, p, radius, attrs, mat):
    pc = bpy.data.pointclouds.new(name)
    pc.resize(len(p))
    S.set_attr(pc, "position", p, "FLOAT_VECTOR")
    S.set_attr(pc, "radius", np.broadcast_to(radius, len(p)))
    for k, (val, kind) in attrs.items():
        S.set_attr(pc, k, val, kind)
    pc.materials.append(mat)
    return S.link(bpy.data.objects.new(name, pc))


def matter_material(m, smooth_normal=True, name="SayD Materia"):
    mt, n = S.material(name)
    col = n("ShaderNodeAttribute", _={"attribute_name": "Col"}).outputs["Color"]
    b = n("ShaderNodeBsdfPrincipled", Base_Color=col, Roughness=m.get("rough", .4), Metallic=1.0 if "f0" in m else 0.0,
          IOR=m.get("ior", 1.5))
    b.inputs["Subsurface Weight"].default_value = m.get("carne", 0)
    b.inputs["Subsurface Scale"].default_value = .003
    if smooth_normal:                                       # la luce vede la superficie vera, non le singole sfere
        n.plug(b.inputs["Normal"], n("ShaderNodeAttribute", _={"attribute_name": "nrm"}).outputs["Vector"])
    out = b
    if m.get("trasparenza"):                                # acqua, vetro: riflesso di Fresnel sulla pelle, luce che passa dentro
        geo, nrm = n("ShaderNodeNewGeometry"), n("ShaderNodeAttribute", _={"attribute_name": "nrm"}).outputs["Vector"]
        fr = n("ShaderNodeFresnel", IOR=m.get("ior", 1.4), Normal=nrm).outputs[0]
        front = n("ShaderNodeMath", _={"operation": "SUBTRACT"}, i0=1.0, i1=geo.outputs["Backfacing"]).outputs[0]
        skin = n("ShaderNodeMath", _={"operation": "GREATER_THAN"}, i0=n("ShaderNodeVectorMath", _={"operation": "LENGTH"}, i0=nrm).outputs["Value"], i1=.5).outputs[0]
        k = n("ShaderNodeMath", _={"operation": "MULTIPLY"}, i0=n("ShaderNodeMath", _={"operation": "MULTIPLY"}, i0=front, i1=skin).outputs[0], i1=fr).outputs[0]
        out = n("ShaderNodeMixShader", i0=k, i1=n("ShaderNodeBsdfTransparent", Color=(*(1 - (1 - base_color(m)) * .06), 1)), i2=n("ShaderNodeBsdfAnisotropic", Color=(1, 1, 1, 1), Roughness=max(m.get("rough", 0), .02), Normal=nrm))
    n("ShaderNodeOutputMaterial", Surface=out)
    return mt


def base_color(m):
    return np.array(m["f0"]) if "f0" in m else S.hex_linear(m["colore"])


# ---------------------------------------------------------------- scala degli zoom
def studio(center, radius, eye, ground=None):
    """Tre luci morbide + sfondo neutro, proporzionati al soggetto."""
    c, e = np.asarray(center, float), np.asarray(eye, float)
    fw = (c - e) / np.linalg.norm(c - e)
    rt = np.cross(fw, [0, 0, 1.0]); rt /= np.linalg.norm(rt)
    up = np.cross(rt, fw)
    pw = 55 * radius ** 2
    S.area(c + (-1.6 * rt + 1.8 * up - 1.6 * fw) * radius * 2, c, radius * 2.2, pw * 3, (1, .96, .9), "Chiave")
    S.area(c + (2.2 * rt + .5 * up - 1.4 * fw) * radius * 2, c, radius * 3, pw * .9, (.82, .9, 1), "Riempimento")
    S.area(c + (.8 * rt + 1.5 * up + 2 * fw) * radius * 2, c, radius * 1.8, pw * 3, (1, 1, 1), "Controluce")
    S.world("#aeb8c4", "#5a5550", .45)
    if ground is not None:
        g = S.mesh_object("Piano", np.array([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]]) * radius * 40 + [c[0], c[1], ground],
                          [[0, 1, 2, 3]], smooth=False)
        mt, n = S.material("Piano")
        n("ShaderNodeOutputMaterial", Surface=n("ShaderNodeBsdfPrincipled", Base_Color=(.32, .33, .35, 1), Roughness=.55))
        g.data.materials.append(mt)


def frame(center, radius, size, azim=30, elev=18, lens=60, name="Camera"):
    a, e = np.radians(azim), np.radians(elev)
    d = np.array([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)])
    fov = 2 * np.arctan(18 / lens) * min(1, size[1] / size[0] if size[1] < size[0] else size[0] / size[1])
    eye = np.asarray(center) + d * radius / np.sin(fov / 2) * 1.08
    cam = S.camera(name, lens)
    S.look_at(cam, eye, center)
    return cam, eye


def atom_picture(material, out, size, samples):
    """Un atomo: nucleo (ingrandito, altrimenti sarebbe invisibile) e nube elettronica 1s..valenza come probabilita'."""
    m = C.MATERIALS[material]
    af = C.atom_fractions(m["comp"])
    sym = max(af, key=lambda s: af[s] * C.element(s)["z"])
    e = C.element(sym)
    S.reset()
    rng = np.random.default_rng(1)
    n = 16000
    z, r_out = e["z"], e["r_cov"]
    shells = min(max(int(np.ceil((z / 2) ** (1 / 3) * 1.6)), 1), 7)
    k = rng.integers(1, shells + 1, n)
    r = rng.gamma(2 * k + 1, 1, n) / (2 * k + 1) * r_out * (k / shells) ** 1.2
    r = np.maximum(r, .16 * r_out)
    d = rng.normal(size=(n, 3)); d /= np.linalg.norm(d, axis=1, keepdims=True)
    mt, nd = S.material("Elettroni")
    nd("ShaderNodeOutputMaterial", Surface=nd("ShaderNodeEmission", Color=(.25, .55, 1, 1), Strength=.55))
    points_object("Nube elettronica", d * r[:, None], .0075 * r_out, {}, mt)
    nuc = min(int(round(e["massa"])), 260)
    p = rng.normal(size=(nuc, 3)) * .05 * r_out
    for _ in range(40):
        pr = cKDTree(p).query_pairs(.058 * r_out, output_type="ndarray")
        if not len(pr):
            break
        dd = p[pr[:, 0]] - p[pr[:, 1]]; L = np.linalg.norm(dd, axis=1, keepdims=True) + 1e-9
        np.add.at(p, pr[:, 0], dd / L * (.058 * r_out - L) * .4); np.add.at(p, pr[:, 1], -dd / L * (.058 * r_out - L) * .4)
    col = np.where((np.arange(nuc) < z)[:, None], [.85, .08, .05], [.35, .37, .42])
    points_object("Nucleo", p, .034 * r_out, {"Col": (col, "FLOAT_COLOR")}, matter_material({"rough": .3}, False, "Nucleoni"))
    cam, eye = frame([0, 0, 0], r_out * 1.25, size)
    studio([0, 0, 0], r_out * 1.25, eye)
    S.world("#0b1020", "#05060a", .5)
    S.render(out, size, samples, view=VIEW)
    return {"livello": "atomo", "elemento": f"{e['nome']} ({sym}, Z={z})", "raggio_m": r_out * 1e-10,
            "nota": "nucleo ingrandito migliaia di volte: nella realta' e' circa 1/20000 del raggio dell'atomo"}


def cluster_picture(material, radius_A, out, size, samples, label):
    m = C.MATERIALS[material]
    sym, pos = C.atoms_block(material, radius_A)
    S.reset()
    # scena in decimi di nanometro: 1 unita' = 1 angstrom
    r = np.array([C.element(s)["r_cov"] for s in sym]) * (1.08 if "f0" in m else .62)
    col = np.array([S.srgb_to_linear(C.element(s)["colore"]) for s in sym])
    if "f0" in m:
        col = col * .25 + np.array(m["f0"]) * .75
    points_object("Atomi", pos, r, {"Col": (col, "FLOAT_COLOR")}, matter_material({"rough": .28}, False))
    if "f0" not in m and len(pos) < 6000:                   # legami covalenti veri: distanza <= somma dei raggi + 15%
        pr = cKDTree(pos).query_pairs(3.0, output_type="ndarray")
        rc = np.array([C.element(s)["r_cov"] for s in sym])
        L = np.linalg.norm(pos[pr[:, 0]] - pos[pr[:, 1]], axis=1)
        pr = pr[L <= 1.15 * (rc[pr[:, 0]] + rc[pr[:, 1]])]
        if len(pr):
            seg = np.stack([pos[pr[:, 0]], pos[pr[:, 1]]], 1)
            mt, nd = S.material("Legami")
            nd("ShaderNodeOutputMaterial", Surface=nd("ShaderNodeBsdfPrincipled", Base_Color=(.5, .52, .55, 1), Roughness=.35))
            S.curves_object("Legami", seg, np.full(seg.shape[:2], .13), mt)
    cam, eye = frame([0, 0, 0], radius_A * 1.12, size)
    studio([0, 0, 0], radius_A * 1.12, eye)
    S.render(out, size, samples, view=VIEW)
    return {"livello": label, "atomi_disegnati": int(len(pos)), "raggio_m": radius_A * 1e-10}


# ---------------------------------------------------------------- esportazione particelle
def write_splats(path, q, col, spacing):
    """PLY in formato 3D Gaussian Splatting: particelle in tempo reale (web, Unreal, Unity) senza triangoli."""
    k = q["skin"]
    p, n, c = q["surface"][k], q["n"][k], np.clip(S.linear_to_srgb(col[k]), 0, 1)
    z = np.tile([0., 0, 1], (len(p), 1))
    w = 1 + (z * n).sum(1)
    xyz = np.cross(z, n)
    bad = w < 1e-6
    quat = np.c_[w, xyz]; quat[bad] = [0, 1, 0, 0]
    quat /= np.linalg.norm(quat, axis=1, keepdims=True)
    s = np.log(np.tile([spacing * .62, spacing * .62, spacing * .08], (len(p), 1)))
    names = ["x", "y", "z", "nx", "ny", "nz", "f_dc_0", "f_dc_1", "f_dc_2", "opacity", "scale_0", "scale_1", "scale_2",
             "rot_0", "rot_1", "rot_2", "rot_3"]
    a = np.c_[p, n, (c - .5) / .28209479177387814, np.full(len(p), 5.0), s, quat].astype("<f4")
    with open(path, "wb") as fh:
        fh.write(("ply\nformat binary_little_endian 1.0\nelement vertex %d\n" % len(p)
                  + "".join(f"property float {x}\n" for x in names) + "end_header\n").encode())
        fh.write(a.tobytes())


# ---------------------------------------------------------------- comando completo
def add(out, material="ferro", source=None, shape="sfera", size=.1, n=600000, seed=1, keep_color=True,
        res=(720, 720), samples=48, zoom=True, assemble=False, log=print):
    if material not in C.MATERIALS:
        raise SystemExit(f"Materiale sconosciuto: {material}. Disponibili: {', '.join(C.MATERIALS)}")
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    m, rng = C.MATERIALS[material], np.random.default_rng(seed)
    rep = {"materiale": material, "metallo": int("f0" in m), "rugosita": m.get("rough", .4), "livelli": []}
    if zoom:
        rep["livelli"].append(atom_picture(material, out / "1_atomo.png", res, samples))
        rep["livelli"].append(cluster_picture(material, 6, out / "2_struttura.png", res, samples, "struttura atomica"))
        rep["livelli"].append(cluster_picture(material, 32, out / "3_nanoparticella.png", res, samples, "nanoparticella"))
        log("  livelli atomici pronti")
    v, f, col = source_mesh(source, shape, size)
    v = np.asarray(v, float)
    q = fill(v, f, col if keep_color else None, n, rng)
    N = C.count_atoms(material, q["volume"])
    per = N["atomi"] / len(q["p"])
    log(f"  {len(q['p'])} particelle, {N['atomi']:.3g} atomi veri, {N['massa_kg']:.4g} kg")
    c = q["col"] if q["col"] is not None else np.tile(base_color(m), (len(q["p"]), 1))
    if q["col"] is None:                                    # grani: nessun materiale vero e' uniforme
        L = np.ptp(v, axis=0).max()
        g = fbm(q["p"] / (L * .06), 4, seed)
        c = c * (1 + (.10 if "f0" in m else .16) * g)[:, None]
    c = np.clip(c, 0, 1)
    S.reset()
    # ogni sfera di pelle e' tangente alla superficie vera: il centro rientra di un raggio
    rs = q["spacing"] * 1.15
    k = q["skin"]
    q["surface"] = q["p"].copy()
    q["p"][k] -= q["n"][k] * rs
    rad = np.where(k, rs, min(q["inner"] * .5, rs))
    ob = points_object("Materia", q["p"], rad, {"Col": (c, "FLOAT_COLOR"), "nrm": (q["n"], "FLOAT_VECTOR"),
                                                "nascita": (birth(q["p"], rng), "FLOAT")}, matter_material(m))
    ob["sayd_ruolo"] = "materia"
    ob["atomi_per_particella"] = per
    if assemble:
        assembly(ob, float(np.ptp(v, axis=0).max()))
    lo, hi = v.min(0), v.max(0)
    cen, rr = (lo + hi) / 2, np.linalg.norm(hi - lo) / 2
    cam, eye = frame(cen, rr, res)
    studio(cen, rr, eye, lo[2] - q["spacing"])
    S.render(out / "4_oggetto.png", res, samples, view=VIEW)
    if assemble:
        for i, fr in enumerate((2, 34, 60)):
            bpy.context.scene.frame_set(fr)
            S.render(out / f"assemblaggio_{i + 1}.png", (res[0] // 2, res[1] // 2), max(samples // 2, 12), view=VIEW)
        bpy.context.scene.frame_set(bpy.context.scene.frame_end)
    S.save(out / "materia.blend")
    write_splats(out / "materia_splat.ply", q, c, q["spacing"])
    err = fidelity(q, rs, v, f, rng)
    rep.update(particelle=int(len(q["p"])), atomi_veri=N["atomi"], massa_kg=N["massa_kg"], volume_m3=q["volume"],
               atomi_per_particella=per, distanza_particelle_m=float(q["spacing"]), errore_massimo_m=err,
               errore_relativo=err / float(np.linalg.norm(hi - lo)))
    (out / "materia.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    log(f"  errore geometrico massimo: {err * 1e6:.2f} micron su {np.linalg.norm(hi - lo) * 1000:.0f} mm")
    return rep


def birth(p, rng):
    """Ordine di crescita: come un cristallo, dal centro verso fuori, con un po' di caso."""
    d = np.linalg.norm(p - p.mean(0), axis=1)
    b = np.clip(d / d.max() * .8 + rng.random(len(p)) * .2, 0, 1)
    b[d.argmin()] = -1                                      # il primo atomo: c'e' dal primo fotogramma
    return b


def assembly(ob, size, frames=72):
    """Animazione: un singolo atomo, poi le particelle arrivano e si dispongono fino all'oggetto finito."""
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, frames + 12
    t = bpy.data.node_groups.new("SayD Assemblaggio", "GeometryNodeTree")
    t.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    t.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n = S.Nodes(t)
    gi, go = n("NodeGroupInput"), n("NodeGroupOutput")
    fr = n("GeometryNodeInputSceneTime").outputs["Frame"]
    prog = n("ShaderNodeMapRange", Value=fr, _={"clamp": True})
    prog.inputs[1].default_value, prog.inputs[2].default_value = 1, frames
    prog.inputs[4].default_value = 1.35
    b = n("GeometryNodeInputNamedAttribute", _={"data_type": "FLOAT"}, Name="nascita").outputs[0]
    age = n("ShaderNodeMapRange", _={"interpolation_type": "SMOOTHERSTEP"}, Value=n("ShaderNodeMath", _={"operation": "SUBTRACT"}, i0=prog.outputs[0], i1=b).outputs[0])
    age.inputs[1].default_value, age.inputs[2].default_value = 0, .3
    left = n("ShaderNodeMath", _={"operation": "SUBTRACT"}, i0=1.0, i1=age.outputs[0]).outputs[0]
    pos = n("GeometryNodeInputPosition").outputs[0]
    rnd = n("FunctionNodeRandomValue", _={"data_type": "FLOAT_VECTOR"})
    rnd.inputs[0].default_value, rnd.inputs[1].default_value = (-size,) * 3, (size,) * 3
    off = n("ShaderNodeVectorMath", _={"operation": "SCALE"}, i0=rnd.outputs[0])
    n.plug(off.inputs["Scale"], n("ShaderNodeMath", _={"operation": "MULTIPLY"}, i0=left, i1=left).outputs[0])
    sp = n("GeometryNodeSetPosition", Geometry=gi.outputs[0], Offset=off.outputs[0])
    vis = n("ShaderNodeMath", _={"operation": "MULTIPLY"}, i0=n("GeometryNodeInputRadius").outputs[0], i1=n("ShaderNodeMath", _={"operation": "MINIMUM"}, i0=1.0, i1=n("ShaderNodeMath", _={"operation": "MULTIPLY"}, i0=age.outputs[0], i1=3.0).outputs[0]).outputs[0])
    first = n("FunctionNodeCompare", _={"data_type": "FLOAT", "operation": "LESS_THAN"}, i0=b, i1=-.5).outputs[0]
    big = n("ShaderNodeMapRange", Value=fr, _={"interpolation_type": "SMOOTHSTEP"})
    big.inputs[1].default_value, big.inputs[2].default_value = 1, frames * .45
    big.inputs[3].default_value, big.inputs[4].default_value = size * .06, 0
    seed = n("ShaderNodeMath", _={"operation": "MULTIPLY"}, i0=big.outputs[0], i1=first)
    vis = n("ShaderNodeMath", _={"operation": "MAXIMUM"}, i0=vis.outputs[0], i1=seed.outputs[0])
    sr = n("GeometryNodeSetPointRadius", Points=sp.outputs[0], Radius=vis.outputs[0])
    n.t.links.new(sr.outputs[0], go.inputs[0])
    md = ob.modifiers.new("Assemblaggio", "NODES")
    md.node_group = t
    sc.frame_set(sc.frame_end)
