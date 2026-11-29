"""Area of one clearing over time from zoom-19 Wayback imagery (all dates co-registered to the last one).
Usage: clearing_timeline.py NAME LAT LON HALF_M SEED_X SEED_Y REL1,REL2,...  (release ids, last = reference)
Open ground = not green: excess-green (2G-R-B)/(R+G+B) below the image's own vegetation threshold (Otsu over
the window) and brightness above the 35th percentile (so dark shadows are not counted). The clearing is the
connected open-ground region containing (or nearest to) the seed point (metres E/N of centre), after a 1 m
morphological opening. Writes out/clearings/NAME.gpkg (one polygon per date), NAME.png, NAME.csv.
"""
import sys, io, os, math, json, urllib.request, concurrent.futures as cf
import numpy as np, geopandas as gpd, pandas as pd
from PIL import Image
from scipy import ndimage as ndi
from skimage.filters import threshold_otsu
from skimage.registration import phase_cross_correlation
from rasterio.features import shapes
from rasterio.transform import Affine
from shapely.geometry import shape
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

R = str(__import__("pathlib").Path(__file__).resolve().parents[1])
name, lat, lon, half, sx, sy = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5]), float(sys.argv[6])
rels = sys.argv[7].split(",")
wb = json.load(open(f"{R}/data/wayback.json")); Z = 19
MPP = 156543.03392 * math.cos(math.radians(lat)) / 2 ** Z
caps = {"14342": "2016-10-21", "3201": "2017-09-28", "48376": "2019-11-29", "44710": "2022-02-15",
        "17632": "2023-04-06", "48925": "2025-02-07", "22869": "2025-10-23"}


def px(lo, la):
    n = 256 * 2 ** Z
    return (lo + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * n


cx, cy = px(lon, lat); hp = half / MPP; x0, y0, x1, y1 = cx - hp, cy - hp, cx + hp, cy + hp


def mosaic(rid):
    tx0, ty0, tx1, ty1 = int(x0 // 256), int(y0 // 256), int(x1 // 256), int(y1 // 256)
    img = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256))
    def get(t):
        cache = f"{R}/data/wayback/tiles/{rid}/{Z}"; os.makedirs(cache, exist_ok=True); p = f"{cache}/{t[0]}_{t[1]}.jpg"
        if not os.path.exists(p):
            open(p, "wb").write(urllib.request.urlopen(wb[rid]["itemURL"].format(level=Z, row=t[1], col=t[0]), timeout=40).read())
        return t, p
    with cf.ThreadPoolExecutor(8) as ex:
        for (tx, ty), p in ex.map(get, [(a, b) for a in range(tx0, tx1 + 1) for b in range(ty0, ty1 + 1)]):
            img.paste(Image.open(p).convert("RGB"), ((tx - tx0) * 256, (ty - ty0) * 256))
    return np.asarray(img.crop((int(x0 - tx0 * 256), int(y0 - ty0 * 256), int(x1 - tx0 * 256), int(y1 - ty0 * 256)))).astype("float32")


ims = {r: mosaic(r) for r in rels}
hh = min(a.shape[0] for a in ims.values()); ww = min(a.shape[1] for a in ims.values())
ims = {r: a[:hh, :ww] for r, a in ims.items()}
ref = ims[rels[-1]].mean(2)
for r in rels[:-1]:
    s, _, _ = phase_cross_correlation(ref, ims[r].mean(2), upsample_factor=4, normalization=None)
    ims[r] = ndi.shift(ims[r], (s[0], s[1], 0), order=1, mode="nearest")
# local metric frame: x east, y north, metres from centre
T = Affine(MPP, 0, -half, 0, -MPP, half)
seed = (int((half - sy) / MPP), int((sx + half) / MPP))
os.makedirs(f"{R}/out/clearings", exist_ok=True)
rows, polys = [], []
fig, axs = plt.subplots(1, len(rels), figsize=(6 * len(rels), 6.3))
for ax, r in zip(np.atleast_1d(axs), rels):
    a = ims[r]; s = a.sum(2) + 1e-6
    exg = (2 * a[..., 1] - a[..., 0] - a[..., 2]) / s
    bright = a.mean(2)
    t = threshold_otsu(exg)
    open_ = (exg < t) & (bright > np.percentile(bright, 35))
    open_ = ndi.binary_opening(open_, structure=np.ones((4, 4)))
    lab, n = ndi.label(open_)
    k = lab[seed]
    if k == 0:
        d = ndi.distance_transform_edt(lab == 0, return_indices=True)[1]
        k = lab[d[0][seed], d[1][seed]]
    reg = ndi.binary_fill_holes(lab == k)
    area = reg.sum() * MPP ** 2
    rows.append(dict(release=r, captured=caps.get(r, "?"), area_m2=round(area)))
    for g, v in shapes(reg.astype("uint8"), mask=reg, transform=T):
        geo = shape(g)
        # metres -> lon/lat
        from shapely.affinity import affine_transform
        geo = affine_transform(geo, [1 / (111320 * math.cos(math.radians(lat))), 0, 0, 1 / 111320, lon, lat])
        polys.append(dict(release=r, captured=caps.get(r, "?"), area_m2=round(area), geometry=geo))
    ax.imshow(np.clip(a, 0, 255).astype("uint8"), extent=[-half, half, -half, half])
    ax.contour(np.flipud(reg), levels=[0.5], colors="red", linewidths=1.2, extent=[-half, half, -half, half], origin="lower")
    ax.plot(sx, sy, "y+", ms=10); ax.set_title(f"captured {caps.get(r, '?')}: {area:,.0f} m²", fontsize=12)
    ax.set_xticks(np.arange(-half // 20 * 20, half + 1, 20)); ax.set_yticks(np.arange(-half // 20 * 20, half + 1, 20))
    ax.grid(color="yellow", alpha=0.35, lw=0.5); ax.tick_params(labelsize=7)
fig.suptitle(f"{name}: open-ground area containing the seed (+), red outline", fontsize=13)
fig.tight_layout(); fig.savefig(f"{R}/out/clearings/{name}.png", dpi=90)
gpd.GeoDataFrame(polys, crs=4326).to_crs(32643).to_file(f"{R}/out/clearings/{name}.gpkg")
pd.DataFrame(rows).to_csv(f"{R}/out/clearings/{name}.csv", index=False)
print(pd.DataFrame(rows).to_string(index=False))
