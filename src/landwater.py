import argparse, os
import numpy as np
from rasterio.features import rasterize
from rasterio.transform import from_origin
from parse import load_points
from osm import fetch_layers
from mesh import heightmap_solid

p = argparse.ArgumentParser()
p.add_argument("gpx")
p.add_argument("--size", type=float, default=200, help="longest side in mm")
p.add_argument("--base", type=float, default=2, help="thickness under water, mm")
p.add_argument("--water-depth", type=float, default=1, help="land above water, mm")
p.add_argument("--exag", type=float, default=0, help="terrain on land (0 = flat)")
args = p.parse_args()

# Terrain grid from step 3 (run terrain.py on the same GPX first!)
data = np.load("output/terrain.npz")
GX, GY, Z = data["GX"], data["GY"], data["Z"]
res = GX[0, 1] - GX[0, 0]
grid_tf = from_origin(GX.min() - res / 2, GY.max() + res / 2, res, res)

# 1) Sea: anything at or below ~0.5 m in the terrain data
water = Z <= 0.5

# 2) Lakes/rivers from OpenStreetMap, "painted" onto the same grid
layers, _ = fetch_layers(load_points(args.gpx))
if "water" in layers:
    polys = [g for g in layers["water"].geometry
             if g.geom_type in ("Polygon", "MultiPolygon")]
    if polys:
        water |= rasterize(polys, out_shape=Z.shape, transform=grid_tf,
                           fill=0, default_value=1).astype(bool)

print(f"Water: {water.mean() * 100:.0f}% of the area")

# Heights in mm
scale = args.size / max(GX.max() - GX.min(), GY.max() - GY.min())
land = args.base + args.water_depth + np.maximum(Z, 0) * scale * args.exag
Zmm = np.where(water, args.base, land)

mesh = heightmap_solid(GX, GY, Zmm, scale)
print(f"Size: {mesh.extents.round(1)} mm, watertight: {mesh.is_watertight}")
os.makedirs("output", exist_ok=True)
mesh.export("output/landwater.stl")
print("Saved output/landwater.stl")