"""S2 · Miocene forest.  Dawn mist, light shafts through the trunks; a
dryopithecine walks along a broad branch, camera tracking alongside.
Card: "It began in the trees."  (Dryopithecus moved on all fours along
branches and also hung below them.)"""
import math

import numpy as np

import lib
from lib import hexcol

BRANCH_Z = 2.2
BRANCH_R = 0.15


def trunk(name, x, y, r, h=34.0, lean=(0.0, 0.0), seed=0, mat=None):
    n = 24
    z = np.linspace(-0.5, h, n)
    path = np.stack([x + lean[0] * z / h + 0.15 * np.sin(z * 0.3 + seed),
                     y + lean[1] * z / h + 0.15 * np.cos(z * 0.25 + seed), z], 1)
    flare = 1 + 0.9 * np.exp(-np.clip(z, 0, None) / 0.8)          # buttress flare at the base
    radii = r * flare * (1 - 0.35 * z / h)
    ob = lib.tube(name, path, radii, sides=18, noise=0.18, seed=seed)
    if mat:
        lib.assign(ob, mat)
    return ob


def leaf_cluster(name, center, n, size, seed, mat):
    """Flat elliptical leaves scattered round a point (foreground foliage)."""
    rng = np.random.default_rng(seed)
    k = 10
    ang = np.linspace(0, 2 * np.pi, k, endpoint=False)
    shape = np.stack([np.cos(ang) * 0.5, np.sin(ang) * 0.2 * (1 - 0.3 * np.cos(ang)), np.zeros(k)], 1)
    shape[:, 0] += 0.5
    V, F = [], []
    for i in range(n):
        s = size * (0.6 + 0.8 * rng.random())
        yaw, pitch, roll = rng.random(3) * [2 * np.pi, 1.2, 1.0] - [0, 0.6, 0.5]
        cy, sy, cp, sp, cr, sr = np.cos(yaw), np.sin(yaw), np.cos(pitch), np.sin(pitch), np.cos(roll), np.sin(roll)
        Rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
        Ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
        Rx = np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
        pts = shape * s
        pts[:, 2] += -0.25 * s * (pts[:, 0] / s) ** 2              # droop
        off = (rng.random(3) - 0.5) * size * np.array([3, 3, 2])
        V.append((Rz @ Ry @ Rx @ pts.T).T + np.asarray(center) + off)
        F.append([list(range(i * k, i * k + k))])
    V = np.concatenate(V)
    me_ob = lib.mesh_from_arrays(name, V, np.array([f[0] for f in F]), smooth=False)
    lib.assign(me_ob, mat)
    return me_ob


