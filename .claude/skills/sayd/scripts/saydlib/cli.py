"""SayD: tutti gli strumenti da riga di comando.  python3 scripts/sayd.py <comando> --help"""
import argparse
import importlib
import inspect
import json
import sys
from pathlib import Path


def rnd_seed(seed):
    """Senza --seme ogni esecuzione e' diversa. Il seme viene stampato, cosi' un risultato riuscito si puo' rifare."""
    import numpy as np
    return int(np.random.SeedSequence().entropy % 10 ** 8) if seed is None else int(seed)


def value(x):
    """Testo della riga di comando -> numero, lista o oggetto; se non lo e', resta testo."""
    for read in (json.loads, float):                        # float accetta anche .6
        try:
            return read(x)
        except ValueError:
            pass
    return x


def pairs(items):
    out = {}
    for it in items:
        if "=" not in it:
            raise SystemExit(f"Scrivi i parametri come nome=valore (ricevuto: {it})")
        k, v = it.split("=", 1)
        out[k] = value(v)
    return out


def show(x):
    import numpy as np

    def plain(o):
        if isinstance(o, np.ndarray):
            return o.tolist() if o.size <= 60 else f"matrice {o.shape}, min {o.min():.6g}, max {o.max():.6g}"
        if isinstance(o, np.generic):
            return o.item()
        if isinstance(o, dict):
            return {str(k): plain(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [plain(v) for v in o]
        return o
    print(json.dumps(plain(x), indent=1, ensure_ascii=False, default=str))


# ------------------------------------------------------------------ inquadrature
SIDES = {"fronte": 0, "tre_quarti": 35, "lato": 90, "dietro": 180, "lato2": 270}


def subject():
    import bpy
    obs = [o for o in bpy.context.scene.objects if o.type in ("MESH", "POINTCLOUD") and not o.name.startswith(("Pavimento", "Piano"))]
    if not obs:
        raise SystemExit("La scena e' vuota: non c'e' niente da inquadrare.")
    return obs


def view(name, lens=70, margin=1.06):
    """Camera a distanza da fotografo (prospettiva naturale) su un lato del soggetto."""
    import numpy as np
    from . import scene as S
    lo, hi = S.bounds(subject())
    c, a, tan = (lo + hi) / 2, np.radians(SIDES[name]), 18 / lens
    to = np.array([np.sin(a), -np.cos(a), .16]); to /= np.linalg.norm(to)
    rt = np.cross([0, 0, 1.0], to); rt /= np.linalg.norm(rt)
    p = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]) - c
    d = max(np.max(np.abs(p @ k) / tan + p @ to) for k in (rt, np.cross(to, rt))) * margin * 1.06     # tutti gli angoli dentro l'inquadratura
    cam = S.camera("Vista", lens)
    S.look_at(cam, c + d * to, c)
    return cam


def ground():
    import bpy
    from . import effects as E, scene as S
    if not any(o.name.startswith(("Pavimento", "Piano")) for o in bpy.context.scene.objects):
        lo, hi = S.bounds(subject())
        E.floor_plane(size=float(max(hi - lo)) * 14, color=(.55, .54, .52), rough=.6).location.z = lo[2]


def shoot(out, side, samples, name="vista_{}.png", transparent=False):
    from . import scene as S
    view(side)
    return S.render(Path(out) / name.format(side), (S_SIDE[0], S_SIDE[0]), samples, transparent)


S_SIDE = [720]


def video(path, samples, size):
    """Filmato MP4 (H.264) dell'intervallo della scena."""
    import bpy
    from . import scene as S
    sc = bpy.context.scene
    S.render(Path(path).with_suffix(".anteprima.png"), size, samples)
    im = sc.render.image_settings
    im.media_type = "VIDEO"
    im.file_format = "FFMPEG"
    sc.render.ffmpeg.format, sc.render.ffmpeg.codec = "MPEG4", "H264"
    sc.render.ffmpeg.constant_rate_factor = "HIGH"
    sc.render.filepath = str(path)
    with S.quiet():
        bpy.ops.render.render(animation=True)
    im.media_type = "IMAGE"
    Path(path).with_suffix(".anteprima.png").unlink(missing_ok=True)
    return str(path)


