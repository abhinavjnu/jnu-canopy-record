"""Canopy loss inside JNU: BEFORE (seasons 2016-2018, i.e. Oct 2016 - May 2019)
vs AFTER (seasons 2023-2025, i.e. Oct 2023 - May 2026), Sentinel-2 10 m.

Season label Y: wet = Oct-Dec Y, dry = Mar-May Y+1.
Tree canopy proxy: dry-season NDVI (grass is brown then, trees mostly green) high.
Loss = canopy BEFORE, and both dry and wet NDVI fell clearly more than the campus-wide
change (de-trended, so a wet or dry year does not show up as loss/gain), patch >= 3 px.
Outputs: out/change/*.tif, out/change/loss_patches.gpkg, printed stats.
"""
import numpy as np, rasterio, geopandas as gpd
from rasterio.features import shapes, geometry_mask
from scipy import ndimage
from shapely.geometry import shape

R = str(__import__("pathlib").Path(__file__).resolve().parents[1])
BEFORE, AFTER = [2016, 2017, 2018], [2023, 2024, 2025]
T_CANOPY, D_DRY, D_WET, MIN_PX = 0.40, -0.15, -0.10, 3


def stack(season, yrs):
    arrs = []
    for y in yrs:
        with rasterio.open(f"{R}/out/s2/ndvi_{season}_{y}.tif") as r:
            arrs.append(r.read(1)); prof = r.profile
    return np.nanmedian(np.stack(arrs), 0), prof


bd, prof = stack("dry", BEFORE); ad, _ = stack("dry", AFTER)
bw, _ = stack("wet", BEFORE); aw, _ = stack("wet", AFTER)
campus = gpd.read_file(f"{R}/data/jnu_boundary.gpkg").to_crs(32643)
inside = geometry_mask(campus.geometry, out_shape=bd.shape, transform=prof["transform"], invert=True)
px_ha = 100 / 1e4

veg = inside & (bd >= 0.25)
off_dry = np.nanmedian((ad - bd)[veg]); off_wet = np.nanmedian((aw - bw)[veg])
ddry = (ad - bd) - off_dry; dwet = (aw - bw) - off_wet

can_b = bd >= T_CANOPY; can_a = ad >= T_CANOPY
cand = inside & can_b & (ddry <= D_DRY) & (dwet <= D_WET)
lab, n = ndimage.label(cand, structure=np.ones((3, 3)))
sizes = ndimage.sum(cand, lab, range(1, n + 1))
keep = np.isin(lab, np.where(sizes >= MIN_PX)[0] + 1)
gain = inside & ~can_b & can_a & (ddry >= -D_DRY)

prof.update(dtype="float32", nodata=np.nan, compress="deflate")
import os; os.makedirs(f"{R}/out/change", exist_ok=True)
for name, a in [("ndvi_dry_before", bd), ("ndvi_dry_after", ad), ("d_dry_detrended", ddry),
                ("d_wet_detrended", dwet)]:
    with rasterio.open(f"{R}/out/change/{name}.tif", "w", **prof) as w:
        w.write(a.astype("float32"), 1)
cls = np.zeros(bd.shape, "uint8"); cls[inside & can_b] = 1; cls[keep] = 2; cls[gain] = 3
p8 = {**prof, "dtype": "uint8", "nodata": 0}
with rasterio.open(f"{R}/out/change/canopy_change_class.tif", "w", **p8) as w:
    w.write(cls, 1)  # 1 stable canopy, 2 loss, 3 gain

polys = [dict(geometry=shape(g)) for g, v in shapes(keep.astype("uint8"), mask=keep,
                                                     transform=prof["transform"]) if v == 1]
gp = gpd.GeoDataFrame(polys, crs=32643)
if len(gp):
    gp["area_m2"] = gp.area.round()
    gp["dry_drop"] = [float(np.nanmean(ddry[geometry_mask([g], bd.shape, prof["transform"], invert=True)]))
                      for g in gp.geometry]
    gp = gp.sort_values("area_m2", ascending=False).reset_index(drop=True)
    gp["patch_id"] = gp.index + 1
    c = gp.to_crs(4326).geometry.centroid
    gp["lon"], gp["lat"] = c.x.round(5), c.y.round(5)
gp.to_file(f"{R}/out/change/loss_patches.gpkg")

print(f"campus offset (after-before median): dry {off_dry:+.3f}  wet {off_wet:+.3f}")
print(f"canopy BEFORE {(inside & can_b).sum() * px_ha:.1f} ha   AFTER {(inside & can_a).sum() * px_ha:.1f} ha")
print(f"detected LOSS {keep.sum() * px_ha:.2f} ha in {len(gp)} patches; GAIN {gain.sum() * px_ha:.2f} ha")
for ts in [0.35, 0.45]:
    print(f"  sensitivity T_CANOPY={ts}: before {(inside & (bd >= ts)).sum() * px_ha:.1f} ha, "
          f"after {(inside & (ad >= ts)).sum() * px_ha:.1f} ha")
print(gp.head(15)[["patch_id", "area_m2", "dry_drop", "lat", "lon"]].to_string(index=False))
