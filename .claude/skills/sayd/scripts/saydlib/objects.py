"""Oggetti rigidi di ogni tipo: solidi smussati, materiali procedurali veri, un comando solo per consegnare.

Unita': metri. Z in alto, fronte verso -Y. Esempio completo: assets/esempi/lampada.py
"""
from pathlib import Path

import bpy                                                   # prima di bmesh: e' lui a renderlo disponibile
import bmesh
import numpy as np

from . import scene as S
from .science import chemistry as C
from .science.mathx import catmull_rom

# materiali d'arredo e carrozzeria che non sono una sostanza sola: si aggiungono a quelli della chimica
EXTRA = {
    "ottone": dict(rho=8500, f0=(.887, .789, .434), rough=.22), "ghisa": dict(rho=7200, f0=(.42, .42, .43), rough=.6),
    "ceramica": dict(rho=2400, colore="#e9e6df", ior=1.52, rough=.12, smalto=.8), "terracotta": dict(rho=1900, colore="#a4583a", ior=1.5, rough=.82),
    "vernice": dict(rho=7850, colore="#8f1418", ior=1.5, rough=.38, smalto=1.0), "tessuto": dict(rho=400, colore="#6d7480", ior=1.45, rough=.95),
    "cuoio": dict(rho=900, colore="#5b3420", ior=1.5, rough=.48), "carta": dict(rho=800, colore="#e8e3d6", ior=1.45, rough=.9),
    "asfalto": dict(rho=2300, colore="#2f2f31", ior=1.5, rough=.92), "mattone": dict(rho=1900, colore="#8c4a36", ior=1.5, rough=.88),
    "foglia": dict(rho=700, colore="#3f6b26", ior=1.42, rough=.42, carne=.25), "corteccia": dict(rho=500, colore="#54412f", ior=1.5, rough=.92),
    "terra": dict(rho=1500, colore="#4f3b2a", ior=1.45, rough=.97), "intonaco": dict(rho=1700, colore="#dcd6ca", ior=1.5, rough=.93),
}


def props(name):
    if name in EXTRA:
        return EXTRA[name]
    if name in C.MATERIALS:
        return C.MATERIALS[name]
    raise SystemExit(f"Materiale sconosciuto: {name}. Disponibili: {', '.join([*C.MATERIALS, *EXTRA])}")


