"""Effetti fisici: sangue (schizzi, gocce, macchie, pozze) e oggetti che cadono. Ogni seme da' un risultato diverso."""
import json
from pathlib import Path

import bpy
import numpy as np

from . import animate as A
from . import scene as S
from .science import physics as P

G = P.G0


# ---------------------------------------------------------------- traiettorie
def fly(p0, v0, d, rho, floor=0.0, dt=5e-4, tmax=4.0):
    """Volo di N gocce con resistenza dell'aria vera (Schiller-Naumann). Ritorna istante, punto e velocita' d'impatto."""
    p, v = p0.astype(float).copy(), v0.astype(float).copy()
    n = len(p)
    th, ph, vh = np.full(n, np.nan), p.copy(), v.copy()
    alive = np.ones(n, bool)
    t = 0.0
    while alive.any() and t < tmax:
        sp = np.linalg.norm(v[alive], axis=1)
        re = P.reynolds(np.maximum(sp, 1e-6), d[alive])
        a = -.75 * P.cd_sphere(re)[:, None] * P.RHO_AIR / rho / d[alive, None] * sp[:, None] * v[alive]
        a[:, 2] -= G
        vn = v[alive] + a * dt
        pn = p[alive] + .5 * (v[alive] + vn) * dt
        idx = np.where(alive)[0]
        hit = pn[:, 2] <= floor + d[alive] / 2
        if hit.any():
            j = idx[hit]
            z0, z1 = p[j, 2] - floor - d[j] / 2, pn[hit, 2] - floor - d[j] / 2
            f = np.clip(z0 / np.maximum(z0 - z1, 1e-12), 0, 1)
            th[j], ph[j], vh[j] = t + f * dt, p[j] + f[:, None] * (pn[hit] - p[j]), vn[hit]
        p[alive], v[alive] = pn, vn
        alive[idx[hit]] = False
        t += dt
    return th, ph, vh


def drag_fit(p0, v0, th, ph):
    """Formula chiusa equivalente (resistenza lineare) che passa per lo stesso punto d'impatto: serve all'animazione."""
    dh = np.linalg.norm((ph - p0)[:, :2], axis=1)
    vh = np.linalg.norm(v0[:, :2], axis=1)
    lo, hi = np.full(len(th), 1e-3), np.full(len(th), 1e3)
    for _ in range(60):
        m = np.sqrt(lo * hi)
        far = vh * m * (1 - np.exp(-th / m)) > dh
        hi, lo = np.where(far, m, hi), np.where(far, lo, m)
    tau = np.sqrt(lo * hi)
    k = tau * (1 - np.exp(-th / tau))
    g = (p0[:, 2] + v0[:, 2] * k - ph[:, 2]) / np.maximum(tau * (th - k), 1e-12)    # gravita' efficace: quota esatta all'impatto
    return tau, g


def spray(rng, n, origin, direction, speed, spread, d_mean):
    """Getto: diametri log-normali, velocita' maggiore al centro del cono."""
    d = np.clip(d_mean * np.exp(rng.normal(-.25, .55, n)), 2e-4, 6e-3)
    u = np.asarray(direction, float); u = u / np.linalg.norm(u)
    e1 = np.cross(u, [0, 0, 1.0]) if abs(u[2]) < .95 else np.array([1., 0, 0])
    e1 /= np.linalg.norm(e1); e2 = np.cross(u, e1)
    th = np.abs(rng.normal(0, np.radians(spread) / 1.5, n)); ph = rng.uniform(0, 2 * np.pi, n)
    dr = np.cos(th)[:, None] * u + np.sin(th)[:, None] * (np.cos(ph)[:, None] * e1 + np.sin(ph)[:, None] * e2)
    sp = speed * rng.uniform(.35, 1.1, n) * np.exp(-(th / np.radians(max(spread, 1))) ** 2 * .3)
    return np.asarray(origin, float) + rng.normal(0, d_mean, (n, 3)), dr * sp[:, None], d


