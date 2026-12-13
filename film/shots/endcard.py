"""S10 · End card background.  A slow drift through dark warm air with
out-of-focus embers and patina-green sparks (the tree's colour); the
website, QR code and handles are laid over it in the edit."""
import numpy as np

import lib
from lib import hexcol


def build(shot):
    sc = lib.new_scene(shot, exposure=0.0)
    lib.world_gradient(sc, hexcol("#120d09"), hexcol("#050404"), strength=1.0)
    warm = lib.Motes("warm", 160, lib.emission("warm", hexcol("#ffb366"), 6.0), size=0.03, seed=1)
    cool = lib.Motes("cool", 70, lib.emission("cool", hexcol("#69c4b1"), 6.0), size=0.03, seed=2)
    n = shot.nframes

    def place(m, t, spread, rise):
        r = m.r
        base = np.stack([(r[:, 0] - 0.5) * spread, 2 + 14 * r[:, 1], (r[:, 2] - 0.5) * spread * 0.6], 1)
        drift = np.stack([0.05 * np.sin(t * 0.4 + r[:, 3] * 6), np.zeros(len(r)), rise * t + 0.05 * np.cos(t * 0.5 + r[:, 4] * 6)], 1)
        p = base + drift
        p[:, 2] = (p[:, 2] + spread * 0.3) % (spread * 0.6) - spread * 0.3
        tw = 0.6 + 0.4 * np.sin(t * (1 + r[:, 5] * 2) + r[:, 6] * 6)
        m.update(p, tw * (0.6 + r[:, 7]))

    def update(f):
        t = shot.t(f)
        place(warm, t, 12, 0.12)
        place(cool, t, 12, 0.08)

    cam, tg = lib.camera(sc, shot, lens=50, loc=(0, -2, 0), target=(0, 10, 0), fstop=1.4, focus=1.5,
                         tall=dict(zoom=0.6))
    lib.key(cam, "location", [(1, (0, -2, 0)), (n, (0, -1.2, 0.05))], interp="LINEAR")
    lib.compositor(sc, bloom=0.3, vignette=0.5)
    return dict(update=update)
