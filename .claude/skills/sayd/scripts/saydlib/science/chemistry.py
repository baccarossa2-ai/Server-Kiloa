"""Chimica: 118 elementi, formule, reazioni, reticoli cristallini, materiali reali (dati in assets/chimica.json)."""
import json
import re
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

import numpy as np

from .physics import N_A


@lru_cache(1)
def data():
    """Tutti i dati chimici di assets/chimica.json."""
    return json.loads((Path(__file__).resolve().parents[3] / "assets" / "chimica.json").read_text(encoding="utf-8"))


def element(sym):
    """Dati di un elemento: massa atomica, raggi, colore."""
    try:
        return data()["elementi"][sym]
    except KeyError:
        raise ValueError(f"elemento sconosciuto: {sym}") from None


def parse(formula):
    """'Ca10(PO4)6(OH)2' o 'CuSO4.5H2O' -> {simbolo: quanti}"""
    total = {}
    for piece in re.split(r"[.·*]", formula.replace(" ", "")):
        m = re.match(r"^(\d+)(?=[A-Z(\[])", piece)
        mult = int(m.group(1)) if m else 1
        stack, i = [{}], m.end() if m else 0
        while i < len(piece):
            ch = piece[i]
            if ch in "([":
                stack.append({}); i += 1
            elif ch in ")]":
                n = re.match(r"\d*", piece[i + 1:]).group()
                if len(stack) < 2:
                    raise ValueError(f"parentesi sbagliate in {formula!r}")
                for k, v in stack.pop().items():
                    stack[-1][k] = stack[-1].get(k, 0) + v * int(n or 1)
                i += 1 + len(n)
            else:
                t = re.match(r"([A-Z][a-z]?)(\d*)", piece[i:])
                if not t:
                    raise ValueError(f"formula non valida: {formula!r}")
                element(t.group(1))
                stack[-1][t.group(1)] = stack[-1].get(t.group(1), 0) + int(t.group(2) or 1)
                i += t.end()
        if len(stack) != 1:
            raise ValueError(f"parentesi sbagliate in {formula!r}")
        for k, v in stack[0].items():
            total[k] = total.get(k, 0) + v * mult
    if not total:
        raise ValueError("formula vuota")
    return total


def molar_mass(formula):
    """g/mol"""
    return sum(element(s)["massa"] * n for s, n in parse(formula).items())