# ---------------------------------------------------------------- materiali
def pbr(name, color=None, rough=None, wear=.35, seed=0, scale=1.0):
    """Materiale fisico con le irregolarita' che lo rendono credibile. wear 0..1 = usura e sporco; scale ingrandisce la trama."""
    d = props(name)
    m, n = S.material(f"SayD {name}")
    base = np.clip(S.hex_linear(color) if isinstance(color, str) else color if color is not None else d["f0"] if "f0" in d else S.hex_linear(d["colore"]), 0, 1)
    r0 = d.get("rough", .5) if rough is None else rough
    if d.get("trasparenza"):
        b = n("ShaderNodeBsdfPrincipled", Base_Color=(*base, 1), Roughness=r0, IOR=d["ior"])
        b.inputs["Transmission Weight"].default_value = 1
        n("ShaderNodeOutputMaterial", Surface=b)
        return m
    co = n("ShaderNodeMapping", Vector=n("ShaderNodeTexCoord").outputs["Object"], Location=tuple(np.random.default_rng(seed).uniform(-9, 9, 3)), Scale=(1 / scale,) * 3)

    def noise(freq, detail=4.0, stretch=(1, 1, 1), dist=0.0):
        v = co if stretch == (1, 1, 1) else n("ShaderNodeVectorMath", _={"operation": "MULTIPLY"}, i0=co, i1=stretch)
        return n("ShaderNodeTexNoise", Vector=v, Scale=freq, Detail=detail, Distortion=dist).outputs[0]

    def ramp(x, lo, hi, a=0.0, b=1.0):
        q = n("ShaderNodeMapRange", Value=x)
        for i, v in enumerate((lo, hi, a, b), 1):
            q.inputs[i].default_value = v
        return q.outputs[0]

    def blend(a, b, k):
        q = n("ShaderNodeMix", _={"data_type": "RGBA"})
        q.inputs["Factor"].default_value = 0
        n.plug(q.inputs["Factor"], k)
        for s, v in (("A", a), ("B", b)):
            n.plug(next(i for i in q.inputs if i.name == s and i.type == "RGBA"), v if hasattr(v, "is_output") else (*np.clip(v, 0, 1), 1))
        return next(o for o in q.outputs if o.type == "RGBA")
    col, big, bumps = base * .82, noise(6, 6), []           # bumps: (altezza, profondita' in metri)
    col = blend(base * .84, np.minimum(base * 1.14, 1), ramp(big, .3, .7))
    if name == "legno":
        ring = n("ShaderNodeTexWave", _={"wave_type": "RINGS", "rings_direction": "Y"}, Vector=n("ShaderNodeVectorMath", _={"operation": "MULTIPLY"}, i0=co, i1=(1, .06, 1)),
                 Scale=14.0, Distortion=5.0, Detail=3.0, Detail_Scale=1.2).outputs[1]
        fib = noise(260, 3, (1, .03, 1))
        col = blend(blend(base * .62, np.minimum(base * 1.25, 1), ramp(ring, .1, .9)), base * .42, ramp(fib, .52, .78, 0, .55))
        bumps.append((fib, 1.2e-4))
    elif name == "marmo":
        v = noise(5, 8, dist=2.6)
        vein = ramp(n("ShaderNodeMath", _={"operation": "ABSOLUTE"}, i0=n("ShaderNodeMath", _={"operation": "SUBTRACT"}, i0=v, i1=.5)), 0, .045, 1, 0)
        col = blend(col, base * [.42, .43, .46], n("ShaderNodeMath", _={"operation": "MULTIPLY"}, i0=vein, i1=ramp(big, .35, .75, .1, .9)))
    elif name in ("granito", "asfalto"):
        cell = n("ShaderNodeTexVoronoi", Vector=co, Scale=420.0).outputs["Color"]
        g = n("ShaderNodeSeparateColor", i0=cell).outputs[0]
        col = blend(blend(base * .35, np.minimum(base * 1.7, .9), ramp(g, .15, .95)), base * [1.15, .9, .82], ramp(noise(90), .55, .7, 0, .5))
        bumps.append((g, 2.5e-4 if name == "asfalto" else 2e-5))
    elif name in ("cemento", "terracotta", "intonaco", "mattone", "terra", "corteccia", "osso"):
        deep = {"terra": 4e-3, "corteccia": 6e-3, "mattone": 7e-4}.get(name, 3.5e-4)
        fine = noise(45 if name == "corteccia" else 120, 7, (1, 1, .18) if name == "corteccia" else (1, 1, 1))
        bumps.append((fine, deep))
        col = blend(col, base * .55, ramp(fine, .5, .75, 0, .75))
    elif name in ("tessuto", "carta"):
        k = 1500.0 if name == "tessuto" else 4000.0
        wv = [n("ShaderNodeTexWave", _={"wave_type": "BANDS", "bands_direction": a}, Vector=co, Scale=k / 20, Distortion=.6).outputs[1] for a in ("X", "Z")]
        weave = n("ShaderNodeMath", _={"operation": "MULTIPLY"}, i0=wv[0], i1=wv[1]).outputs[0]
        bumps.append((weave, 2.5e-4 if name == "tessuto" else 2e-5))
        col = blend(base * .7, np.minimum(base * 1.12, 1), weave)
    elif name in ("cuoio", "pelle", "gomma"):
        bumps.append((n("ShaderNodeTexVoronoi", _={"feature": "SMOOTH_F1"}, Vector=co, Scale=650.0).outputs[0], 1.5e-4 if name == "cuoio" else 5e-5))
    elif name == "foglia":
        bumps.append((noise(300, 3), 8e-5))
    if "f0" in d:                                            # metalli: graffi finissimi in due direzioni, come dopo anni di panni
        scr = [noise(900, 2, s) for s in ((1, .02, .3), (.02, 1, .3))]
        bumps.append((n("ShaderNodeMath", _={"operation": "ADD"}, i0=scr[0], i1=scr[1]).outputs[0], 1.2e-6 + 3e-6 * wear))
    else:                                                    # sporco che resta negli angoli
        ao = n("ShaderNodeAmbientOcclusion", _={"samples": 8}, Distance=.03).outputs["AO"]
        col = blend(blend(col, base * [.45, .42, .38], ramp(ao, .15, .85, .9 * wear, 0)), base * .7, ramp(noise(17, 8), .6, .8, 0, .5 * wear))
    rg = ramp(noise(11, 8), .25, .75, max(r0 * (1 - .35 * wear) - .02, .015), min(r0 * (1 + .5 * wear) + .08 * wear, 1))
    b = n("ShaderNodeBsdfPrincipled", Base_Color=col, Roughness=rg, Metallic=float("f0" in d), IOR=d.get("ior", 1.5))
    b.inputs["Coat Weight"].default_value, b.inputs["Coat Roughness"].default_value = d.get("smalto", 0), .04
    b.inputs["Subsurface Weight"].default_value, b.inputs["Subsurface Scale"].default_value = d.get("carne", 0), .004
    if name == "tessuto":
        b.inputs["Sheen Weight"].default_value = .4
    nr = None
    for h, dep in bumps:
        k = n("ShaderNodeBump", Height=h, Strength=1.0, Distance=dep)
        if nr is not None:
            n.plug(k.inputs["Normal"], nr)
        nr = k.outputs[0]
    if nr is not None:
        n.plug(b.inputs["Normal"], nr)
    n("ShaderNodeOutputMaterial", Surface=b)
    return m


