"""Extra geometry: eyeballs and clothing (hair is in hair.py)."""
import math

import bpy
import numpy as np


CORNEA_DEG = 29.0      # limbus: the cornea covers ~29 degrees either side of the axis


def make_eyes(body, name="eyes", segments=36, rings=30, bulge=0.085):
    """Two eyeballs with the pole (iris) facing forward and a corneal bulge
    over the iris (the cornea is a smaller, steeper sphere: ~1 mm proud of
    the eyeball at its centre), so highlights slide across it as the eye
    and the light move.  Rings are packed toward the front, where the
    curvature changes.  UVs are a polar projection of the front hemisphere
    so a simple disc texture maps on."""
    verts, faces, uvs = [], [], []
    R = body.head_rot
    r = body.eye_r
    s0 = math.sin(math.radians(CORNEA_DEG))
    for center in (body.point("eyeL"), body.point("eyeR")):
        base = len(verts)
        # local axes: pole along character-forward (-Y), carried by the head rotation
        for i in range(rings + 1):
            th = math.pi * (i / rings) ** 1.35  # 0 at the front pole, denser near it
            rr_c = r * (1 + bulge * max(0.0, 1 - (math.sin(th) / s0) ** 2)) if th < math.radians(CORNEA_DEG) else r
            for j in range(segments):
                ph = 2 * math.pi * j / segments
                local = np.array([math.sin(th) * math.cos(ph), -math.cos(th), math.sin(th) * math.sin(ph)])
                verts.append(center + (R @ local) * rr_c)
                rr = th / math.pi                # 0 centre .. 1 back pole
                uvs.append((0.5 + 0.5 * rr * math.cos(ph), 0.5 + 0.5 * rr * math.sin(ph)))
        for i in range(rings):
            for j in range(segments):
                a = base + i * segments + j
                b = base + i * segments + (j + 1) % segments
                c = base + (i + 1) * segments + (j + 1) % segments
                d = base + (i + 1) * segments + j
                faces.append((a, d, c, b))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in verts], [], faces)
    layer = mesh.uv_layers.new(name="UVMap")
    flat = []
    for poly in mesh.polygons:
        for vi in poly.vertices:
            flat.extend(uvs[vi])
    layer.data.foreach_set("uv", flat)
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _tileable_noise(size, seed, beta=1.6, aniso=1.0):
    """Tileable fractal noise in [0, 1] (filtered white noise in Fourier space)."""
    rng = np.random.default_rng(seed)
    f = np.fft.fft2(rng.standard_normal((size, size)))
    fy = np.fft.fftfreq(size)[:, None] * aniso
    fx = np.fft.fftfreq(size)[None, :]
    k = np.sqrt(fx * fx + fy * fy)
    k[0, 0] = 1.0
    a = np.real(np.fft.ifft2(f / k ** beta))
    a = (a - a.min()) / (a.max() - a.min())
    return a


