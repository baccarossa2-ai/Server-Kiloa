"""Sangue e cadute: volume, angolo d'impatto, nessuna compenetrazione, ogni seme diverso."""
import unittest

import bpy

import numpy as np
from saydlib import effects as E, scene as S
from saydlib.science import physics as P

mute = lambda *a: None


class Effetti(unittest.TestCase):
    def test_traiettoria(self):
        """Goccia grande nel vuoto quasi perfetto (densita' altissima): deve cadere come in formula."""
        t, p, v = (np.asarray(x) for x in E.fly(np.array([[0, 0, 1.0]]), np.array([[2.0, 0, 0]]), np.array([.01]), 1e7)[:3])
        self.assertAlmostEqual(float(t[0]), np.sqrt(2 / P.G0), delta=2e-3)
        self.assertAlmostEqual(float(p[0, 0]), 2 * np.sqrt(2 / P.G0), delta=5e-3)

    def test_sangue(self):
        out = []
        for seed in (1, 2, 1):
            S.reset()
            out.append(E.blood(n=200, seed=seed, pool_ml=10, log=mute)[2])
        a, b, c = out
        self.assertEqual(a, c)
        self.assertNotEqual(a["volume_ml"], b["volume_ml"])
        self.assertGreater(a["macchie"], a["gocce"])
        self.assertTrue(.02 < a["pozza"]["raggio_finale_m"] < .12)

    def test_gocce_restano_rosse(self):
        """Le gocce gia' cadute spariscono dalla nuvola: quelle rimaste devono tenere il materiale."""
        S.reset()
        ob = E.blood(n=200, seed=3, log=mute)[0]
        for f in (2, 8, 14):
            bpy.context.scene.frame_set(f)
            e = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
            self.assertEqual([m.name for m in e.data.materials if m], ["SayD Sangue in volo"], f)

    def test_macchia_allungata(self):
        """Medicina legale: sen(angolo d'impatto) = larghezza / lunghezza."""
        r = P.blood_stain(.003, 4.0, 30)
        self.assertAlmostEqual(r["larghezza_m"] / r["lunghezza_m"], .5, delta=1e-6)

    def test_caduta(self):
        from saydlib import matter as M
        end = []
        for seed in (1, 2):
            S.reset()
            obs = [S.mesh_object(s, *M.source_mesh(None, s, .1)[:2]) for s in ("cubo", "lingotto")]
            r = E.fall(obs, seed, .3, seconds=2, log=mute)
            self.assertLess(r["compenetrazione_mm"], 2)
            end.append(np.array([o.location for o in obs]))
        self.assertGreater(np.abs(end[0] - end[1]).max(), .005)


if __name__ == "__main__":
    unittest.main()