def balance(equation):
    """'Fe + O2 -> Fe2O3' -> '4 Fe + 3 O2 -> 2 Fe2O3' (algebra esatta con frazioni)."""
    left, right = re.split(r"->|=|→", equation)
    L, R = [[x.strip() for x in s.split("+")] for s in (left, right)]
    comp = [parse(x) for x in L + R]
    els = sorted({e for c in comp for e in c})
    M = [[Fraction(c.get(e, 0) * (1 if i < len(L) else -1)) for i, c in enumerate(comp)] for e in els]
    piv, r, n = [], 0, len(comp)
    for c in range(n):
        p = next((i for i in range(r, len(M)) if M[i][c] != 0), None)
        if p is None:
            continue
        M[r], M[p] = M[p], M[r]
        M[r] = [x / M[r][c] for x in M[r]]
        for i in range(len(M)):
            if i != r and M[i][c] != 0:
                M[i] = [a - M[i][c] * b for a, b in zip(M[i], M[r])]
        piv.append(c); r += 1
    free = [c for c in range(n) if c not in piv]
    if len(free) != 1:
        raise ValueError("reazione impossibile o non univoca")
    x = [Fraction(0)] * n
    x[free[0]] = Fraction(1)
    for i, c in enumerate(piv):
        x[c] = -M[i][free[0]]
    k = np.lcm.reduce([f.denominator for f in x])
    c = [int(f * int(k)) for f in x]
    g = int(np.gcd.reduce(c))
    c = [v // g for v in c]
    if min(c) <= 0:
        raise ValueError("reazione impossibile: coefficienti non positivi")
    side = lambda names, co: " + ".join((f"{q} " if q > 1 else "") + s for s, q in zip(names, co))
    return side(L, c[:len(L)]) + " -> " + side(R, c[len(L):])


# ---------------------------------------------------------------- materiali
# densita' kg/m3; 'comp' = formula oppure frazioni in massa per i materiali misti.
# colore: riflettanza lineare (metalli: F0 misurata) o hex; ior a 589 nm.
MATERIALS = {
    "ferro": dict(comp="Fe", rho=7874, f0=(.562, .565, .578), rough=.35),
    "acciaio": dict(comp={"Fe": .70, "Cr": .19, "Ni": .09, "Mn": .02}, rho=8000, cella="Fe-fcc", f0=(.60, .60, .60), rough=.22),
    "oro": dict(comp="Au", rho=19300, f0=(1.0, .766, .336), rough=.15),
    "argento": dict(comp="Ag", rho=10490, f0=(.972, .960, .915), rough=.12),
    "rame": dict(comp="Cu", rho=8960, f0=(.955, .638, .538), rough=.22),
    "alluminio": dict(comp="Al", rho=2700, f0=(.913, .922, .924), rough=.25),
    "titanio": dict(comp="Ti", rho=4506, f0=(.542, .497, .449), rough=.3),
    "piombo": dict(comp="Pb", rho=11340, f0=(.632, .626, .641), rough=.45),
    "silicio": dict(comp="Si", rho=2329, f0=(.345, .369, .426), rough=.1),
    "diamante": dict(comp="C", rho=3515, cella="C-diamond", colore="#ffffff", ior=2.417, trasparenza=1, rough=0),
    "sale": dict(comp="NaCl", rho=2165, cella="NaCl", colore="#f4f6f8", ior=1.544, trasparenza=.6, rough=.25),
    "quarzo": dict(comp="SiO2", rho=2648, cella="SiO2", colore="#fbfcff", ior=1.544, trasparenza=1, rough=.02),
    "vetro": dict(comp={"O": .468, "Si": .337, "Na": .096, "Ca": .071, "Mg": .024, "Al": .004}, rho=2500, colore="#f4fbf7", ior=1.52, trasparenza=1, rough=0),
    "ghiaccio": dict(comp="H2O", rho=917, colore="#eaf6ff", ior=1.31, trasparenza=.9, rough=.08),
    "acqua": dict(comp="H2O", rho=998, colore="#f2fbff", ior=1.333, trasparenza=1, rough=0),
    "sangue": dict(comp={"O": .745, "H": .102, "C": .11, "N": .033, "Fe": .0005, "Na": .0035, "Cl": .003, "K": .002, "S": .001}, rho=1060, colore="#5e0505", ior=1.35, rough=.06),
    "carne": dict(comp={"O": .710, "C": .143, "H": .102, "N": .034, "P": .002, "S": .003, "Na": .001, "Cl": .001, "K": .004}, rho=1050, colore="#a04038", ior=1.4, rough=.4, carne=.4),
    "pelle": dict(comp={"O": .645, "C": .204, "H": .100, "N": .042, "Na": .002, "P": .001, "S": .002, "Cl": .003, "K": .001}, rho=1090, colore="#c98f73", ior=1.4, rough=.45, carne=.35),
    "osso": dict(comp={"O": .435, "Ca": .225, "C": .155, "P": .103, "N": .042, "H": .034, "S": .003, "Mg": .002, "Na": .001}, rho=1920, colore="#e6dcc4", ior=1.55, rough=.5, carne=.1),
    "pelo": dict(comp={"C": .50, "O": .22, "N": .16, "H": .07, "S": .05}, rho=1320, colore="#6b4a2f", ior=1.55, rough=.35),
    "legno": dict(comp={"C": .50, "O": .43, "H": .06, "N": .01}, rho=650, colore="#7a5230", ior=1.5, rough=.6),
    "gomma": dict(comp="C5H8", rho=930, colore="#1b1b1c", ior=1.52, rough=.75),
    "plastica": dict(comp="C2H4", rho=950, colore="#d8d8d8", ior=1.51, rough=.35),
    "marmo": dict(comp="CaCO3", rho=2711, colore="#ebe8e2", ior=1.59, rough=.25, carne=.15),
    "granito": dict(comp={"O": .487, "Si": .331, "Al": .077, "K": .034, "Na": .028, "Fe": .024, "Ca": .014, "Mg": .005}, rho=2700, colore="#8d8782", ior=1.55, rough=.55),
    "cemento": dict(comp={"O": .533, "Si": .337, "Ca": .044, "Al": .034, "Na": .029, "Fe": .014, "H": .009}, rho=2300, colore="#8f8c87", ior=1.55, rough=.85),
}


def mass_fractions(comp):
    """Frazioni in massa di una formula o di una lega."""
    if isinstance(comp, str):
        p, m = parse(comp), molar_mass(comp)
        return {s: n * element(s)["massa"] / m for s, n in p.items()}
    t = sum(comp.values())
    return {k: v / t for k, v in comp.items()}


def atom_fractions(comp):
    """Frazioni atomiche di una formula o di una lega."""
    n = {s: w / element(s)["massa"] for s, w in mass_fractions(comp).items()}
    t = sum(n.values())
    return {k: v / t for k, v in n.items()}


def count_atoms(material, volume_m3):
    """Quanti atomi veri ci sono in un oggetto: densita' x volume / massa atomica media x Avogadro."""
    m = MATERIALS[material]
    kg = m["rho"] * volume_m3
    moles = sum(kg * 1000 * w / element(s)["massa"] for s, w in mass_fractions(m["comp"]).items())
    return {"massa_kg": kg, "atomi": moles * N_A,
            "per_elemento": {s: moles * N_A * f for s, f in atom_fractions(m["comp"]).items()}}


# ---------------------------------------------------------------- struttura atomica (angstrom)
_FCC = [(0, 0, 0), (.5, .5, 0), (.5, 0, .5), (0, .5, .5)]


def unit_cell(name):
    """(matrice della cella, [(simbolo, x, y, z frazionari)])"""
    if name == "NaCl":
        a = 5.6402
        return np.eye(3) * a, [("Na", *p) for p in _FCC] + [("Cl", (p[0] + .5) % 1, p[1], p[2]) for p in _FCC]
    if name == "SiO2":                                      # quarzo alfa, P3(2)21
        a, c, x, (ox, oy, oz) = 4.9134, 5.4052, .4697, (.4135, .2669, .1191)
        cell = np.array([[a, 0, 0], [-a / 2, a * np.sqrt(3) / 2, 0], [0, 0, c]])
        si = [("Si", x, 0, 2 / 3), ("Si", 0, x, 1 / 3), ("Si", -x, -x, 0)]
        ox_ = [("O", ox, oy, oz + 2 / 3), ("O", -oy, ox - oy, oz + 1 / 3), ("O", oy - ox, -ox, oz),
               ("O", oy, ox, -oz + 1 / 3), ("O", -ox, oy - ox, -oz + 2 / 3), ("O", ox - oy, -oy, -oz)]
        return cell, [(s, u % 1, v % 1, w % 1) for s, u, v, w in si + ox_]
    if name == "Fe-fcc":                                    # austenite degli acciai inox
        return np.eye(3) * 3.59, [("Fe", *p) for p in _FCC]
    sym = name.split("-")[0]
    if name == "C-diamond":
        lat = {"tipo": "diamond", "a": 3.567}
    else:
        lat = element(sym)["reticolo"]
    if not lat:
        raise ValueError(f"nessun reticolo per {name}")
    a, t = lat["a"], lat["tipo"]
    if t == "hcp":
        cell = np.array([[a, 0, 0], [-a / 2, a * np.sqrt(3) / 2, 0], [0, 0, lat["c"]]])
        return cell, [(sym, 1 / 3, 2 / 3, .25), (sym, 2 / 3, 1 / 3, .75)]
    base = {"sc": [(0, 0, 0)], "bcc": [(0, 0, 0), (.5, .5, .5)], "fcc": _FCC,
            "diamond": _FCC + [(x + .25, y + .25, z + .25) for x, y, z in _FCC]}[t]
    return np.eye(3) * a, [(sym, *p) for p in base]


def cell_density(name):
    """Densita' (kg/m3) calcolata dalla sola cella: se torna con quella misurata, la struttura e' giusta."""
    cell, at = unit_cell(name)
    return sum(element(s)["massa"] for s, *_ in at) / N_A * 1e-3 / (abs(np.linalg.det(cell)) * 1e-30)


def atoms_block(material, radius, seed=0):
    """Gli atomi veri di 'material' dentro una sfera di raggio 'radius' (angstrom): simboli e posizioni."""
    m = MATERIALS[material]
    rng = np.random.default_rng(seed)
    name = m.get("cella") or (m["comp"] if isinstance(m["comp"], str) and m["comp"] in data()["elementi"]
                              and element(m["comp"])["reticolo"] else None)
    if name:
        cell, at = unit_cell(name)
        n = int(np.ceil(radius / np.linalg.norm(cell, axis=1).min())) + 2
        ijk = np.stack(np.meshgrid(*[np.arange(-n, n + 1)] * 3, indexing="ij"), -1).reshape(-1, 3)
        fr = np.array([p[1:] for p in at])
        pos = ((ijk[:, None] + fr[None]).reshape(-1, 3)) @ cell
        sym = np.tile([p[0] for p in at], len(ijk))
        pos -= np.asarray(fr[0]) @ cell
        k = np.linalg.norm(pos, axis=1) <= radius
        sym, pos = sym[k], pos[k]
        if material == "acciaio":                           # lega: Cr, Ni e Mn sostituiscono Fe a caso
            f = atom_fractions(m["comp"])
            sym = rng.choice(list(f), len(sym), p=list(f.values()))
        return sym, pos
    return _amorphous(m, radius, rng)


def _amorphous(m, radius, rng):
    """Liquidi, vetri, tessuti: molecole d'acqua o atomi alla densita' giusta, senza sovrapporsi."""
    from scipy.spatial import cKDTree
    vol = 4 / 3 * np.pi * radius ** 3 * 1e-30
    if m["comp"] == "H2O":
        mol = data()["molecole"]["acqua"]
        base, syms = np.array(mol["pos"]) - np.array(mol["pos"][0]), mol["atomi"]
        n, dmin = int(round(m["rho"] * vol / (18.015e-3 / N_A))), 2.6
    else:
        base, syms = np.zeros((1, 3)), None
        n, dmin = int(round(m["rho"] * 1e3 * vol * N_A * sum(w / element(s)["massa"] for s, w in mass_fractions(m["comp"]).items()))), .95
    p = rng.normal(size=(n, 3))
    p = p / np.linalg.norm(p, axis=1, keepdims=True) * radius * rng.random((n, 1)) ** (1 / 3)
    for _ in range(60):                                     # repulsione finche' nessuno si sovrappone
        pr = cKDTree(p).query_pairs(dmin, output_type="ndarray")
        if len(pr) == 0:
            break
        d = p[pr[:, 0]] - p[pr[:, 1]]
        L = np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)
        push = d / L * (dmin - L) * .5
        np.add.at(p, pr[:, 0], push); np.add.at(p, pr[:, 1], -push)
        r = np.linalg.norm(p, axis=1, keepdims=True)
        p *= np.minimum(1, radius / np.maximum(r, 1e-9))
    if syms is None:
        f = atom_fractions(m["comp"])
        return rng.choice(list(f), n, p=list(f.values())), p
    from scipy.spatial.transform import Rotation
    R = Rotation.random(n, random_state=int(rng.integers(2 ** 31))).as_matrix()
    pos = (np.einsum("nij,kj->nki", R, base) + p[:, None]).reshape(-1, 3)
    return np.tile(syms, n), pos


def arrhenius(a, ea_kj, temp):
    """Costante di velocita' k = A exp(-Ea / RT)."""
    return a * np.exp(-ea_kj * 1e3 / (8.314462618 * temp))
