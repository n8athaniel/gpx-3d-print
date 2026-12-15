import argparse, os
import numpy as np
import trimesh


def heightmap_solid(GX, GY, Zmm, scale):
    """Build a closed solid from a height grid (Z already in mm)."""
    nr, nc = Zmm.shape
    X = (GX - GX.min()) * scale
    Y = (GY - GY.min()) * scale

    top = np.column_stack([X.ravel(), Y.ravel(), Zmm.ravel()])
    bot = top.copy()
    bot[:, 2] = 0
    verts = np.vstack([top, bot])
    N = nr * nc
    idx = np.arange(N).reshape(nr, nc)

    # Two triangles per grid cell
    a, b = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel()
    c, d = idx[1:, :-1].ravel(), idx[1:, 1:].ravel()
    top_f = np.vstack([np.column_stack([a, c, b]), np.column_stack([b, c, d])])
    bot_f = top_f[:, ::-1] + N            # same triangles, flipped, at z=0

    # Walk the outer edge and connect top to bottom
    ring = np.concatenate([idx[0, :], idx[1:, -1],
                           idx[-1, -2::-1], idx[-2:0:-1, 0]])
    i, j = ring, np.roll(ring, -1)
    walls = np.vstack([np.column_stack([i, i + N, j]),
                       np.column_stack([j, i + N, j + N])])

    mesh = trimesh.Trimesh(verts, np.vstack([top_f, bot_f, walls]))
    mesh.fix_normals()
    return mesh


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--size", type=float, default=200, help="longest side in mm")
    p.add_argument("--exag", type=float, default=3, help="vertical exaggeration")
    p.add_argument("--base", type=float, default=3, help="base thickness in mm")
    args = p.parse_args()

    data = np.load("output/terrain.npz")
    GX, GY, Z = data["GX"], data["GY"], data["Z"]

    width = GX.max() - GX.min()
    depth = GY.max() - GY.min()
    scale = args.size / max(width, depth)            # mm per metre
    Zmm = (Z - Z.min()) * scale * args.exag + args.base

    mesh = heightmap_solid(GX, GY, Zmm, scale)
    print(f"Size:       {mesh.extents.round(1)} mm")
    print(f"Watertight: {mesh.is_watertight}")

    os.makedirs("output", exist_ok=True)
    mesh.export("output/terrain.stl")
    print("Saved output/terrain.stl")