# ---------------------------------------------------------------- materiale
def blood_material(age_s=0.0, name="SayD Sangue"):
    """Rosso ossigenato e lucido da fresco; poi l'emoglobina si ossida (metaemoglobina): bruno e opaco."""
    k = 1 - np.exp(-age_s / 5400)
    col = np.array([.30, .005, .004]) * (1 - k) + np.array([.055, .013, .006]) * k
    m, n = S.material(name)
    th = n("ShaderNodeAttribute", _={"attribute_name": "spess"}).outputs["Fac"]
    noise = n("ShaderNodeTexNoise", Scale=900.0, Detail=3.0).outputs[0]
    dark = n("ShaderNodeMix", _={"data_type": "RGBA"})
    dark.inputs["A"].default_value = (*col, 1); dark.inputs["B"].default_value = (*(col * .30), 1)
    n.plug(dark.inputs["Factor"], th)                      # dove e' piu' spesso assorbe piu' luce: piu' scuro
    b = n("ShaderNodeBsdfPrincipled", Base_Color=dark.outputs["Result"], IOR=1.35, Roughness=float(.05 + .5 * k))
    b.inputs["Subsurface Weight"].default_value = .15 * (1 - k)
    b.inputs["Subsurface Scale"].default_value = .0006
    bump = n("ShaderNodeBump", Height=noise, Strength=float(.02 + .25 * k), Distance=.0002)
    n.plug(b.inputs["Normal"], bump.outputs[0])
    n("ShaderNodeOutputMaterial", Surface=b)
    return m


# ---------------------------------------------------------------- macchie
def stain_shape(rng, spines, seg=72, rings=9):
    """Macchia unitaria (raggio 1) con menisco: bordo rotondo, punte sottili, spessore attributo 0..1."""
    a = np.arange(seg) / seg * 2 * np.pi
    edge = 1 + .035 * sum(rng.normal() * np.cos(k * a + rng.uniform(0, 6.28)) / k for k in range(2, 7))
    for _ in range(min(spines, 40)):
        c, w, h = rng.uniform(0, 2 * np.pi), rng.uniform(.03, .07), rng.exponential(.10)
        edge += min(h, .35) * np.exp(-(np.angle(np.exp(1j * (a - c))) / w) ** 2)
    r = np.linspace(0, 1, rings + 1)[1:]
    prof = np.sqrt(np.clip(1 - r ** 6, 0, 1)) * (.55 + .45 * r ** 2)     # bordo piu' spesso del centro (effetto caffe')
    v = [[0, 0, .55]] + [[rr * e * np.cos(x), rr * e * np.sin(x), h] for rr, h in zip(r, prof) for e, x in zip(edge, a)]
    f = [[0, 1 + i, 1 + (i + 1) % seg] for i in range(seg)]
    q = [[1 + j * seg + i, 1 + (j + 1) * seg + i, 1 + (j + 1) * seg + (i + 1) % seg, 1 + j * seg + (i + 1) % seg]
         for j in range(rings - 1) for i in range(seg)]
    return np.array(v), f + q


def mesh_mixed(name, v, faces):
    me = bpy.data.meshes.new(name)
    me.from_pydata(v.tolist(), [], faces)
    me.update()
    me.shade_smooth()
    return me


