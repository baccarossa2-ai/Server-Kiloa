"""Copy, passo 1: misura la foto. Maschera, colori, verso del pelo, luce, nitidezza del bordo."""
import json
from pathlib import Path

import cv2
import numpy as np


def load(path):
    im = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if im is None:
        raise SystemExit(f"Non riesco a leggere l'immagine: {path}")
    if im.ndim == 2:
        im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    if im.dtype == np.uint16:
        im = (im / 257).astype(np.uint8)
    alpha = im[..., 3] if im.shape[2] == 4 else None
    return im[..., :3][..., ::-1].copy(), alpha


def segment(rgb, alpha, seg):
    """Ritaglia il soggetto. seg: {box:[x0,y0,x1,y1], fg:[poligoni], bg:[poligoni]}"""
    h, w = rgb.shape[:2]
    if alpha is not None and (alpha < 128).mean() > 0.02:
        m = (alpha > 127).astype(np.uint8)
    else:
        box = seg.get("box") or [int(w * .04), int(h * .04), int(w * .96), int(h * .96)]
        x0, y0, x1, y1 = [int(v) for v in box]
        gc = np.full((h, w), cv2.GC_BGD, np.uint8)
        gc[max(y0, 0):y1, max(x0, 0):x1] = cv2.GC_PR_FGD
        poly = lambda pts: np.asarray(pts, np.float32).round().astype(np.int32)
        for q in seg.get("fg", []):
            cv2.fillPoly(gc, [poly(q)], cv2.GC_FGD)
        for q in seg.get("bg", []):
            cv2.fillPoly(gc, [poly(q)], cv2.GC_BGD)
        cv2.setRNGSeed(7)
        cv2.grabCut(rgb[..., ::-1].copy(), gc, None, np.zeros((1, 65)), np.zeros((1, 65)), 8, cv2.GC_INIT_WITH_MASK)
        m = ((gc == cv2.GC_FGD) | (gc == cv2.GC_PR_FGD)).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        raise SystemExit("Soggetto non trovato: aggiungi segmentation.box / fg / bg nella spec.")
    m = (lab == 1 + st[1:, cv2.CC_STAT_AREA].argmax()).astype(np.uint8)
    inv = 1 - m                                        # chiude i buchi piccoli
    n, lab, st, _ = cv2.connectedComponentsWithStats(inv)
    for i in range(1, n):
        if st[i, cv2.CC_STAT_AREA] < 0.002 * h * w:
            m[lab == i] = 1
    return m


def signed_distance(m):
    a = cv2.distanceTransform(m, cv2.DIST_L2, 5)
    b = cv2.distanceTransform(1 - m, cv2.DIST_L2, 5)
    return (b - a).astype(np.float32)                  # negativo dentro


def orientation(rgb, m, sigma=2.5):
    """Verso locale delle fibre (pelo, erba, tessuto) dal tensore di struttura.
    Ritorna (du, dv, coerenza): il segno e' ambiguo, lo decide la scheda del soggetto."""
    g = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)[..., 0].astype(np.float32)
    g = g - cv2.GaussianBlur(g, (0, 0), 6)             # toglie macchie e ombre larghe
    gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)
    b = lambda a: cv2.GaussianBlur(a, (0, 0), sigma)
    xx, yy, xy = b(gx * gx), b(gy * gy), b(gx * gy)
    th = 0.5 * np.arctan2(2 * xy, xx - yy) + np.pi / 2  # perpendicolare al gradiente
    coh = np.sqrt((xx - yy) ** 2 + 4 * xy ** 2) / (xx + yy + 1e-3)
    return np.dstack([np.cos(th), np.sin(th), coh * m]).astype(np.float32)


def inflate_normals(m):
    d = cv2.distanceTransform(m, cv2.DIST_L2, 5)
    R = max(d.max(), 1)
    hgt = cv2.GaussianBlur(np.sqrt(np.maximum(R * R - (R - d) ** 2, 0)), (0, 0), 3)
    nx, ny = -cv2.Sobel(hgt, cv2.CV_32F, 1, 0) / 8, -cv2.Sobel(hgt, cv2.CV_32F, 0, 1) / 8
    n = np.dstack([nx, ny, np.ones_like(nx)])
    return n / np.linalg.norm(n, axis=2, keepdims=True)


def light_direction(rgb, m):
    """Direzione della luce principale (minimi quadrati su un modello di Lambert)."""
    L = (rgb.astype(np.float32) / 255) ** 2.2 @ np.array([.2126, .7152, .0722], np.float32)
    sel = m > 0
    A = np.c_[inflate_normals(m)[sel], np.ones(sel.sum())]
    x, *_ = np.linalg.lstsq(A, L[sel], rcond=None)
    x[2] = max(x[2], .25 * np.hypot(x[0], x[1]))            # una luce tutta dietro non illuminerebbe la faccia che vediamo
    v = x[:3] / (np.linalg.norm(x[:3]) + 1e-9)
    r2 = 1 - ((A @ x - L[sel]) ** 2).sum() / (((L[sel] - L[sel].mean()) ** 2).sum() + 1e-9)
    return [round(float(c), 3) for c in v], round(float(max(r2, 0)), 3)


