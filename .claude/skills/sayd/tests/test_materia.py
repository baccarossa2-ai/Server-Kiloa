"""Add: atomi contati giusti, forma senza deformazioni, cristalli con la densita' vera."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
from saydlib import matter as M
from saydlib.science import chemistry as C


class Materia(unittest.TestCase):
    def test_forma_e_particelle(self):
        rng = np.random.default_rng(0)
        for shape in ("sfera", "vaso", "goccia"):
            v, f, _ = M.source_mesh(None, shape, .1)
            self.assertGreater(float(np.einsum("ij,ij->i", v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum()), 0, shape)
            q = M.fill(v, f, None, 60000, rng)
            self.assertLess(M.fidelity(q, 0, v, f, rng) / .1, .02, shape)      # nessun buco piu' grande del 2%
        self.assertAlmostEqual(M.mesh_volume(*M.source_mesh(None, "sfera", .1)[:2]) / (np.pi / 6 * 1e-3), 1, delta=.01)

    def test_pipeline(self):
        with tempfile.TemporaryDirectory() as t:
            r = M.add(t, "oro", None, "sfera", .02, 30000, 1, True, (64, 64), 2, False, False)
            kg = 19300 * np.pi / 6 * .02 ** 3
            self.assertAlmostEqual(r["massa_kg"] / kg, 1, delta=.02)
            self.assertAlmostEqual(r["atomi_veri"] / (kg / .196967 * 6.02214076e23), 1, delta=.02)
            for n in ("4_oggetto.png", "materia.blend", "materia_splat.ply", "materia.json"):
                self.assertTrue((Path(t) / n).stat().st_size > 300, n)

    def test_densita_cristalli(self):
        for name, rho in (("Fe", 7874), ("Au", 19300), ("SiO2", 2648)):
            self.assertAlmostEqual(C.cell_density(name) / rho, 1, delta=.02, msg=name)


if __name__ == "__main__":
    unittest.main()
