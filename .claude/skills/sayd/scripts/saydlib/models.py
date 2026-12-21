"""Corpi pronti all'uso (senza foto): proporzioni anatomiche da cui partire. Unita' della spec: 1 = 1 mm circa."""
import numpy as np


def mirror(items):
    """Duplica le parti/ossa che iniziano per 'S_' (sinistra e destra)."""
    out = []
    for q in items:
        if not q.get("nome", "").startswith("S_"):
            out.append(q)
            continue
        for s, tag in ((-1, "l"), (1, "r")):
            f = lambda p: [p[0] * s, *p[1:]]
            c = dict(q, nome=q["nome"].replace("S_", "").replace("?", tag))
            for k in ("c", "da", "a"):
                if k in c:
                    c[k] = f(c[k])
            if "pts" in c:
                c["pts"] = [f(p) for p in c["pts"]]
            if "rot" in c:
                c["rot"] = [c["rot"][0], c["rot"][1] * s, c["rot"][2] * s]
            if c.get("padre"):
                c["padre"] = c["padre"].replace("?", tag)
            if c.get("parti"):
                c["parti"] = [x.replace("?", tag) for x in c["parti"]]
            out.append(c)
    return out


def quadruped(height=.6, color="#a07a4e", belly="#d8c3a0", pattern=None, fur_mm=18, snout=1.0, legs=1.0, tail=1.0, seed=1):
    """Cane/lupo/felino in piedi, rivolto verso chi guarda (+w). height = altezza al garrese in metri."""
    L, sn = legs, snout
    y = lambda v: -v * (.55 + .45 * L) if v < 300 else -(v + 300 * (.45 * (L - 1)))
    fur = lambda mm, verso, **k: dict(lunghezza_mm=mm, verso=verso, **k)
    parts = [
        dict(nome="dorso", shape="chain", pts=[[0, y(478), -250, 80], [0, y(468), -60, 84], [0, y(462), 130, 96]], blend=40, colore=color, pelo=fur(fur_mm, [0, .25, -1])),
        dict(nome="torace", shape="ellipsoid", c=[0, y(420), 125], r=[84, 122, 150], blend=45, colore=color, pelo=fur(fur_mm, [0, .5, -.8])),
        dict(nome="pancia", shape="ellipsoid", c=[0, y(425), -70], r=[70, 78, 170], blend=40, colore=belly, pelo=fur(fur_mm * .8, [0, .3, -1])),
        dict(nome="collo_p", shape="chain", pts=[[0, y(470), 190, 82], [0, y(560), 265, 66], [0, y(625), 315, 58]], blend=40, colore=color, pelo=fur(fur_mm * 1.3, [0, 1, -.6])),
        dict(nome="S_spalla_?", shape="ellipsoid", c=[62, y(405), 160], r=[40, 105, 62], rot=[12, 0, 0], blend=35, colore=color, pelo=fur(fur_mm * .8, [0, 1, -.3])),
        dict(nome="S_a?1", shape="chain", pts=[[72, y(400), 170, 50], [76, y(265), 140, 33]], blend=26, colore=color, pelo=fur(fur_mm * .6, [0, 1, -.2])),
        dict(nome="S_a?2", shape="chain", pts=[[76, y(265), 140, 31], [74, y(150), 158, 21], [73, y(72), 166, 18], [73, y(34), 174, 19]], blend=12, colore=color, pelo=fur(6, [0, 1, 0], alzata_gradi=15)),
        dict(nome="S_a?3", shape="ellipsoid", c=[73, y(24), 186], r=[25, 24, 40], blend=16, colore=belly, pelo=fur(4, [0, .3, 1], alzata_gradi=12)),
        dict(nome="S_natica_?", shape="ellipsoid", c=[55, y(400), -238], r=[48, 112, 92], rot=[-14, 0, 0], blend=38, colore=color, pelo=fur(fur_mm, [0, 1, -.3])),
        dict(nome="S_p?1", shape="chain", pts=[[64, y(400), -235, 68], [74, y(275), -185, 42]], blend=26, colore=color, pelo=fur(fur_mm * .8, [0, 1, -.2])),
        dict(nome="S_p?2", shape="chain", pts=[[74, y(275), -185, 38], [74, y(200), -248, 24], [73, y(138), -300, 19]], blend=14, colore=color, pelo=fur(8, [0, 1, -.4], alzata_gradi=15)),
        dict(nome="S_p?3", shape="chain", pts=[[73, y(138), -300, 19], [72, y(66), -282, 16], [72, y(26), -262, 22], [72, y(22), -238, 19]], blend=10, colore=belly, pelo=fur(4, [0, 1, .3], alzata_gradi=12)),
        dict(nome="coda_p", shape="chain", pts=[[0, y(505), -320, 28], [0, y(480), -320 - 90 * tail, 25], [0, y(430), -320 - 180 * tail, 22], [0, y(395), -320 - 260 * tail, 10]], blend=22, colore=color, pelo=fur(fur_mm * 1.8, [0, .2, -1])),
        dict(nome="cranio", shape="ellipsoid", c=[0, y(662), 335], r=[66, 60, 78], blend=26, colore=color, pelo=dict(lunghezza_mm=6, da=[0, y(640), 520], alzata_gradi=14)),
        dict(nome="S_guancia_?", shape="ellipsoid", c=[36, y(640), 360], r=[34, 36, 44], blend=22, colore=color, pelo=dict(lunghezza_mm=9, da=[0, y(640), 500], alzata_gradi=16)),
        dict(nome="muso", shape="chain", pts=[[0, y(645), 385, 40], [0, y(636), 385 + 55 * sn, 30], [0, y(632), 385 + 95 * sn, 25]], blend=22, colore=belly, pelo=dict(lunghezza_mm=3, verso=[0, .1, -1], alzata_gradi=10)),
        dict(nome="mandibola", shape="chain", pts=[[0, y(612), 370, 26], [0, y(610), 385 + 75 * sn, 15]], blend=8, colore=belly, pelo=dict(lunghezza_mm=4, verso=[0, .3, -1])),
        dict(nome="tartufo", shape="ellipsoid", c=[0, y(645), 385 + 118 * sn], r=[14, 11, 9], blend=4, colore="#15100e", pelo=dict(densita=0)),
        dict(nome="S_orecchio_?", shape="ellipsoid", c=[46, y(738), 312], r=[25, 50, 9], rot=[-10, 14, 16], blend=10, colore=color, pelo=dict(lunghezza_mm=4, verso=[0, -1, 0], alzata_gradi=12)),
        dict(op="sub", shape="ellipsoid", c=[-45, y(733), 325], r=[14, 34, 9], rot=[-10, -14, -16], blend=5),
        dict(op="sub", shape="ellipsoid", c=[45, y(733), 325], r=[14, 34, 9], rot=[-10, 14, 16], blend=5),
    ]
    bones = [
        dict(nome="bacino", da=[0, y(470), -200], a=[0, y(475), -60], parti=["dorso", "pancia", "natica_l", "natica_r"]),
        dict(nome="busto", da=[0, y(475), -60], a=[0, y(490), 170], padre="bacino", parti=["dorso", "torace", "pancia", "spalla_l", "spalla_r", "collo_p"]),
        dict(nome="collo", da=[0, y(500), 190], a=[0, y(625), 305], padre="busto", parti=["collo_p"]),
        dict(nome="testa", da=[0, y(640), 310], a=[0, y(640), 430], padre="collo", parti=["cranio", "guancia_l", "guancia_r", "muso", "mandibola", "tartufo"]),
        dict(nome="orecchio_1", da=[-34, y(695), 318], a=[-55, y(785), 305], padre="testa", parti=["orecchio_l"]),
        dict(nome="orecchio_2", da=[34, y(695), 318], a=[55, y(785), 305], padre="testa", parti=["orecchio_r"]),
        dict(nome="coda_1", da=[0, y(505), -315], a=[0, y(480), -320 - 90 * tail], padre="bacino", parti=["coda_p"]),
        dict(nome="coda_2", da=[0, y(480), -320 - 90 * tail], a=[0, y(430), -320 - 180 * tail], padre="coda_1", parti=["coda_p"]),
        dict(nome="coda_3", da=[0, y(430), -320 - 180 * tail], a=[0, y(395), -320 - 260 * tail], padre="coda_2", parti=["coda_p"]),
        dict(nome="S_a?_su", da=[72, y(400), 170], a=[76, y(265), 140], padre="busto", parti=["a?1", "spalla_?"]),
        dict(nome="S_a?_giu", da=[76, y(265), 140], a=[73, y(72), 166], padre="a?_su", parti=["a?2"]),
        dict(nome="S_a?_piede", da=[73, y(72), 166], a=[73, y(6), 196], padre="a?_giu", parti=["a?3"]),
        dict(nome="S_p?_su", da=[64, y(400), -235], a=[74, y(275), -185], padre="bacino", parti=["p?1", "natica_?"]),
        dict(nome="S_p?_giu", da=[74, y(275), -185], a=[73, y(138), -300], padre="p?_su", parti=["p?2"]),
        dict(nome="S_p?_piede", da=[73, y(138), -300], a=[72, y(6), -245], padre="p?_giu", parti=["p?3"]),
    ]
    parts, bones = mirror(parts), mirror(bones)
    top = -y(790)
    spec = dict(nome="Quadrupede", altezza_reale_m=height * (top + 0) / (-y(560)), suolo_v=0, seed=seed, parts=parts, ossa=bones,
                fronte=[0, 0, 1], massa_kg=round(65 * height ** 2.6, 1),
                pelo=dict(ciocche=220000, lunghezza_mm=fur_mm, alzata_gradi=20, ciuffi=.5, diametro_um=60),
                occhi=[dict(c=[s * 36, y(668), 395], r=14.5, apertura=[11.5, 9.5], angolo=s * -14, colore="#8a5a22", colore_interno="#b98439", pupilla=[.38, .38], iride=.82, guarda=[s * .35, 0]) for s in (-1, 1)],
                zone_nude=[dict(c=[0, y(645)], r=[13, 11])], materiale=dict(rugosita=.5))
    if pattern:
        spec["mantello"] = {"verso": [0, 0, 1], **pattern}          # la colonna di questo modello va in profondita'
    # le lunghezze del pelo sono in mm veri: si adattano alla taglia
    k = height / .6
    for q in parts:
        if "lunghezza_mm" in q.get("pelo", {}):
            q["pelo"]["lunghezza_mm"] *= k
    return spec


