import argparse, os
import numpy as np
import trimesh
from shapely.geometry import LineString
from rasterio.features import rasterize
from rasterio.transform import from_origin
from parse import load_points
from osm import fetch_layers
from mesh import heightmap_solid
from shapely.geometry import box
from shapely.affinity import affine_transform
from pyproj import Transformer
from shapely.ops import unary_union

import math

p = argparse.ArgumentParser()
p.add_argument("gpx")
p.add_argument("--size", type=float, default=140, help="side length in mm")
p.add_argument("--base", type=float, default=2, help="thickness under water, mm")
p.add_argument("--water-depth", type=float, default=1, help="land above water, mm")
p.add_argument("--exag", type=float, default=0, help="terrain on land (0 = flat)")
p.add_argument("--route-width", type=float, default=1.2, help="mm")
p.add_argument("--route-height", type=float, default=1.0, help="mm above land")
p.add_argument("--buildings", action="store_true", help="add houses")
p.add_argument("--building-exag", type=float, default=3, help="height multiplier")
p.add_argument("--roads", action="store_true", help="add roads")
p.add_argument("--road-height", type=float, default=0.4, help="mm above land")
args = p.parse_args()

data = np.load("output/terrain.npz")
GX, GY, Z, route = data["GX"], data["GY"], data["Z"], data["route"]
res = GX[0, 1] - GX[0, 0]
grid_tf = from_origin(GX.min() - res / 2, GY.max() + res / 2, res, res)
scale = args.size / max(GX.max() - GX.min(), GY.max() - GY.min())   # mm per metre

# --- Land and water ---
water = Z <= 0.5
from project import project
_, crs = project(load_points(args.gpx))
to_ll = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
lon0, lat0 = to_ll.transform(GX.min(), GY.min())
lon1, lat1 = to_ll.transform(GX.max(), GY.max())
layers, _ = fetch_layers(load_points(args.gpx), bbox=(lon0, lat0, lon1, lat1))
if "water" in layers:
    polys = [g for g in layers["water"].geometry
             if g.geom_type in ("Polygon", "MultiPolygon")]
    if polys:
        water |= rasterize(polys, out_shape=Z.shape, transform=grid_tf,
                           fill=0, default_value=1).astype(bool)

land = args.base + args.water_depth + np.maximum(Z, 0) * scale * args.exag
Zmm = np.where(water, args.base, land)
terrain = heightmap_solid(GX, GY, Zmm, scale)

# --- Route: a thick line, from water level up to above the highest land ---
pts_mm = [((x - GX.min()) * scale, (y - GY.min()) * scale) for x, y, _ in route]
outline = LineString(pts_mm).buffer(args.route_width / 2)
bottom = args.base
top = Zmm.max() + args.route_height
route_mesh = trimesh.creation.extrude_polygon(outline, top - bottom)
route_mesh.apply_translation([0, 0, bottom])

# Cut the route out of the terrain so the two parts don't overlap
terrain = terrain.difference(route_mesh)

print(f"Terrain: {terrain.extents.round(1)} mm, watertight: {terrain.is_watertight}")
print(f"Route:   watertight: {route_mesh.is_watertight}")

# --- Buildings ---
def height_m(row):
    for key, mult in (("height", 1), ("building:levels", 3)):
        try:
            v = float(str(row.get(key)).replace("m", "").strip()) * mult
            if math.isfinite(v) and v > 0:
                return v
        except ValueError:
            pass
    return 9.0                                      # guess: ~3 floors

to_mm = [scale, 0, 0, scale, -GX.min() * scale, -GY.min() * scale]
square = box(0, 0, args.size, args.size)
land_top = args.base + args.water_depth

houses = []
if args.buildings and "buildings" in layers:
    for _, row in layers["buildings"].iterrows():
        g = row.geometry
        if g.geom_type not in ("Polygon", "MultiPolygon"):
            continue
        g = affine_transform(g, to_mm).intersection(square).difference(outline)
        if g.is_empty or g.area < 0.3:              # skip tiny sheds
            continue
        h = np.clip(height_m(row) * scale * args.building_exag, 0.6, 4.0)
        for part in getattr(g, "geoms", [g]):
            if part.geom_type != "Polygon" or part.area < 0.3:
                continue
            m = trimesh.creation.extrude_polygon(part, h)
            m.apply_translation([0, 0, land_top - 0.01])
            houses.append(m)
    print(f"Buildings: {len(houses)}")

# --- Roads ---
ROAD_WIDTH = {                     # mm on the print
    "primary": 1.2, "secondary": 1.0, "tertiary": 0.9,
    "residential": 0.7, "unclassified": 0.7, "service": 0.5,
    "footway": 0.5, "path": 0.5,
}

road_mesh = None
if args.roads and "roads" in layers:
    shapes = []
    for _, row in layers["roads"].iterrows():
        g = row.geometry
        if g.geom_type not in ("LineString", "MultiLineString"):
            continue
        w = ROAD_WIDTH.get(row.get("highway"), 0.5)
        shapes.append(affine_transform(g, to_mm).buffer(w / 2))

    roads = unary_union(shapes).intersection(square).difference(outline)
    if houses:   # keep roads out from under buildings
        roads = roads.difference(unary_union(
            [affine_transform(g, to_mm) for g in layers["buildings"].geometry
             if g.geom_type in ("Polygon", "MultiPolygon")]))

    parts = []
    for part in getattr(roads, "geoms", [roads]):
        if part.geom_type == "Polygon" and part.area > 0.2:
            m = trimesh.creation.extrude_polygon(part, args.road_height)
            m.apply_translation([0, 0, land_top - 0.01])
            parts.append(m)
    if parts:
        road_mesh = trimesh.util.concatenate(parts)
        print(f"Roads: {len(parts)} pieces")

scene = trimesh.Scene()
scene.add_geometry(terrain, node_name="terrain")
scene.add_geometry(route_mesh, node_name="route")
if houses:
    scene.add_geometry(trimesh.util.concatenate(houses), node_name="buildings")
if houses:
    print("Buildings bounds:", trimesh.util.concatenate(houses).bounds.round(1))
if road_mesh is not None:
    scene.add_geometry(road_mesh, node_name="roads")
os.makedirs("output", exist_ok=True)
scene.export("output/race.3mf")
print("Saved output/race.3mf")