"""Copy: una foto finta di cui conosciamo la verita' deve tornare con la stessa sagoma e lo stesso colore."""
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
from saydlib import analyze as A, build as B


def photo(path):
    """Una mela verde illuminata da sinistra, su fondo chiaro."""
    h = w = 320
    y, x = np.mgrid[0:h, 0:w].astype(float)
    nx, ny = (x - 160) / 95, (y - 170) / 85
    r2 = nx ** 2 + ny ** 2
    nz = np.sqrt(np.clip(1 - r2, 0, 1))
    lam = np.clip(-.55 * nx - .5 * ny + .67 * nz, 0, 1) * .8 + .2
    rgb = np.where((r2 < 1)[..., None], np.array([.45, .62, .16]) * lam[..., None] ** (1 / 2.2), .93)
    cv2.imwrite(str(path), (rgb[..., ::-1] * 255).astype(np.uint8))


class Copia(unittest.TestCase):
    def test_mela(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            photo(t / "mela.png")
            rep = A.analyze(t / "mela.png", t, {})[3]
            self.assertLess(rep["pelo_0_1"], .5)
            self.assertAlmostEqual(rep["bbox"][0], 65, delta=4)
            spec = {"nome": "Mela", "image": "mela.png", "altezza_reale_m": .075, "parts": [
                {"nome": "polpa", "shape": "ellipsoid", "c": [160, 170, 0], "r": [95, 85, 95], "colore": "#8fae3a"}],
                "materiale": {"rugosita": .35}}
            sub = B.build(spec, t, lambda *a: None)
            last = B.refine(sub, t, 3)
            last = last[-1] if isinstance(last, list) else last
            self.assertGreater(last["sagoma_iou"], .96)
            self.assertLess(last["colore_deltaE"], 9)


if __name__ == "__main__":
    unittest.main()
