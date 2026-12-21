"""Biologia: ritmi vitali, andature, manto. Le leggi allometriche sono medie tra specie (errore tipico 20-30%)."""
import numpy as np

from .mathx import fbm, noise3
from .physics import G0, froude

GOLDEN_ANGLE = 180 * (3 - 5 ** .5)       # fillotassi: 137.508 gradi

# peli/cm2 e diametro in micron: ordini di grandezza da letteratura veterinaria e dermatologica
FUR = {"gatto": (12000, 45), "cane": (2300, 60), "lontra": (140000, 10), "uomo_capelli": (200, 70),
       "cavallo": (1000, 70), "coniglio": (11000, 20)}


def vitals(mass_kg):
    """Frequenze a riposo dei mammiferi (Stahl 1967) e metabolismo basale (Kleiber 1932)."""
    return {"battiti_min": 241 * mass_kg ** -.25, "respiri_min": 53.5 * mass_kg ** -.26,
            "metabolismo_W": 3.4 * mass_kg ** .75, "sangue_litri": .0656 * mass_kg ** 1.02}


def trot_gallop(mass_kg):
    """Velocita' (m/s) e passi al secondo al passaggio trotto-galoppo (Heglund, Taylor, McMahon 1974)."""
    return 1.53 * mass_kg ** .24, 269 * mass_kg ** -.14 / 60


def stride_length(speed, hip):
    """Alexander 1976: lunghezza del passo / altezza anca = 2.3 Fr^0.3, per animali molto diversi."""
    return 2.3 * hip * froude(speed, hip) ** .3


# fase di appoggio di ogni zampa (frazione del ciclo) e duty factor (quanto resta a terra)
GAITS = {
    "passo": dict(fasi={"pl": 0.0, "al": .25, "pr": .5, "ar": .75}, duty=.62),
    "trotto": dict(fasi={"pl": 0.0, "ar": 0.0, "pr": .5, "al": .5}, duty=.45),
    "galoppo": dict(fasi={"pl": 0.0, "pr": .1, "al": .5, "ar": .62}, duty=.28),
    "passo2": dict(fasi={"l": 0.0, "r": .5}, duty=.62),
    "corsa2": dict(fasi={"l": 0.0, "r": .5}, duty=.35),
}


def gait_for(speed, hip, legs=4):
    """Andatura naturale a quella velocita': il cambio avviene a Froude circa 0.5 e 2.5."""
    fr = froude(speed, hip)
    if legs == 2:
        return "passo2" if fr < .5 else "corsa2"
    return "passo" if fr < .5 else "trotto" if fr < 2.5 else "galoppo"


def walk_speed_limit(hip):
    """Oltre questa velocita' (Fr = 1) camminare e' fisicamente impossibile: bisogna correre."""
    return (G0 * hip) ** .5


def turing(size=160, feed=.037, kill=.060, steps=3000, seed=0):
    """Reazione-diffusione di Gray-Scott: macchie e strisce come le genera davvero la pelle (Turing 1952).
    Macchie: feed .030 kill .062 - labirinto/strisce: feed .037 kill .060. Ritorna una tessera 0..1 ripetibile."""
    r = np.random.default_rng(seed)
    u, v = np.ones((size, size), np.float32), np.zeros((size, size), np.float32)
    for _ in range(size // 6):
        x, y = r.integers(0, size, 2)
        v[np.ix_(np.arange(y, y + 6) % size, np.arange(x, x + 6) % size)] = .5
    lap = lambda a: (.2 * (np.roll(a, 1, 0) + np.roll(a, -1, 0) + np.roll(a, 1, 1) + np.roll(a, -1, 1))
                     + .05 * (np.roll(np.roll(a, 1, 0), 1, 1) + np.roll(np.roll(a, 1, 0), -1, 1)
                              + np.roll(np.roll(a, -1, 0), 1, 1) + np.roll(np.roll(a, -1, 0), -1, 1)) - a)
    for _ in range(steps):
        uvv = u * v * v
        u += lap(u) - uvv + feed * (1 - u)
        v += .5 * lap(v) + uvv - (feed + kill) * v
    return (v - v.min()) / max(np.ptp(v), 1e-6)


def coat(p, base, pattern, seed=1):
    """Manto su punti 3D (metri). pattern: {tipo: tigrato|maculato|pezzato, scuro: '#..', scala_mm, forza, verso}. verso = asse lungo cui le strisce si alternano (la colonna)"""
    from ..scene import hex_linear
    s = float(pattern.get("scala_mm", 30)) * 1e-3
    q = p / s
    kind = pattern.get("tipo", "tigrato")
    if kind == "tigrato":
        ax = np.asarray(pattern.get("verso", [1, 0, 0]), float)
        warp = .55 * fbm(q * .3, 3, seed)                   # strisce ondulate e interrotte, mai righe dritte
        k = np.sin(2 * np.pi * (q @ (ax / np.linalg.norm(ax)) * .5 + warp)) + .75 * noise3(q * .55, seed + 9)
        m = 1 / (1 + np.exp(-(k - .35) * 6))
    elif kind == "maculato":
        k = noise3(q * .9, seed) + .3 * noise3(q * 2.1, seed + 3)
        m = 1 / (1 + np.exp(-(k - .22) * 22))
    elif kind == "pezzato":
        m = 1 / (1 + np.exp(-(fbm(q * .25, 4, seed) - .05) * 40))
    else:
        raise ValueError(f"mantello sconosciuto: {kind}")
    m = (m * pattern.get("forza", .85))[:, None]
    return base * (1 - m) + hex_linear(pattern.get("scuro", "#1d1510")) * m
