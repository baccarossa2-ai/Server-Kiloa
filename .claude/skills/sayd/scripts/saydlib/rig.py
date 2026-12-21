"""Scheletro: ossa dalla spec, pesi automatici, palpebre, pelo agganciato alla pelle e mosso dal vento."""
import bpy
import numpy as np
from mathutils import Vector

from . import scene as S
from .science import physics


def _seg_dist(p, a, b):
    ab = b - a
    t = np.clip((p - a) @ ab / max(ab @ ab, 1e-9), 0, 1)
    return np.linalg.norm(p - a - t[:, None] * ab, axis=1)


def build_armature(sub):
    bones = sub.spec["ossa"]
    arm = bpy.data.armatures.new("Scheletro")
    ob = S.link(bpy.data.objects.new("Scheletro", arm))
    ob["sayd_ruolo"] = "scheletro"
    ob.show_in_front = True
    ob["sayd_fronte"] = [float(x) for x in sub.world_dir(sub.spec.get("fronte", [0, 0, 1]))]
    ob["sayd_massa_kg"] = float(sub.spec.get("massa_kg", 4.0))
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    for b in bones:
        e = arm.edit_bones.new(b["nome"])
        e.head, e.tail = Vector(sub.world(b["da"])), Vector(sub.world(b["a"]))
        d = (e.tail - e.head).normalized()
        e.align_roll(Vector((0, -1, 0)) if abs(d.y) < .9 else Vector((0, 0, 1)))
        if b.get("padre"):
            if b["padre"] not in arm.edit_bones:
                raise SystemExit(f"Osso {b['nome']!r}: il padre {b['padre']!r} va definito prima.")
            e.parent = arm.edit_bones[b["padre"]]
    bpy.ops.object.mode_set(mode="OBJECT")
    return ob


def bone_weights(sub, p):
    """Peso di ogni osso su ogni punto: prima la parte del corpo, poi la vicinanza all'osso."""
    bones = sub.spec["ossa"]
    names = [q.get("nome") for q in sub.solid]
    d = np.stack([_seg_dist(p, np.asarray(b["da"], float), np.asarray(b["a"], float)) for b in bones], 1)
    allowed = np.zeros((len(sub.solid), len(bones)), bool)
    for j, b in enumerate(bones):
        for n in b.get("parti", []):
            if n not in names:
                raise SystemExit(f"Osso {b['nome']!r}: la parte {n!r} non esiste.")
            allowed[names.index(n), j] = True
    free = ~allowed.any(1)
    allowed[free] = True
    wp = sub.weights(p, sub.spec.get("fusione_ossa", 14))
    out = np.zeros((len(p), len(bones)))
    for i in range(len(sub.solid)):
        dd = np.where(allowed[i], d, np.inf)
        k = np.exp(-(dd - dd.min(1, keepdims=True)) / sub.spec.get("morbidezza_ossa", 12))
        out += wp[:, i:i + 1] * k / k.sum(1, keepdims=True)
    idx = np.argsort(-out, 1)[:, 4:]                        # massimo 4 ossa per punto (limite dei motori di gioco)
    np.put_along_axis(out, idx, 0, 1)
    return out / out.sum(1, keepdims=True)


def set_groups(ob, w, names):
    for j, n in enumerate(names):
        g = ob.vertex_groups.get(n) or ob.vertex_groups.new(name=n)
        q = np.round(w[:, j] * 64).astype(int)             # pesi a passi di 1/64: veloce e senza differenze visibili
        for lev in np.unique(q[q > 0]):
            g.add(np.where(q == lev)[0].tolist(), lev / 64, "REPLACE")


def skin(ob, arm):
    m = ob.modifiers.new("Scheletro", "ARMATURE")
    m.object = arm
    m.use_deform_preserve_volume = True


