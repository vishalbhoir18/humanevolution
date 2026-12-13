"""S4 · Laetoli.  Raking light across volcanic ash: two parallel trails of
upright footprints (the G1 and G2/G3 trails, 3.66 million years old), with
the deep heel, the in-line big toe and the raised arch that only a habitual
biped leaves.  Raindrop pits, as preserved in the real tuff."""
import math

import numpy as np

import lib
from lib import hexcol


def _smooth_mask(sd, soft=0.04):
    x = np.clip(0.5 - sd / soft, 0, 1)
    return x * x * (3 - 2 * x)


def foot_field(u, v):
    """Depth (0..1) of a footprint in foot coordinates: u heel->toe (0..1),
    v across the foot in units of foot length (+ = medial / big-toe side)."""
    # sole: rounded heel, narrow waist pulled to the lateral side (the arch),
    # broad ball
    hw = np.interp(u, [0.0, 0.12, 0.3, 0.45, 0.6, 0.7, 0.8], [0.11, 0.14, 0.12, 0.11, 0.18, 0.19, 0.16])
    cv = np.interp(u, [0.0, 0.3, 0.45, 0.6, 0.8], [0.0, -0.03, -0.045, 0.0, 0.02])
    sd = np.abs(v - cv) - hw
    heel = np.sqrt(((u - 0.13) * 1.1) ** 2 + v ** 2) - 0.135
    sd = np.where(u < 0.13, heel, sd)
    sd = np.maximum(sd, (u - 0.8) * 1.5)
    dp = np.interp(u, [0.0, 0.14, 0.3, 0.5, 0.66, 0.8], [0.8, 1.0, 0.62, 0.55, 0.88, 0.6])
    arch = (u > 0.22) & (u < 0.58)
    dp = np.where(arch, dp * (1 - 0.75 * np.clip((v + 0.01) / 0.09, 0, 1)), dp)
    F = _smooth_mask(sd) * dp
    for cu, cv_, r, d in ((0.905, 0.115, 0.068, 0.95), (0.89, 0.03, 0.036, 0.6), (0.872, -0.04, 0.033, 0.55),
                          (0.845, -0.1, 0.03, 0.5), (0.81, -0.152, 0.028, 0.45)):
        t = np.sqrt(((u - cu) * 0.9) ** 2 + (v - cv_) ** 2) - r
        F = np.maximum(F, _smooth_mask(t, 0.016) * d)
    return F


def surface(xs, ys, prints, seed=5):
    X, Y = np.meshgrid(xs, ys)
    Z = (lib.fbm(X * 25, Y * 25, 5, seed) - 0.5) * 0.004 + (lib.fbm(X * 3, Y * 3, 3, seed + 1) - 0.5) * 0.02
    D = np.zeros_like(X)
    R = np.zeros_like(X)
    for (px, py, ang, L, side, depth) in prints:
        ca, sa = math.cos(ang), math.sin(ang)
        dx, dy = X - px, Y - py
        u = (dx * ca + dy * sa) / L + 0.5
        v = (-dx * sa + dy * ca) / L * side
        m = (u > -0.4) & (u < 1.4) & (np.abs(v) < 0.6)
        if not m.any():
            continue
        f = np.zeros_like(X)
        f[m] = foot_field(u[m], v[m])
        D = np.maximum(D, f * depth)
        # displaced ash rises in a low rim around the print
        rim = np.zeros_like(X)
        r = np.sqrt(((u[m] - 0.5) / 0.75) ** 2 + (v[m] / 0.32) ** 2)
        rim[m] = np.exp(-((r - 1.0) / 0.25) ** 2) * depth * 0.18
        R = np.maximum(R, rim)
    # raindrop pits
    rng = np.random.default_rng(seed)
    area = (xs[-1] - xs[0]) * (ys[-1] - ys[0])
    for _ in range(int(area * 140)):
        cx, cy = rng.uniform(xs[0], xs[-1]), rng.uniform(ys[0], ys[-1])
        rr = rng.uniform(0.002, 0.0045)
        i0, i1 = np.searchsorted(xs, [cx - 3 * rr, cx + 3 * rr])
        j0, j1 = np.searchsorted(ys, [cy - 3 * rr, cy + 3 * rr])
        sx, sy = X[j0:j1, i0:i1] - cx, Y[j0:j1, i0:i1] - cy
        d2 = (sx * sx + sy * sy) / (rr * rr)
        Z[j0:j1, i0:i1] += -0.0012 * np.exp(-d2 * 1.5) + 0.0004 * np.exp(-((np.sqrt(d2) - 1.3) / 0.4) ** 2)
    return X, Y, Z - D + R, D


