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

def route_stats(path):
    """Distance (m), duration (s or None) and start time (or None) from a GPX."""
    with open(path, encoding="utf-8") as f:
        gpx = gpxpy.parse(f)
    dist = total_distance(load_points(path))
    bounds = gpx.get_time_bounds()
    dur = None
    if bounds.start_time and bounds.end_time:
        dur = (bounds.end_time - bounds.start_time).total_seconds()
    return dist, dur, bounds.start_time


def stats_text(path):
    """e.g. '7.16 km  ·  0:38:12  ·  15.12.2026'"""
    dist, dur, start = route_stats(path)
    parts = [f"{dist / 1000:.2f} km"]
    if dur:
        h, rem = divmod(int(dur), 3600)
        m, s = divmod(rem, 60)
        parts.append(f"{h}:{m:02d}:{s:02d}")
    if start:
        parts.append(start.strftime("%d.%m.%Y"))
    return "  ·  ".join(parts)

if __name__ == "__main__":
    pts = load_points(sys.argv[1])
    eles = [e for _, _, e in pts if e is not None]  # skip missing elevations

    print(f"Points:    {len(pts)}")
    print(f"Distance:  {total_distance(pts) / 1000:.2f} km")
    if eles:
        print(f"Elevation: {min(eles):.0f} m to {max(eles):.0f} m")
    else:
        print("Elevation: none in file")