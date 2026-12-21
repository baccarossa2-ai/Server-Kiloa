"""Oggetti rigidi: solidi chiusi con le misure giuste, materiali che si creano tutti, export con tutti i pezzi."""
import tempfile
import unittest
from pathlib import Path

import bpy
import numpy as np
from saydlib import export as X, objects as O, scene as S
from saydlib.matter import mesh_volume
from saydlib.science import chemistry as C


def signed(ob):
    v, f = S.coords(ob.data).astype(float), S.triangles(ob.data)
    return np.einsum("ij,ij->i", v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum() / 6


class Oggetti(unittest.TestCase):
    def test_volumi(self):
        S.reset()
        r = .05
        cases = {
            "scatola": (O.box("scatola", [.1, .2, .3], None, .002), .006, .01),
            "cilindro": (O.lathe("cilindro", [[0, 0], [r, 0], [r, .2], [0, .2]], smooth=False), np.pi * r * r * .2, .01),
            "tubo": (O.tube("tubo", [[0, 0, 0], [0, 0, .5]], .02), np.pi * 4e-4 * .5, .03),
            "lastra": (O.extrude("lastra", [[0, 0], [.2, 0], [.2, .1], [0, .1]], .02, None, .001), 4e-4, .03),
            "palla": (O.blob("palla", [{"shape": "ellipsoid", "c": [0, 0, 0], "r": [r, r, r]}]), 4 / 3 * np.pi * r ** 3, .02)}
        for n, (ob, vol, tol) in cases.items():
            self.assertAlmostEqual(signed(ob) / vol, 1, delta=tol, msg=n)     # positivo = facce verso l'esterno

    def test_foro(self):
        S.reset()
        a = O.cut(O.box("a", [.1, .1, .1], None, 0), O.lathe("b", [[0, -.1], [.02, -.1], [.02, .1], [0, .1]], smooth=False))
        self.assertAlmostEqual(signed(a) / (1e-3 - np.pi * 4e-4 * .1), 1, delta=.01)

    def test_materiali(self):
        S.reset()
        for n in [*C.MATERIALS, *O.EXTRA]:
            m = O.pbr(n)
            self.assertTrue(any(x.type == "BSDF_PRINCIPLED" for x in m.node_tree.nodes), n)
        with self.assertRaises(SystemExit):
            O.pbr("kryptonite")

    def test_export_completo(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            S.reset()
            O.join("Due pezzi", [O.box("a", [.1, .1, .1], O.pbr("oro")), O.box("b", [.1, .1, .1], O.pbr("legno"), at=(.2, 0, 0))])
            O.box("Separato", [.05, .05, .05], O.pbr("gomma"), at=(-.2, 0, 0))
            O.lathe("Bicchiere", [[0, 0], [.03, 0], [.03, .1], [.028, .1], [.028, .003], [0, .003]], O.pbr("vetro"), smooth=False, at=(0, .2, 0))
            S.save(t / "m.blend")
            X.game(t / "m.blend", t / "g", (4000, 1000, 300), 256, log=lambda *a: None)
            S.reset()
            with S.quiet():
                bpy.ops.import_scene.gltf(filepath=str(t / "g" / "g.glb"))
            obs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
            self.assertTrue(any(o.name.startswith("Bicchiere") for o in obs))
            self.assertEqual(len([o for o in obs if o.name.endswith("_LOD0")]), 2)
            im = next(i for i in bpy.data.images if "ruvido_metallo" in i.name)
            px = np.array(im.pixels[:]).reshape(-1, 4)
            self.assertGreater(px[:, 2].max(), .9)            # l'oro e' metallo
            self.assertLess(px[:, 2].min(), .1)               # il legno no


if __name__ == "__main__":
    unittest.main()
