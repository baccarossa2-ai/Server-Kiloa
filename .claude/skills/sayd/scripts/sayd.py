#!/usr/bin/env python3
"""SayD - launcher. Usa solo la libreria standard, cosi' parte con qualunque Python >= 3.8.

    python3 sayd.py setup     installa Blender + librerie dentro la skill (cartella runtime/)
    python3 sayd.py doctor    controlla che tutto funzioni
    python3 sayd.py <comando>  copy | add | modello | anima | sangue | cadi | scienza | esporta | render | script | test
"""
import json
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
BPY_VERSION = "5.3.1"      # Blender ufficiale, pubblicato su PyPI dalla Blender Foundation
PY_VERSION = "3.13"        # la versione di Python richiesta da questo Blender
THREE_VERSION = "0.180.0"
PACKAGES = [f"bpy=={BPY_VERSION}", "numpy>=2,<3", "scipy>=1.14,<2",
            "opencv-python-headless>=4.10", "scikit-image>=0.25,<1", "pillow>=11"]


def runtime_dir():
    if os.environ.get("SAYD_RUNTIME"):
        return Path(os.environ["SAYD_RUNTIME"]).expanduser()
    inside = SKILL / "runtime"
    home = Path.home() / ".sayd" / "runtime"
    if inside.exists():
        return inside
    if home.exists():
        return home
    return inside if os.access(SKILL, os.W_OK) else home


def runtime_python(rt):
    return rt / "blender" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run(cmd):
    print("  $", " ".join(map(str, cmd)))
    subprocess.run([str(c) for c in cmd], check=True)


def find_uv(rt):
    uv = shutil.which("uv")
    if uv:
        return uv
    boot = rt / "uv"
    exe = boot / ("Scripts/uv.exe" if os.name == "nt" else "bin/uv")
    if not exe.exists():
        run([sys.executable, "-m", "venv", boot])
        run([boot / ("Scripts/python.exe" if os.name == "nt" else "bin/python"),
             "-m", "pip", "install", "-q", "uv"])
    return str(exe)


def fetch_three(rt):
    dest = rt / "three"
    if (dest / "three.module.min.js").exists():
        return
    url = f"https://registry.npmjs.org/three/-/three-{THREE_VERSION}.tgz"
    print("  scarico three.js", THREE_VERSION, "(motore del visualizzatore e del gioco)")
    tgz = rt / "three.tgz"
    with urllib.request.urlopen(url, timeout=120) as r, open(tgz, "wb") as f:
        shutil.copyfileobj(r, f)
    wanted = {"package/build/three.module.min.js": "three.module.min.js",
              "package/build/three.core.min.js": "three.core.min.js",
              "package/LICENSE": "LICENSE"}
    addons = ("package/examples/jsm/loaders/GLTFLoader.js",
              "package/examples/jsm/utils/BufferGeometryUtils.js",
              "package/examples/jsm/utils/SkeletonUtils.js",
              "package/examples/jsm/controls/OrbitControls.js",
              "package/examples/jsm/objects/Sky.js")
    with tarfile.open(tgz) as t:
        for m in t.getmembers():
            if m.name in wanted:
                out = dest / wanted[m.name]
            elif m.name in addons:
                out = dest / "addons" / m.name.split("examples/jsm/")[1]
            else:
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(t.extractfile(m).read())
    tgz.unlink()


def setup(force=False):
    rt = runtime_dir()
    rt.mkdir(parents=True, exist_ok=True)
    py = runtime_python(rt)
    print(f"SayD: installo Blender {BPY_VERSION} in {rt}")
    uv = find_uv(rt)
    if force and (rt / "blender").exists():
        shutil.rmtree(rt / "blender")
    if not py.exists():
        run([uv, "venv", "-q", "--python", PY_VERSION, rt / "blender"])
    run([uv, "pip", "install", "-q", "--python", py, *PACKAGES])
    try:
        fetch_three(rt)
    except Exception as e:  # il 3D funziona anche senza: serve solo a viewer e gioco
        print("  ATTENZIONE: three.js non scaricato:", e)
    return doctor()


def doctor():
    rt = runtime_dir()
    py = runtime_python(rt)
    if not py.exists():
        print("Blender NON e' installato. Esegui: python3", Path(__file__), "setup")
        return 1
    code = ("import json,bpy,addon_utils,numpy,scipy,cv2,skimage;addon_utils.enable('cycles');"
            "bpy.context.scene.render.engine='CYCLES';"
            "print('@@'+json.dumps(dict(blender=bpy.app.version_string,"
            "cycles=bpy.context.scene.render.engine=='CYCLES',"
            "hair=hasattr(bpy.data,'hair_curves'),punti=hasattr(bpy.data,'pointclouds'),"
            "numpy=numpy.__version__,opencv=cv2.__version__)))")
    p = subprocess.run([str(py), "-c", code], capture_output=True, text=True)
    line = [l for l in p.stdout.splitlines() if l.startswith("@@")]
    if not line:
        print("Blender installato ma non parte:\n", p.stderr[-2000:])
        return 1
    info = json.loads(line[0][2:])
    info["three.js"] = (rt / "three" / "three.module.min.js").exists()
    info["runtime"] = str(rt)
    for k, v in info.items():
        print(f"  {k:10} {v}")
    print("SayD pronto.")
    return 0


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if args[0] == "setup":
        return setup("--force" in args)
    if args[0] == "doctor":
        return doctor()
    py = runtime_python(runtime_dir())
    if not py.exists():
        print("Prima installa Blender:  python3", Path(__file__), "setup")
        return 1
    env = dict(os.environ, PYTHONPATH=str(HERE), SAYD_RUNTIME=str(runtime_dir()),
               PYTHONUNBUFFERED="1")
    return subprocess.run([str(py), "-m", "saydlib.cli", *args], env=env).returncode


if __name__ == "__main__":
    sys.exit(main())
