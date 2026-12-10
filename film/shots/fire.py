"""S5 · Fire.  Night.  Homo erectus stands over a fire, lit from below;
embers rise.  Cut to a close-up of an Acheulean hand axe by the hearth,
then a rack focus up to the face.  Card: "Fire. Tools. The whole world."
(Controlled fire is debated before ~1 million years ago; Acheulean hand
axes are made by H. erectus from ~1.76 million years ago.)"""
import math

import bpy
import numpy as np

import lib
from lib import hexcol

FIRE = (0.0, -0.35, 0.0)
CUT = 109                       # local frame of the cut to the close-up


def fire_volume(shot):
    bpy.ops.mesh.primitive_cube_add(size=2, location=(FIRE[0], FIRE[1], 0.55))
    ob = bpy.context.active_object
    ob.name = "flames"
    ob.scale = (0.42, 0.42, 0.6)
    m = bpy.data.materials.new("flames")
    nt = m.node_tree
    nt.nodes.clear()
    N, L = nt.nodes, nt.links
    out = N.new("ShaderNodeOutputMaterial")
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping")
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    mp.inputs["Scale"].default_value = (1.6, 1.6, 0.9)
    nz = N.new("ShaderNodeTexNoise")
    nz.noise_dimensions = "4D"
    nz.inputs["Scale"].default_value = 2.2
    nz.inputs["Detail"].default_value = 5
    nz.inputs["Roughness"].default_value = 0.6
    nz.inputs["Distortion"].default_value = 0.6
    L.new(mp.outputs[0], nz.inputs["Vector"])
    # shape: a flickering cone that thins with height
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["Object"], sep.inputs[0])

    def math_node(op, a=None, b=None, va=None, vb=None):
        n = N.new("ShaderNodeMath")
        n.operation = op
        if a is not None:
            L.new(a, n.inputs[0])
        elif va is not None:
            n.inputs[0].default_value = va
        if b is not None:
            L.new(b, n.inputs[1])
        elif vb is not None:
            n.inputs[1].default_value = vb
        return n.outputs[0]

    h = math_node("MULTIPLY_ADD", sep.outputs["Z"], None, vb=0.5)
    N[-1].inputs[2].default_value = 0.5                     # h = z/2 + 0.5 in 0..1
    rx = math_node("MULTIPLY", sep.outputs["X"], sep.outputs["X"])
    ry = math_node("MULTIPLY", sep.outputs["Y"], sep.outputs["Y"])
    r = math_node("SQRT", math_node("ADD", rx, ry))
    width = math_node("MULTIPLY_ADD", math_node("SUBTRACT", None, h, va=1.0), None, vb=0.75)
    N[-1].inputs[2].default_value = 0.08
    cone = math_node("SUBTRACT", None, math_node("DIVIDE", r, width), va=1.0)
    cone = math_node("MAXIMUM", cone, None, vb=0.0)
    fall = math_node("POWER", math_node("SUBTRACT", None, h, va=1.0), None, vb=1.4)
    nf = math_node("MULTIPLY", math_node("SUBTRACT", nz.outputs["Fac"], None, vb=0.42), None, vb=4.0)
    nf = math_node("MAXIMUM", nf, None, vb=0.0)
    d = math_node("MULTIPLY", math_node("MULTIPLY", nf, cone), fall)
    d = math_node("MULTIPLY", d, None, vb=2.2)
    ramp = N.new("ShaderNodeValToRGB")
    el = ramp.color_ramp.elements
    el[0].position, el[0].color = 0.0, (0, 0, 0, 1)
    el[1].position, el[1].color = 1.0, hexcol("#fff1c4")
    for pos, c in ((0.12, "#5a0d02"), (0.3, "#d1420a"), (0.55, "#ff9a2a")):
        e = el.new(pos)
        e.color = hexcol(c)
    L.new(d, ramp.inputs["Fac"])
    em = N.new("ShaderNodeEmission")
    L.new(ramp.outputs["Color"], em.inputs["Color"])
    strength = math_node("MULTIPLY", d, None, vb=26.0)
    L.new(strength, em.inputs["Strength"])
    L.new(em.outputs[0], out.inputs["Volume"])
    ob.data.materials.append(m)
    ob.visible_shadow = False
    # rising + evolving
    n = shot.nframes
    for f, val in ((1, 0.0), (n, -1.9 * n / 24)):
        mp.inputs["Location"].default_value[2] = val
        mp.inputs["Location"].keyframe_insert("default_value", index=2, frame=f)
    for f, val in ((1, 0.0), (n, 1.2 * n / 24)):
        nz.inputs["W"].default_value = val
        nz.inputs["W"].keyframe_insert("default_value", frame=f)
    for fc in lib.fcurves(nt.animation_data.action):
        for k in fc.keyframe_points:
            k.interpolation = "LINEAR"
    return ob