# ------------------------------------------------------------------ comandi
def cmd_copy(a):
    from . import analyze as A
    if a.azione == "analizza":
        seg = value(a.ritaglio) if a.ritaglio else {}
        rep = A.analyze(a.file, a.out, seg)[3]
        show(rep)
        print(f"\nGuarda {Path(a.out) / 'griglia.png'} (coordinate in pixel) e scrivi la spec: references/copy.md")
        return
    import cv2
    import numpy as np
    from . import build as B, scene as S
    spec = json.loads(Path(a.file).read_text(encoding="utf-8"))
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    sub = B.build(spec, Path(a.file).resolve().parent)
    rep = {"nome": spec.get("nome"), "altezza_m": spec.get("altezza_reale_m"), "pelo": getattr(sub, "hair_info", None)}
    if sub.has_photo:
        rep["calibrazione"] = B.refine(sub, out, a.giri)
        cam, (w, h) = B.photo_camera(sub)
        k = a.lato / max(w, h)
        png = S.render(out / "copia.png", (int(w * k), int(h * k)), a.campioni, True, "Standard")
        rep["finale"], im, ph, _ = B.compare(sub, png)
        side = np.concatenate([ph, im[..., :3] * im[..., 3:] + .5 * (1 - im[..., 3:])], 1)
        cv2.imwrite(str(out / "confronto.png"), (np.clip(side, 0, 1)[..., ::-1] * 255).astype(np.uint8))
        print(f"  finale: sagoma {rep['finale']['sagoma_iou'] * 100:.1f}%  colore dE {rep['finale']['colore_deltaE']}")
    S.save(out / "modello.blend")
    (out / "rapporto.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")      # prima delle viste: sono la parte lenta
    S_SIDE[0] = a.lato
    for side in a.viste.split(",") if a.viste else []:
        shoot(out, side, a.campioni, transparent=True)
    print("Fatto:", out / "modello.blend")


def clips(arm, kinds, variants, seed, seconds, speed, energy=1.0):
    from . import animate as N
    mass, res = float(arm.get("sayd_massa_kg", 10)), []
    for kind in kinds:
        for _ in range(variants):
            s = seed + len(res)
            if kind == "fermo":
                act = N.idle(arm, s, seconds, mass, energy)
                res.append({"clip": act.name, "seme": s})
            else:
                res.append({**walk(arm, s, kind, speed, mass), "seme": s})
    return res


def walk(arm, seed, kind, speed, mass):
    """Un ciclo dell'andatura chiesta ('cammina' = quella naturale per il corpo)."""
    import numpy as np
    from . import animate as N
    from .science import biology as B
    r = N.Rig(arm)
    legs = N.legs_of(r)
    if not legs:
        raise SystemExit("Questo modello non ha gambe con i nomi giusti: vedi references/copy.md. Puoi usare --tipo fermo o vento.")
    hip = float(np.mean([r.head[f"{k}_su"][2] for k in legs]) - min(r.tail[f"{k}_piede" if r.has(f"{k}_piede") else f"{k}_giu"][2] for k in legs))
    if len(legs) == 2 and kind in ("passo", "corsa"):
        kind += "2"
    if speed is None and kind != "cammina":                 # velocita' tipica dell'andatura chiesta, mai la stessa
        v = np.geomspace(.1, 14, 400)
        ok = np.array([B.gait_for(x, hip, len(legs)) == kind for x in v])
        if not ok.any():
            raise SystemExit(f"Andatura '{kind}' impossibile per {len(legs)} gambe. Provane un'altra: " + ", ".join(sorted({B.gait_for(x, hip, len(legs)).rstrip("2") for x in v})))
        lo, hi = v[ok].min(), min(v[ok].max(), v[ok].min() * 2.4)
        u = np.random.default_rng(seed).uniform(.3, .7)
        speed = float(lo ** (1 - u) * hi ** u)
    return N.gait(arm, seed, speed, mass)[1]


