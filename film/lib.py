"""Blender helpers shared by the shots: scene set-up, materials, characters,
cameras, procedural meshes and deterministic particles.

Runs inside Blender (``blender -b -P film/build.py -- ...``) or with the
``bpy`` Python module.  Nothing here is random at render time: every seed is
fixed, so any frame can be rendered on its own, in any order, on any machine.
"""
import math
import os

import bpy
import numpy as np
from mathutils import Vector

FILM = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(FILM)
FONTS = os.path.join(FILM, "assets", "fonts")
FPS = 24

RES = {
    ("wide", "preview"): (640, 360), ("tall", "preview"): (360, 640),
    ("wide", "final"): (1920, 1080), ("tall", "final"): (1080, 1920),
}


def hexcol(h, a=1.0):
    """'#rrggbb' (sRGB) -> linear RGBA, the space Blender colour sockets use."""
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return (*lin, a)


# --------------------------------------------------------------------------
# scene

class Shot:
    """Everything a shot module needs to know about how it is being rendered."""

    def __init__(self, sid, fmt="wide", quality="preview", engine="cycles", nframes=48):
        self.sid, self.fmt, self.quality, self.engine = sid, fmt, quality, engine
        self.nframes = nframes
        self.final = quality == "final"
        self.tall = fmt == "tall"

    def t(self, frame):
        """Seconds since the start of the shot for a 1-based local frame."""
        return (frame - 1) / FPS


def new_scene(shot, exposure=0.0, look="AgX - Medium High Contrast"):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.name = shot.sid
    sc.render.fps = FPS
    sc.frame_start, sc.frame_end = 1, shot.nframes
    sc.unit_settings.system = "METRIC"
    w, h = RES[(shot.fmt, shot.quality)]
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.resolution_percentage = 100
    sc.display_settings.display_device = "sRGB"
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = look
    except TypeError:
        pass
    sc.view_settings.exposure = exposure
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.color_depth = "16" if shot.final else "8"
    sc.render.film_transparent = False
    if shot.engine == "eevee":
        setup_eevee(sc, shot)
    else:
        setup_cycles(sc, shot)
    sc.world = bpy.data.worlds.new("world")
    return sc


def setup_cycles(sc, shot):
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.device = "CPU"
    if shot.final:
        _enable_gpu(sc)
    cy.samples = 160 if shot.final else 10
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.02 if shot.final else 0.08
    cy.use_denoising = True
    try:
        cy.denoiser = "OPENIMAGEDENOISE"
    except TypeError:
        pass
    cy.max_bounces = 6 if shot.final else 3
    cy.diffuse_bounces = 3 if shot.final else 2
    cy.glossy_bounces = 3 if shot.final else 1
    cy.transmission_bounces = 6 if shot.final else 3
    cy.volume_bounces = 1 if shot.final else 0
    cy.transparent_max_bounces = 16
    cy.caustics_reflective = cy.caustics_refractive = False
    cy.sample_clamp_indirect = 8.0
    cy.volume_step_rate = 1.0 if shot.final else 4.0
    cy.volume_max_steps = 512 if shot.final else 128
    sc.render.use_motion_blur = shot.final
    sc.render.motion_blur_shutter = 0.5


def _enable_gpu(sc):
    """Use the GPU if Blender can see one (CUDA/OptiX/HIP/Metal/oneAPI)."""
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
    except KeyError:
        return
    for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        devs = [d for d in prefs.devices if d.type == kind]
        if devs:
            for d in prefs.devices:
                d.use = d.type == kind
            sc.cycles.device = "GPU"
            print("Cycles device:", kind, [d.name for d in devs])
            return
    print("Cycles device: CPU (no supported GPU found)")


def setup_eevee(sc, shot):
    sc.render.engine = "BLENDER_EEVEE"
    ee = sc.eevee
    ee.taa_render_samples = 128 if shot.final else 32
    for k, v in (("use_raytracing", True), ("use_shadows", True), ("volumetric_tile_size", "4"),
                 ("volumetric_samples", 128), ("use_volumetric_shadows", True),
                 ("fast_gi_method", "GLOBAL_ILLUMINATION")):
        try:
            setattr(ee, k, v)
        except (AttributeError, TypeError):
            pass
    sc.render.use_motion_blur = shot.final