def palette(rgb, m, k=6):
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)[m > 0].astype(np.float32)
    lab = lab[np.random.default_rng(0).choice(len(lab), min(len(lab), 20000), replace=False)]
    cv2.setRNGSeed(7)
    _, l, c = cv2.kmeans(lab, k, None, (3, 40, .2), 3, cv2.KMEANS_PP_CENTERS)
    cnt = np.bincount(l.ravel(), minlength=k)
    out = []
    for i in cnt.argsort()[::-1]:
        r = cv2.cvtColor(np.uint8([[np.clip(c[i], 0, 255)]]), cv2.COLOR_LAB2RGB)[0, 0]
        out.append({"hex": "#%02x%02x%02x" % tuple(int(v) for v in r), "quota": round(float(cnt[i] / cnt.sum()), 3)})
    return out


def fiber_score(rgb, m, ori):
    """0 = superficie liscia, 1 = pelo/erba. Energia fine e direzionale dentro la maschera."""
    g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    fine = np.abs(g - cv2.GaussianBlur(g, (0, 0), 1.6))
    core = cv2.erode(m, np.ones((9, 9), np.uint8)) > 0
    if not core.any():
        return 0.0
    return round(float(np.clip(np.median(fine[core]) / 6, 0, 1) * np.clip(ori[..., 2][core].mean() * 1.8, 0, 1)), 3)


def edge_softness(rgb, m):
    """Ampiezza in pixel della transizione al bordo: alta = pelo, fumo, movimento."""
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    sd = signed_distance(m)
    prof = [np.median(lab[r], axis=0) for r in ((sd >= t) & (sd < t + 1) for t in range(-10, 10)) if r.any()]
    if len(prof) < 4:                                       # soggetto che riempie tutta l'immagine: il bordo non si vede
        return 0
    prof = np.array(prof)
    d = np.linalg.norm(prof - prof[0], axis=1) / (np.linalg.norm(prof[-1] - prof[0]) + 1e-6)
    return int(np.clip((np.argmax(d > .9) - np.argmax(d > .1)), 0, 20))


def grid_overlay(rgb, m, ori, out):
    """Foto ingrandita con righello in pixel: serve a chi scrive la spec per leggere le coordinate."""
    h, w = rgb.shape[:2]
    s = max(1, int(np.ceil(1100 / max(h, w))))
    im = cv2.resize(rgb, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
    M = cv2.resize(m, None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST)
    im = np.where(M[..., None] > 0, im, (im * .45).astype(np.uint8)).astype(np.uint8)
    cs, _ = cv2.findContours(M, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(im, cs, -1, (255, 0, 80), 2)
    step = max(10, int(round(max(h, w) / 16 / 10)) * 10)
    for x in range(0, w, step):
        cv2.line(im, (x * s, 0), (x * s, h * s), (0, 140, 255), 1)
        cv2.putText(im, str(x), (x * s + 2, 12), 0, .42, (255, 255, 0), 1, cv2.LINE_AA)
    for y in range(0, h, step):
        cv2.line(im, (0, y * s), (w * s, y * s), (255, 160, 0), 1)
        cv2.putText(im, str(y), (2, y * s + 12), 0, .42, (255, 255, 0), 1, cv2.LINE_AA)
    cv2.imwrite(str(out), im[..., ::-1])


def analyze(image, out, seg=None):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rgb, alpha = load(image)
    m = segment(rgb, alpha, seg or {})
    ori = orientation(rgb, m)
    light, r2 = light_direction(rgb, m)
    ys, xs = np.where(m)
    cut = [side for side, hit in (("alto", ys.min() == 0), ("basso", ys.max() == m.shape[0] - 1),
                                  ("sinistra", xs.min() == 0), ("destra", xs.max() == m.shape[1] - 1)) if hit]
    rep = {"image": str(Path(image).resolve()), "size": [rgb.shape[1], rgb.shape[0]],
           "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
           "tagliato_ai_bordi": cut, "palette": palette(rgb, m),
           "pelo_0_1": fiber_score(rgb, m, ori), "bordo_morbido_px": edge_softness(rgb, m),
           "luce_uvw": light, "luce_affidabilita": r2}
    cv2.imwrite(str(out / "mask.png"), m * 255)
    grid_overlay(rgb, m, ori, out / "griglia.png")
    (out / "analisi.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    return rgb, m, ori, rep
