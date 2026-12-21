"""Controlla formule e dati contro valori pubblicati. Esegui: python3 scripts/sayd.py test"""
import unittest

import numpy as np
from saydlib import sdf
from saydlib.science import biology as B, chemistry as C, mathx as M, physics as P


class Chimica(unittest.TestCase):
    def test_masse_molari(self):
        for f, m in {"H2O": 18.015, "C6H12O6": 180.156, "Ca10(PO4)6(OH)2": 1004.6, "CuSO4.5H2O": 249.68, "NaCl": 58.44}.items():
            self.assertAlmostEqual(C.molar_mass(f) / m, 1, delta=1e-3, msg=f)

    def test_formule_sbagliate(self):
        for f in ("Xx2", "H2O)", "(OH", "", "h2o"):
            with self.assertRaises(ValueError, msg=f):
                C.parse(f)

    def test_bilanciamento(self):
        self.assertEqual(C.balance("Fe + O2 -> Fe2O3"), "4 Fe + 3 O2 -> 2 Fe2O3")
        self.assertEqual(C.balance("C6H12O6 + O2 -> CO2 + H2O"), "C6H12O6 + 6 O2 -> 6 CO2 + 6 H2O")
        self.assertEqual(C.balance("KMnO4 + HCl -> KCl + MnCl2 + H2O + Cl2"), "2 KMnO4 + 16 HCl -> 2 KCl + 2 MnCl2 + 8 H2O + 5 Cl2")
        with self.assertRaises(ValueError):
            C.balance("Fe -> Au")

    def test_densita_dal_reticolo(self):
        """La densita' calcolata atomo per atomo deve coincidere con quella misurata."""
        for cell, rho in {"Fe": 7874, "Au": 19300, "Cu": 8960, "Al": 2700, "Ti": 4506, "Si": 2329, "C-diamond": 3515, "NaCl": 2165, "SiO2": 2648}.items():
            self.assertAlmostEqual(C.cell_density(cell) / rho, 1, delta=.02, msg=cell)

    def test_distanza_tra_atomi(self):
        from scipy.spatial import cKDTree
        for mat, d in {"ferro": 2.48, "oro": 2.88, "diamante": 1.545, "sale": 2.82, "quarzo": 1.61}.items():
            _, p = C.atoms_block(mat, 9)
            self.assertAlmostEqual(np.median(cKDTree(p).query(p, 2)[0][:, 1]), d, delta=.03, msg=mat)

    def test_tutti_i_materiali(self):
        for n, m in C.MATERIALS.items():
            s, p = C.atoms_block(n, 8)
            self.assertEqual(len(s), len(p))
            rho = sum(C.element(x)["massa"] for x in s) / P.N_A * 1e-3 / (4 / 3 * np.pi * 512e-30)
            self.assertAlmostEqual(rho / m["rho"], 1, delta=.15, msg=f"{n}: {rho:.0f} contro {m['rho']}")

    def test_avogadro(self):
        volume = 18.015e-6 / 998                            # 18.015 mg di acqua = 1 millimole = 3 mmol di atomi
        self.assertAlmostEqual(C.count_atoms("acqua", volume)["atomi"] / (3e-3 * P.N_A), 1, delta=1e-3)


