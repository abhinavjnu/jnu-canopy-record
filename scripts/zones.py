"""Focus zones for tree-level analysis -> data/zones.gpkg (EPSG:32643), data/osm_roads.gpkg.
Zones come from OSM plus places named by campus residents (admin parking near the Kaveri water tank, KC market,
wardens' flats near hostels, staff/faculty quarters, roadsides). Edit/redraw in QGIS if a zone is off.
"""
import json, geopandas as gpd, pandas as pd
from shapely.geometry import Point, LineString, Polygon, MultiPoint
from shapely.ops import unary_union

R = str(__import__("pathlib").Path(__file__).resolve().parents[1])
campus = gpd.read_file(f"{R}/data/jnu_boundary.gpkg").to_crs(32643).geometry.iloc[0]
P = lambda lon, lat: gpd.GeoSeries([Point(lon, lat)], crs=4326).to_crs(32643).iloc[0]

# OSM named features
names = json.load(open(f"{R}/data/osm_names.json"))["elements"]
lu = gpd.read_file(f"{R}/data/osm_landuse.gpkg").to_crs(32643)
bld = gpd.read_file(f"{R}/data/osm_buildings.gpkg").to_crs(32643)

zones = []
# 1. Admin parking area: Kaveri hostel, Kaveri water tank, Administrative building
pts = [P(77.16686, 28.54513), P(77.16788, 28.54382), P(77.16663, 28.54244)]
zones.append(("Admin block / Kaveri water tank", MultiPoint(pts).convex_hull.buffer(70)))
# 2. KC market
zones.append(("KC Market", P(77.16706, 28.54853).buffer(130)))
# 3. Staff / faculty quarters = OSM residential landuse inside campus
res = lu[(lu["type"] == "residential") & lu.intersects(campus)]
rel = json.load(open(f"{R}/data/osm_staffq_rel.json"))["elements"][0]  # 'Staff Quarters, JNU' buildings
sq = [gpd.GeoSeries([Polygon([(g["lon"], g["lat"]) for g in mb["geometry"]])], crs=4326).to_crs(32643).iloc[0]
      for mb in rel["members"]]
zones.append(("Staff quarters mapped in OSM (+40 m)",
              unary_union(list(res.geometry) + sq).buffer(40).intersection(campus)))
# 4. Hostel surroundings (wardens' flats sit next to hostels)
hostel_pts = [P(x.get("center", x)["lon"], x.get("center", x)["lat"]) for x in names
              if "hostel" in x["tags"].get("name", "").lower() and "iit" not in x["tags"].get("name", "").lower()
              and x["type"] != "relation" or (x["type"] == "relation" and "Hostel" in x["tags"].get("name", "")
                                              and x["tags"].get("building"))]
hostel_pts = [p for p in hostel_pts if campus.contains(p)]
zones.append(("Hostels + wardens' flats (120 m around hostels)", unary_union([p.buffer(120) for p in hostel_pts]).intersection(campus)))

z = gpd.GeoDataFrame({"zone": [a for a, _ in zones]}, geometry=[g for _, g in zones], crs=32643)

# 5. Roadside strip: 3-15 m from centre line of drivable roads inside campus
rd = json.load(open(f"{R}/data/osm_roads.json"))["elements"]
rows = [dict(osm_id=x["id"], highway=x["tags"].get("highway"), name=x["tags"].get("name"),
             geometry=LineString([(g["lon"], g["lat"]) for g in x["geometry"]]))
        for x in rd if "highway" in x["tags"] and len(x["geometry"]) > 1]
roads = gpd.GeoDataFrame(rows, crs=4326).to_crs(32643)
roads.to_file(f"{R}/data/osm_roads.gpkg")
drive = roads[roads.highway.isin(["primary", "secondary", "tertiary", "residential", "service", "living_street",
                                   "unclassified", "primary_link", "secondary_link", "tertiary_link"])]
drive = drive[drive.intersects(campus)]
lines = unary_union(drive.geometry)
strip = lines.buffer(15).difference(lines.buffer(3)).intersection(campus)
z = pd.concat([z, gpd.GeoDataFrame({"zone": ["Roadside strip (3-15 m from road centre)"]}, geometry=[strip], crs=32643)])
z = pd.concat([z, gpd.GeoDataFrame({"zone": ["Whole campus"]}, geometry=[campus], crs=32643)])
# 6. User / checked housing zones (data/user_zones.gpkg; edit in QGIS) + their union
uz = gpd.read_file(f"{R}/data/user_zones.gpkg").to_crs(32643)
uz = uz[uz.geometry.notna() & uz.zone.notna()]
if len(uz):
    uz = uz.assign(geometry=uz.geometry.intersection(campus))[["zone", "geometry"]]
    z = pd.concat([z, uz, gpd.GeoDataFrame({"zone": ["All housing clusters"]},
                                           geometry=[unary_union(uz.geometry)], crs=32643)])
z["area_ha"] = (z.area / 1e4).round(2)
z.to_file(f"{R}/data/zones.gpkg")
print(z[["zone", "area_ha"]].to_string(index=False)); print("hostels used:", len(hostel_pts))