def cmd_modello(a):
    from . import build as B, models as M, scene as S
    import bpy
    seed = rnd_seed(a.seme)
    par = {"seed": seed % 10 ** 6, **pairs(a.parametri)}
    fn = M.MODELS[a.nome]
    bad = set(par) - set(inspect.signature(fn).parameters)
    if bad:
        raise SystemExit(f"Parametri sconosciuti: {', '.join(sorted(bad))}. Validi: {', '.join(inspect.signature(fn).parameters)}")
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    spec = fn(**par)
    (out / "spec.json").write_text(json.dumps(spec, indent=1, ensure_ascii=False), encoding="utf-8")
    B.build(spec, out)
    if a.clip:
        done = clips(bpy.data.objects["Scheletro"], a.clip.split(","), a.varianti, seed, 8, None)
        show(done)
    ground()
    S.save(out / "modello.blend")
    S_SIDE[0] = a.lato
    bpy.data.objects["Scheletro"].data.pose_position = "REST"
    for side in a.viste.split(",") if a.viste else []:
        shoot(out, side, a.campioni)
    print(f"Fatto: {out / 'modello.blend'}  (seme {seed})")


def cmd_add(a):
    from . import matter as M
    from .science import chemistry as C
    if a.elenco:
        return print("\n".join(f"  {k:12} {m['rho']:>7} kg/m3   {m['comp'] if isinstance(m['comp'], str) else ', '.join(f'{e} {w:.0%}' for e, w in m['comp'].items())}" for k, m in C.MATERIALS.items()))
    seed = rnd_seed(a.seme)
    rep = M.add(a.out, a.materiale, a.sorgente, a.forma, a.dimensione, a.particelle, seed, not a.colore_materiale, (a.lato, a.lato), a.campioni,
                not a.senza_zoom, a.assembla)
    print(f"Fatto: {rep['particelle']} particelle, 1 particella = {rep['atomi_per_particella']:.3g} atomi veri  (seme {seed})")


def cmd_anima(a):
    import bpy
    from . import animate as N, rig as R, scene as S
    S.open_blend(a.file)
    seed, sc = rnd_seed(a.seme), bpy.context.scene
    out = Path(a.out or a.file)
    kinds = a.tipo.split(",")
    arm = next((o for o in sc.objects if o.type == "ARMATURE"), None)
    moves = [k for k in kinds if k not in ("vento", "giro")]
    if moves:
        if arm is None:
            raise SystemExit("Il modello non ha uno scheletro: aggiungi 'ossa' alla spec (references/copy.md).")
        arm.data.pose_position = "POSE"
        res = clips(arm, moves, a.varianti, seed, a.secondi, a.velocita, a.energia)
        show(res)
        act = arm.animation_data.action
        sc.frame_start, sc.frame_end = 1, max(int(act.frame_end) - 1, 1)
    if "vento" in kinds or a.vento is not None:
        hair = [m for o in sc.objects for m in o.modifiers if m.type == "NODES" and m.node_group and m.node_group.name.startswith("SayD Vento")]
        if not hair:
            raise SystemExit("Il modello non ha pelo da muovere.")
        for m in hair:
            R.set_wind(m, 4.0 if a.vento is None else a.vento)
        if not moves:
            sc.frame_start, sc.frame_end = 1 + seed % 4000, seed % 4000 + int(a.secondi * sc.render.fps)      # raffiche sempre diverse
    if "giro" in kinds:
        cam, n = N.turntable(a.secondi)
        sc.camera = cam
        sc.frame_start, sc.frame_end = 1, n
    S.save(out)
    if a.video:
        if "giro" not in kinds:
            view(a.vista, margin=1.15)
        print("  filmato:", video(Path(a.video).resolve(), a.campioni, (a.lato, a.lato)))
    print(f"Fatto: {out}  (seme {seed})")


