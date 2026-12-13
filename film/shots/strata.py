"""S1 · Cold open.  A crane shot down a cliff of sedimentary layers in raking
morning light, dust hanging in the air: going down through rock is going
back through time.  Card: "25 MILLION YEARS AGO"."""
import math

import numpy as np

import lib
from lib import hexcol

# layer palette (sRGB): sandstones, clays, a pale volcanic tuff, dark ash seams
PALETTE = ["#b39a7c", "#8f7a63", "#a0704a", "#c9b8a0", "#6e5a48", "#9b8670",
           "#7d6b5a", "#b08a62", "#d6c9b5", "#57483c", "#a8825a", "#8a6a4e"]


def layers(z_top=16.0, z_bot=-4.0, seed=3):
    rng = np.random.default_rng(seed)
    out, z = [], z_top
    while z > z_bot:
        th = rng.choice([0.08, 0.15, 0.3, 0.5, 0.8, 1.1], p=[0.12, 0.2, 0.25, 0.2, 0.15, 0.08])
        hard = rng.random()
        col = PALETTE[rng.integers(len(PALETTE))]
        if th <= 0.08:
            col, hard = ("#3a3029" if rng.random() < 0.6 else "#e6dfd2"), 0.2
        out.append((z - th, z, hard, col))
        z -= th
    return out


def wall(xmin=-6.0, xmax=48.0, zmin=-1.5, zmax=13.0, res=0.035, seed=3):
    xs = np.arange(xmin, xmax + res, res)
    zs = np.arange(zmin, zmax + res, res)
    X, Zg = np.meshgrid(xs, zs)
    # strata dip ~3 degrees and wander a little
    zz = Zg + X * math.tan(math.radians(3)) + (lib.fbm(X * 0.15, Zg * 0.05, 3, seed) - 0.5) * 0.5
    L = layers(seed=seed)
    bounds = np.array([b for b, _, _, _ in L])
    idx = np.clip(np.searchsorted(-bounds, -zz), 0, len(L) - 1)
    hard0 = np.array([h for _, _, h, _ in L])[idx]
    hard = np.clip(hard0 + (lib.fbm(X * 0.3, zz * 0.3, 3, seed + 4) - 0.5) * 0.6, 0, 1)
    lo = bounds[idx]
    hi = np.array([t for _, t, _, _ in L])[idx]
    th = hi - lo
    u = np.clip((zz - lo) / th, 0, 1)                       # 0 bottom .. 1 top of layer
    # resistant layers stand proud with weathered edges; soft ones recess
    edge = np.minimum(u, 1 - u) * th
    round_ = 1 - np.exp(-edge / (0.06 + 0.08 * lib.fbm(X * 1.5, zz * 1.5, 3, seed + 6)))
    depth = -(0.04 + 0.3 * hard) * round_
    erosion = (lib.fbm(X * 0.9, zz * 2.0, 6, seed + 1) - 0.5) * 0.3 * (1.2 - hard) * round_
    fine = (lib.fbm(X * 7, zz * 11, 5, seed + 2) - 0.5) * 0.035
    lamina = 0.004 * np.sin(zz * 2 * np.pi / 0.035 + lib.fbm(X * 2, zz * 4, 2, seed + 7) * 6)
    # sparse near-vertical joints, only in the harder beds
    j = np.abs(lib.fbm(X * 1.1 + zz * 0.15, zz * 0.12, 3, seed + 5) - 0.5)
    crack = np.where(j < 0.012, -0.06 * (1 - j / 0.012) * (hard > 0.5), 0)
    Y = -depth - erosion - fine - lamina - crack                # +Y is into the rock
    cols = np.array([hexcol(c)[:3] for _, _, _, c in L])[idx]
    shade = 0.78 + 0.44 * lib.fbm(X * 2.5, zz * 9, 5, seed + 9)[..., None]
    band = 1 + 0.08 * np.sin(zz * 2 * np.pi / 0.11)[..., None]
    cols = cols * shade * band
    ob = lib.grid_mesh("wall", xs, zs, np.zeros_like(Y), colors=cols)
    # grid_mesh builds in XY; rotate the data into the XZ plane with Y depth
    co = np.empty(len(ob.data.vertices) * 3)
    ob.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    co = np.stack([co[:, 0], Y.ravel(), co[:, 1]], 1)
    ob.data.vertices.foreach_set("co", co.ravel())
    ob.data.flip_normals()
    ob.data.update()
    return ob


def build(shot):
    sc = lib.new_scene(shot, exposure=0.0)
    lib.world_gradient(sc, hexcol("#2e2620"), hexcol("#8a8070"), strength=0.5)
    ob = wall()
    lib.assign(ob, lib.vertex_color_material("rock", rough=0.92, bump=(90.0, 0.3, 10.0)))
    sun = lib.light("SUN", "sun", (0, 0, 20), 5.0, color=hexcol("#ffe8cc"), size=1.0)
    sun.rotation_euler = lib.sun_dir(62, 30)           # from +X, grazing the wall
    lib.fog_box("haze", (20, -10, 6), (70, 24, 18), 0.018, color=hexcol("#efe2cf"), anisotropy=0.6,
                noise=0.6, noise_scale=0.25)

    n = shot.nframes
    # crane down, looking along the receding cliff
    cam, tg = lib.camera(sc, shot, lens=30, loc=(-1.0, -3.4, 11.2), target=(6.0, 0.2, 9.4),
                         fstop=2.8, focus=5.0, tall=dict(zoom=1.1, shift_x=0.08))
    lib.key(cam, "location", [(1, (-1.0, -3.4, 11.2)), (n, (-0.4, -3.0, 4.4))])
    lib.key(tg, "location", [(1, (6.0, 0.2, 9.4)), (n, (6.4, 0.2, 3.0))])
    lib.handheld(cam, strength=0.0015, scale=60, seed=2)

    dust = lib.Motes("dust", 700, lib.material("mote", hexcol("#fff1dc"), rough=0.4,
                                               emit=hexcol("#ffe2b8"), emit_strength=0.5),
                     size=0.003, seed=4)
    r = dust.r
    base = np.stack([-0.5 + 4.5 * r[:, 0], -3.0 + 2.8 * r[:, 1], 3.0 + 9.5 * r[:, 2]], 1)
    vel = np.stack([0.03 + 0.03 * r[:, 3], 0.01 * (r[:, 4] - 0.5), -0.02 * r[:, 5]], 1)

    def update(f):
        t = shot.t(f)
        wob = np.stack([np.sin(t * 0.7 + r[:, 6] * 6.3), np.cos(t * 0.5 + r[:, 7] * 6.3),
                        np.sin(t * 0.6 + r[:, 5] * 6.3)], 1) * 0.03
        dust.update(base + vel * t + wob, 0.6 + 0.8 * r[:, 6])

    lib.compositor(sc, bloom=0.25, vignette=0.35)
    return dict(update=update)