class Fisica(unittest.TestCase):
    def test_lancio_nel_vuoto(self):
        r = P.projectile(20, 45, 1, .1, cd=0)
        self.assertAlmostEqual(r[-1, 1], 400 / P.G0, delta=.01)

    def test_aria_frena(self):
        self.assertLess(P.projectile(20, 45, .145, .074)[-1, 1], 400 / P.G0)

    def test_velocita_limite(self):
        self.assertAlmostEqual(P.terminal_velocity(4.19e-6, 2e-3), 6.5, delta=.5)      # goccia di pioggia 2 mm (Gunn-Kinzer 6.49)

    def test_pendolo(self):
        self.assertAlmostEqual(P.pendulum_period(1), 2.0061, delta=1e-3)
        self.assertAlmostEqual(P.pendulum_period(1, 90) / P.pendulum_period(1), 1.18034, delta=1e-4)

    def test_fresnel(self):
        self.assertAlmostEqual(P.fresnel(1, 1, 1.5), .04, delta=1e-6)
        self.assertEqual(P.fresnel(.1, 1.5, 1), 1.0)

    def test_corpo_nero(self):
        braci, sole = P.blackbody_rgb(1200), P.blackbody_rgb(6500)
        self.assertGreater(braci[0], 5 * braci[1])
        self.assertLess(np.ptp(sole), .12)

    def test_sangue(self):
        self.assertAlmostEqual(float(P.blood_viscosity(1000)), .0035, delta=.0005)
        self.assertGreater(P.blood_viscosity(.1), .04)
        s = P.blood_stain(.004, 5, 30)
        self.assertAlmostEqual(s["larghezza_m"] / s["lunghezza_m"], .5, delta=1e-6)
        self.assertTrue(.010 < P.blood_stain(.004, 5, 90)["larghezza_m"] < .022)      # 4 mm da ~1.3 m: 13-20 mm

    def test_pelo_nel_vento(self):
        b = P.hair_bend(np.array([.005, .02, .05]), 60e-6, 4)
        self.assertTrue((np.diff(b) > 0).all() and b.max() < .9)
        self.assertEqual(P.hair_bend(np.array([.02]), 60e-6, 0)[0], 0)

    def test_raffiche(self):
        w = P.wind_noise(np.linspace(0, 200, 5000), 1, 5)
        self.assertAlmostEqual(w.mean(), 1, delta=.05)
        self.assertGreater(np.abs(P.wind_noise(np.arange(5.), 1, 5) - P.wind_noise(np.arange(5.), 2, 5)).max(), .01)


class Biologia(unittest.TestCase):
    def test_uomo_e_topo(self):
        self.assertTrue(60 < 241 * 70 ** -.25 < 90)
        self.assertGreater(B.vitals(.03)["battiti_min"], 500)

    def test_andature(self):
        self.assertEqual([B.gait_for(v, .25) for v in (.6, 1.8, 6)], ["passo", "trotto", "galoppo"])
        self.assertAlmostEqual(B.walk_speed_limit(.9), 2.97, delta=.02)

    def test_turing(self):
        t = B.turing(64, steps=800)
        self.assertTrue(.05 < t.std() and t.shape == (64, 64))


class Matematica(unittest.TestCase):
    def test_quaternioni(self):
        q = M.quat_between([1, 0, 0], [0, 1, 0])
        np.testing.assert_allclose(M.quat_rotate(q, [1, 0, 0]), [0, 1, 0], atol=1e-12)
        np.testing.assert_allclose(M.quat_rotate(M.quat_between([1, 0, 0], [-1, 0, 0]), [1, 0, 0]), [-1, 0, 0], atol=1e-9)

    def test_ik(self):
        k, e = M.two_bone_ik([0, 0, 1], [.3, 0, .2], .5, .5, [1, 0, 0])
        self.assertAlmostEqual(np.linalg.norm(k - [0, 0, 1]), .5)
        self.assertAlmostEqual(np.linalg.norm(e - k), .5)
        np.testing.assert_allclose(e, [.3, 0, .2], atol=1e-9)

    def test_molla_esatta(self):
        for z in (.2, 1, 2):
            x, v = 1.0, 0.0
            for _ in range(100):
                x, v = M.spring(x, v, 0, 6, z, .01)
            y, w = M.spring(1.0, 0.0, 0, 6, z, 1.0)
            self.assertAlmostEqual(x, y, places=9); self.assertAlmostEqual(v, w, places=8)

    def test_curva_passa_per_i_punti(self):
        p = np.array([[0, 0], [1, 2], [3, 1], [4, 4.]])
        c = M.catmull_rom(p, 300)
        for q in p:
            self.assertLess(np.linalg.norm(c - q, axis=1).min(), .03)

    def test_sdf(self):
        o = np.zeros((1, 3), np.float32)
        self.assertAlmostEqual(float(sdf.ellipsoid(o + [3, 0, 0], [0, 0, 0], [2, 2, 2])[0]), 1, delta=1e-5)
        self.assertAlmostEqual(float(sdf.lathe(o + [3, 0, 0], [0, 0, 0], [[1, -1], [1, 1]])[0]), 2, delta=1e-5)
        self.assertAlmostEqual(float(sdf.lathe(o, [0, 0, 0], [[1, -1], [1, 1]])[0]), -1, delta=1e-5)
        self.assertAlmostEqual(float(sdf.rounded_box(o + [0, 0, 5], [0, 0, 0], [1, 1, 1], .2)[0]), 4, delta=1e-5)


if __name__ == "__main__":
    unittest.main()
