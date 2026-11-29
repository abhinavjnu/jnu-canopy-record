"""Tree-by-tree change from per-date canopy height maps (CHM) predicted by colab_chm.py.

1. Co-register each date to 2026-03: block-wise phase correlation on the RGB mosaics
   (384 px blocks, 192 px stride), outlier-filtered and interpolated into a smooth shift field,
   then applied to that date's CHM.
2. Individual trees in the BASELINE (2018-11; 2017-05 as cross-check) = local maxima of the
   smoothed CHM >= 4 m, at least ~2.6 m apart; crowns = watershed of CHM >= 2 m.
3. Each baseline tree is followed through 2021-06, 2023-08, 2026-03 using the max CHM within
   ~1.6 m of the tree top:
     standing  : >= 60% of baseline height and >= 3 m
     reduced   : still >= 3 m but < 60% of baseline (pruned / lopped / storm-damaged / dying)
     gone      : < 2 m  (felled, uprooted, dead and removed, or paved)
   'gone_by' = first date from which the tree stays below 2 m in every later date.
4. Canopy cover (CHM >= 3 m) per zone per date.
Outputs: out/trees/trees_baseline.gpkg (points + status), out/trees/crowns_lost.gpkg,
         out/trees/chm_{date}_reg.tif, out/trees/zone_stats.csv
CHM_MODE env: 'matched' (default) or 'raw'.
"""
import os, json
import numpy as np, pandas as pd, geopandas as gpd, rasterio
from rasterio.features import geometry_mask, shapes
from scipy import ndimage as ndi
from skimage.registration import phase_cross_correlation
from skimage.feature import peak_local_max
from skimage.segmentation import watershed
from shapely.geometry import Point, shape

R = str(__import__("pathlib").Path(__file__).resolve().parents[1])
MODE = os.environ.get("CHM_MODE", "matched")
DATES = ["2017-05", "2018-11", "2021-06", "2023-08", "2026-03"]
BASE, LATER = "2018-11", ["2021-06", "2023-08", "2026-03"]
os.makedirs(f"{R}/out/trees", exist_ok=True)

ref_rgb = rasterio.open(f"{R}/data/wayback/2026-03_z18.tif")
prof = ref_rgb.profile; T = ref_rgb.transform
ref = ref_rgb.read().mean(0).astype("float32"); H, W = ref.shape
COSLAT = np.cos(np.radians(28.54)); PX_M = T.a * COSLAT          # ground metres per pixel (~0.525)
PX_AREA = PX_M ** 2


def shift_field(img):
    B, ST = 384, 192
    ys = list(range(0, H - B + 1, ST)); xs = list(range(0, W - B + 1, ST))
    dy = np.full((len(ys), len(xs)), np.nan); dx = dy.copy()
    for i, y in enumerate(ys):
        for j, x in enumerate(xs):
            r = ref[y:y + B, x:x + B]; m = img[y:y + B, x:x + B]
            if r.std() < 5 or m.std() < 5:
                continue
            s, err, _ = phase_cross_correlation(r, m, upsample_factor=4, normalization=None)
            if np.hypot(*s) < 25:
                dy[i, j], dx[i, j] = s
    for a in (dy, dx):  # outlier filter + fill
        med = ndi.generic_filter(np.nan_to_num(a, nan=np.nanmedian(a)), np.median, size=3)
        bad = np.isnan(a) | (np.abs(a - med) > 3)
        a[bad] = med[bad]
    cy = np.array(ys) + B / 2; cx = np.array(xs) + B / 2
    gy, gx = np.mgrid[0:H, 0:W].astype("float32")
    iy = np.interp(gy[:, 0], cy, np.arange(len(cy))); ix = np.interp(gx[0], cx, np.arange(len(cx)))
    II, JJ = np.meshgrid(iy, ix, indexing="ij")
    fy = ndi.map_coordinates(dy, [II, JJ], order=1); fx = ndi.map_coordinates(dx, [II, JJ], order=1)
    return fy.astype("float32"), fx.astype("float32"), np.nanmedian(dy), np.nanmedian(dx)