def make_wrap(body, out_dir, top=-66.0, bottom=-101.0, color=((96, 70, 48), (150, 116, 84)),
              thickness=0.011, name="wrap", tile=5.0, seed=7):
    """A hide wrapped round the hips: body faces between two canonical
    heights (cm below eye level), lifted off the skin, with a ragged hem."""
    import os
    from PIL import Image
    from . import masks as M
    from . import texture as tx
    me = body.obj.data
    can = body._can(body.Vm)
    U, X = can[:, 2], can[:, 0]
    rng = np.random.default_rng(seed)
    # ragged hem: the cut-off height wobbles around the body
    ang = np.arctan2(can[:, 1], can[:, 0])
    hem = bottom + 3.0 * np.sin(ang * 3 + 0.7) + 2.0 * np.sin(ang * 7 + 2.0)
    waist = top + 1.5 * np.sin(ang * 2 + 1.0)
    inside = (U < waist) & (U > hem) & (np.abs(X) < 30.0)
    polys, loops_uv = [], []
    uvl = me.uv_layers.active.data
    for poly in me.polygons:
        vs = list(poly.vertices)
        if all(inside[v] for v in vs):
            polys.append(vs)
            loops_uv.append([tuple(uvl[li].uv) for li in poly.loop_indices])
    used = sorted({v for p in polys for v in p})
    remap = {v: i for i, v in enumerate(used)}
    me.calc_loop_triangles()
    tris = np.empty(len(me.loop_triangles) * 3, dtype=np.int32)
    me.loop_triangles.foreach_get("vertices", tris)
    N = M.vertex_normals(body.V, tris.reshape(-1, 3))
    used_a = np.array(used)
    t = (U[used_a] - waist[used_a]) / (hem[used_a] - waist[used_a])          # 0 waist .. 1 hem
    k = body.scale
    off = thickness * k * (0.9 + 1.3 * t) + 0.004 * k * np.sin(ang[used_a] * 11 + U[used_a] * 0.4)
    P = body.V[used_a] + N[used_a] * off[:, None]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(p) for p in P], [], [[remap[v] for v in p] for p in polys])
    layer = mesh.uv_layers.new(name="UVMap")
    flat = []
    for uvs in loops_uv:
        for (a, b) in uvs:
            flat.extend((a * tile, b * tile))
    layer.data.foreach_set("uv", flat)
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    # skin weights copied from the body
    Wl = body.W[used_a].copy()
    order = np.argsort(-Wl, axis=1)
    keepm = np.zeros_like(Wl, dtype=bool)
    np.put_along_axis(keepm, order[:, :4], True, axis=1)
    Wl[~keepm] = 0
    Wl /= Wl.sum(1, keepdims=True)
    for j, b in enumerate(body.bones):
        nz = np.nonzero(Wl[:, j] > 1e-4)[0]
        if len(nz):
            vg = obj.vertex_groups.new(name=b)
            for i in nz:
                vg.add([int(i)], float(Wl[i, j]), "REPLACE")
    # tileable hide texture
    size = 256
    n1 = _tileable_noise(size, seed, 1.7)
    n2 = _tileable_noise(size, seed + 1, 1.1, aniso=0.35)
    dark = tx.srgb_to_linear(np.array(color[0], np.float32) / 255)
    light = tx.srgb_to_linear(np.array(color[1], np.float32) / 255)
    mix = np.clip(0.55 * n1 + 0.45 * n2, 0, 1)
    col = dark[None, None, :] + (light - dark)[None, None, :] * mix[:, :, None]
    h = 0.6 * n2 + 0.4 * n1
    nrm = tx.height_to_normal(np.pad(h, 1, mode="wrap"), 5.0)[1:-1, 1:-1]
    os.makedirs(out_dir, exist_ok=True)
    sid = body.spec["id"]
    pc = os.path.join(out_dir, f"{sid}_hide.jpg")
    pn = os.path.join(out_dir, f"{sid}_hide_n.jpg")
    Image.fromarray((tx.linear_to_srgb(col) * 255 + 0.5).astype(np.uint8)).save(pc, quality=88)
    Image.fromarray((np.clip(nrm, 0, 1) * 255 + 0.5).astype(np.uint8)).save(pn, quality=88)
    m = bpy.data.materials.new(f"{sid}_hide")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexImage")
    tc.image = bpy.data.images.load(pc)
    nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = bpy.data.images.load(pn)
    tn.image.colorspace_settings.name = "Non-Color"
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.86
    bsdf.inputs["Metallic"].default_value = 0.0
    m.use_backface_culling = False
    obj.data.materials.append(m)
    return obj


