import sys
from pyproj import Transformer
from pyproj.aoi import AreaOfInterest
from pyproj.database import query_utm_crs_info
import matplotlib.pyplot as plt
from parse import load_points


def utm_for(lat, lon):
    """Find the UTM zone (as an EPSG code) for a given point."""
    info = query_utm_crs_info(
        datum_name="WGS 84",
        area_of_interest=AreaOfInterest(lon, lat, lon, lat),
    )[0]
    return f"EPSG:{info.code}"


def project(points):
    """Convert (lat, lon, ele) to (x, y, ele) in metres. Returns the points and the CRS used."""
    lat0, lon0, _ = points[0]
    crs = utm_for(lat0, lon0)
    to_utm = Transformer.from_crs("EPSG:4326", crs, always_xy=True)

    out = []
    for lat, lon, ele in points:
        x, y = to_utm.transform(lon, lat)  # always_xy: lon first!
        out.append((x, y, ele))
    return out, crs


if __name__ == "__main__":
    xy, crs = project(load_points(sys.argv[1]))
    xs = [p[0] for p in xy]
    ys = [p[1] for p in xy]

    print(f"CRS:    {crs}")
    print(f"Width:  {max(xs) - min(xs):.0f} m")
    print(f"Height: {max(ys) - min(ys):.0f} m")

    plt.plot(xs, ys)
    plt.plot(xs[0], ys[0], "go", label="start")
    plt.plot(xs[-1], ys[-1], "ro", label="finish")
    plt.axis("equal")  # keeps the shape from being stretched
    plt.legend()
    plt.title(sys.argv[1])
    import os; os.makedirs("output", exist_ok=True)
    plt.savefig("output/route.png", dpi=150)
    print("Saved output/route.png")