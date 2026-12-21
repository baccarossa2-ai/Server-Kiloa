"""Lampada da tavolo: marmo, ottone, metallo verniciato, vetro.
   python3 scripts/sayd.py script assets/esempi/lampada.py CARTELLA"""
import sys

from saydlib import objects as O, scene as S

S.reset()
marmo, ottone, vernice = O.pbr("marmo", scale=.5), O.pbr("ottone", wear=.5), O.pbr("vernice", color="#1f4d3f")
pezzi = [
    O.lathe("Base", [[.0, 0], [.074, 0], [.080, .004], [.080, .020], [.076, .026], [.0, .026]], marmo, smooth=False),
    O.lathe("Collare", [[0, .026], [.017, .026], [.018, .030], [.012, .038], [.0065, .046], [0, .046]], ottone),
    O.tube("Stelo", [[0, 0, .04], [0, 0, .20], [0, -.012, .30], [0, -.06, .362], [0, -.115, .352]], .0055, ottone),
    O.lathe("Snodo", [[0, -.012], [.010, -.009], [.012, 0], [.010, .009], [0, .012]], ottone, at=(0, -.115, .350)),
    O.lathe("Paralume", [[.018, .052], [.022, .050], [.046, .030], [.074, -.010], [.090, -.052], [.0885, -.052], [.0725, -.011], [.0445, .028], [.020, .046], [0, .047]],
            vernice, at=(0, -.118, .310), rot=(-14, 0, 0)),
    O.tube("Filo", [[0, .07, .010], [.01, .12, .005], [.05, .16, .0032], [.12, .17, .0032], [.19, .15, .0032]], .0028, O.pbr("gomma")),
    O.lathe("Filamento", [[0, -.016], [.007, -.012], [.009, 0], [.006, .012], [0, .016]], O.light_material(watts_m2=40), at=(0, -.122, .300)),
]
for o in pezzi[0:1]:                                          # la base in marmo ha il bordo appena smussato
    O._finish(o, None, .002)
O.lathe("Bulbo", [[0, -.030], [.016, -.026], [.024, -.010], [.020, .010], [.011, .024], [.011, .030]], O.pbr("vetro"), at=(0, -.122, .300))
O.join("Lampada", pezzi)
O.deliver(sys.argv[1] if len(sys.argv) > 1 else "lampada", ("tre_quarti", "lato"), 640, 48)
