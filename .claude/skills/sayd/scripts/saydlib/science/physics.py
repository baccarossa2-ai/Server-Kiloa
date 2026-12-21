"""Fisica in unita' SI. Ogni formula dice da dove viene e dove smette di valere."""
import numpy as np

# CODATA 2018/2022 (h, e, k_B, N_A e c sono esatti per definizione dal 2019)
C = 299792458.0
G = 6.67430e-11
H = 6.62607015e-34
K_B = 1.380649e-23
N_A = 6.02214076e23
E_CHARGE = 1.602176634e-19
R_GAS = K_B * N_A
SIGMA_SB = 5.670374419e-8
G0 = 9.80665
RHO_AIR, MU_AIR = 1.225, 1.789e-5          # aria a 15 C, livello del mare (ISA)
RHO_WATER, MU_WATER = 998.2, 1.002e-3      # acqua a 20 C


# ---------------------------------------------------------------- aria e vento
def reynolds(v, size, rho=RHO_AIR, mu=MU_AIR):
    """Numero di Reynolds."""
    return rho * np.abs(v) * size / mu


def cd_sphere(re):
    """Resistenza di una sfera liscia: Schiller-Naumann fino a Re 1000, poi 0.44 (fino a ~2e5)."""
    re = np.maximum(re, 1e-12)
    return np.where(re < 1000, 24 / re * (1 + .15 * re ** .687), 0.44)


def cd_cylinder(re):
    """Resistenza di un cilindro di traverso (White, Viscous Fluid Flow): valida per 1 < Re < 2e5."""
    return 1 + 10 * np.maximum(re, 1e-9) ** (-2 / 3)


def hair_bend(length, diameter, wind, young=3.8e9):
    """Rapporto freccia/lunghezza (0..~0.9) di un pelo incastrato alla radice nel vento.
    Trave di Eulero-Bernoulli con carico uniforme q: freccia = q L^4 / (8 E I);
    la saturazione evita che le grandi flessioni allunghino il pelo."""
    length, wind = np.asarray(length, float), abs(float(wind))
    if wind == 0:
        return np.zeros_like(length)
    q = .5 * RHO_AIR * cd_cylinder(reynolds(wind, diameter)) * diameter * wind ** 2
    inertia = np.pi * diameter ** 4 / 64
    x = q * length ** 3 / (8 * young * inertia)
    return 0.9 * x / np.sqrt(x * x + 0.81)


BEAUFORT = [(0.3, "calma: il fumo sale dritto"), (1.6, "bava di vento: il fumo si piega"),
            (3.4, "brezza leggera: le foglie frusciano"), (5.5, "brezza tesa: foglie e rametti sempre mossi, bandiere distese"),
            (8.0, "vento moderato: polvere e carte volano"), (10.8, "vento teso: ondeggiano gli arbusti"),
            (13.9, "vento fresco: si muovono i rami grossi"), (17.2, "vento forte: si muovono alberi interi"),
            (20.8, "burrasca: si spezzano i rametti"), (24.5, "burrasca forte: danni ai tetti"),
            (28.5, "tempesta: alberi sradicati"), (32.7, "tempesta violenta"), (np.inf, "uragano")]


def beaufort(v):
    """Grado Beaufort e segni visibili per una velocita' del vento in m/s."""
    for i, (top, text) in enumerate(BEAUFORT):
        if v < top:
            return i, text


def wind_noise(t, seed, speed, n=12):
    """Raffiche: somma di sinusoidi con spettro -5/3 (Kolmogorov), media 1, intensita' ~18%."""
    r = np.random.default_rng(seed)
    f = np.geomspace(.05, 3, n) * max(speed, .5) / 3
    a = f ** (-5 / 6) * np.sqrt(np.gradient(f))
    a *= .18 * np.sqrt(2) / np.sqrt((a ** 2).sum())
    return 1 + (a * np.sin(2 * np.pi * f * np.asarray(t)[..., None] + r.uniform(0, 2 * np.pi, n))).sum(-1)


# ---------------------------------------------------------------- moto
def projectile(v0, angle_deg, mass, diameter, h0=0.0, cd=None, dt=1e-3, rho=RHO_AIR):
    """Lancio con resistenza dell'aria (RK4). Ritorna array [t, x, y, vx, vy] fino al suolo."""
    area = np.pi * diameter ** 2 / 4

    def acc(s):
        v = np.hypot(s[2], s[3])
        k = cd if cd is not None else float(cd_sphere(reynolds(v, diameter, rho)))
        f = -.5 * rho * k * area * v / mass
        return np.array([s[2], s[3], f * s[2], f * s[3] - G0])
    a = np.radians(angle_deg)
    s, t, out = np.array([0, h0, v0 * np.cos(a), v0 * np.sin(a)]), 0.0, []
    while True:
        out.append([t, *s])
        k1 = acc(s); k2 = acc(s + dt / 2 * k1); k3 = acc(s + dt / 2 * k2); k4 = acc(s + dt * k3)
        n = s + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
        if n[1] <= 0 and n[3] < 0:
            f = s[1] / max(s[1] - n[1], 1e-12)
            out.append([t + f * dt, *(s + f * (n - s))])
            return np.array(out)
        s, t = n, t + dt