def link(obj, coll=None):
    (coll or bpy.context.scene.collection).objects.link(obj)
    return obj


# --------------------------------------------------------------------------
# world, lights, fog

def world_color(sc, color, strength=1.0):
    nt = sc.world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg.inputs["Color"].default_value = color if len(color) == 4 else (*color, 1)
    bg.inputs["Strength"].default_value = strength
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    return bg


def world_gradient(sc, bottom, top, strength=1.0, horizon=None, sharp=1.0):
    """Vertical sky gradient (linear RGBA colours), cheap and art-directable."""
    nt = sc.world.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    bg = nt.nodes.new("ShaderNodeBackground")
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    m = nt.nodes.new("ShaderNodeMath")
    m.operation = "POWER"
    m.inputs[1].default_value = sharp
    # world "Generated" is the view direction: z = sin(elevation), 0 at the horizon
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 1.0
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    nt.links.new(mr.outputs[0], m.inputs[0])
    nt.links.new(m.outputs[0], ramp.inputs["Fac"])
    el = ramp.color_ramp.elements
    el[0].color, el[1].color = bottom, top
    if horizon is not None:
        e = el.new(0.06)
        e.color = horizon
    nt.links.new(ramp.outputs[0], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    return bg


def light(kind, name, loc, energy, color=(1, 1, 1), rot=None, target=None, size=None,
          spot_deg=None, blend=0.3):
    ld = bpy.data.lights.new(name, kind)
    ld.energy = energy
    ld.color = color[:3]
    if size is not None:
        if kind == "SUN":
            ld.angle = math.radians(size)
        elif kind == "AREA":
            ld.size = size
        else:
            ld.shadow_soft_size = size
    if kind == "SPOT" and spot_deg:
        ld.spot_size = math.radians(spot_deg)
        ld.spot_blend = blend
    ob = link(bpy.data.objects.new(name, ld))
    ob.location = loc
    if rot is not None:
        ob.rotation_euler = [math.radians(a) for a in rot]
    if target is not None:
        aim(ob, target)
    return ob


def aim(ob, target):
    d = Vector(target) - Vector(ob.location)
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def sun_dir(azimuth, elevation):
    """Rotation (degrees) for a sun lamp shining FROM azimuth/elevation (deg).
    azimuth 0 = from -Y (in front of a camera looking along +Y), 90 = from +X."""
    a, e = math.radians(azimuth), math.radians(elevation)
    src = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    return (-src).to_track_quat("-Z", "Y").to_euler()


def fog_box(name, center, size, density, color=(1, 1, 1, 1), anisotropy=0.3, noise=0.0,
            noise_scale=0.3, height_falloff=None):
    """Volume box.  `height_falloff` (m) thins the fog with height."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = size
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = color
    vol.inputs["Anisotropy"].default_value = anisotropy
    dens = density_value = nt.nodes.new("ShaderNodeValue")
    dens.outputs[0].default_value = density
    cur = dens.outputs[0]
    if noise:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = noise_scale
        nz.inputs["Detail"].default_value = 3
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value = 0.35
        mr.inputs["From Max"].default_value = 0.7
        mr.inputs["To Min"].default_value = 1 - noise
        mr.inputs["To Max"].default_value = 1 + noise
        nt.links.new(nz.outputs["Fac"], mr.inputs["Value"])
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        nt.links.new(cur, mul.inputs[0])
        nt.links.new(mr.outputs[0], mul.inputs[1])
        cur = mul.outputs[0]
    if height_falloff:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Object"], sep.inputs[0])
        # object z in -0.5..0.5 -> world height above box bottom
        ht = nt.nodes.new("ShaderNodeMath")
        ht.operation = "MULTIPLY_ADD"
        ht.inputs[1].default_value = size[2]
        ht.inputs[2].default_value = size[2] / 2
        nt.links.new(sep.outputs["Z"], ht.inputs[0])
        ex = nt.nodes.new("ShaderNodeMath")
        ex.operation = "MULTIPLY"
        ex.inputs[1].default_value = -1.0 / height_falloff
        nt.links.new(ht.outputs[0], ex.inputs[0])
        e2 = nt.nodes.new("ShaderNodeMath")
        e2.operation = "EXPONENT"
        nt.links.new(ex.outputs[0], e2.inputs[0])
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        nt.links.new(cur, mul.inputs[0])
        nt.links.new(e2.outputs[0], mul.inputs[1])
        cur = mul.outputs[0]
    nt.links.new(cur, vol.inputs["Density"])
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    ob.data.materials.append(m)
    ob.visible_shadow = True
    _ = density_value
    return ob


# --------------------------------------------------------------------------
# materials

def material(name, color=(0.5, 0.5, 0.5, 1), rough=0.6, metal=0.0, emit=None, emit_strength=0.0,
             spec=0.5, sss=0.0, transmission=0.0, alpha=1.0, bump=None):
    """Principled material.  `bump` = (scale, strength, detail) of a noise bump."""
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = color
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Specular IOR Level"].default_value = spec
    if sss:
        b.inputs["Subsurface Weight"].default_value = sss
    if transmission:
        b.inputs["Transmission Weight"].default_value = transmission
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
    if emit is not None:
        b.inputs["Emission Color"].default_value = emit
        b.inputs["Emission Strength"].default_value = emit_strength
    nt.links.new(b.outputs[0], out.inputs["Surface"])
    if bump:
        add_noise_bump(nt, b, *bump)
    return m


def add_noise_bump(nt, bsdf, scale=40.0, strength=0.3, detail=6.0, coords="Object"):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = detail
    nt.links.new(tc.outputs[coords], nz.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = strength
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs[0], bsdf.inputs["Normal"])
    return nz


def emission(name, color, strength):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = color
    e.inputs["Strength"].default_value = strength
    nt.links.new(e.outputs[0], out.inputs["Surface"])
    return m


def vertex_color_material(name, rough=0.85, bump=(60.0, 0.25, 8.0), attr="Col", spec=0.3,
                          rough_attr=False):
    """Principled material whose base colour comes from a colour attribute."""
    m = material(name, rough=rough, spec=spec, bump=bump)
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_name = attr
    nt.links.new(a.outputs["Color"], b.inputs["Base Color"])
    return m


def assign(ob, mat):
    ob.data.materials.clear()
    ob.data.materials.append(mat)
    return ob


# --------------------------------------------------------------------------
# noise (numpy) for procedural geometry

def _lattice(seed, n=512):
    rng = np.random.default_rng(seed)
    return rng.random((n, n)).astype(np.float64)


_LAT = {}


def vnoise(x, y, seed=0):
    """2-D value noise in [0,1] with smoothstep interpolation (tiles every 512)."""
    if seed not in _LAT:
        _LAT[seed] = _lattice(seed)
    L = _LAT[seed]
    n = L.shape[0]
    xi, yi = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    xf, yf = x - xi, y - yi
    u, v = xf * xf * (3 - 2 * xf), yf * yf * (3 - 2 * yf)
    x0, y0 = xi % n, yi % n
    x1, y1 = (x0 + 1) % n, (y0 + 1) % n
    a = L[x0, y0] * (1 - u) + L[x1, y0] * u
    b = L[x0, y1] * (1 - u) + L[x1, y1] * u
    return a * (1 - v) + b * v


def fbm(x, y, octaves=5, seed=0, lac=2.0, gain=0.5):
    tot, amp, norm = 0.0, 1.0, 0.0
    for o in range(octaves):
        tot = tot + amp * vnoise(x, y, seed + o * 17)
        norm += amp
        amp *= gain
        x, y = x * lac + 13.1, y * lac + 7.7
    return tot / norm


# --------------------------------------------------------------------------
# meshes

def grid_mesh(name, xs, ys, Z, colors=None, smooth=True):
    """Height-field mesh on the regular grid xs (nx) x ys (ny); Z shape (ny, nx).
    `colors` (ny, nx, 3) linear RGB stored as point colour attribute 'Col'."""
    nx, ny = len(xs), len(ys)
    X, Y = np.meshgrid(xs, ys)
    V = np.stack([X.ravel(), Y.ravel(), np.asarray(Z).ravel()], 1).astype(np.float32)
    idx = np.arange(nx * ny).reshape(ny, nx)
    a, b = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel()
    c, d = idx[1:, 1:].ravel(), idx[1:, :-1].ravel()
    F = np.stack([a, b, c, d], 1)
    return mesh_from_arrays(name, V, F, colors=None if colors is None else colors.reshape(-1, 3),
                            smooth=smooth)


def mesh_from_arrays(name, V, F, colors=None, smooth=True, uv=None):
    me = bpy.data.meshes.new(name)
    nv, nf = len(V), len(F)
    k = F.shape[1]
    me.vertices.add(nv)
    me.vertices.foreach_set("co", np.asarray(V, np.float32).ravel())
    me.loops.add(nf * k)
    me.loops.foreach_set("vertex_index", np.asarray(F, np.int32).ravel())
    me.polygons.add(nf)
    me.polygons.foreach_set("loop_start", np.arange(0, nf * k, k, dtype=np.int32))
    me.polygons.foreach_set("loop_total", np.full(nf, k, np.int32))
    me.update(calc_edges=True)
    me.validate()
    if smooth:
        me.polygons.foreach_set("use_smooth", np.ones(nf, bool))
    if colors is not None:
        ca = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
        rgba = np.concatenate([np.asarray(colors, np.float32), np.ones((nv, 1), np.float32)], 1)
        ca.data.foreach_set("color", rgba.ravel())
    if uv is not None:
        layer = me.uv_layers.new(name="UVMap")
        layer.data.foreach_set("uv", np.asarray(uv, np.float32)[np.asarray(F).ravel()].ravel())
    me.update()
    ob = bpy.data.objects.new(name, me)
    link(ob)
    return ob


def tube(name, path, radii, sides=16, noise=0.0, seed=0, cap=True):
    """Tube along a polyline `path` (n,3) with per-point `radii` (n,)."""
    path = np.asarray(path, float)
    radii = np.broadcast_to(np.asarray(radii, float), (len(path),))
    n = len(path)
    T = np.gradient(path, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    ref = np.array([0.0, 0.0, 1.0]) if abs(T[0][2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    N0 = np.cross(T[0], ref)
    N0 /= np.linalg.norm(N0)
    Ns = [N0]
    for i in range(1, n):            # parallel transport
        Nn = Ns[-1] - np.dot(Ns[-1], T[i]) * T[i]
        Ns.append(Nn / np.linalg.norm(Nn))
    Ns = np.array(Ns)
    Bs = np.cross(T, Ns)
    ang = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    V = []
    for i in range(n):
        r = radii[i]
        if noise:
            r = r * (1 + noise * (fbm(np.cos(ang) * 2 + i * 0.3, np.sin(ang) * 2 + seed, 3, seed) - 0.5) * 2)
        V.append(path[i] + (np.cos(ang)[:, None] * Ns[i] + np.sin(ang)[:, None] * Bs[i]) * np.asarray(r)[..., None]
                 if np.ndim(r) else path[i] + (np.cos(ang)[:, None] * Ns[i] + np.sin(ang)[:, None] * Bs[i]) * r)
    V = np.concatenate(V)
    F = []
    for i in range(n - 1):
        for j in range(sides):
            a, b = i * sides + j, i * sides + (j + 1) % sides
            F.append([a, b, b + sides, a + sides])
    F = np.array(F)
    ob = mesh_from_arrays(name, V, F)
    return ob


def icosphere(name, radius=1.0, subdiv=2, loc=(0, 0, 0)):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=radius, location=loc)
    ob = bpy.context.active_object
    ob.name = name
    ob.data.polygons.foreach_set("use_smooth", np.ones(len(ob.data.polygons), bool))
    ob.data.update()
    return ob


def displace_blob(ob, amount=0.3, scale=1.5, seed=0):
    """Lumpy organic blob: push icosphere vertices along their normal by fbm."""
    me = ob.data
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    r = np.linalg.norm(co, axis=1, keepdims=True)
    nrm = co / r
    d = fbm(nrm[:, 0] * scale + nrm[:, 2] * 3.1 + 10, nrm[:, 1] * scale + nrm[:, 2] * 1.7 + 10, 4, seed)
    co = co + nrm * ((d - 0.5) * 2 * amount * r.mean())[:, None]
    me.vertices.foreach_set("co", co.ravel())
    me.update()
    return ob


def curve_line(name, pts, bevel=0.01, mat=None, resolution=12):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.resolution_u = resolution
    cu.bevel_depth = bevel
    cu.bevel_resolution = 3
    cu.use_fill_caps = True
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)
    for p, c in zip(sp.bezier_points, pts):
        p.co = c
        p.handle_left_type = p.handle_right_type = "AUTO"
    ob = link(bpy.data.objects.new(name, cu))
    if mat:
        cu.materials.append(mat)
    return ob


def text_obj(name, body, font_file, size=1.0, extrude=0.0, bevel=0.0, align="CENTER",
             spacing=1.0, line=1.0, mat=None):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body
    cu.font = bpy.data.fonts.load(os.path.join(FONTS, font_file), check_existing=True)
    cu.size = size
    cu.extrude = extrude
    cu.bevel_depth = bevel
    cu.bevel_resolution = 4
    cu.align_x = align
    cu.align_y = "CENTER"
    cu.space_character = spacing
    cu.space_line = line
    ob = link(bpy.data.objects.new(name, cu))
    if mat:
        cu.materials.append(mat)
    return ob


# --------------------------------------------------------------------------
# characters

_FOOT = {"biped": ("foot_l", "foot_r"), "quadruped": ("foot_l", "foot_r")}


def character(mid, action="Idle", loc=(0, 0, 0), yaw=0.0, start=1, nframes=400, offset=0.0,
              speed=1.0):
    """Import models/<mid>.glb and play `action` on a looping NLA strip.

    The models face -Y.  `yaw` (deg) turns the character about Z.  `offset`
    (frames) shifts the cycle phase so a group does not move in unison;
    `speed` < 1 slows the cycle.  Returns (root_empty, armature, meshes).
    """
    before = set(bpy.data.objects)
    acts_before = set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT, "models", mid + ".glb"))
    new = [o for o in bpy.data.objects if o not in before]
    for o in list(new):        # custom bone-shape sphere the importer adds
        if o.type == "MESH" and o.parent is None and o.name.startswith("Icosphere"):
            new.remove(o)
            bpy.data.objects.remove(o, do_unlink=True)
    arm = next(o for o in new if o.type == "ARMATURE")
    meshes = [o for o in new if o.type == "MESH"]
    acts = {a.name.split(".")[0]: a for a in bpy.data.actions if a not in acts_before}
    root = link(bpy.data.objects.new("CHAR_" + mid, None))
    root.empty_display_size = 0.3
    arm.parent = root
    root.location = loc
    root.rotation_euler = (0, 0, math.radians(yaw))
    set_action(arm, acts[action], start=start, nframes=nframes, offset=offset, speed=speed)
    arm["actions"] = list(acts)
    root["mid"] = mid
    for m in meshes:
        m.visible_shadow = True
    return root, arm, meshes, acts


def set_action(arm, act, start=1, nframes=400, offset=0.0, speed=1.0):
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = None
    for tr in list(ad.nla_tracks):
        ad.nla_tracks.remove(tr)
    tr = ad.nla_tracks.new()
    a0, a1 = act.frame_range
    cyc = max(a1 - a0, 1.0) / speed                 # scaled cycle length
    strip = tr.strips.new(act.name, int(start), act)
    try:
        if strip.action_slot is None and len(act.slots):
            strip.action_slot = act.slots[0]
    except AttributeError:
        pass
    strip.scale = 1.0 / speed
    strip.repeat = math.ceil((nframes + 2 * cyc) / cyc) + 1
    strip.frame_start_ui = start - cyc - (offset % cyc)
    strip.extrapolation = "HOLD"
    return strip


def bone_world(arm, bone, frame=None):
    if frame is not None:
        bpy.context.scene.frame_set(frame)
    pb = arm.pose.bones[bone]
    return arm.matrix_world @ pb.head


def walk_speed(arm, frames=60):
    """Ground speed (m/s) implied by an in-place walk: median speed of the
    lower (planted) foot, measured in the armature's own space."""
    sc = bpy.context.scene
    fl, fr = "foot_l", "foot_r"
    P = []
    for f in range(1, frames + 1):
        sc.frame_set(f)
        P.append([np.array(arm.pose.bones[b].head) for b in (fl, fr)])
    P = np.array(P)                                      # (frames, 2, 3)
    vel = np.diff(P, axis=0) * FPS
    low = np.argmin(P[:-1, :, 2], axis=1)
    planted = vel[np.arange(len(low)), low]               # (frames-1, 3)
    # forward is -Y in armature space: a planted foot slides towards +Y
    return float(np.median(planted[:, 1]))


def walk_path(root, arm, start_xy, heading_deg, nframes, speed=None, z=0.0):
    """Move `root` in a straight line at the walk's own ground speed so feet
    do not slide.  heading_deg: direction of travel (0 = -Y, 90 = +X)."""
    v = speed if speed is not None else walk_speed(arm)
    h = math.radians(heading_deg)
    d = Vector((math.sin(h), -math.cos(h), 0))
    p0 = Vector((start_xy[0], start_xy[1], z))
    root.rotation_euler = (0, 0, h)
    root.location = p0
    root.keyframe_insert("location", frame=1)
    root.location = p0 + d * v * (nframes - 1) / FPS
    root.keyframe_insert("location", frame=nframes)
    linear(root)
    return v


def linear(ob, extrapolate=True):
    ad = ob.animation_data
    if not ad or not ad.action:
        return
    for fc in fcurves(ad.action):
        for k in fc.keyframe_points:
            k.interpolation = "LINEAR"
        if extrapolate:
            fc.extrapolation = "LINEAR"


def fcurves(action):
    """F-curves of an action (Blender 4.4+ layered actions or older)."""
    try:
        return list(action.fcurves)
    except AttributeError:
        out = []
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    out.extend(bag.fcurves)
        return out


def ease(ob, kind="BEZIER"):
    ad = ob.animation_data
    if not ad or not ad.action:
        return
    for fc in fcurves(ad.action):
        for k in fc.keyframe_points:
            k.interpolation = kind
            if kind == "BEZIER":
                k.handle_left_type = k.handle_right_type = "AUTO_CLAMPED"


def flicker(ob, path, base, amount, scale=3.0, seed=0, index=-1):
    """Keyframe a property once and add an F-curve noise modifier (firelight)."""
    tgt = ob
    if index >= 0:
        getattr(tgt, path)[index] = base
        tgt.keyframe_insert(path, index=index, frame=1)
    else:
        setattr(tgt, path, base)
        tgt.keyframe_insert(path, frame=1)
    for fc in fcurves(tgt.animation_data.action):
        if fc.data_path.endswith(path):
            mod = fc.modifiers.new("NOISE")
            mod.scale = scale
            mod.strength = amount
            mod.phase = seed * 7.3
            mod.depth = 2


# --------------------------------------------------------------------------
# cameras

def camera(sc, shot, name="cam", lens=35.0, loc=(0, -5, 1.6), target=(0, 0, 1.0), fstop=None,
           focus=None, tall=None):
    """Camera aimed at an empty `target` (animate either).  For the vertical
    9:16 version the lens keeps the same horizontal scale as the centre of
    the 16:9 frame; `tall` = dict(zoom=, shift_x=, shift_y=) recomposes it."""
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_fit = "HORIZONTAL"
    cd.sensor_width = 36.0
    cd.clip_start, cd.clip_end = 0.05, 5000
    if shot.tall:
        tz = tall or {}
        cd.sensor_width = 36.0 * 9 / 16 / tz.get("zoom", 1.0)
        cd.shift_x = tz.get("shift_x", 0.0)
        cd.shift_y = tz.get("shift_y", 0.0)
    ob = link(bpy.data.objects.new(name, cd))
    ob.location = loc
    tg = link(bpy.data.objects.new(name + "_target", None))
    tg.location = target
    c = ob.constraints.new("TRACK_TO")
    c.target = tg
    c.track_axis = "TRACK_NEGATIVE_Z"
    c.up_axis = "UP_Y"
    if fstop:
        cd.dof.use_dof = True
        cd.dof.aperture_fstop = fstop
        if focus is None:
            cd.dof.focus_object = tg
        elif isinstance(focus, (int, float)):
            cd.dof.focus_distance = focus
        else:
            cd.dof.focus_object = focus
    sc.camera = ob
    return ob, tg


def key(ob, path, frames_values, interp="BEZIER", index=-1):
    """keyframes: [(frame, value), ...].  `path` may be dotted, e.g. on a
    camera's data block: key(cam.data, "dof.focus_distance", ...)."""
    parts = path.split(".")
    tgt = ob
    for p in parts[:-1]:
        tgt = getattr(tgt, p)
    for f, v in frames_values:
        if index >= 0:
            getattr(tgt, parts[-1])[index] = v
            ob.keyframe_insert(path, index=index, frame=f)
        else:
            setattr(tgt, parts[-1], v)
            ob.keyframe_insert(path, frame=f)
    ad = ob.animation_data
    for fc in fcurves(ad.action):
        if fc.data_path == path and (index < 0 or fc.array_index == index):
            for k in fc.keyframe_points:
                k.interpolation = interp
                if interp == "BEZIER":
                    k.handle_left_type = k.handle_right_type = "AUTO_CLAMPED"


def handheld(cam_ob, strength=0.004, scale=30.0, seed=1):
    """Subtle hand-held wobble on rotation (after the Track-To, via delta)."""
    for i in range(3):
        cam_ob.delta_rotation_euler[i] = 0.0
        cam_ob.keyframe_insert("delta_rotation_euler", index=i, frame=1)
    for fc in fcurves(cam_ob.animation_data.action):
        if fc.data_path == "delta_rotation_euler":
            m = fc.modifiers.new("NOISE")
            m.scale = scale
            m.strength = strength * (0.5 if fc.array_index == 2 else 1.0)
            m.phase = seed * 10 + fc.array_index * 3.3


# --------------------------------------------------------------------------
# deterministic particles (dust motes, embers, ash)

class Motes:
    """N small icosahedra whose positions are an analytic function of time,
    rewritten before each frame.  Deterministic, so frames can render in any
    order.  `fn(t, base, rng_vals) -> positions, scales`."""

    def __init__(self, name, n, mat, size=0.01, seed=0):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=1.0)
        proto = bpy.context.active_object
        pv = np.array([v.co[:] for v in proto.data.vertices])
        pf = np.array([p.vertices[:] for p in proto.data.polygons])
        bpy.data.objects.remove(proto, do_unlink=True)
        self.pv, self.n, self.size = pv, n, size
        V = np.zeros((n * len(pv), 3))
        F = (pf[None, :, :] + (np.arange(n) * len(pv))[:, None, None]).reshape(-1, 3)
        self.ob = mesh_from_arrays(name, V, F, smooth=False)
        assign(self.ob, mat)
        self.ob.visible_shadow = False
        rng = np.random.default_rng(seed)
        self.r = rng.random((n, 8))

    def update(self, pos, scale):
        V = (pos[:, None, :] + self.pv[None, :, :] * (self.size * scale)[:, None, None]).reshape(-1, 3)
        me = self.ob.data
        me.vertices.foreach_set("co", V.astype(np.float32).ravel())
        me.update()