chm = {}
gy, gx = np.mgrid[0:H, 0:W].astype("float32")
for d in DATES:
    cached = f"{R}/out/trees/chm_{d}_{MODE}_reg.tif"
    if os.path.exists(cached):
        chm[d] = rasterio.open(cached).read(1); continue
    f = f"{R}/out/chm/{d}_{'raw' if d == '2026-03' else MODE}.tif"
    c = rasterio.open(f).read(1).astype("float32") / 10.0  # int16 decimetres (colab_pack.py)
    c[c < 0] = 0
    if d != "2026-03":
        img = rasterio.open(f"{R}/data/wayback/{d}_z18.tif").read().mean(0).astype("float32")
        fy, fx, my, mx = shift_field(img)
        # phase_cross_correlation shift s: shifting moving image by s aligns it with ref
        c = ndi.map_coordinates(c, [gy - fy, gx - fx], order=1, mode="nearest")
        print(f"{d}: median shift dy {my:+.1f} dx {mx:+.1f} px", flush=True)
    chm[d] = c
    p = {**prof, "count": 1, "dtype": "float32", "compress": "deflate", "photometric": None}
    p.pop("photometric", None)
    with rasterio.open(cached, "w", **p) as w:
        w.write(c, 1)

campus = gpd.read_file(f"{R}/data/jnu_boundary.gpkg").to_crs(3857)
inside = geometry_mask(campus.geometry, (H, W), T, invert=True)


def detect(c):
    sm = ndi.gaussian_filter(c, 1.0)
    pk = peak_local_max(sm, min_distance=5, threshold_abs=4.0, labels=inside.astype(int), exclude_border=False)
    mk = np.zeros((H, W), "int32"); mk[pk[:, 0], pk[:, 1]] = np.arange(1, len(pk) + 1)
    crowns = watershed(-sm, mk, mask=(sm >= 2.0) & inside)
    return pk, sm, crowns


pk, smb, crowns = detect(chm[BASE])
fp = np.zeros((7, 7), bool); yy, xx = np.mgrid[-3:4, -3:4]; fp[(yy ** 2 + xx ** 2) <= 9] = True  # r≈1.6 m
smooth = {d: ndi.gaussian_filter(chm[d], 1.0) for d in DATES}
hmax = {d: ndi.maximum_filter(smooth[d], footprint=fp) for d in DATES}
rows = []
crown_px = np.bincount(crowns.ravel(), minlength=len(pk) + 1)
for k, (y, x) in enumerate(pk, 1):
    h0 = float(smb[y, x]); rec = {"tree_id": k, "h_base": round(h0, 1)}
    st = []
    for d in LATER:
        h = float(hmax[d][y, x]); rec[f"h_{d}"] = round(h, 1)
        st.append("gone" if h < 2 else ("reduced" if h < 0.6 * h0 else "standing"))
    rec["h_2017-05"] = round(float(hmax["2017-05"][y, x]), 1)
    rec["status_2026"] = st[-1]
    gone_by = None
    for i, d in enumerate(LATER):
        if all(s == "gone" for s in st[i:]):
            gone_by = d; break
    rec["gone_by"] = gone_by
    rec["crown_m2"] = round(float(crown_px[k] * PX_AREA), 1)
    X, Y = T * (x + 0.5, y + 0.5); rec["geometry"] = Point(X, Y)
    rows.append(rec)
tr = gpd.GeoDataFrame(rows, crs=3857)
# zone membership
zones = gpd.read_file(f"{R}/data/zones.gpkg").to_crs(3857)
for _, z in zones.iterrows():
    tr[z.zone] = tr.within(z.geometry)
tr.to_crs(32643).to_file(f"{R}/out/trees/trees_baseline.gpkg")

lost_ids = tr.loc[tr.status_2026 == "gone", "tree_id"].values
lm = np.isin(crowns, lost_ids)
polys = [dict(tree_id=int(v), geometry=shape(g)) for g, v in shapes(np.where(lm, crowns, 0).astype("int32"),
                                                                    mask=lm, transform=T) if v > 0]
gpd.GeoDataFrame(polys, crs=3857).dissolve("tree_id").reset_index().to_crs(32643).to_file(
    f"{R}/out/trees/crowns_lost.gpkg")

# zone stats
out = []
for _, z in zones.iterrows():
    zm = geometry_mask([z.geometry], (H, W), T, invert=True) & inside
    t = tr[tr[z.zone]]
    r = {"zone": z.zone, "area_ha": round(zm.sum() * PX_AREA / 1e4, 2), "trees_2018": len(t),
         "gone_by_2026": int((t.status_2026 == "gone").sum()),
         "reduced_2026": int((t.status_2026 == "reduced").sum())}
    r["pct_gone"] = round(100 * r["gone_by_2026"] / max(len(t), 1), 1)
    for d in DATES:
        r[f"canopy%_{d}"] = round(100 * float((smooth[d][zm] >= 3).mean()), 1)
    for d in LATER:
        r[f"gone_by_{d}"] = int((t.gone_by == d).sum())
    out.append(r)
st = pd.DataFrame(out); st.to_csv(f"{R}/out/trees/zone_stats.csv", index=False)
pd.set_option("display.width", 250)
print(st.to_string(index=False))
