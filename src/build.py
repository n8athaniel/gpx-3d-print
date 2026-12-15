import argparse, math, os
import numpy as np
import trimesh
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath
from pyproj import Transformer
from rasterio.features import rasterize, shapes
from rasterio.transform import from_origin
from scipy.ndimage import gaussian_filter
from shapely.affinity import affine_transform, translate, scale as shp_scale
from shapely.geometry import LineString, Polygon, box, shape
from shapely.ops import unary_union

from parse import load_points, stats_text
from project import project
from osm import fetch_layers
from mesh import heightmap_solid

# ---------- Options ----------
p = argparse.ArgumentParser()
p.add_argument("gpx")
p.add_argument("--size", type=float, default=140, help="total side length in mm")
p.add_argument("--base", type=float, default=4, help="thickness under water, mm")
p.add_argument("--water-depth", type=float, default=1, help="land above water, mm")
p.add_argument("--water-skin", type=float, default=0.6, help="water layer thickness, mm")
p.add_argument("--smooth", type=float, default=2, help="coastline smoothing (0 = off)")
p.add_argument("--exag", type=float, default=0, help="terrain on land (0 = flat)")
p.add_argument("--route-width", type=float, default=1.2, help="mm")
p.add_argument("--route-height", type=float, default=1.0, help="mm above land")
p.add_argument("--buildings", action="store_true", help="add houses")
p.add_argument("--building-exag", type=float, default=3, help="height multiplier")
p.add_argument("--roads", action="store_true", help="add roads")
p.add_argument("--road-height", type=float, default=0.4, help="mm above land")
p.add_argument("--frame", action="store_true", help="add a frame with text")
p.add_argument("--frame-width", type=float, default=3, help="mm")
p.add_argument("--text-band", type=float, default=12, help="mm of room for text")
p.add_argument("--title", default="", help="big text, e.g. race name")
p.add_argument("--subtitle", default=None, help="small text (default: distance, time, date)")
p.add_argument("--privacy", type=float, default=0, help="hide first/last N metres of the route")
p.add_argument("--magnets", action="store_true", help="magnet holes in the back")
p.add_argument("--magnet-d", type=float, default=8, help="magnet diameter, mm")
p.add_argument("--magnet-h", type=float, default=2, help="magnet thickness, mm")
args = p.parse_args()

# ---------- Layout: with a frame, the map shrinks so the total stays --size ----------
fw = args.frame_width if args.frame else 0
band = args.text_band if args.frame else 0
map_size = args.size - 2 * fw - band
side = (args.size - map_size) / 2                   # frame width left/right

# ---------- Grid and scale ----------
data = np.load("output/terrain.npz")
GX, GY, Z, route = data["GX"], data["GY"], data["Z"], data["route"]
# Privacy: drop the first and last N metres so start/finish (e.g. home) isn't shown
if args.privacy > 0:
    step = np.hypot(np.diff(route[:, 0]), np.diff(route[:, 1]))
    dist = np.concatenate([[0], np.cumsum(step)])
    keep = (dist >= args.privacy) & (dist <= dist[-1] - args.privacy)
    if keep.sum() < 2:
        raise SystemExit("Route is too short for that privacy distance.")
    route = route[keep]
    print(f"Privacy:   hid {args.privacy:.0f} m at each end")
res = GX[0, 1] - GX[0, 0]
grid_tf = from_origin(GX.min() - res / 2, GY.max() + res / 2, res, res)
scale = map_size / max(GX.max() - GX.min(), GY.max() - GY.min())   # mm per metre
to_mm = [scale, 0, 0, scale, -GX.min() * scale, -GY.min() * scale]
square = box(0, 0, map_size, map_size)
land_top = args.base + args.water_depth