def leaf_material():
    m = lib.material("leaf", hexcol("#26361c"), rough=0.55)
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    out = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial")
    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    tr.inputs["Color"].default_value = hexcol("#5d7a32")
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = 0.45
    nt.links.new(b.outputs[0], mix.inputs[1])
    nt.links.new(tr.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return m


def branch_material():
    """Bark with moss in the crevices and on the upper side."""
    m = lib.material("branch", hexcol("#4a3f33"), rough=0.9, bump=(22.0, 0.7, 10.0))
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 3.0
    nz.inputs["Detail"].default_value = 8
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.45
    ramp.color_ramp.elements[0].color = hexcol("#4a3f33")
    ramp.color_ramp.elements[1].position = 0.62
    ramp.color_ramp.elements[1].color = hexcol("#4d5a2c")
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    return m


def build(shot):
    sc = lib.new_scene(shot, exposure=0.3)
    lib.world_gradient(sc, hexcol("#1c2418"), hexcol("#6f8a7a"), strength=0.35)
    rng = np.random.default_rng(11)
    bark = lib.material("bark", hexcol("#3a3128"), rough=0.9, bump=(9.0, 0.6, 8.0))
    moss = lib.material("bark_moss", hexcol("#35402a"), rough=0.95, bump=(14.0, 0.5, 8.0))

    # the branch the ape walks along, grown out of a big trunk on the right
    xs = np.linspace(-9, 7.5, 40)
    path = np.stack([xs, np.zeros_like(xs), BRANCH_Z - 0.02 * np.clip(-xs - 4, 0, None) ** 2], 1)
    radii = BRANCH_R * (1 + 0.25 * np.clip((xs - 3) / 4.5, 0, 1)) * (1 - 0.25 * np.clip((-xs - 3) / 6, 0, 1))
    br = lib.tube("branch", path, radii, sides=24, noise=0.08, seed=5)
    br.scale = (1, 1.6, 1)
    lib.assign(br, branch_material())
    trunk("trunk_main", 7.6, 0.4, 0.75, seed=1, mat=bark)

    # forest depth: trunks receding into mist, plus a few dark near ones
    for i in range(55):
        y = 5 + 70 * rng.random() ** 1.6
        x = (rng.random() - 0.5) * (14 + y * 1.4)
        if abs(x - 7.6) < 1.5 and y < 4:
            continue
        trunk(f"t{i}", x, y, 0.15 + (0.25 + 0.02 * y) * rng.random(), seed=i + 3,
              lean=((rng.random() - 0.5) * 2, (rng.random() - 0.5) * 2), mat=bark if i % 3 else moss)
    for i, x in enumerate((-3.4, 4.6)):        # two slim trunks between us and the branch
        trunk(f"near{i}", x, -1.6, 0.12 + 0.04 * i, seed=40 + i, mat=bark)

    # canopy masses (mostly above frame) to break up the light
    canopy = lib.material("canopy", hexcol("#1f2b17"), rough=0.8)
    for i in range(40):
        c = (rng.random() * 70 - 35, rng.random() * 70 - 6, 13 + rng.random() * 10)
        ob = lib.icosphere(f"can{i}", radius=3 + 4 * rng.random(), subdiv=3, loc=c)
        ob.scale = (1, 1, 0.45)
        lib.displace_blob(ob, 0.45, 2.0, i)
        lib.assign(ob, canopy)

    # lianas
    vine = lib.material("vine", hexcol("#3b3a26"), rough=0.9)
    for i in range(22):
        x, y = rng.random() * 26 - 13, rng.random() * 24 - 1.5
        bottom = 0.6 + 3 * rng.random()
        pts = [(x, y, 16), (x + 0.4 * (rng.random() - 0.5), y, 9), (x + 0.3, y + 0.2, bottom + 1.0),
               (x + 0.5 * (rng.random() - 0.5), y, bottom)]
        lib.curve_line(f"vine{i}", pts, bevel=0.012 + 0.02 * rng.random(), mat=vine)

    # forest floor
    gx, gy = np.linspace(-40, 40, 120), np.linspace(-8, 80, 120)
    GX, GY = np.meshgrid(gx, gy)
    floor = lib.grid_mesh("floor", gx, gy, (lib.fbm(GX * 0.2, GY * 0.2, 4, 7) - 0.5) * 0.8)
    lib.assign(floor, lib.material("litter", hexcol("#2b2419"), rough=1.0, bump=(6.0, 0.5, 6.0)))

    # foreground foliage, close to the lens and soft
    lm = leaf_material()
    leaf_cluster("leaves_l", (-2.0, -3.4, 3.4), 60, 0.16, 1, lm)
    leaf_cluster("leaves_r", (2.4, -3.2, 1.1), 50, 0.15, 2, lm)
    leaf_cluster("leaves_b", (-0.4, 1.8, 3.6), 70, 0.14, 3, lm)
    leaf_cluster("leaves_c", (-6.0, 0.8, 2.9), 80, 0.14, 4, lm)

    # light: low sun behind the forest, mist to catch the shafts
    sun = lib.light("SUN", "sun", (0, 0, 30), 9.0, color=hexcol("#ffe2b0"), size=1.5)
    sun.rotation_euler = lib.sun_dir(200, 28)
    lib.light("AREA", "fill", (-2.5, -4.5, 4.0), 420, color=hexcol("#e0dccb"), size=4, target=(0, 0, 2.5))
    lib.light("AREA", "rim", (1.0, 3.0, 4.5), 90, color=hexcol("#ffd9a0"), size=2, target=(0, 0, 2.6))
    lib.fog_box("mist", (0, 30, 8), (90, 80, 18), 0.011, color=hexcol("#e6eadc"), anisotropy=0.7,
                noise=0.7, noise_scale=0.08, height_falloff=10.0)

    # the ape, walking right to left along the top of the branch
    n = shot.nframes
    root, arm, meshes, acts = lib.character("dryo", "Walk", nframes=n)
    v = lib.walk_path(root, arm, (2.9, 0.0), -90, n, z=BRANCH_Z + BRANCH_R * 0.97)
    x_end = 2.9 - v * (n - 1) / 24

    cam, tg = lib.camera(sc, shot, lens=50, loc=(2.3, -4.3, 2.95), target=(2.0, 0, 2.45),
                         fstop=2.0, focus=root, tall=dict(zoom=1.1))
    lib.key(cam, "location", [(1, (2.3, -4.3, 2.95)), (n, (x_end + 0.9, -4.0, 3.0))], interp="LINEAR")
    lib.key(tg, "location", [(1, (2.0, 0, 2.45)), (n, (x_end + 0.1, 0, 2.55))], interp="LINEAR")
    lib.handheld(cam, strength=0.0025, scale=45, seed=4)
    print(f"forest: walk speed {v:.2f} m/s, ape from x=2.9 to {x_end:.2f}")
    lib.compositor(sc, bloom=0.35, vignette=0.4)
    return {}