# ------------------------------------------------------------------ clothing
def _hide_material(body, out_dir, tag, color, seed, rough=0.86, size=256, fur=0.0):
    """Tileable hide (or fur-side-out hide) material."""
    import os
    from PIL import Image
    from . import texture as tx
    n1 = _tileable_noise(size, seed, 1.7)
    n2 = _tileable_noise(size, seed + 1, 1.1, aniso=0.35)
    n3 = _tileable_noise(size, seed + 2, 0.6, aniso=0.12)            # fine fibre / fur streaks
    dark = tx.srgb_to_linear(np.array(color[0], np.float32) / 255)
    light = tx.srgb_to_linear(np.array(color[1], np.float32) / 255)
    mix = np.clip(0.5 * n1 + 0.35 * n2 + fur * 0.6 * (n3 - 0.5) + 0.15, 0, 1)
    col = dark[None, None, :] + (light - dark)[None, None, :] * mix[:, :, None]
    h = 0.55 * n2 + 0.35 * n1 + fur * 0.8 * n3
    nrm = tx.height_to_normal(np.pad(h, 1, mode="wrap"), 5.0 + 6.0 * fur)[1:-1, 1:-1]
    os.makedirs(out_dir, exist_ok=True)
    sid = body.spec["id"]
    pc = os.path.join(out_dir, f"{sid}_{tag}.jpg")
    pn = os.path.join(out_dir, f"{sid}_{tag}_n.jpg")
    Image.fromarray((tx.linear_to_srgb(col) * 255 + 0.5).astype(np.uint8)).save(pc, quality=88)
    Image.fromarray((np.clip(nrm, 0, 1) * 255 + 0.5).astype(np.uint8)).save(pn, quality=88)
    m = bpy.data.materials.new(f"{sid}_{tag}")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexImage")
    tc.image = bpy.data.images.load(pc)
    nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = bpy.data.images.load(pn)
    tn.image.colorspace_settings.name = "Non-Color"
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = 0.0
    m.use_backface_culling = False
    return m