def blood(origin=(0, 0, 1.2), direction=(.7, 0, .5), speed=3.5, n=900, spread=24, drop_mm=2.2, seed=None, floor=0.0, fps=30,
          pool_ml=0.0, age_s=0.0, start=1, log=print):
    """Schizzo completo: gocce in volo, impatto, macchie ellittiche con punte e satelliti, pozza che si allarga."""
    seed = int(np.random.SeedSequence().entropy % 10 ** 8) if seed is None else int(seed)
    rng = np.random.default_rng(seed)
    p0, v0, d = spray(rng, n, origin, direction, speed, spread, drop_mm * 1e-3)
    delay = rng.exponential(.035, n)                       # il getto non parte tutto nello stesso istante
    th, ph, vh = fly(p0, v0, d, P.RHO_BLOOD, floor)
    ok = np.isfinite(th)
    p0, v0, d, th, ph, vh, delay = (x[ok] for x in (p0, v0, d, th, ph, vh, delay))
    n = len(d)
    tau, g = drag_fit(p0, v0, th, ph)
    sp = np.linalg.norm(vh, axis=1)
    ang = np.degrees(np.arcsin(np.clip(-vh[:, 2] / np.maximum(sp, 1e-9), .05, 1)))
    st = [P.blood_stain(a, b, c) for a, b, c in zip(d, sp, ang)]
    wid, lon, spn = (np.array([s[k] for s in st], float) for k in ("larghezza_m", "lunghezza_m", "punte"))
    lon = np.minimum(lon, wid * 6)
    head = np.arctan2(vh[:, 1], vh[:, 0])
    # satelliti: goccioline che partono dal bordo quando le punte si staccano
    par = np.repeat(np.arange(n), np.minimum(rng.poisson(spn * .18), 12))
    ds = d[par] * rng.uniform(.06, .22, len(par))
    phi = rng.normal(0, 1.1, len(par))
    dist = wid[par] * (.6 + rng.exponential(.55, len(par)))
    x, y = np.cos(phi) * dist * lon[par] / wid[par] * .8, np.sin(phi) * dist
    ca, sa = np.cos(head[par]), np.sin(head[par])
    sat = np.stack([ph[par, 0] + ca * x - sa * y, ph[par, 1] + sa * x + ca * y, np.full(len(par), floor)], 1)
    mat = blood_material(age_s)
    variants = bpy.data.collections.new("Macchie modello")
    for i, k in enumerate((0, 6, 10, 16, 24, 34)):
        v, f = stain_shape(rng, k)
        me = mesh_mixed(f"Macchia {i}", v, f)
        S.set_attr(me, "spess", np.clip(v[:, 2], 0, 1))
        me.materials.append(mat)
        variants.objects.link(bpy.data.objects.new(f"Macchia {i}", me))
    pick = np.searchsorted([3, 8, 13, 20, 29], spn)
    # volume conservato: spessore = volume goccia / area macchia
    thick = np.pi / 6 * d ** 3 / (np.pi / 4 * wid * lon)
    c = np.r_[np.c_[ph[:, :2] + np.c_[np.cos(head), np.sin(head)] * (lon - wid)[:, None] * .5, np.full(n, floor)], sat]
    c[:, 2] += rng.uniform(2e-5, 1.2e-4, len(c))
    sc = np.r_[np.c_[lon / 2, wid / 2, np.maximum(thick * 1.6, 4e-5)], np.c_[ds * 1.6, ds * 1.1, np.full(len(ds), 5e-5)]]
    ts = np.r_[th + delay, (th + delay)[par] + dist / np.maximum(sp[par] * .8, .3)]
    grow = np.r_[8 * d / np.maximum(sp, .2) / 3, np.full(len(ds), .004)]
    ob = drops_object(p0, v0, d, th, tau, g, delay, blood_material(0, "SayD Sangue in volo"), start, fps)
    ob.data.materials[0].node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = .2
    stains = stains_object(c, np.r_[head, head[par] + phi * .7], sc, np.r_[pick, np.zeros(len(par), int)], ts, grow, variants, start, fps)
    out = {"seme": seed, "gocce": n, "macchie": len(c), "volume_ml": float((np.pi / 6 * d ** 3).sum() * 1e6), "durata_s": float((th + delay).max()),
           "velocita_impatto_ms": [round(float(np.percentile(sp, q)), 2) for q in (5, 50, 95)]}
    lo, hi = np.percentile(ph[:, :2], [8, 92], axis=0)
    out["centro_macchie_m"], out["raggio_macchie_m"] = [round(float(x), 3) for x in (lo + hi) / 2], round(float(np.linalg.norm(hi - lo) / 2), 3)
    if pool_ml > 0:
        out["pozza"] = pool([float(np.median(ph[:, 0])), float(np.median(ph[:, 1])), floor], pool_ml, rng, mat, start + float(np.median(th + delay)) * fps, fps)
    log(f"  sangue: seme {seed}, {n} gocce, {len(c)} macchie, {out['volume_ml']:.1f} ml")
    return ob, stains, out


def _group(name):
    t = bpy.data.node_groups.new(name, "GeometryNodeTree")
    t.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    t.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n = S.Nodes(t)
    gi, go = n("NodeGroupInput"), n("NodeGroupOutput")
    att = lambda k, kind="FLOAT": n("GeometryNodeInputNamedAttribute", _={"data_type": kind}, Name=k).outputs[0]
    m = lambda op, a, b=None: n("ShaderNodeMath", _={"operation": op}, **({"i0": a} if b is None else {"i0": a, "i1": b})).outputs[0]
    return t, n, gi, go, att, m


def _time(n, m, start, fps):
    return m("DIVIDE", m("SUBTRACT", n("GeometryNodeInputSceneTime").outputs["Frame"], float(start)), float(fps))