def hand_axe(loc, rot_z, mat):
    """Acheulean biface: a teardrop, thick at the butt, worked to a point."""
    ob = lib.icosphere("handaxe", radius=1.0, subdiv=4, loc=(0, 0, 0))
    me = ob.data
    co = np.array([v.co[:] for v in me.vertices])
    x = co[:, 0]                                   # -1 butt .. +1 tip
    taper = np.clip(1.0 - 0.55 * (x + 1) / 2, 0.2, 1) * np.sqrt(np.clip(1 - (x * 0.98) ** 2, 0, 1)) / \
        np.sqrt(np.clip(1 - x ** 2, 1e-4, 1))
    co[:, 1] *= np.where(np.abs(x) < 1, taper, 0.3)
    co[:, 2] *= 0.42 * (1.15 - 0.45 * (x + 1) / 2)
    # flake scars: shallow facets
    sc = np.abs(np.sin(co[:, 0] * 9 + co[:, 1] * 7)) * 0.04 + np.abs(np.sin(co[:, 1] * 11 - co[:, 0] * 5)) * 0.03
    co[:, 2] -= np.sign(co[:, 2]) * sc
    co *= np.array([0.085, 0.05, 0.05])
    me.vertices.foreach_set("co", co.ravel())
    me.update()
    ob.location = loc
    ob.rotation_euler = (0.05, 0.0, rot_z)
    lib.assign(ob, mat)
    for p in me.polygons:
        p.use_smooth = False
    return ob


def stars_world(sc):
    nt = sc.world.node_tree
    nt.nodes.clear()
    N, L = nt.nodes, nt.links
    out = N.new("ShaderNodeOutputWorld")
    tc = N.new("ShaderNodeTexCoord")
    vor = N.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 420
    L.new(tc.outputs["Generated"], vor.inputs["Vector"])
    mr = N.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.06
    mr.inputs["From Max"].default_value = 0.0
    L.new(vor.outputs["Distance"], mr.inputs["Value"])
    pw = N.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = 6
    L.new(mr.outputs[0], pw.inputs[0])
    sky = N.new("ShaderNodeMixRGB") if hasattr(bpy.types, "ShaderNodeMixRGB") else None
    bg = N.new("ShaderNodeBackground")
    add = N.new("ShaderNodeMath")
    add.operation = "MULTIPLY_ADD"
    add.inputs[1].default_value = 3.0
    add.inputs[2].default_value = 0.012
    L.new(pw.outputs[0], add.inputs[0])
    L.new(add.outputs[0], bg.inputs["Strength"])
    bg.inputs["Color"].default_value = hexcol("#9fb4d6")
    L.new(bg.outputs[0], out.inputs["Surface"])
    _ = sky


