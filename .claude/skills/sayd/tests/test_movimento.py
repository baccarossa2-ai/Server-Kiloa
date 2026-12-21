"""Animazioni: piedi che non scivolano, cicli che si chiudono, ogni seme un movimento diverso."""
import unittest

import bpy
import numpy as np
from saydlib import animate as N, build as B, models as M, rig as R, scene as S


def pose(arm, frame, bones):
    bpy.context.scene.frame_set(frame)
    dg = bpy.context.evaluated_depsgraph_get()
    e = arm.evaluated_get(dg)
    return np.array([[*e.pose.bones[b].head, *e.pose.bones[b].tail] for b in bones])


class Movimento(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = M.MODELS["quadrupede"](seed=5)
        spec["pelo"]["ciocche"] = 3000
        spec["voxel"] = 9
        B.build(spec, ".", lambda *a: None)
        cls.arm = bpy.data.objects["Scheletro"]
        cls.bones = [b.name for b in cls.arm.pose.bones]

    def track(self, act):
        self.arm.animation_data.action = act
        a, b = (int(x) for x in act.frame_range)
        return np.stack([pose(self.arm, f, self.bones) for f in range(a, b + 1)])

    def test_piedi_fermi_a_terra(self):
        for seed, speed in ((1, .9), (2, 2.4), (3, 6.0)):
            _, info = N.gait(self.arm, seed, speed, 17)
            self.assertLess(info["scivolamento_piedi_mm"], .5, info)

    def test_ciclo_chiuso_e_senza_scatti(self):
        act, _ = N.gait(self.arm, 4, 1.0, 17)
        t = self.track(act)
        step = np.abs(np.diff(t, axis=0)).max((1, 2))
        self.assertLess(np.abs(t[0] - t[-1]).max(), 1.5 * np.median(step))
        self.assertLess(step.max(), 6 * np.median(step))

    def test_sempre_diverse(self):
        for make in (lambda s: N.gait(self.arm, s, 1.0, 17)[0], lambda s: N.idle(self.arm, s, 3, 17)):
            a, b, a2 = (self.track(make(s)) for s in (10, 11, 10))
            n = min(len(a), len(b))
            self.assertGreater(np.abs(a[:n] - b[:n]).max(), .003)
            self.assertLess(np.abs(a - a2).max(), 1e-5)     # stesso seme: stesso movimento, si puo' rifare

    def test_vento(self):
        hair = next(o for o in bpy.data.objects if o.type == "CURVES")
        md = next(m for m in hair.modifiers if m.type == "NODES" and m.node_group.name.startswith("SayD Vento"))
        out = []
        for speed, frame in ((0, 1), (4, 1), (12, 1), (12, 30)):
            R.set_wind(md, speed)
            hair.update_tag()
            bpy.context.scene.frame_set(frame)
            e = hair.evaluated_get(bpy.context.evaluated_depsgraph_get())
            out.append(S.get_attr(e.data, "position", 3))
        push = [np.linalg.norm(x - out[0], axis=1).mean() for x in out[1:]]
        self.assertGreater(push[0], 0)
        self.assertGreater(push[1], 1.5 * push[0])        # piu' vento, piu' piega
        self.assertGreater(np.abs(out[3] - out[2]).max(), 1e-5)      # le raffiche si muovono nel tempo
        R.set_wind(md, 0)

    def test_orientamento_facce(self):
        me = self.arm.children[0].data if self.arm.children and self.arm.children[0].type == "MESH" else bpy.data.objects["Quadrupede"].data
        v, f = S.coords(me).astype(float), S.triangles(me)
        self.assertGreater(np.einsum("ij,ij->i", v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum(), 0)


if __name__ == "__main__":
    unittest.main()