def drops_object(p0, v0, d, th, tau, g, delay, mat, start, fps):
    pc = bpy.data.pointclouds.new("Gocce")
    pc.resize(len(d))
    S.set_attr(pc, "position", p0, "FLOAT_VECTOR")
    S.set_attr(pc, "radius", d / 2)
    for k, x in (("t_hit", th), ("tau", tau), ("grav", g), ("ritardo", delay), ("spess", np.full(len(d), .5))):
        S.set_attr(pc, k, x)
    S.set_attr(pc, "vel", v0, "FLOAT_VECTOR")
    pc.materials.append(mat)
    ob = S.link(bpy.data.objects.new("Gocce di sangue", pc))
    ob["sayd_ruolo"] = "sangue"
    t, n, gi, go, att, m = _group("SayD Gocce")
    now = m("SUBTRACT", _time(n, m, start, fps), att("ritardo"))
    tt, T = m("MAXIMUM", now, 0.0), att("tau")
    k = m("MULTIPLY", T, m("SUBTRACT", 1.0, m("EXPONENT", m("DIVIDE", m("MULTIPLY", tt, -1.0), T))))
    mv = n("ShaderNodeVectorMath", _={"operation": "SCALE"}, i0=att("vel", "FLOAT_VECTOR"))
    n.plug(mv.inputs["Scale"], k)
    dz = m("MULTIPLY", m("MULTIPLY", att("grav"), T), m("SUBTRACT", k, tt))
    off = n("ShaderNodeVectorMath", _={"operation": "ADD"}, i0=mv.outputs[0], i1=n("ShaderNodeCombineXYZ", Z=dz).outputs[0])
    dead = m("MAXIMUM", m("GREATER_THAN", now, att("t_hit")), m("LESS_THAN", now, 0.0))
    dl = n("GeometryNodeDeleteGeometry", Geometry=gi.outputs[0], Selection=dead)
    dl.domain = "POINT"
    sp = n("GeometryNodeSetPosition", Geometry=dl.outputs[0], Offset=off.outputs[0])
    sm = n("GeometryNodeSetMaterial", Geometry=sp.outputs[0])       # eliminando punti la nuvola perde i materiali: si rimette qui
    sm.inputs["Material"].default_value = mat
    t.links.new(sm.outputs[0], go.inputs[0])
    ob.modifiers.new("Volo", "NODES").node_group = t
    return ob


def stains_object(c, ang, sc, pick, ts, grow, variants, start, fps):
    pc = bpy.data.pointclouds.new("Macchie")
    pc.resize(len(c))
    S.set_attr(pc, "position", c, "FLOAT_VECTOR")
    S.set_attr(pc, "ang", np.c_[np.zeros((len(c), 2)), ang], "FLOAT_VECTOR")
    S.set_attr(pc, "sca", sc, "FLOAT_VECTOR")
    S.set_attr(pc, "tipo", pick, "INT")
    S.set_attr(pc, "t0", ts); S.set_attr(pc, "cresce", grow)
    ob = S.link(bpy.data.objects.new("Macchie di sangue", pc))
    ob["sayd_ruolo"] = "sangue"
    t, n, gi, go, att, m = _group("SayD Macchie")
    now = m("SUBTRACT", _time(n, m, start, fps), att("t0"))
    col = n("GeometryNodeCollectionInfo", _={"transform_space": "ORIGINAL"}, Collection=variants, Separate_Children=True, Reset_Children=True)
    dl = n("GeometryNodeDeleteGeometry", Geometry=gi.outputs[0], Selection=m("LESS_THAN", now, 0.0))
    dl.domain = "POINT"
    f = m("POWER", m("MINIMUM", m("DIVIDE", now, att("cresce")), 1.0), .5)      # la lamina si allarga come la radice del tempo
    f = m("MAXIMUM", f, .05)
    sca = n("ShaderNodeVectorMath", _={"operation": "SCALE"}, i0=att("sca", "FLOAT_VECTOR"))
    n.plug(sca.inputs["Scale"], f)
    rot = n("FunctionNodeEulerToRotation", Euler=att("ang", "FLOAT_VECTOR")).outputs[0]
    io = n("GeometryNodeInstanceOnPoints", Points=dl.outputs[0], Instance=col.outputs[0], Pick_Instance=True, Rotation=rot, Scale=sca.outputs[0])
    n.plug(io.inputs["Instance Index"], att("tipo", "INT"))
    t.links.new(io.outputs[0], go.inputs[0])
    ob.modifiers.new("Macchie", "NODES").node_group = t
    return ob