def cmd_sangue(a):
    import bpy
    import numpy as np
    from . import effects as E, matter as M, scene as S
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    seed = rnd_seed(a.seme)
    if a.scena:
        S.open_blend(a.scena)
        if not any(o.name.startswith(("Pavimento", "Piano")) for o in bpy.context.scene.objects):
            E.floor_plane(size=60).location.z = a.pavimento
        body = S.bounds(subject())
    else:
        S.reset()
        E.floor_plane()
    ob, st, info = E.blood(tuple(value(a.origine)), tuple(value(a.direzione)), a.velocita, a.gocce, a.apertura, a.goccia_mm, seed, a.pavimento, pool_ml=a.pozza_ml, age_s=a.eta_s)
    show(info)
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, 90
    if not a.scena:
        c, o = np.array([*info["centro_macchie_m"], a.pavimento]), np.asarray(value(a.origine), float)
        r = max(info["raggio_macchie_m"], .25)
        M.studio(c, r * 1.6, c + np.array([0, -1.6, .8]))
        u, t = np.asarray(value(a.direzione), float), .3      # dove si trova il getto al fotogramma 10
        fly_c = o + u / np.linalg.norm(u) * a.velocita * .72 * t * .9 - [0, 0, 4.9 * t * t]
        fly_r = max(a.velocita * .1, .15)
        cams = [S.camera("Camera volo", 45), S.camera("Camera", 45)]
        S.look_at(cams[0], fly_c + np.array([0, -1, .1]) * fly_r * 2.7, fly_c)
        S.look_at(cams[1], c + np.array([0, -.8, .62]) * r * 3.4, c)
    S.save(out / "sangue.blend")
    for i, f in enumerate((10, 90)):
        sc.frame_set(f)
        if not a.scena:
            sc.camera = cams[i]
        elif sc.camera is None:                             # una scena senza camera: inquadra soggetto e schizzi
            c, r = np.array([*info["centro_macchie_m"], a.pavimento]), info["raggio_macchie_m"]
            lo, hi = np.minimum(body[0], c - [r, r, 0]), np.maximum(body[1], c + [r, r, 0])
            c, R = (lo + hi) / 2, np.linalg.norm(hi - lo) / 2
            S.look_at(S.camera("Camera", 45), c + np.array([-.62, -.68, .4]) * R * 2.9, c)
            sc.camera = bpy.data.objects["Camera"]
        S.render(out / f"sangue_{f:03d}.png", (a.lato, a.lato), a.campioni)
    if a.video:
        video(out / "sangue.mp4", a.campioni, (a.lato, a.lato))
    print(f"Fatto: {out / 'sangue.blend'}  (seme {seed})")


def cmd_cadi(a):
    import bpy
    from . import effects as E, matter as M, objects as O, scene as S
    import numpy as np
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    seed = rnd_seed(a.seme)
    load = []
    for it in a.oggetti:                                    # forma:materiale:dimensione oppure file.glb:materiale
        shape, mat, size = (it.split(":") + ["ferro", str(.12)][len(it.split(":")) - 1:])[:3]
        file = shape if Path(shape).suffix else None
        load.append((Path(shape).stem, mat, M.source_mesh(file, None if file else shape, float(size))[:2]))
    S.reset()                                               # aprire un file svuota la scena: prima si leggono tutti, poi si costruisce
    E.floor_plane()
    obs, rho = [], []
    for i, (name, mat, (v, f)) in enumerate(load):
        o = S.mesh_object(name, v, f)
        o.data.materials.append(O.pbr(mat, seed=i))
        obs.append(o); rho.append(O.props(mat)["rho"])
    show(E.fall(obs, seed, a.altezza, seconds=a.secondi, density=rho[0] if len(set(rho)) == 1 else rho, bounce=a.rimbalzo))
    sc = bpy.context.scene                                  # inquadra tutto il percorso, dal lancio a quando si fermano
    pts = []
    for fr in range(1, sc.frame_end + 1, 6):
        sc.frame_set(fr); pts += [np.array(c) for c in S.bounds(obs)]
    lo, hi = np.min(pts, 0), np.max(pts, 0)
    c, r = (lo + hi) / 2, np.linalg.norm(hi - lo) / 2
    M.studio(c, r, c + np.array([.6, -1.4, .5]))
    cam = S.camera("Camera", 45); S.look_at(cam, c + np.array([.38, -.87, .3]) * r * 2.6, c)
    S.save(out / "caduta.blend")
    for fr in (6, bpy.context.scene.frame_end):
        bpy.context.scene.frame_set(fr)
        S.render(out / f"caduta_{fr:03d}.png", (a.lato, a.lato), a.campioni)
    if a.video:
        video(out / "caduta.mp4", a.campioni, (a.lato, a.lato))
    print(f"Fatto: {out / 'caduta.blend'}  (seme {seed})")