def light_material(color=(1, .86, .68), watts_m2=60.0):
    """Superficie che emette luce (lampadina, schermo, insegna)."""
    m, n = S.material("SayD luce")
    b = n("ShaderNodeBsdfPrincipled", Base_Color=(.8, .8, .8, 1), Emission_Color=(*color, 1), Emission_Strength=watts_m2)
    n("ShaderNodeOutputMaterial", Surface=b)
    return m


# ---------------------------------------------------------------- forme
def _finish(ob, mat, bevel=0.0, segments=3, at=(0, 0, 0), rot=(0, 0, 0)):
    if mat is not None:
        ob.data.materials.append(mat)
        if any(x.type == "BSDF_PRINCIPLED" and x.inputs["Transmission Weight"].default_value > .5 for x in mat.node_tree.nodes):
            ob["sayd_ruolo"] = "vetro"
    if bevel > 0:                                            # nessuno spigolo vero e' affilato: lo smusso prende la luce
        b = ob.modifiers.new("Smusso", "BEVEL")
        b.width, b.segments, b.limit_method, b.angle_limit, b.harden_normals = bevel, segments, "ANGLE", np.radians(35), False
        w = ob.modifiers.new("Normali", "WEIGHTED_NORMAL"); w.keep_sharp = True
        for k in list(ob.modifiers):
            with bpy.context.temp_override(object=ob, active_object=ob):
                bpy.ops.object.modifier_apply(modifier=k.name)
    ob.location, ob.rotation_euler = at, np.radians(rot)
    bpy.context.view_layer.update()
    return ob


def box(name, size, mat=None, bevel=.002, at=(0, 0, 0), rot=(0, 0, 0)):
    s = np.asarray(size, float) / 2
    v = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]) * s
    f = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    return _finish(S.mesh_object(name, v, f), mat, min(bevel, s.min() * .9), 4, at, rot)


def lathe(name, profile, mat=None, segments=128, smooth=True, at=(0, 0, 0), rot=(0, 0, 0), points=80):
    """Oggetto di rivoluzione. profile: [[raggio, z], ...] dal basso esterno verso l'alto (e poi giu' dentro, se e' cavo)."""
    p = np.asarray(catmull_rom(profile, points) if smooth else profile, float)
    p[:, 0] = np.maximum(p[:, 0], 0)
    a = np.linspace(0, 2 * np.pi, segments, endpoint=False)
    v = np.stack([np.outer(p[:, 0], np.cos(a)), np.outer(p[:, 0], np.sin(a)), np.repeat(p[:, 1:2], segments, 1)], -1).reshape(-1, 3)
    i, j = np.meshgrid(np.arange(len(p) - 1), np.arange(segments), indexing="ij")
    q = lambda a, b: (a * segments + b % segments).ravel()
    f = np.stack([q(i, j), q(i, j + 1), q(i + 1, j + 1), q(i + 1, j)], 1)
    ob = S.mesh_object(name, v, f)
    return _finish(_clean(ob), mat, 0, 3, at, rot)


