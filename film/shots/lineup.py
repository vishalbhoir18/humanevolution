"""S7 · The family tree.  All seven stand in mist at blue hour; glowing
branches draw themselves across the ground from one root to each of them,
forking as they go.  Card: "Not a ladder. A family tree."
(The branching follows the site's tree: the Miocene apes split off first;
Neanderthals and modern humans share a late common ancestor.)"""
import bpy
import numpy as np

import lib
from lib import hexcol

POS = {"dryo": (-4.4, 8.0), "rama": (-3.0, 6.9), "austra": (-1.5, 8.4), "habilis": (0.0, 7.1),
       "erectus": (1.5, 8.6), "neander": (3.0, 7.3), "sapiens": (4.4, 8.5)}
NODES = {"R": (0.0, 2.6), "A": (-2.4, 4.9), "B": (0.7, 4.6), "C": (1.3, 5.9), "D": (3.3, 6.2)}
EDGES = [  # parent, child, start frame, end frame
    ("R", "A", 6, 34), ("R", "B", 6, 34),
    ("A", "dryo", 30, 64), ("A", "rama", 30, 58), ("B", "austra", 30, 64), ("B", "C", 30, 52),
    ("C", "habilis", 50, 80), ("C", "erectus", 50, 84), ("C", "D", 50, 74),
    ("D", "neander", 72, 100), ("D", "sapiens", 72, 104),
]


def point(k):
    return NODES.get(k) or POS[k]


def build(shot):
    sc = lib.new_scene(shot, exposure=-0.35)
    lib.world_gradient(sc, hexcol("#c98a5a"), hexcol("#16233a"), strength=0.7,
                       horizon=hexcol("#7d6a78"), sharp=0.4)
    n = shot.nframes
    gx, gy = np.linspace(-40, 40, 120), np.linspace(-10, 300, 140)
    GX, GY = np.meshgrid(gx, gy)
    z = (lib.fbm(GX * 0.3, GY * 0.3, 4, 3) - 0.5) * 0.05 + np.clip((GY - 30) / 200, 0, 1) * 4 * \
        lib.fbm(GX * 0.02, GY * 0.02, 3, 5)
    g = lib.grid_mesh("ground", gx, gy, z)
    lib.assign(g, lib.material("earth", hexcol("#3a332c"), rough=1.0, bump=(20.0, 0.3, 6.0)))

    for i, (mid, (x, y)) in enumerate(POS.items()):
        lib.character(mid, "Idle", loc=(x, y, 0.0), yaw=(x * -2.0), nframes=n, offset=i * 13)

    sun = lib.light("SUN", "low_sun", (0, 0, 10), 2.2, color=hexcol("#ffb27a"), size=3.0)
    sun.rotation_euler = lib.sun_dir(180, 4)
    lib.light("AREA", "sky_fill", (0, -2, 6), 220, color=hexcol("#7f95c2"), size=10, target=(0, 7.5, 0.8))
    lib.fog_box("mist", (0, 40, 4), (80, 80, 10), 0.03, color=hexcol("#c8cbd6"), anisotropy=0.6,
                noise=0.5, noise_scale=0.15, height_falloff=1.6)

    # the glowing tree on the ground
    glow = lib.emission("branch", hexcol("#69c4b1"), 9.0)
    for a, b, f0, f1 in EDGES:
        pa, pb = np.array(point(a)), np.array(point(b))
        mid = (pa + pb) / 2 + np.array([0, 0.25])
        pts = [(pa[0], pa[1], 0.03), (mid[0], mid[1], 0.03), (pb[0], pb[1], 0.03)]
        ob = lib.curve_line(f"edge_{a}_{b}", pts, bevel=0.016 if a == "R" else 0.012, mat=glow)
        cu = ob.data
        cu.bevel_factor_mapping_end = "SPLINE"
        lib.key(cu, "bevel_factor_end", [(1, 0.0), (f0, 0.0), (f1, 1.0)])
        # a node light-up where the branch arrives
        dot = lib.icosphere(f"node_{b}", radius=0.05 if b in NODES else 0.09, subdiv=2,
                            loc=(pb[0], pb[1], 0.03))
        dot.scale = (1, 1, 0.3)
        lib.assign(dot, glow)
        lib.key(dot, "scale", [(f1 - 1, (0.0, 0.0, 0.0)), (f1 + 4, (1.2, 1.2, 0.36)), (f1 + 10, (1, 1, 0.3))])
    root = lib.icosphere("node_R", radius=0.08, subdiv=2, loc=(*NODES["R"], 0.03))
    root.scale = (1, 1, 0.3)
    lib.assign(root, glow)
    lib.key(root, "scale", [(1, (0.0, 0.0, 0.0)), (6, (1.3, 1.3, 0.4)), (12, (1, 1, 0.3))])
    # a faint glow on the ground under the branches
    halo = bpy.data.lights.new("tree_glow", "AREA")
    halo.energy = 0.0
    halo.color = hexcol("#69c4b1")[:3]
    halo.size = 8
    ho = lib.link(bpy.data.objects.new("tree_glow", halo))
    ho.location = (0, 6, 0.6)
    ho.rotation_euler = (3.14159, 0, 0)
    lib.key(halo, "energy", [(1, 0.0), (40, 25.0), (n, 60.0)])

    cam, tg = lib.camera(sc, shot, lens=32, loc=(0.0, -4.2, 2.7), target=(0.0, 7.4, 0.75),
                         fstop=4.0, focus=10.5, tall=dict(zoom=0.68))
    # the 9:16 frame is narrow: a shorter push-in keeps the outer figures in shot
    end = (0.0, -3.4, 2.4) if shot.tall else (0.0, -2.6, 2.15)
    lib.key(cam, "location", [(1, (0.0, -4.2, 2.7)), (n, end)])
    lib.handheld(cam, strength=0.0012, scale=50, seed=9)
    lib.compositor(sc, bloom=0.55, threshold=0.7, size=0.75, vignette=0.4)
    return {}
