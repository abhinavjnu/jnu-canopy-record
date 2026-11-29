"""Zoom-19 before/after crop with a labelled 20 m grid, for manual digitizing.
Usage: grid_chip.py LAT LON HALF_M OUT_NAME [BEFORE_ID] [AFTER_ID]
Grid labels are metres east (x) / north (y) of the centre; convert with local_to_lonlat().
"""
import sys, io, math, json, urllib.request, concurrent.futures as cf
import numpy as np
from PIL import Image
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

R = str(__import__("pathlib").Path(__file__).resolve().parents[1])
lat, lon, half = float(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])
name = sys.argv[4]
ids = [sys.argv[5] if len(sys.argv) > 5 else "3201", sys.argv[6] if len(sys.argv) > 6 else "22869"]
wb = json.load(open(f"{R}/data/wayback.json"))
Z = 19
MPP = 156543.03392 * math.cos(math.radians(lat)) / 2 ** Z  # ground m per pixel


def px(lo, la):
    n = 256 * 2 ** Z
    return (lo + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * n


cx, cy = px(lon, lat); hp = half / MPP
x0, y0, x1, y1 = cx - hp, cy - hp, cx + hp, cy + hp


def mosaic(rid):
    url = wb[rid]["itemURL"]; tx0, ty0, tx1, ty1 = int(x0 // 256), int(y0 // 256), int(x1 // 256), int(y1 // 256)
    img = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256))

    def get(t):
        for _ in range(3):
            try:
                return t, urllib.request.urlopen(url.format(level=Z, row=t[1], col=t[0]), timeout=30).read()
            except Exception:
                pass
        return t, None
    with cf.ThreadPoolExecutor(12) as ex:
        for (tx, ty), b in ex.map(get, [(a, c) for a in range(tx0, tx1 + 1) for c in range(ty0, ty1 + 1)]):
            if b:
                img.paste(Image.open(io.BytesIO(b)).convert("RGB"), ((tx - tx0) * 256, (ty - ty0) * 256))
    return img.crop((int(x0 - tx0 * 256), int(y0 - ty0 * 256), int(x1 - tx0 * 256), int(y1 - ty0 * 256)))


ims = [np.asarray(mosaic(r)).astype("float32") for r in ids]
# align BEFORE to AFTER (phase correlation on grey levels; imagery is offset 2-10 m between dates)
from skimage.registration import phase_cross_correlation
from scipy import ndimage as ndi
hh = min(ims[0].shape[0], ims[1].shape[0]); ww = min(ims[0].shape[1], ims[1].shape[1])
ims = [a[:hh, :ww] for a in ims]
sh, _, _ = phase_cross_correlation(ims[1].mean(2), ims[0].mean(2), upsample_factor=4, normalization=None)
ims[0] = ndi.shift(ims[0], (sh[0], sh[1], 0), order=1, mode="nearest")
print(f"aligned before->after by dy {sh[0] * MPP:+.1f} m, dx {sh[1] * MPP:+.1f} m")
fig, axs = plt.subplots(1, 2, figsize=(18, 9.4))
ext = [-half, half, -half, half]
for ax, rid, im in zip(axs, ids, ims):
    ax.imshow(np.clip(im, 0, 255).astype("uint8"), extent=ext)
    ticks = np.arange(-half // 20 * 20, half + 1, 20)
    ax.set_xticks(ticks); ax.set_yticks(ticks); ax.grid(color="yellow", alpha=0.45, lw=0.6)
    ax.tick_params(labelsize=7)
    ax.set_title(wb[rid]["itemTitle"].replace("World Imagery ", "") + f"  (centre {lat:.5f}, {lon:.5f}; m E/N)")
fig.tight_layout(); fig.savefig(f"{R}/out/trees/chips/{name}.png", dpi=95)
print("ok", f"{R}/out/trees/chips/{name}.png")