def tube(name, points, radius, mat=None, sides=24, at=(0, 0, 0), rot=(0, 0, 0), smooth=True, n=80):
    """Tubo lungo una curva: manici, cavi, telai, rami. radius: numero o un raggio per punto."""
    p = np.asarray(points, float)
    r = np.broadcast_to(np.asarray(radius, float), len(p))
    q = catmull_rom(np.c_[p, r], n) if smooth and len(p) > 2 else np.c_[p, r]
    p, r = q[:, :3], q[:, 3]
    t = np.gradient(p, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True)
    u = np.cross(t[0], [0, 0, 1] if abs(t[0][2]) < .9 else [1, 0, 0]); u /= np.linalg.norm(u)
    a = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    rings = []
    for k in range(len(p)):                                  # terna trasportata: il tubo non si torce
        u = u - (u @ t[k]) * t[k]; u /= np.linalg.norm(u)
        w = np.cross(t[k], u)
        rings.append(p[k] + r[k] * (np.outer(np.cos(a), u) + np.outer(np.sin(a), w)))
    v = np.concatenate(rings)
    i, j = np.meshgrid(np.arange(len(p) - 1), np.arange(sides), indexing="ij")
    q = lambda a, b: (a * sides + b % sides).ravel()
    ob = S.mesh_object(name, v, np.stack([q(i, j), q(i, j + 1), q(i + 1, j + 1), q(i + 1, j)], 1))
    return _finish(_clean(ob), mat, min(float(r.min()) * .3, .002), 3, at, rot)


def extrude(name, outline, depth, mat=None, bevel=.002, at=(0, 0, 0), rot=(0, 0, 0)):
    """Sagoma piana [[x, z], ...] estrusa di 'depth' lungo Y: lastre, profili, lettere, carrozzerie viste di lato."""
    o = np.asarray(outline, float)
    n = len(o)
    v = np.concatenate([np.c_[o[:, 0], np.full(n, y), o[:, 1]] for y in (-depth / 2, depth / 2)])
    bm = bmesh.new()
    vs = [bm.verts.new(x) for x in v]
    bm.faces.new(vs[:n]); bm.faces.new(vs[n:][::-1])
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((vs[i], vs[i + n], vs[j + n], vs[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.shade_smooth()
    return _finish(S.link(bpy.data.objects.new(name, me)), mat, bevel, 4, at, rot)


def blob(name, parts, mat=None, step=None, smooth=.7, at=(0, 0, 0), rot=(0, 0, 0)):
    """Forma organica fusa da ellissoidi, catene, scatole (le 'parts' della spec, qui in metri con Z in alto)."""
    from .sdf import Grid, part_bounds
    lo = np.min([part_bounds(p, 0)[0] for p in parts if p.get("op") != "sub"], 0)
    hi = np.max([part_bounds(p, 0)[1] for p in parts if p.get("op") != "sub"], 0)
    st = step or float((hi - lo).max()) / 160
    g = Grid(lo - 4 * st, hi + 4 * st, st)
    for p in parts:
        g.add(p)
    v, f = g.mesh(smooth)
    return _finish(_clean(S.mesh_object(name, v, f)), mat, 0, 3, at, rot)


def _clean(ob):
    """Salda i punti doppi, chiude i buchi ai capi e gira tutte le facce verso l'esterno."""
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data); bm.free()
    ob.data.shade_smooth()
    return ob


def cut(ob, tool):
    """Toglie da ob la forma di tool (fori, incavi)."""
    m = ob.modifiers.new("Taglio", "BOOLEAN")
    m.object, m.operation, m.solver = tool, "DIFFERENCE", "EXACT"
    with bpy.context.temp_override(object=ob, active_object=ob):
        bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.data.objects.remove(tool)
    return ob


def join(name, obs):
    """Unisce i pezzi in un oggetto solo (una texture sola nel gioco). I vetri restano separati: devono restare trasparenti."""
    obs = [o for o in obs if o.get("sayd_ruolo") != "vetro"]
    with bpy.context.temp_override(object=obs[0], active_object=obs[0], selected_objects=obs, selected_editable_objects=obs):
        bpy.ops.object.join()
    obs[0].name = name
    obs[0]["sayd_ruolo"] = "corpo"
    return obs[0]


def deliver(out, views=("tre_quarti",), size=720, samples=64, ground=True, studio=True):
    """Luci da studio, pavimento, salvataggio e render. Poi: sayd.py esporta CARTELLA/modello.blend -o ... --web"""
    from . import cli, matter as M
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    lo, hi = S.bounds(cli.subject())
    c, r = (lo + hi) / 2, float(np.linalg.norm(hi - lo) / 2)
    if ground:
        cli.ground()
    if studio:
        M.studio(c, r, c + r * np.array([1.6, -2.6, .6]))
    S.save(out / "modello.blend")
    cli.S_SIDE[0] = size
    pics = [cli.shoot(out, v, samples) for v in views]
    print("Fatto:", out / "modello.blend")
    return pics
