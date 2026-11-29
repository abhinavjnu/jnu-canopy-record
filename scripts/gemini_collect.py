"""Collect Gemini chip labels (out/gemini/*.txt) into a map layer.
x, y (metres E/N of chip centre, 2026-03 frame) -> lat/lon. Writes out/gemini/changes.gpkg
(points + circles of size_m), out/gemini/changes.csv, and prints a summary by place and type.
"""
import glob, json, math, os, re
import pandas as pd, geopandas as gpd
from shapely.geometry import Point

R = str(__import__("pathlib").Path(__file__).resolve().parents[1])
plan = pd.read_csv(f"{R}/out/trees/chip_plan.csv").set_index("chip")
rows, bad = [], []
for f in sorted(glob.glob(f"{R}/out/gemini/*.txt")):
    chip = os.path.basename(f)[:-4]
    if chip not in plan.index:
        continue
    txt = open(f).read()
    m = re.findall(r"```json\s*(.*?)```", txt, re.S)
    if not m:
        bad.append(chip); continue
    try:
        items = json.loads(m[-1])
    except Exception:
        bad.append(chip); continue
    c = plan.loc[chip]
    for it in items:
        try:
            x, y = float(it["x"]), float(it["y"])
        except Exception:
            continue
        lat = c.lat + y / 111320.0; lon = c.lon + x / (111320.0 * math.cos(math.radians(c.lat)))
        rows.append(dict(chip=chip, kind=c.kind, place=c.label, change=it.get("type"), confidence=it.get("confidence"),
                         size_m=float(it.get("size_m") or 5), note=it.get("note", ""), x_m=x, y_m=y,
                         lat=round(lat, 6), lon=round(lon, 6), chip_png=f"out/trees/chips/ai/{chip}.png",
                         geometry=Point(lon, lat)))
g = gpd.GeoDataFrame(rows, crs=4326)
g.drop(columns="geometry").to_csv(f"{R}/out/gemini/changes.csv", index=False)
gp = g.to_crs(32643); gp["geometry"] = gp.apply(lambda r: r.geometry.buffer(max(r.size_m / 2, 1.5)), axis=1)
gp.to_file(f"{R}/out/gemini/changes.gpkg", layer="areas"); g.to_crs(32643).to_file(f"{R}/out/gemini/changes.gpkg", layer="points")
print(f"chips parsed {g.chip.nunique()} / {len(plan)}; unparsed: {bad}")
real = g[g["change"] != "cannot_tell"]
print(pd.crosstab(real["change"], real.confidence, margins=True).to_string())
hm = real[real.confidence.isin(["high", "medium"]) & (real["change"] != "vegetation_gain")]
print("\nhigh+medium losses by kind:\n", pd.crosstab(hm.kind, hm["change"], margins=True).to_string())