# ---------- OpenStreetMap data for the whole square ----------
points = load_points(args.gpx)
_, crs = project(points)
to_ll = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
lon0, lat0 = to_ll.transform(GX.min(), GY.min())
lon1, lat1 = to_ll.transform(GX.max(), GY.max())
layers, _ = fetch_layers(points, bbox=(lon0, lat0, lon1, lat1))

# ---------- Where is water? ----------
water = Z <= 0.5
if "water" in layers:
    polys = [g for g in layers["water"].geometry
             if g.geom_type in ("Polygon", "MultiPolygon")]
    if polys:
        water |= rasterize(polys, out_shape=Z.shape, transform=grid_tf,
                           fill=0, default_value=1).astype(bool)

# Smooth the coastline: blur the water mask, then cut it at 50 %
if args.smooth > 0:
    water = gaussian_filter(water.astype(float), sigma=args.smooth) > 0.5

# ---------- Terrain (lowered where water goes) ----------
skin = min(args.water_skin, args.base - 0.4)
land = land_top + np.maximum(Z, 0) * scale * args.exag
Zmm = np.where(water, args.base - skin, land)
terrain = heightmap_solid(GX, GY, Zmm, scale)

# ---------- Route ----------
pts_mm = [((x - GX.min()) * scale, (y - GY.min()) * scale) for x, y, _ in route]
outline = LineString(pts_mm).buffer(args.route_width / 2)
bottom = args.base - skin
top = Zmm.max() + args.route_height
route_mesh = trimesh.creation.extrude_polygon(outline, top - bottom)
route_mesh.apply_translation([0, 0, bottom])
terrain = terrain.difference(route_mesh)

# Magnet holes in the bottom, one near each corner
if args.magnets:
    hole_d = args.magnet_d + 0.3            # a little slack so the magnet fits
    hole_h = args.magnet_h + 0.2
    if args.base - skin - hole_h < 0.8:
        print("Warning: base is thin for these magnets, try --base 4")
    inset = 12
    for x, y in [(inset, inset), (map_size - inset, inset),
                 (inset, map_size - inset), (map_size - inset, map_size - inset)]:
        hole = trimesh.creation.cylinder(radius=hole_d / 2, height=hole_h * 2, sections=48)
        hole.apply_translation([x, y, 0])   # centred at z=0, so it cuts 0 → hole_h
        terrain = terrain.difference(hole)
    print(f"Magnets:   4 holes, {hole_d:.1f} mm wide, {hole_h:.1f} mm deep")

# ---------- Water part ----------
water_mesh = None
water_polys = [shape(geom) for geom, val in
               shapes(water.astype("uint8"), mask=water, transform=grid_tf) if val == 1]
if water_polys:
    water_shape = affine_transform(unary_union(water_polys), to_mm)
    water_shape = water_shape.buffer(0.3).buffer(-0.3).simplify(0.1)
    water_shape = water_shape.intersection(square).difference(outline)
    parts = []
    for part in getattr(water_shape, "geoms", [water_shape]):
        if part.geom_type == "Polygon" and part.area > 0.2:
            m = trimesh.creation.extrude_polygon(part, skin)
            m.apply_translation([0, 0, args.base - skin])
            parts.append(m)
    if parts:
        water_mesh = trimesh.util.concatenate(parts)
        print(f"Water:     {len(parts)} areas")

# ---------- Buildings ----------
def height_m(row):
    for key, mult in (("height", 1), ("building:levels", 3)):
        try:
            v = float(str(row.get(key)).replace("m", "").strip()) * mult
            if math.isfinite(v) and v > 0:
                return v
        except ValueError:
            pass
    return 9.0

houses = []
if args.buildings and "buildings" in layers:
    for _, row in layers["buildings"].iterrows():
        g = row.geometry
        if g.geom_type not in ("Polygon", "MultiPolygon"):
            continue
        g = affine_transform(g, to_mm).intersection(square).difference(outline)
        if g.is_empty:
            continue
        h = np.clip(height_m(row) * scale * args.building_exag, 0.6, 4.0)
        for part in getattr(g, "geoms", [g]):
            if part.geom_type != "Polygon" or part.area < 0.3:
                continue
            m = trimesh.creation.extrude_polygon(part, h)
            m.apply_translation([0, 0, land_top - 0.01])
            houses.append(m)
    print(f"Buildings: {len(houses)}")