# --------------------------------------------------------------------------
# compositor: gentle bloom + lens vignette, rendered into every frame

def compositor(sc, bloom=0.3, threshold=1.0, size=0.6, vignette=0.3):
    try:
        tree = bpy.data.node_groups.new("comp", "CompositorNodeTree")
        sc.compositing_node_group = tree
    except Exception as e:                     # older Blender: skip the extras
        print("compositor skipped:", e)
        return
    tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    n, ln = tree.nodes, tree.links
    rl = n.new("CompositorNodeRLayers")
    rl.scene = sc
    out = n.new("NodeGroupOutput")
    cur = rl.outputs["Image"]
    if bloom:
        gl = n.new("CompositorNodeGlare")
        gl.inputs["Type"].default_value = "Bloom"
        gl.inputs["Threshold"].default_value = threshold
        gl.inputs["Strength"].default_value = bloom
        gl.inputs["Size"].default_value = size
        ln.new(cur, gl.inputs["Image"])
        cur = gl.outputs["Image"]
    if vignette:
        em = n.new("CompositorNodeEllipseMask")
        em.inputs["Size"].default_value = (1.25, 1.25)
        bl = n.new("CompositorNodeBlur")
        r = sc.render.resolution_x // 3
        bl.inputs["Size"].default_value = (r, r)
        ln.new(em.outputs["Mask"], bl.inputs["Image"])
        mx = n.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        mx.blend_type = "MULTIPLY"
        mx.inputs[0].default_value = vignette
        ln.new(cur, mx.inputs[6])
        ln.new(bl.outputs["Image"], mx.inputs[7])
        cur = mx.outputs[2]
    ln.new(cur, out.inputs[0])