def trails():
    """(x, y, heading, foot length, side, depth) for the two Laetoli trails."""
    out = []
    for (y0, L, step, depth, toe) in ((0.16, 0.185, 0.39, 0.011, 0.09), (-0.16, 0.215, 0.47, 0.014, 0.07)):
        x = -0.6 if L < 0.2 else -0.35
        k = 0
        while x < 4.2:
            side = 1 if k % 2 else -1                     # alternate left/right
            ang = toe * side * -1
            out.append((x, y0 + 0.05 * side, ang, L, side, depth))
            x += step
            k += 1
    return out


def build(shot):
    sc = lib.new_scene(shot, exposure=0.1)
    lib.world_gradient(sc, hexcol("#9a8f82"), hexcol("#6f7d8f"), strength=0.6, sharp=0.5)
    res = 0.0045
    xs = np.arange(-0.9, 4.2, res)
    ys = np.arange(-0.9, 0.9, res)
    X, Y, Z, D = surface(xs, ys, trails())
    base = np.array(hexcol("#b8afa3")[:3])
    tint = lib.fbm(X * 6, Y * 6, 4, 9)[..., None]
    cols = base * (0.82 + 0.3 * tint) * (1 - 6.0 * np.clip(D, 0, 0.02)[..., None])
    ash = lib.grid_mesh("ash", xs, ys, Z, colors=cols)
    lib.assign(ash, lib.vertex_color_material("ash", rough=0.95, bump=(400.0, 0.12, 4.0)))
    # a wider ground beyond the scanned patch
    gx, gy = np.linspace(-6, 12, 60), np.linspace(-6, 6, 40)
    far = lib.grid_mesh("ground", gx, gy, np.zeros((40, 60)) - 0.004)
    lib.assign(far, lib.material("ash_far", hexcol("#a9a095"), rough=1.0, bump=(60.0, 0.2, 4.0)))
    far.location.z = -0.001

    sun = lib.light("SUN", "sun", (0, 0, 5), 5.5, color=hexcol("#ffd7a6"), size=0.8)
    sun.rotation_euler = lib.sun_dir(115, 9)              # low, raking across the trail
    lib.light("AREA", "sky", (0, -2, 3), 25, color=hexcol("#9fb2cc"), size=5, target=(1, 0, 0))

    n = shot.nframes
    cam, tg = lib.camera(sc, shot, lens=35, loc=(-0.75, -0.40, 0.48), target=(0.45, 0.02, 0.0),
                         fstop=2.8, tall=dict(zoom=1.35, shift_x=0.02))
    lib.key(cam, "location", [(1, (-0.75, -0.40, 0.48)), (n, (0.2, -0.30, 0.42))])
    lib.key(tg, "location", [(1, (0.45, 0.02, 0.0)), (n, (1.3, 0.0, 0.0))])
    cam.data.dof.focus_object = None
    lib.key(cam.data, "dof.focus_distance", [(1, 1.3), (n, 1.2)])
    lib.fog_box("haze", (2, 0, 0.6), (14, 10, 1.6), 0.06, color=hexcol("#d9cfc2"), anisotropy=0.3)
    lib.handheld(cam, strength=0.0015, scale=40, seed=8)

    # fine ash still drifting down
    m = lib.material("flake", hexcol("#d8d2ca"), rough=0.8)
    ashfall = lib.Motes("ashfall", 260, m, size=0.0016, seed=3)
    r = ashfall.r
    base_p = np.stack([-0.6 + 2.4 * r[:, 0], -0.6 + 1.2 * r[:, 1], r[:, 2]], 1)

    def update(f):
        t = shot.t(f)
        z = (base_p[:, 2] - t * (0.05 + 0.05 * r[:, 3])) % 0.7
        x = base_p[:, 0] + 0.04 * t + 0.01 * np.sin(t * 1.3 + r[:, 4] * 6)
        ashfall.update(np.stack([x, base_p[:, 1], z], 1), 0.6 + 0.8 * r[:, 5])

    lib.compositor(sc, bloom=0.2, vignette=0.4)
    return dict(update=update)