SCIENCE = {"matematica": "mathx", "fisica": "physics", "chimica": "chemistry", "biologia": "biology"}


def cmd_scienza(a):
    if not a.funzione:
        for it, mod in SCIENCE.items():
            m = importlib.import_module(f".science.{mod}", __package__)
            print(f"\n{it}")
            for n, f in inspect.getmembers(m, inspect.isfunction):
                if f.__module__ == m.__name__ and not n.startswith("_"):
                    print(f"  {it}.{n}{inspect.signature(f)}\n      {(inspect.getdoc(f) or '').splitlines()[0] if inspect.getdoc(f) else ''}")
        return
    try:
        mod, name = a.funzione.split(".")
        fn = getattr(importlib.import_module(f".science.{SCIENCE.get(mod, mod)}", __package__), name)
    except (ValueError, AttributeError, ImportError):
        raise SystemExit(f"Funzione sconosciuta: {a.funzione}. Elenco completo: sayd.py scienza")
    pos = [value(x) for x in a.argomenti if "=" not in x or a.testo]
    show(fn(*pos, **({} if a.testo else pairs([x for x in a.argomenti if "=" in x]))))


def cmd_esporta(a):
    from . import export as X, web as W
    out = Path(a.out)
    src = Path(a.file)
    if src.suffix.lower() == ".blend":
        rep = X.game(src, out, tuple(int(x) for x in a.lod.split(",")), a.texture, a.fbx, a.pelo_alembic)
        show(rep)
        model = out / f"{out.name}.glb"
    else:
        model = src
        out.mkdir(parents=True, exist_ok=True)
    if a.web:
        print("  pagina web:", W.viewer(model, out / "web", False, a.titolo, a.vento, a.sangue))
    if a.unico:
        print("  pagina unica:", W.viewer(model, out / f"{model.stem}.html", True, a.titolo, a.vento, a.sangue))
    if a.gioco:
        print("  gioco:", W.starter_game(model, out / "gioco", a.titolo or "Gioco SayD"))


def cmd_render(a):
    import bpy
    from . import scene as S
    S.open_blend(a.file)
    if a.fotogramma is not None:
        bpy.context.scene.frame_set(a.fotogramma)
    if a.vista != "scena":
        view(a.vista)
    elif bpy.context.scene.camera is None:
        view("tre_quarti")
    out = Path(a.out).resolve(); out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix.lower() == ".mp4":
        video(out, a.campioni, (a.lato, a.lato))
    else:
        S.render(out, (a.lato, a.lato), a.campioni, a.trasparente)
    print("Fatto:", out)


def cmd_script(a):
    import runpy
    sys.argv = [a.file, *a.argomenti]
    runpy.run_path(a.file, run_name="__main__")