def attach_uv(me, f):
    """UV in cui ogni triangolo ha la sua casella: il pelo ritrova sempre il suo punto di pelle."""
    n = len(f)
    side = int(np.ceil(np.sqrt(n)))
    cell = np.stack([np.arange(n) % side, np.arange(n) // side], 1) / side
    tri = np.array([[.15, .15], [.85, .15], [.15, .85]]) / side
    uv = me.uv_layers.new(name="attacco")
    uv.data.foreach_set("uv", (cell[:, None] + tri[None]).astype(np.float32).ravel())
    return cell, tri


def attach_hair(sub, cell, tri):
    h, ob = sub.hair, sub.hair_ob
    S.set_attr(sub.body.data, "rest_position", S.coords(sub.body.data), "FLOAT_VECTOR")
    uv = cell[h["tri"]] + np.einsum("ni,ij->nj", h["bary"], tri)
    S.set_attr(ob.data, "surface_uv_coordinate", uv, "FLOAT2", "CURVE")
    ob.data.surface, ob.data.surface_uv_map = sub.body, "attacco"
    ob.parent = sub.body


def set_input(md, ident, value):
    """Imposta un input di un modificatore a nodi (Blender >= 5.2: properties.inputs; prima: md[...])."""
    if hasattr(md, "properties") and hasattr(md.properties, "inputs"):
        getattr(md.properties.inputs, ident).value = value
    else:
        md[ident] = value


def wind_nodes(ob, direction, speed, length, diameter=60e-6, attached=True, name="SayD Vento"):
    """Vento animato sul pelo (o erba): piega calcolata con la fisica, raffiche che viaggiano con l'aria."""
    t = bpy.data.node_groups.new(name, "GeometryNodeTree")
    t.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    vs = t.interface.new_socket("Velocita (m/s)", in_out="INPUT", socket_type="NodeSocketFloat")
    ds = t.interface.new_socket("Direzione", in_out="INPUT", socket_type="NodeSocketVector")
    bs = t.interface.new_socket("Piega", in_out="INPUT", socket_type="NodeSocketFloat")
    t.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n = S.Nodes(t)
    gi, go = n("NodeGroupInput"), n("NodeGroupOutput")
    geo = gi.outputs["Geometry"]
    if attached:
        geo = n("GeometryNodeDeformCurvesOnSurface", Curves=geo).outputs[0]
    m = lambda op, a, b=None: n("ShaderNodeMath", _={"operation": op}, **({"i0": a} if b is None else {"i0": a, "i1": b})).outputs[0]
    sec = n("GeometryNodeInputSceneTime").outputs["Seconds"]
    drift = n("ShaderNodeVectorMath", _={"operation": "SCALE"}, i0=gi.outputs["Direzione"])
    n.plug(drift.inputs["Scale"], m("MULTIPLY", sec, gi.outputs["Velocita (m/s)"]))
    adv = n("ShaderNodeVectorMath", _={"operation": "SUBTRACT"}, i0=n("GeometryNodeInputPosition").outputs[0], i1=drift.outputs[0])
    size = max(length * 6, 1e-3)
    gust = n("ShaderNodeTexNoise", _={"noise_dimensions": "4D"}, Vector=adv.outputs[0], W=sec, Scale=.35 / size, Detail=2.0).outputs[0]
    g = n("ShaderNodeMapRange", Value=gust, _={"clamp": False})
    g.inputs[1].default_value, g.inputs[2].default_value, g.inputs[3].default_value, g.inputs[4].default_value = .3, .7, .35, 1.65
    u = n("ShaderNodeSplineParameter") if hasattr(bpy.types, "ShaderNodeSplineParameter") else n("GeometryNodeSplineParameter")
    u = u.outputs["Factor"]
    L = n("GeometryNodeInputNamedAttribute", _={"data_type": "FLOAT"}, Name="lunghezza").outputs[0]
    amp = m("MULTIPLY", m("MULTIPLY", m("MULTIPLY", u, u), L), m("MULTIPLY", gi.outputs["Piega"], g.outputs[0]))
    off = n("ShaderNodeVectorMath", _={"operation": "SCALE"}, i0=gi.outputs["Direzione"])
    n.plug(off.inputs["Scale"], amp)
    sp = n("GeometryNodeSetPosition", Geometry=geo, Offset=off.outputs[0])
    t.links.new(sp.outputs[0], go.inputs[0])
    md = ob.modifiers.new(name, "NODES")
    md.node_group = t
    t["lunghezza"], t["diametro"] = float(length), float(diameter)          # servono a set_wind per ricalcolare la piega
    d = np.asarray(direction, float); d = d / max(np.linalg.norm(d), 1e-9)
    set_input(md, ds.identifier, tuple(float(x) for x in d))
    set_wind(md, speed)
    return md


def set_wind(md, speed):
    """Cambia la velocita' del vento di un modello gia' fatto: raffiche e piega del pelo insieme."""
    t = md.node_group
    ident = {i.name: i.identifier for i in t.interface.items_tree if i.item_type == "SOCKET" and i.in_out == "INPUT"}
    set_input(md, ident["Velocita (m/s)"], float(speed))
    set_input(md, ident["Piega"], float(np.mean(physics.hair_bend(np.array([t.get("lunghezza", .012)]), t.get("diametro", 60e-6), speed))))


def eyelids(sub, e, idx):
    """Palpebra: calotta poco piu' grande del bulbo, nascosta nel cranio; ruotando chiude l'occhio."""
    R = float(e["r"]) * 1.05
    c = np.asarray(e["c"], float)
    th = np.linspace(0, np.radians(66), 14)
    ph = np.linspace(0, 2 * np.pi, 40, endpoint=False)
    T, P = np.meshgrid(th, ph, indexing="ij")
    loc = np.stack([np.sin(T) * np.cos(P), np.sin(T) * np.sin(P), np.cos(T)], -1).reshape(-1, 3) * R
    i = np.arange(13)[:, None] * 40 + np.arange(40)
    j = np.arange(13)[:, None] * 40 + (np.arange(40) + 1) % 40
    f = np.stack([j, j + 40, i + 40, i], -1).reshape(-1, 4)
    a = np.radians(118)                                     # posa di riposo: aperta (ruotata in su, dentro la testa)
    open_ = loc @ np.array([[1, 0, 0], [0, np.cos(a), np.sin(a)], [0, -np.sin(a), np.cos(a)]]).T
    if open_[:, 1].mean() > 0:
        open_ = loc @ np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]]).T
    ob = S.mesh_object(f"Palpebra {idx}", sub.world(open_ + c), f)
    if sub.has_photo:
        ap = e.get("apertura", [e["r"] * .85, e["r"] * .66])
        y, x = int(c[1] - ap[1] * 1.7), int(c[0])
        col = sub.albedo[max(y - 3, 0):y + 4, max(x - 5, 0):x + 6].reshape(-1, 3).mean(0) * .6
    else:
        col = sub.part_color(c[None] + [0, -R * 1.3, 0])[0]
    m, n = S.material(f"SayD Palpebra {idx}")
    n("ShaderNodeOutputMaterial", Surface=n("ShaderNodeBsdfPrincipled", Base_Color=(*[float(v) for v in col], 1), Roughness=.6))
    ob.data.materials.append(m)
    ob["sayd_ruolo"] = "palpebra"
    return ob


