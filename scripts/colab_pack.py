"""Runs ON COLAB: repack float32 CHMs as int16 decimetres (nodata -1) for a fast download."""
import glob, os
import numpy as np, rasterio

os.makedirs("/content/jnu/chm16", exist_ok=True)
for f in sorted(glob.glob("/content/jnu/chm/*.tif")):
    with rasterio.open(f) as r:
        a = r.read(1); p = r.profile
    p.update(dtype="int16", nodata=-1, compress="deflate", predictor=2, zlevel=9)
    o = f.replace("/chm/", "/chm16/")
    with rasterio.open(o, "w", **p) as w:
        w.write(np.where(np.isnan(a), -1, np.round(a * 10)).astype("int16"), 1)
    print(os.path.basename(o), round(os.path.getsize(o) / 1e6, 1), "MB", flush=True)