def soil_material():
    """Dark earth, greyer with ash towards the hearth."""
    m = lib.material("soil", hexcol("#3b2c20"), rough=1.0, bump=(90.0, 0.9, 10.0))
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 6.0
    nz.inputs["Detail"].default_value = 8
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = hexcol("#1c1611")
    ramp.color_ramp.elements[1].color = hexcol("#3a2d22")
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    # ash ring round the fire
    grad = nt.nodes.new("ShaderNodeTexGradient")
    grad.gradient_type = "SPHERICAL"
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (-FIRE[0] / 0.9, -FIRE[1] / 0.9, 0)
    mp.inputs["Scale"].default_value = (1 / 0.9, 1 / 0.9, 1)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs[0], grad.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(grad.outputs["Fac"], mix.inputs[0])
    nt.links.new(ramp.outputs["Color"], mix.inputs[6])
    mix.inputs[7].default_value = hexcol("#3e3a36")
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    return m


def build(shot):
    sc = lib.new_scene(shot, exposure=0.0)
    stars_world(sc)
    n = shot.nframes
    rng = np.random.default_rng(2)

    # ground, hearth stones, logs
    gx, gy = np.linspace(-30, 30, 160), np.linspace(-12, 200, 160)
    GX, GY = np.meshgrid(gx, gy)
    hills = np.clip((GY - 40) / 160, 0, 1) * (6 + 14 * lib.fbm(GX * 0.03, GY * 0.01, 3, 4))
    g = lib.grid_mesh("ground", gx, gy, hills + (lib.fbm(GX * 0.8, GY * 0.8, 4, 2) - 0.5) * 0.06)
    lib.assign(g, soil_material())
    stone = lib.material("stone", hexcol("#3a3632"), rough=0.85, bump=(140.0, 1.0, 12.0))
    for i in range(11):
        a = i / 11 * 2 * np.pi + rng.random() * 0.2
        ob = lib.icosphere(f"stone{i}", radius=0.07 + 0.03 * rng.random(), subdiv=4,
                           loc=(FIRE[0] + np.cos(a) * 0.36, FIRE[1] + np.sin(a) * 0.36, 0.03))
        ob.scale = (1.3, 1.0, 0.7)
        lib.displace_blob(ob, 0.25, 2.0, i)
        lib.assign(ob, stone)
    wood = lib.material("wood", hexcol("#2a1a10"), rough=0.85, bump=(18.0, 0.5, 6.0))
    ember_m = lib.material("char", hexcol("#1a0f0a"), rough=0.9, emit=hexcol("#ff5a14"), emit_strength=1.5)
    for i in range(4):
        a = i * np.pi / 2 + 0.4
        p0 = np.array([FIRE[0] + np.cos(a) * 0.32, FIRE[1] + np.sin(a) * 0.32, 0.03])
        p1 = np.array([FIRE[0] - np.cos(a) * 0.05, FIRE[1] - np.sin(a) * 0.05, 0.16])
        lib.assign(lib.tube(f"log{i}", [p0, (p0 + p1) / 2, p1], [0.035, 0.032, 0.025], sides=10,
                            noise=0.1, seed=i), wood if i % 2 else ember_m)
    fire_volume(shot)

    # hand axe on a flat stone by the hearth
    slab = lib.icosphere("slab", radius=0.16, subdiv=4, loc=(-0.42, -0.85, 0.01))
    slab.scale = (1.1, 0.85, 0.16)
    lib.displace_blob(slab, 0.3, 3.0, 7)
    lib.assign(slab, stone)
    flint = lib.material("flint", hexcol("#5e5244"), rough=0.4, spec=0.6, bump=(90.0, 0.25, 6.0))
    hand_axe((-0.42, -0.85, 0.045), math.radians(25), flint)
    for i in range(6):                              # waste flakes
        fl = lib.icosphere(f"flake{i}", radius=0.02, subdiv=1,
                           loc=(-0.6 + 0.35 * rng.random(), -1.0 + 0.3 * rng.random(), 0.004))
        fl.scale = (1.2, 0.8, 0.15)
        lib.assign(fl, flint)

    # Homo erectus, standing over the fire
    root, arm, meshes, acts = lib.character("erectus", "Idle", loc=(0.32, 0.62, 0.0), yaw=-12,
                                            nframes=n)

    # light: firelight with flicker, a cold moon rim from behind
    fl1 = lib.light("POINT", "fire_key", (FIRE[0], FIRE[1], 0.5), 150, color=hexcol("#ff9440"), size=0.25)
    lib.flicker(fl1.data, "energy", 150, 45, scale=2.5, seed=1)
    fl2 = lib.light("POINT", "fire_low", (FIRE[0] + 0.1, FIRE[1] - 0.1, 0.25), 45, color=hexcol("#ff6a20"),
                    size=0.2)
    lib.flicker(fl2.data, "energy", 45, 18, scale=1.5, seed=2)
    lib.key(fl2.data, "energy", [(CUT - 1, 45.0), (CUT, 14.0)], interp="CONSTANT")
    moon = lib.light("SUN", "moon", (0, 0, 10), 0.35, color=hexcol("#8fa8d8"), size=1.0)
    moon.rotation_euler = lib.sun_dir(165, 28)

    # embers
    emb = lib.Motes("embers", 80, lib.emission("ember", hexcol("#ff8a2a"), 12.0), size=0.0028, seed=9)
    r = emb.r

    def update(f):
        t = shot.t(f)
        life = 1.6 + 1.6 * r[:, 0]
        age = (t + r[:, 1] * life) % life
        k = age / life
        x = FIRE[0] + (r[:, 2] - 0.5) * 0.3 + 0.12 * np.sin(age * 3 + r[:, 3] * 6) * k
        y = FIRE[1] + (r[:, 4] - 0.5) * 0.3 + 0.12 * np.cos(age * 2.5 + r[:, 5] * 6) * k
        z = 0.25 + age * (0.5 + 0.5 * r[:, 6]) + 0.2 * k * k
        emb.update(np.stack([x, y, z], 1), (1 - k) * (0.5 + r[:, 7]))

    # camera A: low, fire in the foreground, figure behind it
    camA, tgA = lib.camera(sc, shot, "camA", lens=28, loc=(-0.7, -2.5, 0.62), target=(0.15, 0.4, 0.98),
                           fstop=2.0, focus=3.1, tall=dict(zoom=0.9, shift_x=0.03))
    lib.key(camA, "location", [(1, (-0.7, -2.5, 0.62)), (CUT, (-0.5, -2.05, 0.7))])
    lib.handheld(camA, strength=0.003, scale=30, seed=3)
    # camera B: hand axe, rack focus up to the face
    camB, tgB = lib.camera(sc, shot, "camB", lens=55, loc=(-0.95, -1.75, 0.32),
                           target=(-0.42, -0.85, 0.06), fstop=1.8, tall=dict(zoom=1.0))
    camB.data.dof.focus_object = None
    face = lib.bone_world(arm, "head", 1)
    d_axe = math.dist(camB.location, (-0.42, -0.85, 0.06))
    d_face = math.dist(camB.location, (face[0], face[1], face[2] + 0.1))
    t1, t2 = CUT + 30, CUT + 66
    lib.key(camB.data, "dof.focus_distance", [(CUT, d_axe), (t1, d_axe), (t2, d_face)])
    lib.key(tgB, "location", [(CUT, (-0.42, -0.85, 0.06)), (t1, (-0.40, -0.80, 0.08)),
                              (t2 + 10, (face[0] - 0.1, face[1], face[2] - 0.1))])
    lib.key(camB, "location", [(CUT, (-0.95, -1.75, 0.32)), (n, (-0.85, -1.6, 0.5))])
    lib.handheld(camB, strength=0.002, scale=30, seed=5)
    m1 = sc.timeline_markers.new("A", frame=1)
    m1.camera = camA
    m2 = sc.timeline_markers.new("B", frame=CUT)
    m2.camera = camB
    sc.camera = camA
    # the close-up is graded darker so the flint and flames carry the frame
    lib.key(sc, "view_settings.exposure", [(CUT - 1, 0.0), (CUT, -0.9)], interp="CONSTANT")

    lib.compositor(sc, bloom=0.45, threshold=0.9, size=0.7, vignette=0.45)
    return dict(update=update)
