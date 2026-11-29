"""Build evidence assets for confirmed changes.
Input: out/verify/verdicts.csv (vid, verdict in confirmed|plausible|rejected, my_note) joined with to_verify.csv,
       plus manual entries out/verify/manual_items.csv (id,title,lat,lon,half_m,kind,note) for measured spots.
Output (site/):
  base.jpg (+ base bounds in data.json) - campus overview, Wayback Oct-2025, zoom 16
  img/<id>_pair.jpg   - aligned 2017-09-28 | 2025-10-23 pair, 60 m box (or half_m)
  img/<id>_strip.jpg  - same spot on 7 capture dates (timeline)
  data.json           - items with id, title, kind, change, lat, lon, x%, y% on base, notes, files
"""
import json, math, os, io, threading, urllib.request, concurrent.futures as cf
import numpy as np, pandas as pd
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi
from skimage.registration import phase_cross_correlation

R = str(__import__("pathlib").Path(__file__).resolve().parents[1]); S = f"{R}/site"; os.makedirs(f"{S}/img", exist_ok=True)
wb = json.load(open(f"{R}/data/wayback.json"))
DATES = [("14342", "2016-10-21"), ("3201", "2017-09-28"), ("48376", "2019-11-29"), ("44710", "2022-02-15"),
         ("17632", "2023-04-06"), ("48925", "2025-02-07"), ("22869", "2025-10-23")]


def px(lo, la, Z):
    n = 256 * 2 ** Z
    return (lo + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * n


def tile(rid, x, y, Z):
    cache = f"{R}/data/wayback/tiles/{rid}/{Z}"; os.makedirs(cache, exist_ok=True); p = f"{cache}/{x}_{y}.jpg"
    if not os.path.exists(p):
        b = urllib.request.urlopen(wb[rid]["itemURL"].format(level=Z, row=y, col=x), timeout=40).read(); tmp = f"{p}.{os.getpid()}.{threading.get_ident()}"; open(tmp, "wb").write(b); os.replace(tmp, p)
    return Image.open(p).convert("RGB")


def crop(rid, lat, lon, half_m, Z=19):
    mpp = 156543.03392 * math.cos(math.radians(lat)) / 2 ** Z; hp = half_m / mpp
    cx, cy = px(lon, lat, Z); x0, y0, x1, y1 = cx - hp, cy - hp, cx + hp, cy + hp
    tx0, ty0, tx1, ty1 = int(x0 // 256), int(y0 // 256), int(x1 // 256), int(y1 // 256)
    img = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256))
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            img.paste(tile(rid, tx, ty, Z), ((tx - tx0) * 256, (ty - ty0) * 256))
    return np.asarray(img.crop((int(x0 - tx0 * 256), int(y0 - ty0 * 256), int(x1 - tx0 * 256), int(y1 - ty0 * 256)))).astype("float32"), mpp


def aligned_set(lat, lon, half):
    ref, mpp = crop("22869", lat, lon, half + 15)
    out = {}
    for rid, d in DATES:
        a, _ = crop(rid, lat, lon, half + 15)
        h, w = min(a.shape[0], ref.shape[0]), min(a.shape[1], ref.shape[1]); a = a[:h, :w]
        if rid != "22869":
            try:
                s, _, _ = phase_cross_correlation(ref[:h, :w].mean(2), a.mean(2), upsample_factor=4, normalization=None)
                if np.hypot(*s) * mpp < 12:
                    a = ndi.shift(a, (s[0], s[1], 0), order=1, mode="nearest")
            except Exception:
                pass
        m = int(15 / mpp); out[d] = Image.fromarray(np.clip(a[m:h - m, m:w - m], 0, 255).astype("uint8"))
    return out


def mark(im, frac, size):
    im = im.resize((size, size)); d = ImageDraw.Draw(im); r = max(8, frac * size / 2)
    d.ellipse([size / 2 - r, size / 2 - r, size / 2 + r, size / 2 + r], outline=(255, 40, 40), width=2)
    return im


def build(item):
    half = float(item["half_m"]); sets = aligned_set(item["lat"], item["lon"], half)
    frac = min(0.9, float(item.get("size_m", 10)) / (2 * half))
    a, b = mark(sets["2017-09-28"], frac, 720), mark(sets["2025-10-23"], frac, 720)
    pair = Image.new("RGB", (1448, 720), (255, 255, 255)); pair.paste(a, (0, 0)); pair.paste(b, (728, 0))
    pair.save(f"{S}/img/{item['id']}_pair.jpg", quality=86)
    strip = Image.new("RGB", (7 * 408 - 8, 400), (255, 255, 255)); d = ImageDraw.Draw(strip)
    for i, (_, dt) in enumerate(DATES):
        strip.paste(mark(sets[dt], frac, 400), (i * 408, 0))
    strip.save(f"{S}/img/{item['id']}_strip.jpg", quality=86)
    return item["id"]


if __name__ == "__main__":
    items = []
    v = f"{R}/out/verify/verdicts.csv"
    if os.path.exists(v):
        vd = pd.read_csv(v).merge(pd.read_csv(f"{R}/out/verify/to_verify.csv"), on="vid")
        for _, r in vd[vd.verdict.isin(["confirmed", "plausible"])].iterrows():
            items.append(dict(id=r.vid, title=r.get("title") if isinstance(r.get("title"), str) else r.change.replace("_", " "),
                              lat=r.lat, lon=r.lon, half_m=max(25, r.size_m * 1.6), size_m=r.size_m, kind=r.kind,
                              place=r.place, change=r.change, verdict=r.verdict, gemini_note=r.note,
                              my_note=r.my_note if isinstance(r.my_note, str) else ""))
    m = f"{R}/out/verify/manual_items.csv"
    if os.path.exists(m):
        for _, r in pd.read_csv(m).iterrows():
            items.append(dict(id=r.id, title=r.title, lat=r.lat, lon=r.lon, half_m=r.half_m, size_m=r.size_m, kind=r.kind,
                              place=r.place, change=r.change, verdict=r.verdict, gemini_note="", my_note=r.note))
    with cf.ThreadPoolExecutor(6) as ex:
        done = list(ex.map(build, items))
    # base map
    Z = 16; lat0, lon0, lat1, lon1 = 28.5255, 77.1535, 28.5555, 77.1815
    x0, y1p = px(lon0, lat0, Z); x1, y0p = px(lon1, lat1, Z)
    tx0, ty0, tx1, ty1 = int(x0 // 256), int(y0p // 256), int(x1 // 256), int(y1p // 256)
    img = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256))
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            img.paste(tile("22869", tx, ty, Z), ((tx - tx0) * 256, (ty - ty0) * 256))
    img = img.crop((int(x0 - tx0 * 256), int(y0p - ty0 * 256), int(x1 - tx0 * 256), int(y1p - ty0 * 256)))
    img.save(f"{S}/base.jpg", quality=80)
    for it in items:
        X, Y = px(it["lon"], it["lat"], Z); it["x"] = round(100 * (X - x0) / (x1 - x0), 2); it["y"] = round(100 * (Y - y0p) / (y1p - y0p), 2)
        it["lat"] = round(float(it["lat"]), 6); it["lon"] = round(float(it["lon"]), 6)
    json.dump(dict(items=items, dates=[d for _, d in DATES], base=dict(w=img.width, h=img.height)),
              open(f"{S}/data.json", "w"), ensure_ascii=False, indent=1, default=float)
    print(len(items), "items; base", img.size)