def pool_radius(volume, t):
    """Corrente viscosa di gravita' (Huppert 1982): R = 0.894 (g V^3 / 3 nu)^(1/8) t^(1/8), fino al menisco d'equilibrio."""
    h_eq = 2 * np.sqrt(P.SIGMA_BLOOD / (P.RHO_BLOOD * G)) * np.sin(np.radians(35) / 2) * 1.0
    r_eq = np.sqrt(volume / np.pi / h_eq)
    nu = float(P.blood_viscosity(5.0)) / P.RHO_BLOOD
    r = .894 * (G * volume ** 3 / (3 * nu)) ** .125 * np.maximum(t, 1e-3) ** .125
    return np.minimum(r, r_eq), h_eq


def pool(center, ml, rng, mat, start, fps, seconds=8):
    v, f = stain_shape(rng, 0, 160, 14)
    a = np.arctan2(v[:, 1], v[:, 0])
    lob = 1 + sum(rng.normal(0, .10) * np.cos(k * a + rng.uniform(0, 6.28)) / k ** .7 for k in range(2, 6))
    v[:, :2] *= lob[:, None]
    me = mesh_mixed("Pozza", v, f)
    S.set_attr(me, "spess", np.clip(v[:, 2] * 1.4, 0, 1))
    me.materials.append(mat)
    ob = S.link(bpy.data.objects.new("Pozza di sangue", me))
    ob["sayd_ruolo"] = "sangue"
    ob.location = (center[0], center[1], center[2] + 1e-4)
    ts = np.linspace(.02, seconds, 24)
    r, h = pool_radius(ml * 1e-6, ts)
    vol = ml * 1e-6
    ob.scale = (1e-4,) * 3; ob.keyframe_insert("scale", frame=1); ob.keyframe_insert("scale", frame=start)
    for t, x in zip(ts, r):
        ob.scale = (x, x, vol / (np.pi * x * x))
        ob.keyframe_insert("scale", frame=start + t * fps)
    return {"volume_ml": ml, "raggio_finale_m": round(float(r[-1]), 4)}


