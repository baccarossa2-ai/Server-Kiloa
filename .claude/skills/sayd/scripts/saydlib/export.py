"""Esporta per giochi e siti: un GLB con tre livelli di dettaglio, texture cotte, pelo in tempo reale e tutte le clip."""
import json
from pathlib import Path

import bpy
import numpy as np
from scipy.spatial import cKDTree

from . import scene as S


def _only(*obs):
    for o in [x for x in bpy.context.view_layer.objects if x]:
        o.select_set(o in obs)
    bpy.context.view_layer.objects.active = obs[0]


def tubes(pts, radius, sides=4):
    """Curve (baffi, corde) come tubi sottili di triangoli."""
    n, k = pts.shape[:2]
    t = np.gradient(pts, axis=1)
    t /= np.linalg.norm(t, axis=2, keepdims=True) + 1e-12
    e1 = np.cross(t, [.3, .2, .9]); e1 /= np.linalg.norm(e1, axis=2, keepdims=True) + 1e-12
    e2 = np.cross(t, e1)
    a = np.arange(sides) / sides * 2 * np.pi
    v = pts[:, :, None] + radius[:, :, None, None] * (np.cos(a)[None, None, :, None] * e1[:, :, None] + np.sin(a)[None, None, :, None] * e2[:, :, None])
    i = (np.arange(n)[:, None, None] * k + np.arange(k - 1)[None, :, None]) * sides + np.arange(sides)
    j = (np.arange(n)[:, None, None] * k + np.arange(k - 1)[None, :, None]) * sides + (np.arange(sides) + 1) % sides
    return v.reshape(-1, 3), np.stack([i, j, j + sides, i + sides], -1).reshape(-1, 4)


def strands(ob):
    """Punti (N, K, 3) e raggi di un oggetto curve con lo stesso numero di punti per filo."""
    cu = ob.data
    k = len(cu.points) // max(len(cu.curves), 1)
    p = np.empty(len(cu.points) * 3, np.float32); cu.points.foreach_get("position", p)
    r = np.empty(len(cu.points), np.float32); cu.points.foreach_get("radius", r)
    return p.reshape(-1, k, 3), r.reshape(-1, k)


def _bake(src, dst, image, kind, dist, sock="Base Color"):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 1
    sc.render.bake.use_selected_to_active = True
    sc.render.bake.cage_extrusion = dist
    sc.render.bake.max_ray_distance = dist * 3
    sc.render.bake.margin = 8
    nodes = dst.data.materials[0].node_tree.nodes
    t = nodes.new("ShaderNodeTexImage"); t.image = image
    nodes.active = t
    _only(dst, src)
    undo = []
    if kind == "EMIT":                                      # colore puro: il colore base passa da un'emissione
        for m in src.data.materials:
            tr = m.node_tree
            b = next(n for n in tr.nodes if n.type == "BSDF_PRINCIPLED")
            o = next(n for n in tr.nodes if n.type == "OUTPUT_MATERIAL")
            e = tr.nodes.new("ShaderNodeEmission")
            v = b.inputs[sock]
            if v.is_linked:
                tr.links.new(v.links[0].from_socket, e.inputs[0])
            else:
                e.inputs[0].default_value = v.default_value if v.type == "RGBA" else (v.default_value,) * 3 + (1,)
            old = o.inputs[0].links[0].from_socket
            tr.links.new(e.outputs[0], o.inputs[0])
            undo.append((tr, old, o, e))
    with S.quiet():
        bpy.ops.object.bake(type=kind)
    for tr, old, o, e in undo:
        tr.links.new(old, o.inputs[0]); tr.nodes.remove(e)
    nodes.remove(t)


def lowpoly(body, tris, name):
    me = body.data.copy()
    ob = S.link(bpy.data.objects.new(name, me))
    ob.matrix_world = body.matrix_world
    for g in body.vertex_groups:
        ob.vertex_groups.new(name=g.name)
    n = len(S.triangles(me))
    if n > tris:
        m = ob.modifiers.new("Riduci", "DECIMATE")
        m.ratio = tris / n
        with bpy.context.temp_override(object=ob, active_object=ob):
            bpy.ops.object.modifier_apply(modifier=m.name)
    return ob


def limit_weights(ob, limit=4):
    """Al massimo 4 ossa per vertice, somma 1: il limite dei motori di gioco."""
    if ob.vertex_groups:
        with bpy.context.temp_override(object=ob, active_object=ob):
            bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=limit)
            bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)