def rig(sub, log=print):
    """Collega tutto: corpo, occhi, palpebre, baffi e pelo seguono le ossa."""
    spec = sub.spec
    head = spec.get("osso_testa", "testa")
    names = [b["nome"] for b in spec["ossa"]]
    if spec.get("occhi") and head not in names:
        raise SystemExit("Con gli occhi serve un osso 'testa' (oppure indica 'osso_testa').")
    for i, e in enumerate(spec.get("occhi", [])):
        c, r = np.asarray(e["c"], float), float(e["r"])
        for n in (f"occhio_{i + 1}", f"palpebra_{i + 1}"):
            spec["ossa"].append({"nome": n, "da": c.tolist(), "a": (c + [0, 0, r]).tolist(), "padre": head, "_speciale": True})
    arm = build_armature(sub)
    special = [b for b in spec["ossa"] if b.get("_speciale")]
    spec["ossa"] = [b for b in spec["ossa"] if not b.get("_speciale")]
    set_groups(sub.body, bone_weights(sub, sub.v), names)
    skin(sub.body, arm)
    sub.body.parent = arm
    for i, e in enumerate(spec.get("occhi", [])):
        lid = eyelids(sub, e, i + 1)
        for ob, b in ((bpy.data.objects[f"Bulbo {i + 1}"], f"occhio_{i + 1}"), (bpy.data.objects[f"Cornea {i + 1}"], f"occhio_{i + 1}"),
                      (lid, f"palpebra_{i + 1}")):
            set_groups(ob, np.ones((len(ob.data.vertices), 1)), [b])
            skin(ob, arm)
            ob.parent = arm
    w = bpy.data.objects.get("Baffi")
    if w:
        mw = w.matrix_world.copy()
        w.parent, w.parent_type, w.parent_bone = arm, "BONE", head
        bpy.context.view_layer.update()
        w.matrix_world = mw
    log(f"  scheletro: {len(names) + len(special)} ossa")
    return arm
