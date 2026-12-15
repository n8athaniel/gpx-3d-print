import os, sys
import osmnx as ox
import matplotlib.pyplot as plt
from parse import load_points
from project import project

LAYERS = {
    "water":     {"natural": ["water", "bay", "strait"], "waterway": ["riverbank"],
                  "landuse": ["reservoir", "basin"]},
    "buildings": {"building": True},
    "roads":     {"highway": ["primary", "secondary", "tertiary",
                              "residential", "unclassified", "service", "footway", "path"]},
}


def fetch_layers(points, margin_deg=0.003, bbox=None):
    if bbox is None:
        lats = [p[0] for p in points]
        lons = [p[1] for p in points]
        bbox = (min(lons) - margin_deg, min(lats) - margin_deg,
                max(lons) + margin_deg, max(lats) + margin_deg)

    _, crs = project(points)
    out = {}
    for name, tags in LAYERS.items():
        try:
            gdf = ox.features.features_from_bbox(bbox, tags)
            out[name] = gdf.to_crs(crs)          # into the same metres as the route
        except Exception as e:                  # e.g. no water in the area
            print(f"{name}: none ({e.__class__.__name__})")
    return out, crs


if __name__ == "__main__":
    pts = load_points(sys.argv[1])
    layers, crs = fetch_layers(pts)
    xy, _ = project(pts)

    fig, ax = plt.subplots(figsize=(10, 6))
    colors = {"water": "steelblue", "buildings": "dimgray", "roads": "lightgray"}
    for name, gdf in layers.items():
        print(f"{name}: {len(gdf)} features")
        gdf.plot(ax=ax, color=colors[name], linewidth=0.5)
    ax.plot([p[0] for p in xy], [p[1] for p in xy], "r-", lw=2)
    ax.set_aspect("equal")
    ax.axis("off")

    os.makedirs("output", exist_ok=True)
    plt.savefig("output/map.png", dpi=200, bbox_inches="tight")
    print("Saved output/map.png")