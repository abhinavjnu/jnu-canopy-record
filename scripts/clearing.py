"""Pixel-level canopy -> open-ground conversion, 2018-11 -> 2026-03 (co-registered CHMs from trees.py).
cleared = smoothed CHM >= 3 m in 2018-11 AND < 1.5 m in 2026-03, morphological opening (r≈1 m),
patches >= 15 m². This catches clearing EDGES and gradual widening (parking, verges, footpaths)
that the crown-unit method misses. A 2017-05 check is stored (cleared_also_vs_2017 = canopy in 2017 too).
Outputs: out/trees/cleared_patches.gpkg, appends to out/trees/zone_stats.csv as cleared_m2.
"""
import numpy as np, pandas as pd, geopandas as gpd, rasterio
from rasterio.features import shapes, geometry_mask
from scipy import ndimage as ndi
from shapely.geometry import shape

R = str(__import__("pathlib").Path(__file__).resolve().parents[1])
rd = lambda d: rasterio.open(f"{R}/out/trees/chm_{d}_matched_reg.tif")
src = rd("2026-03"); T = src.transform; H, W = src.shape
a26 = ndi.gaussian_filter(src.read(1), 1.0)
a18 = ndi.gaussian_filter(rd("2018-11").read(1), 1.0)
a17 = ndi.gaussian_filter(rd("2017-05").read(1), 1.0)
PXA = (T.a * np.cos(np.radians(28.54))) ** 2
campus = gpd.read_file(f"{R}/data/jnu_boundary.gpkg").to_crs(3857)
inside = geometry_mask(campus.geometry, (H, W), T, invert=True)

m = inside & (a18 >= 3) & (a26 < 1.5)
m = ndi.binary_opening(m, structure=np.ones((3, 3)))
lab, n = ndi.label(m)
sz = ndi.sum(m, lab, range(1, n + 1)) * PXA
keep = np.isin(lab, np.where(sz >= 15)[0] + 1)
lab2, n2 = ndi.label(keep)
g = gpd.GeoDataFrame([dict(pid=int(v), geometry=shape(s)) for s, v in
                      shapes(lab2.astype("int32"), mask=keep, transform=T) if v > 0], crs=3857).dissolve("pid").reset_index()
idx = ndi.labeled_comprehension
g["area_m2"] = (g.to_crs(32643).area).round(1)
g["h2018_mean"] = [round(float(v), 1) for v in ndi.mean(a18, lab2, g.pid)]
g["also_canopy_2017"] = [bool(v >= 3) for v in ndi.mean(a17, lab2, g.pid)]
zones = gpd.read_file(f"{R}/data/zones.gpkg").to_crs(3857)
g["zone"] = ""
for _, z in zones[zones.zone != "Whole campus"].iterrows():
    hit = g.intersects(z.geometry)
    g.loc[hit, "zone"] = g.loc[hit, "zone"].where(g.loc[hit, "zone"] == "", g.loc[hit, "zone"] + "; ") + z.zone
g.to_crs(32643).to_file(f"{R}/out/trees/cleared_patches.gpkg")

st = pd.read_csv(f"{R}/out/trees/zone_stats.csv")
cm = []
for _, z in zones.iterrows():
    zm = geometry_mask([z.geometry], (H, W), T, invert=True)
    cm.append(round(float((keep & zm).sum() * PXA), 0))
st["cleared_m2_2018_2026"] = cm
# rest of campus = outside every focus/housing zone
from shapely.ops import unary_union
people = unary_union(zones[zones.zone != "Whole campus"].geometry)
rest = zones[zones.zone == "Whole campus"].geometry.iloc[0].difference(people)
rm = geometry_mask([rest], (H, W), T, invert=True) & inside
st = st[st.zone != "Rest of campus (outside all zones)"]
st = pd.concat([st, pd.DataFrame([{"zone": "Rest of campus (outside all zones)", "area_ha": round(rm.sum() * PXA / 1e4, 2),
                                   "cleared_m2_2018_2026": round(float((keep & rm).sum() * PXA), 0)}])], ignore_index=True)
st["cleared_per_ha_m2"] = (st.cleared_m2_2018_2026 / st.area_ha).round(1)
st.to_csv(f"{R}/out/trees/zone_stats.csv", index=False)
print(f"{len(g)} cleared patches, {keep.sum() * PXA / 1e4:.2f} ha; biggest:")
print(g.sort_values("area_m2", ascending=False).head(12)[["pid", "area_m2", "h2018_mean", "also_canopy_2017", "zone"]].to_string(index=False))
print(st[["zone", "area_ha", "cleared_m2_2018_2026", "cleared_per_ha_m2"]].to_string(index=False))