def human(height=1.78, skin="#c08a6a", hair="#2a1c12", shirt="#3f5f7a", trousers="#262d3a", shoes="#23201e", lips="#a8685a", seed=1):
    """Persona vestita in posa A: proporzioni medie (Drillis & Contini 1966). Base da personalizzare."""
    p = lambda *a: [a[0], -a[1], *a[2:]]
    sh, tr, sc = shirt, trousers, shoes
    parts = mirror([
        dict(nome="bacino_p", shape="ellipsoid", c=p(0, 965, -2), r=[156, 108, 108], blend=50, colore=tr),
        dict(nome="addome", shape="ellipsoid", c=p(0, 1105, 0), r=[140, 150, 100], blend=60, colore=sh),
        dict(nome="torace", shape="ellipsoid", c=p(0, 1295, -4), r=[168, 170, 118], blend=60, colore=sh),
        dict(nome="S_petto_?", shape="ellipsoid", c=p(80, 1345, 62), r=[88, 62, 46], blend=60, colore=sh),
        dict(nome="S_spalla_?", shape="ellipsoid", c=p(172, 1412, -4), r=[62, 62, 60], blend=50, colore=sh),
        dict(nome="S_trapezio_?", shape="chain", pts=[p(45, 1482, -18, 40), p(150, 1428, -14, 44)], blend=40, colore=sh),
        dict(nome="S_manica_?", shape="chain", pts=[p(190, 1405, -4, 58), p(222, 1290, -6, 56)], blend=26, colore=sh),
        dict(nome="collo_p", shape="chain", pts=[p(0, 1460, -10, 56), p(0, 1570, 6, 53)], blend=24),
        dict(nome="cranio", shape="ellipsoid", c=p(0, 1696, 2), r=[75, 86, 97], blend=24),
        dict(nome="faccia", shape="ellipsoid", c=p(0, 1636, 36), r=[60, 80, 60], blend=26),
        dict(nome="S_zigomo_?", shape="ellipsoid", c=p(40, 1642, 62), r=[15, 11, 10], blend=30),
        dict(nome="mento", shape="ellipsoid", c=p(0, 1570, 74), r=[24, 16, 18], blend=26),
        dict(nome="S_mandibola_?", shape="chain", pts=[p(56, 1612, 8, 16), p(18, 1572, 70, 14)], blend=24),
        dict(nome="S_arcata_?", shape="chain", pts=[p(8, 1682, 97, 8), p(34, 1687, 93, 8), p(56, 1677, 76, 7)], blend=12),
        dict(nome="naso", shape="chain", pts=[p(0, 1674, 98, 8), p(0, 1650, 108, 9), p(0, 1631, 116, 11)], blend=12),
        dict(nome="S_narice_?", shape="ellipsoid", c=p(11, 1627, 106), r=[8, 7, 10], blend=7),
        dict(nome="labbro_su", shape="chain", pts=[p(-23, 1599, 88, 2.5), p(-6, 1603, 97, 4), p(6, 1603, 97, 4), p(23, 1599, 88, 2.5)], blend=7, colore=lips),
        dict(nome="labbro_giu", shape="chain", pts=[p(-21, 1597, 88, 2.5), p(0, 1593, 96, 5), p(21, 1597, 88, 2.5)], blend=6, colore=lips),
        dict(nome="S_orecchio_?", shape="ellipsoid", c=p(77, 1650, -4), r=[8, 31, 17], rot=[0, 18, 0], blend=8),
        dict(nome="S_b?1", shape="chain", pts=[p(200, 1380, -4, 46), p(232, 1270, -6, 44), p(262, 1130, -4, 37)], blend=14),
        dict(nome="S_b?2", shape="chain", pts=[p(262, 1130, -4, 38), p(285, 1040, 6, 38), p(318, 885, 22, 25)], blend=12),
        dict(nome="S_mano_?", shape="box", c=p(330, 822, 32), half=[13, 46, 36], round=12, rot=[0, 0, -10], blend=14),
        dict(nome="S_pollice_?", shape="chain", pts=[p(322, 858, 58, 13), p(320, 815, 82, 10), p(320, 785, 90, 8)], blend=9),
        *[dict(nome=f"S_dito{i}_?", shape="chain", pts=[p(337, 782, z, 9.5), p(344, 748, z, 8.5), p(344, 748 - ln, z - 1, 7)], blend=5)
          for i, (z, ln) in enumerate(((58, 28), (41, 36), (24, 31), (8, 20)))],
        dict(nome="S_?1", shape="chain", pts=[p(90, 925, 0, 92), p(98, 720, 4, 76), p(100, 505, 4, 60)], blend=34, colore=tr),
        dict(nome="S_?2", shape="chain", pts=[p(100, 505, 4, 60), p(102, 395, -12, 60), p(100, 230, -10, 50), p(100, 90, -12, 48)], blend=14, colore=tr),
        dict(nome="S_?3", shape="chain", pts=[p(100, 46, -36, 39), p(104, 38, 50, 37), p(108, 30, 125, 30), p(108, 26, 160, 24)], blend=9, colore=sc),
        dict(nome="S_suola_?", shape="box", c=p(105, 11, 60), half=[37, 11, 124], round=10, blend=3, colore="#d8d4cc"),
        dict(op="sub", shape="chain", pts=[p(-22, 1598, 92, 1.3), p(0, 1598.5, 102, 1.6), p(22, 1598, 92, 1.3)], blend=2),
    ])
    for q in parts:
        q.setdefault("colore", skin)
        q["pelo"] = {"densita": 0}
        if q.get("nome") == "cranio":
            q["pelo"] = {"densita": 1, "lunghezza_mm": 22, "da": p(12, 1770, -50), "alzata_gradi": 24}
    bones = mirror([
        dict(nome="bacino", da=p(0, 950, 0), a=p(0, 1060, 0), parti=["bacino_p", "addome"]),
        dict(nome="busto", da=p(0, 1060, 0), a=p(0, 1440, -8), padre="bacino", parti=["addome", "torace", "petto_l", "petto_r", "trapezio_l", "trapezio_r", "spalla_l", "spalla_r", "collo_p"]),
        dict(nome="collo", da=p(0, 1465, -8), a=p(0, 1560, 8), padre="busto", parti=["collo_p"]),
        dict(nome="testa", da=p(0, 1560, 8), a=p(0, 1780, 8), padre="collo", parti=["cranio", "faccia", "mento", "naso", "orecchio_l", "orecchio_r", "zigomo_l", "zigomo_r", "mandibola_l", "mandibola_r", "arcata_l", "arcata_r", "narice_l", "narice_r", "labbro_su", "labbro_giu"]),
        dict(nome="S_b?_su", da=p(185, 1415, -4), a=p(262, 1130, -4), padre="busto", parti=["b?1", "manica_?", "spalla_?"]),
        dict(nome="S_b?_giu", da=p(262, 1130, -4), a=p(320, 875, 22), padre="b?_su", parti=["b?2"]),
        dict(nome="S_b?_mano", da=p(320, 875, 22), a=p(346, 710, 32), padre="b?_giu", parti=["mano_?", "pollice_?", "dito0_?", "dito1_?", "dito2_?", "dito3_?"]),
        dict(nome="S_?_su", da=p(92, 925, 0), a=p(100, 505, 10), padre="bacino", parti=["?1"]),
        dict(nome="S_?_giu", da=p(100, 505, 10), a=p(100, 85, -12), padre="?_su", parti=["?2"]),
        dict(nome="S_?_piede", da=p(100, 85, -12), a=p(106, 4, 120), padre="?_giu", parti=["?3", "suola_?"]),
    ])
    return dict(nome="Umano", altezza_reale_m=height, suolo_v=0, seed=seed, parts=parts, ossa=bones, fronte=[0, 0, 1],
                massa_kg=round(22 * height ** 2, 1), voxel=3.0, liscia=.5, sfuma_colori=1.6, fusione_ossa=20, morbidezza_ossa=22,
                materiale=dict(rugosita=.52, carne=.12, carne_mm=3, rilievo=.10, ior=1.4),
                pelo=dict(ciocche=60000, lunghezza_mm=22, alzata_gradi=24, ciuffi=.45, disordine=.3, diametro_um=80, colore=hair),
                zone_nude=[dict(c=p(0, 1628, 80), r=[74, 88], prof=62), dict(c=p(0, 1545, 0), r=[140, 105], prof=200)] +
                          [dict(c=p(s * 76, 1650, -4), r=[16, 36], prof=40) for s in (-1, 1)],
                zone_pelo=[dict(c=p(s * 33, 1690, 90), r=[23, 5], angolo=s * 7, prof=26, densita=.8, lunghezza_mm=8, alzata_gradi=14, verso=[s, .12, -.2]) for s in (-1, 1)],
                occhi=[dict(c=[s * 32, -1664], r=12.3, apertura=[14.5, 6.0], angolo=s * -4, sporge=-3.2, colore="#4d3a22", colore_interno="#7a5a34", sclera="#cfc6be", pupilla=[.26, .26], iride=.5) for s in (-1, 1)])


MODELS = {"quadrupede": quadruped, "umano": human}
