"""Download a georeferenced Esri Wayback mosaic (EPSG:3857 GeoTIFF) for the JNU box.
Usage: wayback_mosaic.py RELEASE_ID LABEL [ZOOM]
Writes data/wayback/{LABEL}_z{ZOOM}.tif ; tiles are cached in data/wayback/tiles/.
"""
import sys, io, os, math, json, urllib.request, concurrent.futures as cf
import numpy as np, rasterio
from rasterio.transform import from_origin
from PIL import Image

R = str(__import__("pathlib").Path(__file__).resolve().parents[1])
rid, label = sys.argv[1], sys.argv[2]
Z = int(sys.argv[3]) if len(sys.argv) > 3 else 18
BOX = (77.1530, 28.5250, 77.1815, 28.5555)  # campus + margin (lon0, lat0, lon1, lat1)
url = json.load(open(f"{R}/data/wayback.json"))[rid]["itemURL"]
cache = f"{R}/data/wayback/tiles/{rid}/{Z}"; os.makedirs(cache, exist_ok=True)


def tile_xy(lon, lat):
    n = 2 ** Z
    return int((lon + 180) / 360 * n), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)


x0, y0 = tile_xy(BOX[0], BOX[3]); x1, y1 = tile_xy(BOX[2], BOX[1])


def fetch(t):
    x, y = t; p = f"{cache}/{x}_{y}.jpg"
    if not os.path.exists(p):
        for _ in range(4):
            try:
                b = urllib.request.urlopen(url.format(level=Z, row=y, col=x), timeout=40).read(); break
            except Exception:
                b = None
        if b is None:
            return t, None
        open(p, "wb").write(b)
    return t, p


tiles = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
W, H = (x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256
arr = np.zeros((3, H, W), "uint8"); miss = 0
with cf.ThreadPoolExecutor(12) as ex:
    for (x, y), p in ex.map(fetch, tiles):
        if p is None:
            miss += 1; continue
        im = np.asarray(Image.open(p).convert("RGB")).transpose(2, 0, 1)
        arr[:, (y - y0) * 256:(y - y0 + 1) * 256, (x - x0) * 256:(x - x0 + 1) * 256] = im
# EPSG:3857 geotransform of tile grid
C = 2 * math.pi * 6378137; res = C / (256 * 2 ** Z)
ox = x0 * 256 * res - C / 2; oy = C / 2 - y0 * 256 * res
out = f"{R}/data/wayback/{label}_z{Z}.tif"
with rasterio.open(out, "w", driver="GTiff", width=W, height=H, count=3, dtype="uint8", crs="EPSG:3857",
                   transform=from_origin(ox, oy, res, res), compress="jpeg", photometric="ycbcr",
                   tiled=True, blockxsize=512, blockysize=512) as d:
    d.write(arr)
print(f"{label}: {len(tiles)} tiles ({miss} missing), {W}x{H} px @ {res:.3f} m (3857) -> {out}")
