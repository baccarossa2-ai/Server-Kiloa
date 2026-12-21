"""Pacchetti per il web: cartella pronta, pagina unica autonoma, gioco di partenza."""
import base64
import json
import os
import shutil
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]
WEB = SKILL / "assets" / "web"
MODULES = {"three": "three.module.min.js", "three/core": "three.core.min.js", "three/addons/loaders/GLTFLoader.js": "addons/loaders/GLTFLoader.js",
           "three/addons/utils/BufferGeometryUtils.js": "addons/utils/BufferGeometryUtils.js", "three/addons/utils/SkeletonUtils.js": "addons/utils/SkeletonUtils.js",
           "three/addons/controls/OrbitControls.js": "addons/controls/OrbitControls.js", "three/addons/objects/Sky.js": "addons/objects/Sky.js"}


def three_dir():
    d = Path(os.environ.get("SAYD_RUNTIME", SKILL / "runtime")) / "three"
    if not (d / "three.module.min.js").exists():
        raise SystemExit("Manca three.js: esegui prima 'sayd.py setup'.")
    return d


def module_source(name):
    """Codice del modulo con gli import relativi resi nomi: cosi' funziona sia da cartella sia dentro una pagina unica."""
    t = (three_dir() / MODULES[name]).read_text(encoding="utf-8")
    return (t.replace("./three.core.min.js", "three/core").replace("'../utils/BufferGeometryUtils.js'", "'three/addons/utils/BufferGeometryUtils.js'")
            .replace("'../utils/SkeletonUtils.js'", "'three/addons/utils/SkeletonUtils.js'"))


def write_modules(out):
    lib = Path(out) / "sayd"
    imp = {}
    for k, rel in MODULES.items():
        p = lib / "three" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(module_source(k), encoding="utf-8")
        imp[k] = f"./sayd/three/{rel}"
    shutil.copy(three_dir() / "LICENSE", lib / "three" / "LICENSE")
    shutil.copy(WEB / "sayd.js", lib / "sayd.js")
    imp["sayd"] = "./sayd/sayd.js"
    return {"imports": imp}


def _js(d):
    return json.dumps(d).replace("</", "<\\/")


def viewer(model, out, single=False, title=None, wind=1.5, blood=True, attrs=""):
    """Pagina con il modello. single=True: un solo file .html che si apre anche con un doppio clic, senza server."""
    model, out = Path(model), Path(out)
    if model.suffix.lower() not in (".glb", ".ply"):
        raise SystemExit("La pagina web vuole un .glb (sayd esporta) o un materia_splat.ply (sayd add).")
    title = title or model.stem.replace("_", " ")
    meta = model.parent / "materia.json"
    if model.suffix.lower() == ".ply":
        attrs += " materia"
        if meta.exists():
            d = json.loads(meta.read_text(encoding="utf-8"))
            attrs += f' metallo="{d.get("metallo", 0)}" rugosita="{d.get("rugosita", .4)}"'
    html = (WEB / "visore.html").read_text(encoding="utf-8")
    from html import escape
    html = html.replace("__TITOLO__", escape(title, quote=True)).replace("__SANGUE__", "true" if blood else "false")
    b64 = lambda b: base64.b64encode(b).decode()
    if single:
        imp = {k: "data:text/javascript;base64," + b64(module_source(k).encode()) for k in MODULES if k != "three/addons/objects/Sky.js"}
        imp["sayd"] = "data:text/javascript;base64," + b64((WEB / "sayd.js").read_bytes())
        page = out if out.suffix == ".html" else out / f"{model.stem}.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        html = html.replace("__IMPORTMAP__", _js({"imports": imp})).replace("__ATTR__", f'vento="{wind}"{attrs}').replace("__DATI__", '"' + b64(model.read_bytes()) + '"')
    else:
        out.mkdir(parents=True, exist_ok=True)
        page = out / "index.html"
        if model.resolve() != (out / model.name).resolve():
            shutil.copy(model, out / model.name)
        html = html.replace("__IMPORTMAP__", _js(write_modules(out))).replace("__ATTR__", f'src="{escape(model.name, quote=True)}" vento="{wind}"{attrs}').replace("__DATI__", "null")
    page.write_text(html, encoding="utf-8")
    return page


def starter_game(model, out, title="Gioco SayD"):
    """Gioco di partenza in terza persona: terreno, erba, vento, sole, animali o persone con vita propria, sangue."""
    from html import escape
    model, out = Path(model), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if model.resolve() != (out / model.name).resolve():
        shutil.copy(model, out / model.name)
    html = (WEB / "gioco.html").read_text(encoding="utf-8")
    html = html.replace("__TITOLO__", escape(title, quote=True)).replace("__IMPORTMAP__", _js(write_modules(out))).replace("__MODELLO__", _js(model.name))
    (out / "index.html").write_text(html, encoding="utf-8")
    shutil.copy(WEB / "gioco.js", out / "gioco.js")
    return out / "index.html"