def terminal_velocity(mass, diameter, rho=RHO_AIR, mu=MU_AIR):
    """Velocita' limite di caduta di una sfera nell'aria (m/s)."""
    v, area = 1.0, np.pi * diameter ** 2 / 4
    for _ in range(200):
        v = .5 * v + .5 * np.sqrt(2 * mass * G0 / (rho * area * float(cd_sphere(reynolds(v, diameter, rho, mu)))))
    return v


def pendulum_period(length, amplitude_deg=0.0, g=G0):
    """Periodo esatto anche per grandi oscillazioni (media aritmetico-geometrica)."""
    a, b = 1.0, np.cos(np.radians(amplitude_deg) / 2)
    for _ in range(30):
        a, b = (a + b) / 2, np.sqrt(a * b)
    return 2 * np.pi * np.sqrt(length / g) / a


def froude(v, leg, g=G0):
    """Numero di Froude: sopra 0.5 gli animali smettono di camminare."""
    return v * v / (g * leg)


# ---------------------------------------------------------------- luce e calore
def fresnel(cos_i, n1, n2):
    """Riflettanza non polarizzata (Fresnel esatto)."""
    s2 = (n1 / n2) ** 2 * (1 - cos_i ** 2)
    if s2 >= 1:
        return 1.0
    ct = np.sqrt(1 - s2)
    rs = (n1 * cos_i - n2 * ct) / (n1 * cos_i + n2 * ct)
    rp = (n1 * ct - n2 * cos_i) / (n1 * ct + n2 * cos_i)
    return float((rs * rs + rp * rp) / 2)


def planck(lam, temp):
    """Radianza spettrale di un corpo nero (legge di Planck)."""
    x = H * C / (lam * K_B * temp)
    return 2 * H * C ** 2 / lam ** 5 / np.expm1(np.minimum(x, 700))


def _cie(lam_nm):
    """CIE 1931 2 gradi, approssimazione analitica di Wyman, Sloan, Shirley (JCGT 2013)."""
    def g(l, a, m, s1, s2):
        return a * np.exp(-.5 * ((l - m) / np.where(l < m, s1, s2)) ** 2)
    l = lam_nm
    return np.stack([g(l, 1.056, 599.8, 37.9, 31.0) + g(l, .362, 442.0, 16.0, 26.7) + g(l, -.065, 501.1, 20.4, 26.2),
                     g(l, .821, 568.8, 46.9, 40.5) + g(l, .286, 530.9, 16.3, 31.1),
                     g(l, 1.217, 437.0, 11.8, 36.0) + g(l, .681, 459.0, 26.0, 13.8)], -1)


def blackbody_rgb(temp):
    """Colore (RGB lineare sRGB, massimo = 1) di un corpo a 'temp' kelvin: braci, lava, sole."""
    lam = np.arange(380, 781, 2.0)
    xyz = (planck(lam * 1e-9, temp)[:, None] * _cie(lam)).sum(0)
    m = np.array([[3.2406, -1.5372, -.4986], [-.9689, 1.8758, .0415], [.0557, -.2040, 1.0570]])
    rgb = np.maximum(m @ xyz, 0)
    return rgb / rgb.max()


# ---------------------------------------------------------------- liquidi e sangue
def blood_viscosity(shear_rate):
    """Sangue umano a 37 C, ematocrito ~45%: Carreau (Cho & Kensey 1991), in Pa s.
    Denso da fermo, fluido quando scorre: per questo cola lento ma schizza veloce."""
    return .00345 + (.056 - .00345) * (1 + (3.313 * np.asarray(shear_rate, float)) ** 2) ** ((.3568 - 1) / 2)


RHO_BLOOD, SIGMA_BLOOD = 1060.0, 0.058     # kg/m3, N/m


def blood_stain(diameter, speed, angle_deg):
    """Macchia di una goccia che colpisce un piano a 'angle_deg' (90 = perpendicolare).
    Diametro: Scheller & Bousfield 1995, D/D0 = 0.61 (Re^2 Oh)^0.166. Forma: larghezza/lunghezza = sin(angolo)
    (Balthazard). Punte: N = 0.76 We^0.5 sin^3(angolo) (Knock & Davison 2007)."""
    mu = float(blood_viscosity(speed / diameter))
    s = np.sin(np.radians(angle_deg))
    vn = speed * s
    re, we = RHO_BLOOD * vn * diameter / mu, RHO_BLOOD * vn ** 2 * diameter / SIGMA_BLOOD
    oh = np.sqrt(we) / max(re, 1e-9)
    width = diameter * max(.61 * (re ** 2 * oh) ** .166, 1.0)
    return {"larghezza_m": float(width), "lunghezza_m": float(width / max(s, .05)),
            "punte": int(round(.76 * np.sqrt(RHO_BLOOD * speed ** 2 * diameter / SIGMA_BLOOD) * s ** 3)),
            "reynolds": float(re), "weber": float(we)}


def buoyancy_fraction(rho_body, rho_fluid=RHO_WATER):
    """Frazione sommersa di un corpo che galleggia (Archimede)."""
    return min(rho_body / rho_fluid, 1.0)