def cmd_test(a):
    import subprocess
    root = Path(__file__).resolve().parents[2] / "tests"
    files = [f for f in sorted(root.glob("test_*.py")) if not a.quali or f.stem[5:] in a.quali]
    if not files:
        raise SystemExit("Nessun test con quel nome. Disponibili: " + ", ".join(f.stem[5:] for f in root.glob("test_*.py")))
    procs = [(f, subprocess.Popen([sys.executable, "-W", "ignore", str(f)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)) for f in files]
    bad = 0
    for f, p in procs:
        txt = p.communicate()[0]
        bad += p.returncode != 0
        print(f"{'OK    ' if p.returncode == 0 else 'ERRORE'} {f.stem}\n" + "\n".join(txt.splitlines()[-4 if p.returncode == 0 else -40:]))
    raise SystemExit(1 if bad else 0)


# ------------------------------------------------------------------ argomenti
def parser():
    ap = argparse.ArgumentParser(prog="sayd.py", description="SayD: dal dire al 3D.")
    sp = ap.add_subparsers(dest="cmd", required=True, metavar="comando")

    def add(name, fn, help, out="obbligatorio", side=720, samples=64):
        p = sp.add_parser(name, help=help, description=help)
        p.set_defaults(fn=fn)
        if out:
            p.add_argument("-o", "--out", required=out == "obbligatorio", help="cartella (o file) di uscita")
        if side:
            p.add_argument("--lato", type=int, default=side, help="lato dell'immagine in pixel")
            p.add_argument("--campioni", type=int, default=samples, help="qualita' del render (raggi per pixel)")
        return p
    seed = lambda p: p.add_argument("--seme", type=int, help="ripete un risultato gia' visto; senza, e' sempre diverso")

    p = add("copy", cmd_copy, "Copy: guarda una foto e la ricostruisce in 3D", side=900, samples=96)
    p.add_argument("azione", choices=["analizza", "costruisci"])
    p.add_argument("file", help="foto (analizza) o spec.json (costruisci)")
    p.add_argument("--ritaglio", help='JSON per aiutare il ritaglio: {"box":[x0,y0,x1,y1],"fg":[[[x,y],...]],"bg":[...]}')
    p.add_argument("--giri", type=int, default=4, help="giri di confronto con la foto")
    p.add_argument("--viste", default="tre_quarti,lato,dietro", help="viste extra separate da virgola")

    p = add("modello", cmd_modello, "Modelli di partenza completi: corpo, pelo, occhi, scheletro, animazioni")
    p.add_argument("nome", choices=["quadrupede", "umano"])
    p.add_argument("parametri", nargs="*", help='nome=valore, es. height=0.7 color="#3b3a38"')
    p.add_argument("--clip", default="", help="es. fermo,passo,trotto,galoppo oppure fermo,passo,corsa")
    p.add_argument("--varianti", type=int, default=1)
    p.add_argument("--viste", default="tre_quarti")
    seed(p)

    p = add("add", cmd_add, "Add: oggetto fatto di particelle di materia, dall'atomo al visibile", out="facoltativo", samples=48)
    p.add_argument("--materiale", default="ferro")
    p.add_argument("--forma", default="sfera", help="sfera, cubo, goccia, lingotto, vaso")
    p.add_argument("--sorgente", help="un modello .blend .glb .obj .ply .stl da trasformare in materia")
    p.add_argument("--dimensione", type=float, default=.1, help="metri")
    p.add_argument("--particelle", type=int, default=600000)
    p.add_argument("--colore-materiale", action="store_true", help="ignora i colori della sorgente")
    p.add_argument("--senza-zoom", action="store_true", help="salta le immagini di atomo e cristallo")
    p.add_argument("--assembla", action="store_true", help="animazione: da un atomo all'oggetto")
    p.add_argument("--elenco", action="store_true", help="mostra i materiali")
    seed(p)

    p = add("anima", cmd_anima, "Animazioni sempre diverse", out="facoltativo", side=480, samples=16)
    p.add_argument("file")
    p.add_argument("--tipo", default="fermo", help="fermo, cammina, passo, trotto, galoppo, corsa, vento, giro (anche piu' d'uno: fermo,passo)")
    p.add_argument("--varianti", type=int, default=1, help="quante versioni diverse di ogni tipo")
    p.add_argument("--velocita", type=float, help="m/s")
    p.add_argument("--vento", type=float, help="m/s")
    p.add_argument("--secondi", type=float, default=6)
    p.add_argument("--energia", type=float, default=1.0, help="0.3 assonnato, 1 normale, 2 agitato")
    p.add_argument("--video", help="file .mp4 da creare")
    p.add_argument("--vista", default="lato", choices=list(SIDES))
    seed(p)

    p = add("sangue", cmd_sangue, "Sangue fisico: volo, impatto, macchie, pozza", samples=48)
    p.add_argument("--scena", help="file .blend in cui aggiungerlo")
    p.add_argument("--origine", default="[0,0,1.2]")
    p.add_argument("--direzione", default="[0.7,0,0.5]")
    p.add_argument("--velocita", type=float, default=3.5)
    p.add_argument("--gocce", type=int, default=900)
    p.add_argument("--goccia-mm", type=float, default=2.2)
    p.add_argument("--apertura", type=float, default=24)
    p.add_argument("--pavimento", type=float, default=0.0)
    p.add_argument("--pozza-ml", type=float, default=0.0)
    p.add_argument("--eta-s", type=float, default=0.0, help="secondi dall'evento: il sangue scurisce")
    p.add_argument("--video", action="store_true")
    seed(p)

    p = add("cadi", cmd_cadi, "Oggetti che cadono, rimbalzano e si fermano", samples=32)
    p.add_argument("oggetti", nargs="+", help="forma:materiale:metri, es. lingotto:oro:0.12 o tazza.glb:quarzo")
    p.add_argument("--altezza", type=float, default=.6)
    p.add_argument("--secondi", type=float, default=3)
    p.add_argument("--rimbalzo", type=float, default=.35)
    p.add_argument("--video", action="store_true")
    seed(p)

    p = add("scienza", cmd_scienza, "Matematica, fisica, chimica, biologia (senza argomenti: elenco)", out=None, side=None)
    p.add_argument("funzione", nargs="?")
    p.add_argument("argomenti", nargs="*", help="valori o nome=valore")
    p.add_argument("--testo", action="store_true", help="tratta gli argomenti come testo (serve per le equazioni chimiche con '=')")

    p = add("esporta", cmd_esporta, "GLB/FBX per giochi, pagina web, pagina unica, gioco di partenza", side=None)
    p.add_argument("file", help="modello.blend (oppure un .glb o materia_splat.ply gia' pronto)")
    p.add_argument("--lod", default="60000,22000,6000")
    p.add_argument("--texture", type=int, default=2048)
    p.add_argument("--fbx", action="store_true", help="anche FBX (Unreal, Unity)")
    p.add_argument("--pelo-alembic", action="store_true", help="anche il pelo vero come Alembic (Unreal Groom)")
    p.add_argument("--web", action="store_true", help="cartella web con il componente <sayd-modello>")
    p.add_argument("--unico", action="store_true", help="una sola pagina .html che si apre con un doppio clic")
    p.add_argument("--gioco", action="store_true", help="gioco di partenza in terza persona")
    p.add_argument("--titolo")
    p.add_argument("--vento", type=float, default=1.5)
    p.add_argument("--sangue", action="store_true", help="pulsante per lo schizzo nella pagina")

    p = add("render", cmd_render, "Fotografa o filma un .blend", side=1080, samples=128)
    p.add_argument("file")
    p.add_argument("--vista", default="scena", choices=["scena", *SIDES])
    p.add_argument("--fotogramma", type=int)
    p.add_argument("--trasparente", action="store_true")

    p = add("script", cmd_script, "Esegue un tuo script Python con Blender e la libreria SayD (oggetti rigidi, scene)", out=None, side=None)
    p.add_argument("file")
    p.add_argument("argomenti", nargs="*")

    p = add("test", cmd_test, "Controlla che la skill funzioni", out=None, side=None)
    p.add_argument("quali", nargs="*", help="solo alcuni, es. scienza movimento")
    return ap


def main():
    import warnings
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    a = parser().parse_args()
    if a.cmd == "add" and not a.elenco and not a.out:
        raise SystemExit("Manca -o CARTELLA")
    try:
        a.fn(a)
    except BrokenPipeError:                                 # l'uscita e' stata tagliata da un altro programma (es. head)
        sys.stderr.close()


if __name__ == "__main__":
    main()