def _skin_object(name, P, faces, uvs, Wl, bones, mat):
    """Mesh object with per-vertex UVs (uvs indexed like P) and weights."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(p) for p in P], [], [list(map(int, f)) for f in faces])
    mesh.update()
    lay = mesh.uv_layers.new(name="UVMap")
    li = np.empty(len(mesh.loops), dtype=np.int64)
    mesh.loops.foreach_get("vertex_index", li)
    lay.data.foreach_set("uv", np.asarray(uvs, np.float32)[li].reshape(-1))
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    Wl = np.asarray(Wl, float)
    order = np.argsort(-Wl, axis=1)
    keepm = np.zeros_like(Wl, dtype=bool)
    np.put_along_axis(keepm, order[:, :4], True, axis=1)
    Wl = np.where(keepm, Wl, 0)
    Wl /= np.maximum(Wl.sum(1, keepdims=True), 1e-9)
    for j, b in enumerate(bones):
        nz = np.nonzero(Wl[:, j] > 1e-4)[0]
        if len(nz):
            vg = obj.vertex_groups.new(name=b)
            for i in nz:
                vg.add([int(i)], float(Wl[i, j]), "REPLACE")
    obj.data.materials.append(mat)
    return obj


def make_skirt(body, out_dir, top=-66.0, bottom=-98.0, color=((96, 70, 48), (150, 116, 84)),
               offset=0.012, flare=0.10, rows=12, cols=56, seed=7, name="wrap", **_):
    """A hide wrapped round the hips and hanging free, like a short skirt:
    it bridges the legs instead of following each thigh (which read as
    shorts).  Built on the horizontal outline of the hips and thighs at each
    height; the hem is ragged.  The lower part is weighted partly to the
    thighs so it swings with the legs."""
    from .sculpt import sstep
    can = body._can(body.Vm)
    U = can[:, 2]
    V = body.V
    s = body.skel
    I = s.idx
    bones = body.bones
    arm_j = [j for j, b in enumerate(bones) if b.startswith(("upperarm", "lowerarm", "hand", "thumb", "index",
                                                             "middle", "ring", "pinky"))]
    ok = body.W[:, arm_j].sum(1) < 0.2

    def z_at(u):
        sel = ok & (np.abs(U - u) < 1.2)
        return float(np.median(V[sel, 2]))

    z_top, z_bot = z_at(top), z_at(bottom)
    c = s.head[I["pelvis"]][:2]
    rel = V[:, :2] - c
    th = np.arctan2(rel[:, 1], rel[:, 0])
    rad = np.hypot(rel[:, 0], rel[:, 1])
    thetas = np.linspace(-np.pi, np.pi, cols, endpoint=False)
    t_rows = np.linspace(0, 1, rows + 1)
    zs = z_top + (z_bot - z_top) * t_rows
    R = np.full((rows + 1, cols), np.nan)
    for k, z in enumerate(zs):
        band = ok & (np.abs(V[:, 2] - z) < 0.03)
        if not band.any():
            continue
        for j, t in enumerate(thetas):
            d = np.abs(np.angle(np.exp(1j * (th[band] - t))))
            sel = d < (np.pi / cols) * 1.8
            if sel.any():
                R[k, j] = rad[band][sel].max()
    for k in range(rows + 1):                       # fill gaps, then bridge the hollows between the legs
        r = R[k]
        good = ~np.isnan(r)
        if not good.any():
            R[k] = R[k - 1]
            continue
        R[k] = np.interp(thetas, np.r_[thetas[good] - 2 * np.pi, thetas[good], thetas[good] + 2 * np.pi],
                         np.r_[r[good], r[good], r[good]])
        for _ in range(cols):
            R[k] = np.maximum(R[k], 0.985 * 0.5 * (np.roll(R[k], 1) + np.roll(R[k], -1)))
    for k in range(1, rows + 1):                    # a wrap hangs: it never tucks back in below the hips
        R[k] = np.maximum(R[k], R[k - 1] * 0.995)
    rng = np.random.default_rng(seed)
    R = R + offset + flare * t_rows[:, None] ** 1.5 * R
    hem = 0.022 * np.sin(thetas * 3 + rng.uniform(0, 6)) + 0.014 * np.sin(thetas * 7 + rng.uniform(0, 6)) \
        + 0.01 * rng.standard_normal(cols)
    P, UV, Wl = [], [], []
    ip = bones.index("pelvis")
    il, ir = bones.index("thigh_l"), bones.index("thigh_r")
    for k in range(rows + 1):
        z = zs[k] - hem * t_rows[k] ** 2
        for j, t in enumerate(thetas):
            P.append((c[0] + R[k, j] * np.cos(t), c[1] + R[k, j] * np.sin(t), z[j] if np.ndim(z) else z))
            UV.append((j / cols * 4.0, k / rows * 1.6))
            w = np.zeros(len(bones))
            leg = 0.55 * sstep(0.3, 1.0, t_rows[k])
            wl, wr = leg * sstep(-0.3, 0.5, np.cos(t)), leg * sstep(-0.3, 0.5, -np.cos(t))
            w[ip], w[il], w[ir] = 1 - wl - wr, wl, wr
            Wl.append(w)
    faces = []
    for k in range(rows):
        for j in range(cols):
            a, b = k * cols + j, k * cols + (j + 1) % cols
            faces.append((a, a + cols, b + cols, b))          # outward-facing winding
    # the last column wraps round: give it its own UV seam copy
    P, UV, Wl = np.array(P), np.array(UV), np.array(Wl)
    seam = np.arange(rows + 1) * cols
    P = np.vstack([P, P[seam]])
    UV = np.vstack([UV, np.c_[np.full(rows + 1, 4.0), UV[seam, 1]]])
    Wl = np.vstack([Wl, Wl[seam]])
    extra = len(P) - (rows + 1)
    faces = [(a, d, c2, b) if (b % cols) else (a, d, extra + (c2 // cols), extra + (b // cols))
             for (a, d, c2, b) in faces]
    mat = _hide_material(body, out_dir, "hide", color, seed)
    return _skin_object(name, P, faces, UV, Wl, bones, mat)
