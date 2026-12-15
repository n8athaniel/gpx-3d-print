import math, os, sys
import numpy as np
import rasterio
from rasterio.merge import merge
from rasterio.transform import rowcol
from pyproj import Transformer
import matplotlib.pyplot as plt
from parse import load_points
from project import project

BASE = "https://copernicus-dem-30m.s3.amazonaws.com"


def tile_url(lat, lon):
    """Copernicus tiles are 1x1 degree, named by their south-west corner."""
    ns = "N" if lat >= 0 else "S"
    ew = "E" if lon >= 0 else "W"
    name = f"Copernicus_DSM_COG_10_{ns}{abs(lat):02d}_00_{ew}{abs(lon):03d}_00_DEM"
    return f"/vsicurl/{BASE}/{name}/{name}.tif"


def fetch_dem(lat_min, lat_max, lon_min, lon_max):
    """Download only the area we need (COG files allow partial reads)."""
    urls = [tile_url(la, lo)
            for la in range(math.floor(lat_min), math.floor(lat_max) + 1)
            for lo in range(math.floor(lon_min), math.floor(lon_max) + 1)]
    srcs = [rasterio.open(u) for u in urls]
    dem, transform = merge(srcs, bounds=(lon_min, lat_min, lon_max, lat_max))
    for s in srcs:
        s.close()
    return dem[0], transform


def terrain_grid(points, margin=200, res=10):
    """Return a regular grid in metres (GX, GY) with heights Z around the route."""
    xy, crs = project(points)
    xs = [p[0] for p in xy]
    ys = [p[1] for p in xy]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    half = max(max(xs) - min(xs), max(ys) - min(ys)) / 2 + margin
    x0, x1 = cx - half, cx + half
    y0, y1 = cy - half, cy + half

    gx = np.arange(x0, x1, res)
    gy = np.arange(y1, y0, -res)          # north to south, like an image
    GX, GY = np.meshgrid(gx, gy)

    # Convert every grid point back to lat/lon to look it up in the DEM
    to_ll = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    LON, LAT = to_ll.transform(GX, GY)

    pad = 0.005
    dem, tf = fetch_dem(LAT.min() - pad, LAT.max() + pad,
                        LON.min() - pad, LON.max() + pad)
    rows, cols = rowcol(tf, LON.ravel(), LAT.ravel())
    rows = np.clip(np.asarray(rows), 0, dem.shape[0] - 1)
    cols = np.clip(np.asarray(cols), 0, dem.shape[1] - 1)
    Z = dem[rows, cols].reshape(GX.shape).astype(float)
    return GX, GY, Z, xy, crs


if __name__ == "__main__":
    GX, GY, Z, xy, crs = terrain_grid(load_points(sys.argv[1]))
    print(f"Grid:   {Z.shape[1]} x {Z.shape[0]} cells")
    print(f"Height: {Z.min():.0f} m to {Z.max():.0f} m")

    os.makedirs("output", exist_ok=True)
    np.savez("output/terrain.npz", GX=GX, GY=GY, Z=Z, route=np.array(xy))

    plt.imshow(Z, cmap="terrain",
               extent=(GX.min(), GX.max(), GY.min(), GY.max()))
    plt.plot([p[0] for p in xy], [p[1] for p in xy], "r-", lw=1)
    plt.colorbar(label="m")
    plt.savefig("output/terrain.png", dpi=150)
    print("Saved output/terrain.png")