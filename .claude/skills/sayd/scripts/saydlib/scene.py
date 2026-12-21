"""Aiuti per Blender: scena, luci, materiali, camera, render, confronto."""
import contextlib
import os
import sys

import bpy                                                  # prima di addon_utils: e' lui a renderlo importabile
import addon_utils
import numpy as np
from mathutils import Matrix, Vector


@contextlib.contextmanager
def quiet():
    """Zittisce i messaggi di Blender (che arrivano dal C, non da Python)."""
    sys.stdout.flush()
    null, old = os.open(os.devnull, os.O_WRONLY), os.dup(1)
    os.dup2(null, 1)
    try:
        yield
    finally:
        os.dup2(old, 1)
        os.close(null)
        os.close(old)


def reset(fps=30):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon_utils.enable("cycles")
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.render.fps = fps
    s.unit_settings.system = "METRIC"
    s.view_settings.view_transform = "AgX"
    return s


def open_blend(path):
    with quiet():
        bpy.ops.wm.open_mainfile(filepath=str(path))
        addon_utils.enable("cycles")
    return bpy.context.scene


def save(path):
    with quiet():
        for im in bpy.data.images:
            if im.source in ("FILE", "GENERATED") and im.has_data and not im.packed_file:
                im.pack()
        bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)


def link(ob, parent=None):
    bpy.context.scene.collection.objects.link(ob)
    if parent:
        ob.parent = parent
    return ob


def mesh_object(name, v, f, smooth=True):
    me = bpy.data.meshes.new(name)
    v, f = np.asarray(v, np.float32), np.asarray(f, np.int32)
    me.vertices.add(len(v))
    me.vertices.foreach_set("co", v.ravel())
    me.loops.add(f.size)
    me.loops.foreach_set("vertex_index", f.ravel())
    me.polygons.add(len(f))
    me.polygons.foreach_set("loop_start", np.arange(0, f.size, f.shape[1], dtype=np.int32))
    me.update(calc_edges=True)
    me.validate()
    if smooth:
        me.shade_smooth()
    return link(bpy.data.objects.new(name, me))


def set_attr(data, name, values, kind="FLOAT", domain="POINT"):
    a = data.attributes.get(name) or data.attributes.new(name, kind, domain)
    field = {"FLOAT": "value", "INT": "value", "BOOLEAN": "value", "FLOAT_VECTOR": "vector",
             "FLOAT2": "vector", "FLOAT_COLOR": "color"}[kind]
    values = np.asarray(values)
    if kind == "FLOAT_COLOR" and values.shape[-1] == 3:
        values = np.c_[values, np.ones(len(values))]
    dt = np.int32 if kind == "INT" else bool if kind == "BOOLEAN" else np.float32
    a.data.foreach_set(field, values.astype(dt).ravel())
    return a


def get_attr(data, name, width=1):
    a = data.attributes[name]
    out = np.empty(len(a.data) * width, np.float32)
    a.data.foreach_get({1: "value", 2: "vector", 3: "vector", 4: "color"}[width], out)
    return out.reshape(-1, width) if width > 1 else out


def coords(me):
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def triangles(me):
    me.calc_loop_triangles()
    t = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", t)
    return t.reshape(-1, 3)


def curves_object(name, pts, radius, mat=None):
    """pts: (n_ciocche, n_punti, 3) in metri; radius: (n_ciocche, n_punti)."""
    n, k = pts.shape[:2]
    cu = bpy.data.hair_curves.new(name)
    cu.add_curves([k] * n)
    cu.position_data.foreach_set("vector", pts.astype(np.float32).ravel())
    set_attr(cu, "radius", radius.ravel())
    if mat:
        cu.materials.append(mat)
    return link(bpy.data.objects.new(name, cu))


def image_from_array(name, rgb, colorspace="sRGB"):
    """rgb in 0..1, riga 0 in alto."""
    h, w = rgb.shape[:2]
    im = bpy.data.images.get(name)
    if im is None or tuple(im.size) != (w, h):
        im = bpy.data.images.new(name, w, h, alpha=False)
    im.colorspace_settings.name = colorspace
    px = np.ones((h, w, 4), np.float32)
    px[..., :3] = rgb[::-1, :, :3]
    im.pixels.foreach_set(px.ravel())
    im.update()
    im.pack()
    return im


