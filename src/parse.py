import sys
import gpxpy

def load_points(path):
    with open(path, encoding="utf-8") as f: 
        gpx = gpxpy.parse(f)

    points = []
    for track in gpx.tracks:
        for seg in track.segments:
            for p in seg.points:
                points.append((p.latitude, p.longitude, p.elevation))
    for route in gpx.routes:
        for p in route.points:
            points.append((p.latitude, p.longitude, p.elevation))
    return points

def total_distance(points):
    """Sum the distance between each pair of neighbouring points, in metres."""
    dist = 0.0
    for (lat1, lon1, _), (lat2, lon2, _) in zip(points, points[1:]):
        dist += gpxpy.geo.haversine_distance(lat1, lon1, lat2, lon2)
    return dist
     

if __name__ == "__main__":
    pts = load_points(sys.argv[1])
    eles = [e for _, _, e in pts if e is not None]  # skip missing elevations

    print(f"Points:    {len(pts)}")
    print(f"Distance:  {total_distance(pts) / 1000:.2f} km")
    if eles:
        print(f"Elevation: {min(eles):.0f} m to {max(eles):.0f} m")
    else:
        print("Elevation: none in file")