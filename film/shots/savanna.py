"""S3 · Savanna.  Long-lens silhouette: an australopith walks upright across
open grassland in front of a huge low sun.  Card: "Then, they stood up."
(Bipedal australopiths lived in mixed woodland-grassland in East Africa.)"""
import math

import numpy as np

import lib
from lib import hexcol

DIST = 34.0          # walker distance from camera
CAM_Z = 0.4
RIDGE = 0.75         # the walker is on a low rise, so the sky is behind the legs


def grass(name, xr, yr, count, length, children, seed, mat, length_rand=0.5):
    xs, ys = np.linspace(*xr, 2), np.linspace(*yr, 2)
    em = lib.grid_mesh(name, xs, ys, np.zeros((2, 2)))
    mod = em.modifiers.new("grass", "PARTICLE_SYSTEM")
    ps = em.particle_systems[0]
    ps.seed = seed
    st = ps.settings
    st.type = "HAIR"
    st.count = count
    st.hair_length = length
    st.use_emit_random = True
    st.emit_from = "FACE"
    st.distribution = "RAND"
    st.factor_random = 0.04          # slight random lean
    st.length_random = 0.4
    st.child_type = "INTERPOLATED"
    st.rendered_child_count = children
    st.child_percent = 2
    st.child_length = 1.0
    st.child_length_threshold = length_rand
    st.clump_factor = 0.3
    st.roughness_1 = 0.04
    st.roughness_2 = 0.08
    st.roughness_endpoint = 0.06
    st.root_radius = 1.0
    st.tip_radius = 0.0
    st.radius_scale = 0.004
    st.display_step = 3
    st.render_step = 3
    em.show_instancer_for_render = False
    em.data.materials.append(mat)
    st.material_slot = mat.name
    _ = mod
    return em


def acacia(name, x, y, h, w, mat, seed=0):
    """Umbrella thorn tree: short trunk forking into a flat-topped crown."""
    rng = np.random.default_rng(seed)
    fork = (x, y, h * 0.45)
    lib.assign(lib.tube(name + "_trunk", [(x, y, -0.3), (x + 0.2, y, h * 0.25), fork],
                        [0.35, 0.28, 0.22], sides=8), mat)
    for i in range(4):
        ang = i * np.pi / 2 + rng.random() * 0.8
        tip = (x + np.cos(ang) * w * 0.45, y + np.sin(ang) * w * 0.3, h * 0.88)
        mid = ((fork[0] + tip[0]) / 2, (fork[1] + tip[1]) / 2, h * 0.7)
        lib.assign(lib.tube(f"{name}_b{i}", [fork, mid, tip], [0.16, 0.11, 0.07], sides=6), mat)
    ob = lib.icosphere(name + "_crown", radius=1.0, subdiv=3, loc=(x, y, h))
    ob.scale = (w, w * 0.7, h * 0.14)
    lib.displace_blob(ob, 0.5, 3.0, seed + 5)
    lib.assign(ob, mat)
    return ob


def build(shot):
    sc = lib.new_scene(shot, exposure=-0.1, look="AgX - Medium High Contrast")
    lib.world_gradient(sc, hexcol("#f6b25a"), hexcol("#5b2f35"), strength=1.3,
                       horizon=hexcol("#e98a3c"), sharp=0.32)
    silh = lib.material("silhouette", hexcol("#1a120c"), rough=0.9)
    grass_m = lib.material("grass", hexcol("#3b2a18"), rough=0.7)

    # ground
    gx = np.linspace(-90, 90, 120)
    gy = np.concatenate([np.linspace(-5, 80, 140), np.linspace(82, 2500, 60)])
    GX, GY = np.meshgrid(gx, gy)
    rise = RIDGE * np.exp(-((GY - DIST) / 9.0) ** 2) - 1.2 * np.clip((GY - DIST - 8) / 40, 0, 1)
    ground = lib.grid_mesh("ground", gx, gy, rise + (lib.fbm(GX * 0.05, GY * 0.05, 3, 3) - 0.5) * 0.08)
    lib.assign(ground, lib.material("earth", hexcol("#2a1c12"), rough=1.0))

    # the sun: a big emissive disc low on the horizon, far behind the walker
    sun_d = 1500.0
    sun_r = sun_d * math.tan(math.radians(1.75))
    sun_z = CAM_Z + sun_d * math.tan(math.radians(1.6))
    disc = lib.icosphere("sun", radius=sun_r, subdiv=4, loc=(-6.0, sun_d, sun_z))
    lib.assign(disc, lib.emission("sun", hexcol("#ffb24f"), 7.0))
    lib.light("SUN", "sunlight", (0, 0, 10), 2.5, color=hexcol("#ffb766"), size=2.0).rotation_euler = \
        lib.sun_dir(178, 1.5)

    # distant acacias and a low ridge
    acacia("acacia1", -21, 260, 8.5, 7.5, silh, seed=1)
    acacia("acacia2", 30, 340, 10, 8.5, silh, seed=2)

    # grass: tall and soft in the foreground, short where the walker is
    near = grass("grass_near", (-4, 4), (8, 20), 2200, 0.32, 40 if shot.final else 18, 1, grass_m)
    crest = grass("grass_crest", (-10, 10), (28, 40), 2500, 0.2, 30 if shot.final else 14, 2, grass_m, 0.6)
    for g, y0, y1 in ((near, 8, 20), (crest, 28, 40)):        # drape emitters on the terrain
        co = np.empty(len(g.data.vertices) * 3)
        g.data.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        g.data.vertices.foreach_set("co", co.ravel())
    crest.location.z = RIDGE - 0.05
    near.location.z = RIDGE * np.exp(-((14 - DIST) / 9.0) ** 2)

    # the walker
    n = shot.nframes
    root, arm, meshes, acts = lib.character("austra", "Walk", nframes=n)
    for m in meshes:
        lib.assign(m, silh) if m.name.startswith("eyes") else None
    x0 = 2.6
    v = lib.walk_path(root, arm, (x0, DIST), -90, n, z=RIDGE)
    x1 = x0 - v * (n - 1) / 24
    print(f"savanna: walk speed {v:.2f} m/s, x {x0} -> {x1:.2f}")

    tz = CAM_Z + DIST * math.tan(math.radians(1.9))
    cam, tg = lib.camera(sc, shot, lens=135, loc=(0.4, 0, CAM_Z), target=(0.4, DIST, tz),
                         fstop=4.0, focus=DIST, tall=dict(zoom=1.0))
    lib.key(cam, "location", [(1, (0.6, 0, CAM_Z)), (n, (-0.6, 0, CAM_Z + 0.03))], interp="LINEAR")
    lib.key(tg, "location", [(1, (0.6, DIST, tz)), (n, (-1.4, DIST, tz + 0.03))], interp="LINEAR")
    lib.handheld(cam, strength=0.0008, scale=40, seed=6)
    lib.compositor(sc, bloom=0.5, threshold=0.8, size=0.75, vignette=0.35)
    return {}