# ---------- Roads ----------
ROAD_WIDTH = {
    "primary": 1.2, "secondary": 1.0, "tertiary": 0.9,
    "residential": 0.7, "unclassified": 0.7, "service": 0.5,
    "footway": 0.5, "path": 0.5,
}

road_mesh = None
if args.roads and "roads" in layers:
    road_shapes = []
    for _, row in layers["roads"].iterrows():
        g = row.geometry
        if g.geom_type not in ("LineString", "MultiLineString"):
            continue
        w = ROAD_WIDTH.get(row.get("highway"), 0.5)
        road_shapes.append(affine_transform(g, to_mm).buffer(w / 2))

    roads = unary_union(road_shapes).intersection(square).difference(outline)
    if houses:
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
        print(f"Roads:     {len(parts)} pieces")

# ---------- Frame and text ----------
def text_shape(text, height, cx, cy, max_width):
    font = FontProperties(family="DejaVu Sans", weight="bold")
    tp = TextPath((0, 0), text, size=1, prop=font)
    shp = Polygon()
    for ring in tp.to_polygons():
        if len(ring) >= 3:
            shp = shp.symmetric_difference(Polygon(ring).buffer(0))
    minx, miny, maxx, maxy = shp.bounds
    k = min(height / (maxy - miny), max_width / (maxx - minx))
    shp = shp_scale(shp, k, k, origin=(0, 0))
    minx, miny, maxx, maxy = shp.bounds
    return translate(shp, cx - (minx + maxx) / 2, cy - (miny + maxy) / 2)

frame_mesh = text_mesh = None
if args.frame:
    frame_h = land_top + 1.0
    outer = box(-side, -fw - band, map_size + side, map_size + fw)
    frame_mesh = trimesh.creation.extrude_polygon(outer.difference(square), frame_h)

    subtitle = args.subtitle if args.subtitle is not None else stats_text(args.gpx)
    cx = map_size / 2
    texts = []
    if args.title:
        texts.append(text_shape(args.title, 5, cx, -band * 0.38, args.size - 10))
    if subtitle:
        texts.append(text_shape(subtitle, 3, cx, -band * 0.80, args.size - 10))

    parts = []
    for t in texts:
        for part in getattr(t, "geoms", [t]):
            if part.geom_type == "Polygon" and part.area > 0.05:
                m = trimesh.creation.extrude_polygon(part, 0.6)
                m.apply_translation([0, 0, frame_h - 0.01])
                parts.append(m)
    if parts:
        text_mesh = trimesh.util.concatenate(parts)
    w, h = outer.bounds[2] - outer.bounds[0], outer.bounds[3] - outer.bounds[1]
    print(f"Frame:     {w:.0f} x {h:.0f} mm total, map {map_size:.0f} mm")
    print(f"Subtitle:  {subtitle}")

# ---------- Save ----------
print(f"Terrain:   {terrain.extents.round(1)} mm, watertight: {terrain.is_watertight}")

scene = trimesh.Scene()
scene.add_geometry(terrain, node_name="terrain")
scene.add_geometry(route_mesh, node_name="route")
for mesh, name in ((water_mesh, "water"), (road_mesh, "roads"),
                   (frame_mesh, "frame"), (text_mesh, "text")):
    if mesh is not None:
        scene.add_geometry(mesh, node_name=name)
if houses:
    scene.add_geometry(trimesh.util.concatenate(houses), node_name="buildings")

os.makedirs("output", exist_ok=True)
scene.export("output/race.3mf")
print("Saved output/race.3mf")