"""Candidate housing clusters from Microsoft ML building footprints (2026 release).
Drops footprints overlapping OSM-named non-residential buildings (schools, hostels, library, ...),
clusters the rest (single-linkage, 30 m gap), keeps clusters with >= 4 buildings,
zone = union of buildings buffered 25 m, clipped to campus.
Writes data/housing_candidates.gpkg and out/trees/chips/housing_candidates.png (IDs on 2026 imagery).
"""
import io, math, json, urllib.request, concurrent.futures as cf
import numpy as np, geopandas as gpd
from shapely.ops import unary_union
from PIL import Image
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

R = str(__import__("pathlib").Path(__file__).resolve().parents[1])
campus = gpd.read_file(f"{R}/data/jnu_boundary.gpkg").to_crs(32643).geometry.iloc[0]
ms = gpd.read_file(f"{R}/data/ms_buildings.gpkg").to_crs(32643)
ms = ms[ms.intersects(campus) & (ms.area_m2 >= 40)].copy()
osm = gpd.read_file(f"{R}/data/osm_buildings.gpkg").to_crs(32643)
nonres = osm[osm.name.notna() & ~osm.name.str.contains("Quarter|Staff|Flat|Residen", case=False, na=False)]
nr = unary_union(nonres.buffer(8).geometry)
ms["nonres"] = ms.intersects(nr)
res = ms[~ms.nonres].copy()

# single-linkage clustering by 30 m buffer overlap
blobs = unary_union(res.buffer(15).geometry)
blobs = list(getattr(blobs, "geoms", [blobs]))
res["cl"] = -1
for i, bl in enumerate(blobs):
    res.loc[res.intersects(bl), "cl"] = i
rows = []
for i, grp in res.groupby("cl"):
    if len(grp) < 4:
        continue
    z = unary_union(grp.buffer(25).geometry).intersection(campus)
    rows.append(dict(n_bldg=len(grp), bldg_area=int(grp.area_m2.sum()), mean_bldg=int(grp.area_m2.mean()), geometry=z))
hc = gpd.GeoDataFrame(rows, crs=32643).sort_values("n_bldg", ascending=False).reset_index(drop=True)
hc["cid"] = hc.index + 1
c = hc.to_crs(4326).geometry.representative_point(); hc["lat"] = c.y.round(5); hc["lon"] = c.x.round(5)
hc["area_ha"] = (hc.area / 1e4).round(2)
hc.to_file(f"{R}/data/housing_candidates.gpkg")
print(hc[["cid", "n_bldg", "mean_bldg", "area_ha", "lat", "lon"]].to_string(index=False))

# overview on 2026 imagery, zoom 17
wb = json.load(open(f"{R}/data/wayback.json")); url = wb["22869"]["itemURL"]; Z = 17
def px(lo, la):
    n = 256 * 2 ** Z; return (lo + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * n
cb = gpd.GeoSeries([campus], crs=32643).to_crs(4326).total_bounds
x0, y1 = px(cb[0], cb[1]); x1, y0 = px(cb[2], cb[3]); x0 -= 30; y0 -= 30; x1 += 30; y1 += 30
tx0, ty0, tx1, ty1 = int(x0 // 256), int(y0 // 256), int(x1 // 256), int(y1 // 256)
img = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256))
def get(t):
    return t, urllib.request.urlopen(url.format(level=Z, row=t[1], col=t[0]), timeout=30).read()
with cf.ThreadPoolExecutor(12) as ex:
    for (tx, ty), b in ex.map(get, [(a, b) for a in range(tx0, tx1 + 1) for b in range(ty0, ty1 + 1)]):
        img.paste(Image.open(io.BytesIO(b)).convert("RGB"), ((tx - tx0) * 256, (ty - ty0) * 256))
img = img.crop((int(x0 - tx0 * 256), int(y0 - ty0 * 256), int(x1 - tx0 * 256), int(y1 - ty0 * 256)))
fig, ax = plt.subplots(figsize=(14, 16)); ax.imshow(img)
def draw(g, **kw):
    for p in getattr(g, "geoms", [g]):
        xs, ys = zip(*[px(*q) for q in p.exterior.coords]); ax.plot(np.array(xs) - x0, np.array(ys) - y0, **kw)
for g in gpd.GeoSeries(nonres.geometry, crs=32643).to_crs(4326):
    draw(g, color="white", lw=0.8)
for _, r in hc.to_crs(4326).iterrows():
    draw(r.geometry, color="cyan", lw=1.4)
    X, Y = px(r.lon, r.lat)
    ax.text(X - x0, Y - y0, str(r.cid), color="black", fontsize=10, weight="bold", ha="center", va="center",
            bbox=dict(boxstyle="round,pad=0.15", fc="yellow", alpha=0.85))
ax.axis("off"); ax.set_title("Candidate building clusters (cyan, numbered); white = OSM-named non-residential")
fig.tight_layout(); fig.savefig(f"{R}/out/trees/chips/housing_candidates.png", dpi=80)
