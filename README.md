# gpx-3d-print

Turn a GPX file into a 3MF file for printing.

<img src="docs/image_github.jpg" width="500" alt="Framed route map">

## Data sources

- Elevation: [Copernicus GLO-30 DEM](https://registry.opendata.aws/copernicus-dem/) (30 m, global, no API key)
- Water, buildings and roads: [OpenStreetMap](https://www.openstreetmap.org/) via [osmnx](https://github.com/gboeing/osmnx)

## Requirements

- Python 3.10+
- Linux, macOS or WSL on Windows.

## Setup

```bash
git clone https://github.com/n8athaniel/gpx-3d-print.git
cd gpx-3d-print
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Usage
1. Add the `.gpx` file(s) in `data/`
2. Run:

```bash
python src/app.py
```

### Command line

```bash
python src/terrain.py data/myrace.gpx
python src/build.py data/myrace.gpx --buildings --roads --frame --title "My Race" --privacy 200 --magnets
```

`terrain.py` must be run first for each GPX file. It downloads the elevation data and saves it to `output/terrain.npz`.

| Option | Default | Description |
|---|---|---|
| `--size` | 140 | Total side length in mm (frame included) |
| `--base` | 4 | Thickness under water (mm) |
| `--water-depth` | 1 | How much land sits above water (mm) |
| `--water-skin` | 0.6 | Thickness of the separate water part (mm) |
| `--smooth` | 2 | Coastline smoothing (0 = off) |
| `--exag` | 0 | Terrain exaggeration (0 = flat) |
| `--route-width` | 1.2 | Route width (mm) |
| `--route-height` | 1.0 | Route height above land (mm) |
| `--buildings` | off | Add buildings |
| `--building-exag` | 3 | Building height multiplier |
| `--roads` | off | Add roads |
| `--road-height` | 0.4 | Road height (mm) |
| `--frame` | off | Add a frame with text |
| `--frame-width` | 3 | Frame border (mm) |
| `--text-band` | 12 | Space for text under the map (mm) |
| `--title` | – | Big text, e.g. the race name |
| `--subtitle` | auto | Small text (default: distance, time and date from the GPX) |
| `--privacy` | 0 | Hide the first and last N metres of the route |
| `--magnets` | off | Magnet holes in the back (4 corners) |
| `--magnet-d` | 8 | Magnet diameter (mm) |
| `--magnet-h` | 2 | Magnet thickness (mm) |


## Privacy

`data/`, `output/` and `cache/` are ignored by git.