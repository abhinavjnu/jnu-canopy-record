"""Yearly Sentinel-2 L2A NDVI composites over JNU (Planetary Computer, no login).

Two seasons per year, so trees can be told apart from seasonal grass:
  wet  = 1 Oct - 15 Dec  (post-monsoon: everything green, low cloud)
  dry  = 1 Mar - 31 May  (grass dry/brown; trees, esp. ridge evergreens, stay green)
Canopy (proxy) = wet NDVI >= T_WET and dry NDVI >= T_DRY. Thresholds are a judgement
call; sensitivity is checked in stats.py.
Output: out/s2/ndvi_{season}_{year}.tif (10 m, EPSG:32643, AOI = campus + 300 m buffer)
"""
import sys
import numpy as np
import rioxarray  # noqa: F401  (.rio accessor)
import geopandas as gpd
import pystac_client, planetary_computer
from odc.stac import load

ROOT = str(__import__("pathlib").Path(__file__).resolve().parents[1])
aoi = gpd.read_file(f"{ROOT}/data/jnu_boundary.gpkg").to_crs(32643).buffer(300).to_crs(4326)
bbox = list(aoi.total_bounds)
cat = pystac_client.Client.open("https://planetarycomputer.microsoft.com/api/stac/v1",
                                modifier=planetary_computer.sign_inplace)
SEASONS = {"wet": ("10-01", "12-15", 0), "dry": ("03-01", "05-31", 1)}  # dry uses next year's spring
years = [int(y) for y in sys.argv[1:]] or list(range(2016, 2026))

for yr in years:
    for s, (a, b, off) in SEASONS.items():
        y = yr + off
        if y > 2026:
            continue
        items = list(cat.search(collections=["sentinel-2-l2a"], bbox=bbox,
                                datetime=f"{y}-{a}/{y}-{b}",
                                query={"eo:cloud_cover": {"lt": 40}}).items())
        if not items:
            print(yr, s, "no scenes"); continue
        # processing baseline >= 04.00 (incl. reprocessed pre-2022 scenes) carries a +1000
        # BOA offset; apply it per scene by baseline, not by date
        def pb(i):
            return float(i.properties.get("s2:processing_baseline", "0"))
        groups = [(g, off) for g, off in (([i for i in items if pb(i) < 4], 0),
                                          ([i for i in items if pb(i) >= 4], 1000)) if g]
        nd, oks = [], []
        for g, offv in groups:
            ds = load(g, bands=["B04", "B08", "SCL"], bbox=bbox, crs="EPSG:32643",
                      resolution=10, groupby="solar_day", chunks={}).compute()
            ok = ds.SCL.isin([4, 5, 6, 7])  # vegetation, bare, water, unclassified
            red = ds.B04.astype("float32") - offv; nir = ds.B08.astype("float32") - offv
            nd.append(((nir - red) / (nir + red)).where(ok & (red > 0) & (nir > 0)))
            oks.append(ok)
        import xarray as xr
        ndvi = xr.concat(nd, "time"); okall = xr.concat(oks, "time")
        med = ndvi.median("time")
        nvalid = okall.sum("time")
        med = med.where(nvalid >= 3)
        med.rio.write_crs(32643, inplace=True)
        out = f"{ROOT}/out/s2/ndvi_{s}_{yr}.tif"
        med.astype("float32").rio.to_raster(out, compress="deflate")
        print(yr, s, f"{len(items)} scenes, median valid obs {int(nvalid.median())}, "
              f"mean NDVI {float(med.mean()):.3f} -> {out}", flush=True)
