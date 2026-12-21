"""Esportazione: GLB leggibile, livelli di dettaglio decrescenti, facce verso l'esterno, pagina web autonoma."""
import json
import re
import struct
import tempfile
import unittest
from pathlib import Path

import bpy
import numpy as np
from saydlib import animate as N, build as B, export as X, models as M, scene as S, web as W


class Esporta(unittest.TestCase):
    def test_gioco_e_web(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            spec = M.MODELS["quadrupede"](seed=2)
            spec["pelo"]["ciocche"], spec["voxel"] = 12000, 8
            B.build(spec, t, lambda *a: None)
            arm = bpy.data.objects["Scheletro"]
            N.gait(arm, 1, 1.0, 17)
            N.idle(arm, 2, 2, 17)
            S.save(t / "m.blend")
            X.game(t / "m.blend", t / "cane", (12000, 4000, 1500), 256, log=lambda *a: None)
            glb = t / "cane" / "cane.glb"
            raw = glb.read_bytes()
            self.assertEqual(raw[:4], b"glTF")
            js = json.loads(raw[20:20 + struct.unpack("<I", raw[12:16])[0]])
            self.assertEqual(len(js["animations"]), 2)
            self.assertTrue(any("_PELO" in p["attributes"] for m in js["meshes"] for p in m["primitives"]))

            S.reset()
            with S.quiet():
                bpy.ops.import_scene.gltf(filepath=str(glb))
            lod = {o.name[-1]: o for o in bpy.context.scene.objects if o.type == "MESH" and "LOD" in o.name}
            n = []
            for k in sorted(lod):
                v, f = S.coords(lod[k].data).astype(float), S.triangles(lod[k].data)
                self.assertGreater(np.einsum("ij,ij->i", v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum(), 0)
                n.append(len(f))
            self.assertEqual(n, sorted(n, reverse=True))

            page = Path(W.viewer(glb, t / "uno.html", True))
            html = page.read_text(encoding="utf-8")
            self.assertIn("sayd-modello", html)
            self.assertFalse(re.findall(r'(?:src|href)="https?://', html))     # si apre senza rete
            self.assertTrue((Path(W.starter_game(glb, t / "gioco")).parent / "gioco.js").exists() or (t / "gioco" / "gioco.js").exists())


if __name__ == "__main__":
    unittest.main()
