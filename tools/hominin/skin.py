"""Compose skin / hair PBR textures for a shaped body.

Everything here is *inferred* soft tissue: skin tone, hair colour and hair
cover do not fossilise.  The per-species choices live in looks.py together
with the reasoning behind them.
"""
import os

import bpy
import numpy as np

from . import masks as M
from . import texture as tx
from .sculpt import sstep, g


def _lin(rgb255):
    return tx.srgb_to_linear(np.array(rgb255, dtype=np.float32) / 255.0)


def vertex_regions(body):
    """Per-vertex masks (R, G, B) = (palm / sole, hand / foot, ventral torso)."""
    me = body.obj.data
    me.calc_loop_triangles()
    tris = np.empty(len(me.loop_triangles) * 3, dtype=np.int32)
    me.loop_triangles.foreach_get("vertices", tris)
    tris = tris.reshape(-1, 3)
    N = M.vertex_normals(body.Vm, tris)             # canonical A-pose normals
    W, bones = body.W, body.bones

    def wsum(pred):
        cols = [i for i, b in enumerate(bones) if pred(b)]
        return W[:, cols].sum(1)

    hand = wsum(lambda b: b.startswith(("hand", "thumb", "index", "middle", "ring", "pinky")))
    foot = wsum(lambda b: b.startswith(("foot", "ball")))
    torso = wsum(lambda b: b.startswith(("spine", "pelvis")))
    # in the A-pose palms and soles face the ground
    palm = sstep(0.25, 0.75, hand) * sstep(-0.05, -0.45, N[:, 2])
    sole = sstep(0.25, 0.75, foot) * sstep(-0.35, -0.75, N[:, 2])
    ventral = sstep(0.3, 0.8, torso) * sstep(0.15, 0.6, -N[:, 1])
    return np.stack([np.clip(palm + sole, 0, 1), np.clip(hand + foot, 0, 1), ventral], axis=1)