# ---------------------------------------------------------------- oggetti che cadono
def fall(objects, seed=None, height=1.0, floor=0.0, seconds=3.0, fps=30, density=1000.0, bounce=.35, friction=.5, spin=4.0, log=print):
    """Corpi rigidi veri (motore Bullet dentro Blender), poi cotti in fotogrammi chiave. Ogni seme: lancio diverso."""
    seed = int(np.random.SeedSequence().entropy % 10 ** 8) if seed is None else int(seed)
    rng = np.random.default_rng(seed)
    sc = bpy.context.scene
    sc.render.fps = fps
    n = int(seconds * fps)
    sc.frame_start, sc.frame_end = 1, n
    if sc.rigidbody_world is None:
        bpy.ops.rigidbody.world_add()
    w = sc.rigidbody_world
    w.substeps_per_frame, w.solver_iterations = 20, 30
    w.point_cache.frame_start, w.point_cache.frame_end = 1, n
    sc.gravity = (0, 0, -G)
    rho = list(density) if isinstance(density, (list, tuple)) else None      # una densita' per oggetto
    ground = S.mesh_object("Suolo fisico", np.array([[-20, -20, floor], [20, -20, floor], [20, 20, floor], [-20, 20, floor]]), [[0, 1, 2, 3]], smooth=False)
    ground.hide_render = True

    def body(ob, kind, shape):
        with bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob]):
            bpy.ops.rigidbody.object_add(type=kind)
        ob.rigid_body.collision_shape = shape
        ob.rigid_body.friction, ob.rigid_body.restitution = friction, bounce
        ob.rigid_body.use_margin, ob.rigid_body.collision_margin = True, 0.0005
    body(ground, "PASSIVE", "MESH")
    for i, ob in enumerate(objects):
        v = S.coords(ob.data) if ob.type == "MESH" else None
        f = S.triangles(ob.data)
        from .matter import mesh_volume
        cen = (v.max(0) + v.min(0)) / 2                     # origine al centro: ruota attorno al baricentro
        ob.data.transform(__import__("mathutils").Matrix.Translation((-cen).tolist()))
        body(ob, "ACTIVE", "CONVEX_HULL")
        ob.rigid_body.angular_damping, ob.rigid_body.linear_damping = .35, .02   # attrito volvente
        ob.rigid_body.mass = max(mesh_volume(v, f) * (rho.pop(0) if rho else density), 1e-4)
        q = rng.normal(size=4); q /= np.linalg.norm(q)
        ob.rotation_mode = "QUATERNION"
        size = np.ptp(v, axis=0).max()
        rad = float(np.linalg.norm(v - cen, axis=1).max())  # sfera che lo contiene: girando non tocca mai chi sta sotto
        top = floor + height if i == 0 else top + rad * 1.05
        loc = np.array([rng.normal(0, .25 * size), rng.normal(0, .25 * size), max(top, floor + rad)])
        top = loc[2] + rad * 1.05
        vel, om = rng.normal(0, .35, 3) * [1, 1, 0], rng.normal(0, spin, 3)
        from mathutils import Quaternion
        q0 = Quaternion(q.tolist())
        ob.rigid_body.kinematic = True                     # due fotogrammi guidati: danno velocita' e rotazione iniziali
        for fr in (1, 2, 3):
            dt = (fr - 1) / fps
            ob.location = (loc + vel * dt - [0, 0, .5 * G * dt ** 2]).tolist()
            ob.rotation_quaternion = Quaternion((om / np.linalg.norm(om)).tolist(), float(np.linalg.norm(om) * dt)) @ q0
            ob.keyframe_insert("location", frame=fr); ob.keyframe_insert("rotation_quaternion", frame=fr)
        ob.rigid_body.keyframe_insert("kinematic", frame=1)
        ob.rigid_body.kinematic = False
        ob.rigid_body.keyframe_insert("kinematic", frame=3)
    rec = {ob: [] for ob in objects}
    for fr in range(1, n + 1):
        sc.frame_set(fr)
        dg = bpy.context.evaluated_depsgraph_get()
        for ob in objects:
            M = ob.evaluated_get(dg).matrix_world
            rec[ob].append((np.array(M.translation), np.array(M.to_quaternion())))
    for ob in objects:
        with bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob]):
            bpy.ops.rigidbody.object_remove()
        ob.animation_data_clear()
        prev = None
        for fr, (l, q) in enumerate(rec[ob], 1):
            q = -q if prev is not None and q @ prev < 0 else q
            prev = q
            ob.location, ob.rotation_quaternion = l, q
            ob.keyframe_insert("location", frame=fr); ob.keyframe_insert("rotation_quaternion", frame=fr)
    bpy.data.objects.remove(ground)
    bpy.ops.rigidbody.world_remove()
    low = min(float((np.array(__import__("mathutils").Matrix.LocRotScale(rec[o][-1][0].tolist(), __import__("mathutils").Quaternion(rec[o][-1][1].tolist()), None))[:3] @ np.c_[S.coords(o.data), np.ones(len(o.data.vertices))].T)[2].min()) for o in objects)
    end = [float(np.linalg.norm(rec[o][-1][0] - rec[o][-4][0]) * fps / 3) for o in objects]
    log(f"  caduta: seme {seed}, {len(objects)} oggetti, quota minima finale {low * 1000:.1f} mm")
    return {"seme": seed, "oggetti": len(objects), "compenetrazione_mm": round(max(floor - low, 0) * 1000, 2), "velocita_finale_ms": round(max(end), 4)}


def floor_plane(size=6, color=(.42, .40, .37), rough=.35, name="Pavimento"):
    """Pavimento di cemento levigato, con variazioni: serve a dare contatto, ombre e riflessi."""
    g = S.mesh_object(name, np.array([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]]) * size, [[0, 1, 2, 3]], smooth=False)
    m, n = S.material(name)
    co = n("ShaderNodeTexCoord").outputs["Object"]
    a = n("ShaderNodeTexNoise", Vector=co, Scale=1.3, Detail=9.0, Roughness=.62).outputs[0]
    b = n("ShaderNodeTexNoise", Vector=co, Scale=90.0, Detail=4.0).outputs[0]
    mix = n("ShaderNodeMix", _={"data_type": "RGBA"}, Factor=a)
    mix.inputs["A"].default_value = (*(np.array(color) * .62), 1); mix.inputs["B"].default_value = (*(np.minimum(np.array(color) * 1.35, .8)), 1)
    r = n("ShaderNodeMapRange", Value=a)
    r.inputs[3].default_value, r.inputs[4].default_value = rough * .7, min(rough * 1.6, 1)
    p = n("ShaderNodeBsdfPrincipled", Base_Color=mix.outputs["Result"], Roughness=r.outputs[0],
          Normal=n("ShaderNodeBump", Height=b, Strength=.12, Distance=.001).outputs[0])
    n("ShaderNodeOutputMaterial", Surface=p)
    g.data.materials.append(m)
    return g