class Nodes:
    """Costruttore compatto di alberi di nodi."""

    def __init__(self, tree):
        self.t = tree

    def __call__(self, kind, **inputs):
        attrs = inputs.pop("_", {})
        n = self.t.nodes.new(kind)
        for k, v in attrs.items():
            setattr(n, k, v)
        for k, v in inputs.items():
            key = int(k[1:]) if k[0] == "i" and k[1:].isdigit() else k.replace("_", " ")
            self.plug(n.inputs[key], v)
        return n

    def plug(self, sock, v):
        if hasattr(v, "bl_rna") and hasattr(v, "is_output"):
            self.t.links.new(v, sock)
        elif isinstance(v, bpy.types.Node):
            self.t.links.new(next(o for o in v.outputs if o.enabled), sock)
        else:
            sock.default_value = v


def material(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    return m, Nodes(m.node_tree)


def hex_linear(h):
    c = np.array([int(h.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]) / 255
    return srgb_to_linear(c)


def srgb_to_linear(c):
    c = np.asarray(c, np.float32)
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    c = np.clip(np.asarray(c, np.float32), 0, 1)
    return np.where(c <= .0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - .055)


def look_at(ob, eye, target):
    d = Vector(target) - Vector(eye)
    ob.location = eye
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def camera(name="Camera", lens=85, ortho=None):
    c = bpy.data.cameras.new(name)
    ob = link(bpy.data.objects.new(name, c))
    c.lens = lens
    c.clip_start, c.clip_end = 1e-4, 1e4
    if ortho:
        c.type, c.ortho_scale = "ORTHO", ortho
    bpy.context.scene.camera = ob
    return ob


def world(sky="#8fb4dc", ground="#6b6258", strength=0.6):
    """Cielo sfumato: luce ambiente senza file HDRI esterni."""
    w = bpy.data.worlds.new("SayD Cielo")
    bpy.context.scene.world = w
    w.use_nodes = True
    w.node_tree.nodes.clear()
    n = Nodes(w.node_tree)
    z = n("ShaderNodeSeparateXYZ", Vector=n("ShaderNodeNewGeometry").outputs["Incoming"]).outputs["Z"]
    f = n("ShaderNodeMapRange", Value=z, _={"interpolation_type": "SMOOTHSTEP"})
    f.inputs["From Min"].default_value, f.inputs["From Max"].default_value = 0.25, -0.35
    mix = n("ShaderNodeMix", _={"data_type": "RGBA"})
    n.plug(mix.inputs[0], f.outputs[0])
    mix.inputs[6].default_value = (*hex_linear(ground), 1)
    mix.inputs[7].default_value = (*hex_linear(sky), 1)
    bg = n("ShaderNodeBackground", Color=mix.outputs[2], Strength=strength)
    n("ShaderNodeOutputWorld", Surface=bg)
    return w


def sun(direction, strength=4.0, angle_deg=3.0, color=(1, .95, .87), name="Sole"):
    """direction: vettore che va dal soggetto verso la luce."""
    l = bpy.data.lights.new(name, "SUN")
    l.energy, l.angle, l.color = strength, np.radians(angle_deg), color
    ob = link(bpy.data.objects.new(name, l))
    ob.rotation_euler = Vector(direction).to_track_quat("Z", "Y").to_euler()
    return ob


def area(loc, target, size, power, color=(1, 1, 1), name="Area"):
    l = bpy.data.lights.new(name, "AREA")
    l.size, l.energy, l.color = size, power, color
    ob = link(bpy.data.objects.new(name, l))
    look_at(ob, loc, target)
    return ob


def render(path, size, samples=64, transparent=False, view="AgX", bounces=8):
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    c = s.cycles
    c.samples, c.use_adaptive_sampling, c.adaptive_threshold = samples, True, 0.02
    c.use_denoising, c.denoiser = True, "OPENIMAGEDENOISE"
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces = bounces, min(4, bounces), min(4, bounces)
    c.transmission_bounces, c.transparent_max_bounces = bounces, 64
    c.caustics_reflective = c.caustics_refractive = False
    c.sample_clamp_indirect = 8
    s.render.resolution_x, s.render.resolution_y = int(size[0]), int(size[1])
    s.render.resolution_percentage = 100
    s.render.film_transparent = transparent
    s.view_settings.view_transform = view
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    s.render.filepath = str(path)
    with quiet():
        bpy.ops.render.render(write_still=True)
    return str(path)


def bounds(objects):
    pts = []
    for o in objects:
        if o.type == "MESH":
            pts.append(coords(o.data) @ np.array(o.matrix_world.to_3x3()).T + np.array(o.matrix_world.translation))
        elif o.type in ("POINTCLOUD", "CURVES"):
            pts.append(np.array([o.matrix_world @ Vector(c) for c in o.bound_box]))
    p = np.concatenate(pts)
    return p.min(0), p.max(0)


__all__ = [n for n in dir() if not n.startswith("_")]