def _seg_dist(x, y, a, b):
    """Distance (cm) from points (x, y) to the segment a-b, and the position t
    (0..1) of the nearest point along it."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    t = np.clip(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy), 0, 1)
    return np.hypot(x - (ax + t * dx), y - (ay + t * dy)), t


def face_detail(X, F, U, look):
    """Soft-tissue relief of the face in the canonical head frame (cm):
    returns (height, colour multiplier, roughness offset).  Positions were
    measured on the shaped heads (eye centres at x = +-2.9, mouth corners at
    x = +-2.4, u = -7.3; nose tip at u = -4.1)."""
    AX = np.abs(X)
    wr = look.get("face_wrinkles", 0.5)
    front = sstep(-2.5, 0.0, F)
    h = np.zeros_like(X)
    # smile (nasolabial) folds: from beside the nostril to beyond the mouth corner
    d, t = _seg_dist(AX, U, (1.9, -4.5), (3.05, -7.9))
    h -= 0.55 * (0.5 + 0.5 * wr) * np.exp(-(d / 0.22) ** 2) * sstep(0.0, 0.15, t) * sstep(1.0, 0.8, t) * front
    h += 0.25 * np.exp(-((d - 0.45) / 0.35) ** 2) * (AX > 1.9 + (U + 4.5) * -0.34) * front * sstep(1.0, 0.6, t)
    # upper-eyelid fold and the groove under the lower lid
    re = np.hypot(AX - 2.93, U)
    lid = sstep(-0.2, 0.5, F)
    h -= 0.5 * np.exp(-((re - 1.12) / 0.08) ** 2) * sstep(0.25, 0.65, U) * sstep(4.6, 4.0, AX) * sstep(1.3, 1.8, AX) * lid
    h -= 0.22 * wr * np.exp(-((re - 1.35) / 0.12) ** 2) * sstep(-0.35, -0.75, U) * sstep(4.4, 3.6, AX) * lid
    # crow's feet at the outer corner of each eye
    for ang in (-0.35, 0.0, 0.35):
        d, t = _seg_dist(AX, U, (4.55, 0.05), (4.55 + 0.95 * np.cos(ang), 0.05 + 0.95 * np.sin(ang)))
        h -= 0.18 * wr * np.exp(-(d / 0.05) ** 2) * sstep(1.0, 0.5, t) * sstep(-3.0, -1.0, F)
    # groove under the lower lip, the philtrum, faint forehead lines
    d, t = _seg_dist(AX, U, (0.0, -9.15), (1.9, -8.9))
    h -= 0.35 * np.exp(-(d / 0.22) ** 2) * front
    h += 0.18 * np.exp(-((AX - 0.45) / 0.16) ** 2) * sstep(-4.8, -5.2, U) * sstep(-6.45, -6.1, U) * front
    fl = look.get("forehead_lines", 0.4)
    if fl:
        for k in range(3):
            uk = 4.2 + 1.05 * k + 0.12 * np.sin(X * 0.8 + k)
            h -= 0.16 * fl * np.exp(-((U - uk) / 0.07) ** 2) * sstep(4.5, 2.5, AX) * sstep(-3.0, -0.5, F)
    # neck rings
    for uk in (-16.8, -18.6):
        h -= 0.14 * wr * np.exp(-((U - uk - 0.25 * np.cos(X * 0.4)) / 0.1) ** 2) * sstep(-6.0, -3.0, F) * (U > -21)
    # colour: darker lids and under-eyes, a pink inner corner, the lip border
    cmul = np.ones_like(X)
    peri = np.exp(-((re - 1.2) / 0.55) ** 2) * sstep(4.9, 4.1, AX) * lid * look.get("periorbital", 0.12)
    cmul *= 1 - peri
    caruncle = np.exp(-(((AX - 1.68) / 0.22) ** 2 + ((U + 0.1) / 0.2) ** 2)) * sstep(0.3, 1.2, F)
    # roughness: oily T-zone, drier cheeks
    tzone = (g(X, 0, 0.9) * sstep(-4.6, -1.5, U) * sstep(1.5, 2.5, F) + g(X, 0, 3.2) * sstep(3.0, 4.5, U) * sstep(8.0, 6.5, U) * front)
    rdelta = -0.05 * np.clip(tzone, 0, 1) + 0.05 * g(AX, 4.6, 1.5) * g(U, -3.0, 1.8) * front
    return h, cmul, rdelta, caruncle


def gltf_occlusion(nt, socket):
    """Route a channel to the glTF exporter's occlusion slot (the custom
    "glTF Material Output" node group the exporter looks for)."""
    grp = bpy.data.node_groups.get("glTF Material Output")
    if grp is None:
        grp = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        grp.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    node = nt.nodes.new("ShaderNodeGroup")
    node.node_tree = grp
    nt.links.new(socket, node.inputs["Occlusion"])
    return node


def compose(body, look, out_dir, size=2048, log=print):
    """Bake and write <id>_color.jpg, <id>_normal.jpg, <id>_orm.jpg.
    Returns the Blender material."""
    obj = body.obj
    sid = body.spec["id"]
    root = body.data.root
    can = body._can(body.Vm) / 100.0
    lo, hi = can.min(0), can.max(0)
    tx.set_point_attr(obj, "can", (can - lo) / (hi - lo))
    tx.set_point_attr(obj, "stance", body.V_stance)
    tx.set_point_attr(obj, "reg", vertex_regions(body))

    bk = tx.Baker(obj, size=size)
    cmap = bk.attribute("can")
    cover = cmap.sum(2) > 1e-6
    C = (cmap * (hi - lo) + lo) * 100.0            # canonical head-frame cm
    X, F, U = C[:, :, 0], C[:, :, 1], C[:, :, 2]
    AX = np.abs(X)
    reg = bk.attribute("reg")
    palm, extrem, ventral = reg[:, :, 0], reg[:, :, 1], reg[:, :, 2]
    k = look.get("strand", 1.0)
    nA = bk.noise("stance", [dict(scale=(520, 520, 520), detail=2.0),
                             dict(scale=(26, 26, 26), detail=4.0),
                             dict(scale=(430 / k, 430 / k, 24 / k), detail=3.0)])
    nB = bk.noise("stance", [dict(scale=(170 / k, 170 / k, 11 / k), detail=3.0),
                             dict(scale=(150, 150, 150), detail=3.0),
                             dict(scale=(5.5, 5.5, 5.5), detail=2.0)])
    nP = bk.noise("stance", [dict(scale=(1400, 1400, 1400), kind="voronoi"),
                             dict(scale=(3200, 3200, 3200), detail=1.0),
                             dict(scale=(60, 60, 60), detail=2.0)])
    ao = bk.ao(look.get("ao_samples", 24))
    ao = np.clip(tx.blur(ao, 1), 0, 1)
    pores, mottle, strand = nA[:, :, 0], nA[:, :, 1], nA[:, :, 2]
    clump, crease, broad = nB[:, :, 0], nB[:, :, 1], nB[:, :, 2]

    def norm(a):                                   # stretch noise to ~0..1
        m = a[cover]
        p1, p99 = np.percentile(m, [1, 99])
        return np.clip((a - p1) / (p99 - p1 + 1e-6), 0, 1)

    pores, mottle, strand, clump, crease, broad = map(norm, (pores, mottle, strand, clump, crease, broad))
    coily = look.get("curl") == "coily"
    if coily:
        # tightly curled hair: a dense, even field of small coils (no strands)
        nC = bk.noise("stance", [dict(scale=(650, 650, 650), kind="voronoi"),
                                 dict(scale=(1500, 1500, 1500), detail=2.0),
                                 dict(scale=(240, 240, 240), kind="voronoi")])
        coil, micro, bigcoil = 1 - norm(nC[:, :, 0]), norm(nC[:, :, 1]), 1 - norm(nC[:, :, 2])
        hair_pat = np.clip(0.6 * coil ** 1.4 + 0.25 * micro + 0.3 * bigcoil, 0, 1.2)
    else:
        hair_pat = 0.55 * strand + 0.45 * clump

    lips = tx.load_mask(root, "lips", size)
    nails = np.clip(tx.load_mask(root, "fingernails", size) + tx.load_mask(root, "toenails", size), 0, 1)
    ears = tx.load_mask(root, "ears", size)
    lids = tx.load_mask(root, "eyelids", size)
    areola = tx.load_mask(root, "aureolae", size)
    mouth_in = tx.load_mask(root, "inside-mouth", size)

    is_head = U > -17.0
    jit = (mottle - 0.5) * 1.7 + (crease - 0.5) * 0.9         # cm, breaks up region edges (isotropic)

    # ------------------------------------------------------------ hair regions
    scalp = M.scalp(X, F, U, look.get("hairline"), jit) * is_head * (1 - ears)
    beard = M.beard(X, F, U, jit, soft=2.2) * is_head * (1 - lips) * (1 - ears)
    brows = M.brows(X, F, U, jit)

    face_bare = sstep(-3.2, -0.6, F + jit * 0.5) * sstep(-10.6, -8.6, U + jit * 0.4) * sstep(3.9, 2.9, U + jit * 0.3) * is_head
    face_bare = np.clip(face_bare + lids + ears * look.get("ear_bare", 1.0), 0, 1)

    cov = look.get("cover", {})
    body_cov = cov.get("body", 0.1) + (cov.get("ventral", cov.get("body", 0.1)) - cov.get("body", 0.1)) * ventral
    body_cov = body_cov * (1 - 0.75 * extrem) + cov.get("hands", 0.0) * extrem
    head_cov = cov.get("head", cov.get("body", 0.1))
    fur_cov = np.where(is_head, head_cov, body_cov)
    fur_cov = fur_cov * (1 - face_bare * (1 - cov.get("face", 0.0))) * (1 - palm) * (1 - lips) * (1 - nails)
    hair_cov = np.clip(scalp * look.get("scalp", 0.0) + beard * look.get("beard", 0.0), 0, 1)
    brow_cov = brows * look.get("brows", 0.0) * (0.75 if look.get("groom", {}).get("brows") else 1.0)

    def strands(c, fine, coarse):
        """Coverage 0..1 -> per-texel hair presence, strand-shaped at the low end."""
        t = 0.6 * fine + 0.4 * coarse
        return sstep(1.0 - c - 0.32, 1.0 - c + 0.22, t) * sstep(0.0, 0.06, c)

    fur_a = strands(fur_cov, strand, clump)
    # scalp / beard edges are stippled with isotropic noise so they do not "drip"
    hair_a = sstep(0.26, 0.66, hair_cov + (pores - 0.5) * 0.45 + (crease - 0.5) * 0.35) * sstep(0.0, 0.06, hair_cov)
    brow_a = strands(brow_cov, strand, pores)

    # ------------------------------------------------------------------ colour
    skin = _lin(look["skin"])
    col = np.ones((size, size, 3), np.float32) * skin
    mv = look.get("mottle", 1.0)
    col *= (1 - 0.09 * mv + 0.18 * mv * mottle)[:, :, None] * (0.95 + 0.10 * broad)[:, :, None]
    # the eye sockets and the hollows beside the nose sit in shadow and read darker
    orbit = g(AX, 2.9, 2.1) * g(U, 0.1, 1.5) * sstep(-2.0, 0.5, F) * is_head
    fh, fcol, frough, caruncle = face_detail(X, F, U, look)
    fh, fcol, frough, caruncle = fh * is_head, np.where(is_head, fcol, 1.0), frough * is_head, caruncle * is_head
    col *= fcol[:, :, None]
    car = caruncle * 0.35
    col = col * (1 - car[:, :, None]) + _lin(look.get("caruncle", (176, 96, 92)))[None, None, :] * car[:, :, None]
    col *= (1 - 0.16 * orbit)[:, :, None]
    flush = _lin(look.get("flush", (150, 70, 60)))
    f_amt = look.get("flush_amt", 0.16)
    cheeks = g(AX, 4.6, 2.0) * g(U, -3.0, 1.9) * sstep(-3.0, 0.5, F)
    nose_tip = g(X, 0, 1.6) * g(U, -3.8, 1.3) * sstep(2.0, 3.6, F)
    fl = np.clip((cheeks * 0.8 + nose_tip * 0.7) * is_head + ears * 0.8 + lids * 0.35, 0, 1) * f_amt
    col = col * (1 - fl[:, :, None]) + flush * fl[:, :, None]
    pm = palm * 0.9
    col = col * (1 - pm[:, :, None]) + _lin(look.get("palm", look["skin"])) * pm[:, :, None]
    # lips: a slightly darker border (vermilion line) and fine variation
    border = np.clip(4 * lips * (1 - lips), 0, 1)
    col *= (1 - 0.18 * border * look.get("lip_border", 1.0))[:, :, None]
    lm = lips * look.get("lip_amt", 0.75) * (0.9 + 0.1 * norm(nP[:, :, 2]))
    col = col * (1 - lm[:, :, None]) + _lin(look.get("lips", (120, 70, 66))) * lm[:, :, None]
    nm = nails * 0.85
    col = col * (1 - nm[:, :, None]) + _lin(look.get("nails", (196, 170, 150))) * nm[:, :, None]
    ar = areola * 0.5
    col = col * (1 - ar[:, :, None]) + _lin(look.get("lips", (120, 70, 66))) * ar[:, :, None]
    col = col * (1 - mouth_in[:, :, None]) + _lin((70, 30, 30)) * mouth_in[:, :, None]

    def lay(col, alpha, dark, light, pat=None):
        pat = (0.55 * strand + 0.45 * clump) if pat is None else pat
        tone = _lin(dark)[None, None, :] + (_lin(light) - _lin(dark))[None, None, :] * np.clip(pat, 0, 1)[:, :, None]
        tone = tone * (0.85 + 0.3 * broad)[:, :, None]
        return col * (1 - alpha[:, :, None]) + tone * alpha[:, :, None]

    fur = look.get("fur", ((40, 30, 24), (88, 66, 50)))
    hair = look.get("hair", fur)
    # skin under dense hair reads darker (shadowing between strands)
    shade = 1 - look.get("under_shade", 0.35) * np.clip(fur_cov + hair_cov, 0, 1) * (1 - np.maximum(fur_a, hair_a))
    col *= shade[:, :, None]
    col = lay(col, fur_a, *fur)
    col = lay(col, hair_a, *hair, pat=hair_pat)
    col = lay(col, brow_a, *hair)
    col *= (1 - look.get("ao_amt", 0.55) * (1 - ao))[:, :, None]
    col[~cover] = skin

    # --------------------------------------------------------------- roughness
    any_hair = np.clip(fur_a + hair_a + brow_a, 0, 1)
    rough = look.get("skin_rough", 0.68) + 0.10 * pores
    rough -= 0.06 * (nose_tip + g(AX, 0, 3.5) * g(U, 4.5, 2.2) * sstep(-2, 1, F)) * is_head
    rough = rough + frough
    rough = rough * (1 - lips * 0.9) + look.get("lip_rough", 0.6) * lips * 0.9
    rough = rough * (1 - nails) + 0.3 * nails
    rough = rough * (1 - palm * 0.7) + 0.66 * palm * 0.7
    rough = rough * (1 - any_hair) + (look.get("under_rough", 0.74) + 0.12 * strand) * any_hair
    rough = np.clip(rough, 0.2, 1.0)
    rough[~cover] = 0.6

    # ------------------------------------------------------------------ height
    wr = look.get("wrinkle", 1.0)
    h = 0.10 * pores + 0.16 * wr * np.abs(crease - 0.5) * 2 * (1 - any_hair)
    fur_pat = 0.75 * strand + 0.55 * clump
    hp = (1.1 * hair_pat) if coily else fur_pat
    h += (np.clip(fur_a + brow_a, 0, 1) * fur_pat + hair_a * hp) * look.get("hair_relief", 1.0)
    h *= (1 - nails) * (1 - 0.6 * lips)
    h += lips * 0.11 * np.abs(np.sin(X * 6.5 + crease * 3.0)) * look.get("lip_lines", 1.0)
    # pores: fine pits, strongest on the nose, cheeks and forehead
    pore_pits = 1 - np.clip(norm(nP[:, :, 0]) * 1.6, 0, 1)
    pore_amt = 0.05 + 0.07 * np.clip(g(AX, 0, 2.2) * sstep(-5.0, -1.0, U) * sstep(1.0, 3.0, F)
                                     + g(AX, 4.0, 1.8) * g(U, -2.8, 1.8) * sstep(-1.0, 1.5, F)
                                     + g(U, 5.0, 2.5) * sstep(-2.0, 0.5, F), 0, 1) * is_head
    h -= pore_pits * pore_amt * (1 - any_hair) * (1 - lips) * look.get("pores", 1.0)
    h += 0.025 * norm(nP[:, :, 1]) * (1 - any_hair)
    h += fh * (1 - any_hair) * look.get("creases", 1.0)
    h[~cover] = 0
    nrm = tx.height_to_normal(tx.blur(h, 0) if False else h, look.get("bump", 3.2) * size / 2048.0)
    nrm[~cover] = (0.5, 0.5, 1.0)

    # occlusion (glTF occlusionTexture): dense hair shadows itself, so ambient
    # light and reflections are dimmed there; elsewhere a gentle baked AO
    hair_dense = np.clip(hair_a + 0.7 * fur_a + 0.5 * brow_a, 0, 1)
    occ = (1 - look.get("hair_occlusion", 0.6) * hair_dense) * (0.65 + 0.35 * ao)
    occ[~cover] = 1.0
    orm = np.stack([occ, rough, np.zeros_like(rough)], axis=2)
    os.makedirs(out_dir, exist_ok=True)
    files = {}
    from PIL import Image
    for name, arr, q in (("color", tx.linear_to_srgb(col), 88), ("normal", nrm, 84), ("orm", orm, 84)):
        p = os.path.join(out_dir, f"{sid}_{name}.jpg")
        a8 = (np.clip(arr[::-1], 0, 1) * 255.0 + 0.5).astype(np.uint8)
        im = Image.fromarray(a8)
        if name == "orm" and size > 1024:
            im = im.resize((1024, 1024), Image.LANCZOS)
        im.save(p, quality=q, subsampling=2, optimize=True)
        files[name] = p
    imgs = {}
    for name, p in files.items():
        img = bpy.data.images.load(p)
        img.colorspace_settings.name = "sRGB" if name == "color" else "Non-Color"
        imgs[name] = img

    m = bpy.data.materials.new(f"{sid}_skin")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexImage")
    tc.image = imgs["color"]
    nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = imgs["normal"]
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(tn.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    to = nt.nodes.new("ShaderNodeTexImage")
    to.image = imgs["orm"]
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(to.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    gltf_occlusion(nt, sep.outputs["Red"])
    obj.data.materials.clear()
    obj.data.materials.append(m)
    for a in ("can", "stance", "reg"):
        ca = obj.data.color_attributes.get(a)
        if ca:
            obj.data.color_attributes.remove(ca)
    bpy.data.materials.remove(bk.mat)
    return m, files


def eye_material(body, look, out_dir, size=512):
    """Iris / sclera texture for the polar-mapped eyeballs, under a clear,
    glossy coat (glTF KHR_materials_clearcoat): the wet cornea."""
    from PIL import Image
    sid = body.spec["id"]
    rng = np.random.default_rng(3)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    u = (xx + 0.5) / size - 0.5
    v = (yy + 0.5) / size - 0.5
    r = np.sqrt(u * u + v * v) * 2          # 0 centre .. 1 back pole (linear in angle)
    ang = np.arctan2(v, u)
    ir = look.get("iris_r", 29.0 / 180.0)   # the limbus
    # real sclera sits in the shadow of the lids and is never paper-white;
    # web viewers cannot shadow the eyeball, so the albedo carries that
    sclera = _lin(look.get("sclera", (232, 226, 214))) * look.get("sclera_shade", 0.62)
    iris = look.get("iris", ((120, 78, 38), (58, 36, 18)))
    iris_in, iris_out = _lin(iris[0]), _lin(iris[1])
    col = np.ones((size, size, 3), np.float32) * sclera
    # sclera: darker toward the back and under the upper lid, warmer in the corners, fine vessels
    col *= (1 - 0.3 * sstep(0.4, 1.0, r))[:, :, None]
    col *= (1 - 0.18 * sstep(0.0, 0.5, v * 2) * sstep(ir, 0.6, r))[:, :, None]
    corner = np.exp(-((np.abs(u) * 2 - 0.31) / 0.07) ** 2) * np.exp(-(v * 2 / 0.12) ** 2)   # visible corners ~55 deg
    col[:, :, 0] *= 1 + 0.10 * corner
    col[:, :, 1:] *= (1 - 0.06 * corner)[:, :, None]
    veins = np.zeros_like(r)
    for _ in range(26):
        a0 = rng.uniform(-np.pi, np.pi)
        wig = a0 + 0.08 * np.sin(r * rng.uniform(10, 25) + rng.uniform(0, 6))
        dang = np.angle(np.exp(1j * (ang - wig)))
        veins += np.exp(-(dang / rng.uniform(0.006, 0.014)) ** 2) * sstep(ir * 1.25, 0.55, r) * rng.uniform(0.3, 1.0)
    col[:, :, 1:] *= (1 - 0.22 * np.clip(veins, 0, 1))[:, :, None]
    # iris: radial fibres, crypts, a lighter collarette ring, darker limbal ring
    t = np.clip(r / ir, 0, 1)
    fib = 0.5 + 0.5 * np.sin(ang * 90 + 2.0 * np.sin(ang * 13) + 3 * t)
    fib2 = 0.5 + 0.5 * np.sin(ang * 37 + 1.3 * np.sin(ang * 5 + 1))
    crypt = np.exp(-((t - 0.62) / 0.12) ** 2) * (0.5 + 0.5 * np.sin(ang * 11 + 1.7)) ** 6
    ic = iris_in[None, None, :] + (iris_out - iris_in)[None, None, :] * sstep(0.3, 1.0, t)[:, :, None]
    ic = ic * (0.72 + 0.28 * fib + 0.12 * fib2)[:, :, None]
    ic *= (1 + 0.35 * np.exp(-((t - 0.48) / 0.06) ** 2))[:, :, None]      # collarette
    ic *= (1 - 0.45 * crypt)[:, :, None]
    a = sstep(ir * 1.04, ir * 0.94, r)
    col = col * (1 - a[:, :, None]) + ic * a[:, :, None]
    limb = np.exp(-((r - ir * 0.98) / (ir * 0.09)) ** 2) * 0.6
    col *= (1 - limb)[:, :, None]
    pupil = sstep(ir * 0.40, ir * 0.34, r)
    col *= (1 - pupil * 0.985)[:, :, None]
    os.makedirs(out_dir, exist_ok=True)
    p = os.path.join(out_dir, f"{sid}_eye.jpg")
    Image.fromarray((tx.linear_to_srgb(col)[::-1] * 255 + 0.5).astype(np.uint8)).save(p, quality=90)
    img = bpy.data.images.load(p)
    m = bpy.data.materials.new(f"{sid}_eye")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexImage")
    tc.image = img
    nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.32
    bsdf.inputs["Metallic"].default_value = 0.0
    for name, val in (("Coat Weight", 0.7), ("Coat Roughness", 0.03), ("Coat IOR", 1.376)):
        try:
            bsdf.inputs[name].default_value = val
        except KeyError:
            pass
    return m