def fur_attribute(ob, hair, body):
    """Per ogni vertice: direzione, lunghezza e tinta del pelo vero attorno. Il visore lo ricrea a strati in tempo reale."""
    pts = strands(hair)[0]
    root, tip = pts[:, 0], pts[:, -1]
    v = S.coords(ob.data)
    tree = cKDTree(root)
    gap = np.median(tree.query(root[:: max(len(root) // 5000, 1)], 5)[0][:, 4])      # distanza tipica tra le ciocche
    d, i = tree.query(v, 12)
    L = np.linalg.norm(np.diff(pts, axis=1), axis=2).sum(1)
    w = np.exp(-(d / (np.median(d) + 1e-9)) ** 2)
    w /= w.sum(1, keepdims=True)
    dr = tip - root
    dr /= np.linalg.norm(dr, axis=1, keepdims=True) + 1e-12
    dr = (dr[i] * w[..., None]).sum(1)
    dr /= np.linalg.norm(dr, axis=1, keepdims=True) + 1e-12
    le = (L[i] * w).sum(1) * np.clip(1.75 - d[:, 4] / (4 * gap + 1e-9), 0, 1)     # dove non c'e' pelo: zero
    a = np.c_[dr[:, 0], dr[:, 2], -dr[:, 1]] * le[:, None]                                    # glTF: Y in alto
    S.set_attr(ob.data, "_PELO", a, "FLOAT_VECTOR")
    if "Col" in hair.data.attributes and "Col" in body.data.attributes:      # tinta = colore del pelo / colore della pelle sotto
        hc = S.get_attr(hair.data, "Col", 4)[:, :3].reshape(len(pts), -1, 3).mean(1)
        from .matter import vertex_colors
        nude = S.get_attr(body.data, "nudo")[:, None] if "nudo" in body.data.attributes else 0
        bv, bc = S.coords(body.data), vertex_colors(body) * (.55 + .45 * nude)             # lo stesso colore che finisce nella texture (vedi build.skin_material)
        skin = bc[cKDTree(bv).query(v, 6)[1]].mean(1)
        tint = (hc[i] * w[..., None]).sum(1) / np.maximum(skin, .004)
        if "SayD Vista" in bpy.data.images:                 # Copy: la texture ha gia' i colori della foto, resta da togliere solo l'ombra sulla pelle
            tint = np.repeat(1 / (.55 + .45 * (nude[cKDTree(bv).query(v)[1]] if np.ndim(nude) else 0) + np.zeros((len(v), 1))), 3, 1)
        S.set_attr(ob.data, "_TINTA", np.clip(tint, .02, 4.0), "FLOAT_VECTOR")
    return float(np.median(L))


def game(blend, out, lods=(60000, 22000, 6000), tex=2048, fbx=False, groom=False, log=print):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    S.open_blend(blend)
    sc = bpy.context.scene
    objs = list(sc.objects)
    role = lambda r: [o for o in objs if o.get("sayd_ruolo") == r]
    arm = (role("scheletro") or [None])[0]
    if arm:
        arm.data.pose_position = "REST"
        bpy.context.view_layer.update()
    bodies = role("corpo") + [o for o in objs if o.type == "MESH" and o.get("sayd_ruolo") is None and not o.name.startswith(("Pavimento", "Piano"))]
    if not bodies:
        raise SystemExit("Nel file non c'e' nessun modello da esportare. I modelli fatti di particelle (Add) si esportano gia' in materia_splat.ply")
    name = Path(out).name
    keep, rep = [], {"lod": [], "file": []}
    hair = (role("pelo") or [None])[0]
    seen, foto = bpy.data.images.get("SayD Vista"), bpy.data.images.get("SayD Foto")
    if hair and seen and foto:                              # la taratura di Copy esagera i contrasti per il pelo di Cycles: nel gioco servono quelli veri
        px = np.empty(len(seen.pixels), np.float32); seen.pixels.foreach_get(px)
        foto.pixels.foreach_set(px); foto.update()
        for b in bodies:
            c = S.get_attr(b.data, "Col", 4)
            S.set_attr(b.data, "Col", np.clip(c[:, :3] * np.array(hair["sayd_visivo"]), 0, 1), "FLOAT_COLOR")
    for bi, body in enumerate(bodies):
        me = body.data
        lo, hi = S.bounds([body])
        size = float(np.linalg.norm(hi - lo))
        for m in list(body.modifiers):
            if m.type == "ARMATURE":
                body.modifiers.remove(m)
        low = lowpoly(body, lods[0], f"Corpo{bi or ''}_LOD0")
        while low.data.uv_layers:
            low.data.uv_layers.remove(low.data.uv_layers[0])
        low.data.uv_layers.new(name="UVMap")
        _only(low)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=np.radians(66), island_margin=.003)
        bpy.ops.object.mode_set(mode="OBJECT")
        src = next((n for n in me.materials[0].node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if me.materials else None
        mt, n = S.material(f"{name}_corpo{bi or ''}")
        col = bpy.data.images.new(f"{name}_colore{bi or ''}", tex, tex)
        nor = bpy.data.images.new(f"{name}_normali{bi or ''}", tex, tex); nor.colorspace_settings.name = "Non-Color"
        mt.use_backface_culling = True
        low.data.materials.clear(); low.data.materials.append(mt)
        val = lambda k, d: d if src is None or src.inputs[k].is_linked else float(src.inputs[k].default_value)
        b = n("ShaderNodeBsdfPrincipled", Roughness=.75 if hair else val("Roughness", .5), Metallic=val("Metallic", 0.0))
        n("ShaderNodeOutputMaterial", Surface=b)
        dist = size * .004
        _bake(body, low, col, "EMIT", dist)
        _bake(body, low, nor, "NORMAL", dist)
        for im, fmt in ((col, "JPEG"), (nor, "JPEG")):
            im.filepath_raw = str(out / f"{im.name}.jpg"); im.file_format = fmt
            im.save(); im.pack()
        if not hair and me.materials and (len(me.materials) > 1 or src.inputs["Roughness"].is_linked):
            for m_ in me.materials:                         # lo smalto trasparente sopra la vernice: superficie piu' liscia
                q = next(x for x in m_.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
                if q.inputs["Coat Weight"].default_value > 0 and q.inputs["Roughness"].is_linked:
                    k = m_.node_tree.nodes.new("ShaderNodeMath"); k.operation = "MULTIPLY"
                    m_.node_tree.links.new(q.inputs["Roughness"].links[0].from_socket, k.inputs[0])
                    k.inputs[1].default_value = 1 - .6 * q.inputs["Coat Weight"].default_value
                    m_.node_tree.links.new(k.outputs[0], q.inputs["Roughness"])
            n.plug(b.inputs["Roughness"], 0.5)              # piu' materiali insieme: ruvidita' e metallo diventano una texture
            half = max(tex // 2, 256)
            maps = []
            for k in ("Roughness", "Metallic"):
                im = bpy.data.images.new(k, half, half); im.colorspace_settings.name = "Non-Color"
                _bake(body, low, im, "EMIT", dist, k)
                px = np.empty(half * half * 4, np.float32); im.pixels.foreach_get(px)
                maps.append(px.reshape(-1, 4)[:, 0]); bpy.data.images.remove(im)
            orm = bpy.data.images.new(f"{name}_ruvido_metallo{bi or ''}", half, half); orm.colorspace_settings.name = "Non-Color"
            orm.pixels.foreach_set(np.stack([np.ones(half * half), *maps, np.ones(half * half)], 1).astype(np.float32).ravel())
            orm.filepath_raw = str(out / f"{orm.name}.jpg"); orm.file_format = "JPEG"
            orm.save(); orm.pack()
            sep = n("ShaderNodeSeparateColor", i0=n("ShaderNodeTexImage", _={"image": orm}).outputs[0])
            n.plug(b.inputs["Roughness"], sep.outputs[1]); n.plug(b.inputs["Metallic"], sep.outputs[2])
        lit = [q for m_ in me.materials for q in m_.node_tree.nodes if q.type == "BSDF_PRINCIPLED" and q.inputs["Emission Strength"].default_value > 0] if me.materials else []
        if lit:                                             # parti luminose: colore cotto a parte, forza nel materiale
            em = bpy.data.images.new(f"{name}_luce{bi or ''}", 512, 512)
            on = {q.id_data: q for q in lit}
            for m_ in me.materials:                         # chi non emette deve restare nero
                if m_.node_tree not in on:
                    next(q for q in m_.node_tree.nodes if q.type == "BSDF_PRINCIPLED").inputs["Emission Color"].default_value = (0, 0, 0, 1)
            _bake(body, low, em, "EMIT", dist, "Emission Color")
            em.filepath_raw = str(out / f"{em.name}.jpg"); em.file_format = "JPEG"; em.save(); em.pack()
            n.plug(b.inputs["Emission Color"], n("ShaderNodeTexImage", _={"image": em}).outputs[0])
            b.inputs["Emission Strength"].default_value = min(max(q.inputs["Emission Strength"].default_value for q in lit), 12)
        tc = n("ShaderNodeTexImage", _={"image": col}); tn = n("ShaderNodeTexImage", _={"image": nor})
        n.plug(b.inputs["Base Color"], tc.outputs[0])
        n.plug(b.inputs["Normal"], n("ShaderNodeNormalMap", Color=tn.outputs[0]).outputs[0])
        levels = [low] + [lowpoly(low, t, f"Corpo{bi or ''}_LOD{i}") for i, t in enumerate(lods[1:], 1) if t < len(S.triangles(low.data))]
        for ob in levels:
            for at in list(ob.data.attributes):             # via i dati che servivano solo a Blender
                if at.name in ("Col", "davanti", "nudo", "rest_position", "sayd_n"):
                    ob.data.attributes.remove(at)
            limit_weights(ob)
            if hair and hair.parent == body:
                rep["pelo_mm"] = round(fur_attribute(ob, hair, body) * 1000, 2)
            if arm:
                ob.parent = arm
                ob.modifiers.new("Scheletro", "ARMATURE").object = arm
            rep["lod"].append({"nome": ob.name, "triangoli": len(S.triangles(ob.data))})
        keep += levels
    for o in role("occhio") + role("palpebra"):
        if o.name.startswith("Cornea"):
            m, n = S.material("Cornea")
            b = n("ShaderNodeBsdfPrincipled", Base_Color=(1, 1, 1, 1), Roughness=.02, Alpha=.10, IOR=1.376)
            n("ShaderNodeOutputMaterial", Surface=b)
            m.surface_render_method = "BLENDED"
            o.data.materials[0] = m
        keep.append(o)
    for o in role("vetro"):
        keep.append(o)
    for o in role("baffi"):
        p, r = strands(o)
        M = np.array(o.matrix_world)
        v, f = tubes(p @ M[:3, :3].T + M[:3, 3], np.maximum(r, 6e-5))
        w = S.mesh_object("Baffi_mesh", v, f)
        m, n = S.material("Baffi")
        n("ShaderNodeOutputMaterial", Surface=n("ShaderNodeBsdfPrincipled", Base_Color=(.86, .84, .8, 1), Roughness=.35))
        w.data.materials.append(m)
        if arm and o.parent_bone:
            g = w.vertex_groups.new(name=o.parent_bone)
            g.add(list(range(len(v))), 1, "REPLACE")
            w.parent = arm
            w.modifiers.new("Scheletro", "ARMATURE").object = arm
        keep.append(w)
    if arm:
        arm.data.pose_position = "POSE"
        arm["sayd_clip"] = json.dumps([{**{k: a[k] for k in ("seme", "tipo", "velocita_ms") if k in a}, "nome": a.name, "durata_s": round(float(a.frame_end - a.frame_start) / sc.render.fps, 3)}
                                       for a in bpy.data.actions if "tipo" in a])
        keep.append(arm)
    if groom and hair:
        _only(hair)
        with S.quiet():
            bpy.ops.wm.alembic_export(filepath=str(out / f"{name}_pelo.abc"), selected=True, start=1, end=1)
        rep["file"].append(f"{name}_pelo.abc")
    for o in objs:                                          # i pezzi pesanti (pelo vero, mesh piena) rallenterebbero ogni fotogramma
        if o not in keep:
            bpy.data.objects.remove(o)
    bpy.context.view_layer.update()
    _only(*keep)
    bpy.context.view_layer.objects.active = arm or keep[0]
    path = out / f"{name}.glb"
    with S.quiet():
        bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_attributes=True, export_extras=True,
                                  export_animation_mode="ACTIONS", export_force_sampling=True, export_optimize_animation_size=True,
                                  export_animations=bool(arm), export_image_format="JPEG", export_image_quality=90, export_yup=True,
                                  export_vertex_color="NONE", export_apply=False, export_skins=True)
        if fbx:
            bpy.ops.export_scene.fbx(filepath=str(out / f"{name}.fbx"), use_selection=True, add_leaf_bones=False, bake_anim_use_all_actions=True,
                                     bake_anim_use_nla_strips=False, mesh_smooth_type="FACE", path_mode="COPY", embed_textures=True, apply_unit_scale=True)
            rep["file"].append(f"{name}.fbx")
    rep["file"].insert(0, path.name)
    rep["dimensione_MB"] = round(path.stat().st_size / 1e6, 2)
    rep["clip"] = [a.name for a in bpy.data.actions if "tipo" in a]
    log(f"  esportato {path} ({rep['dimensione_MB']} MB)")
    return rep
