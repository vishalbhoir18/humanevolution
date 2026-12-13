"""Hair as geometry: scalp hair, beards, brows, eyelashes and body fur.

Each region is covered with strand cards: narrow ribbons textured with an
alpha-cut image of many hair strands.  This is the standard real-time
technique.  Unlike hair painted or sculpted onto the skin it gives a real,
soft silhouette, parallax and self-shadowing, and it renders in every glTF
viewer, including AR (alpha MASK, double-sided).

* Cards are grown on the finished body surface (rest stance), so they follow
  the reshaped anatomy exactly, and they copy the skin weights of the point
  they grow from, so they move with the body.
* Coverage and flow are functions of the canonical body frame that the skin
  textures use (masks.py), so the cards sit on the painted hair under-layer.
* Card normals are bent toward the surface normal: the hair is shaded as a
  volume (like a scalp), not as hundreds of flat ribbons.
* Eyelashes use the eyelash helper strips of the MakeHuman base mesh, carried
  through the head sculpt and the same rigid head transform as the face.

What hair looked like (cover, length, curl, colour) does not fossilise; the
choices are recorded per species in looks.py.
"""
import os

import bpy
import numpy as np

from . import masks as M
from .sculpt import HeadField, g, sstep

TILE_W, TILE_H = 128, 1024
KINDS = ("coily", "wavy", "straight", "fur", "shaggy", "brow", "lash", "fuzz")
COL = {k: i for i, k in enumerate(KINDS)}


# ----------------------------------------------------------------- texture
def _srgb_to_lin(c):
    c = np.asarray(c, np.float32) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _lin_to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


STRANDS = dict(
    #        n, thick root/tip px, amp px, wavelength px, length range, clump, drift px
    coily=dict(n=60, t=(2.6, 1.3), amp=(3.0, 5.5), lam=(9, 16), length=(0.55, 1.0), clump=0.0, drift=10, kink=1.0),
    wavy=dict(n=46, t=(2.8, 1.0), amp=(3.0, 8.0), lam=(140, 300), length=(0.7, 1.0), clump=0.35, drift=14),
    straight=dict(n=48, t=(2.6, 1.0), amp=(0.5, 2.0), lam=(300, 600), length=(0.75, 1.0), clump=0.25, drift=6),
    fur=dict(n=44, t=(3.0, 1.0), amp=(1.0, 3.0), lam=(220, 420), length=(0.6, 1.0), clump=0.55, drift=8),
    shaggy=dict(n=38, t=(3.2, 1.0), amp=(4.0, 10.0), lam=(220, 420), length=(0.65, 1.0), clump=0.6, drift=16),
    brow=dict(n=24, t=(2.6, 0.9), amp=(0.5, 1.5), lam=(400, 800), length=(0.45, 1.0), clump=0.1, drift=40),
    lash=dict(n=30, t=(3.2, 1.0), amp=(0.0, 0.0), lam=(400, 800), length=(0.55, 1.0), clump=0.0, drift=0, arc=26),
    fuzz=dict(n=26, t=(2.0, 1.0), amp=(2.5, 4.5), lam=(10, 18), length=(0.35, 1.0), clump=0.0, drift=10, kink=1.0),
)


def _tile(rng, kind, dark, light):
    """One tile (TILE_H x TILE_W): strands rooted at row 0, premultiplied
    colour and alpha.  Returns (rgb_straight, alpha)."""
    P = STRANDS[kind]
    w, h = TILE_W, TILE_H
    X = np.arange(w, dtype=np.float32)[None, :]
    Cp = np.zeros((h, w, 3), np.float32)
    A = np.zeros((h, w), np.float32)
    dark, light = np.asarray(dark, np.float32), np.asarray(light, np.float32)
    n_clumps = max(3, P["n"] // 9)
    clump_x = rng.uniform(0.15 * w, 0.85 * w, n_clumps)
    for _ in range(P["n"]):
        L = int(h * rng.uniform(*P["length"]))
        if L < 8:
            continue
        y = np.arange(L, dtype=np.float32)
        s = y / L
        x0 = rng.uniform(0.1 * w, 0.9 * w)
        amp = rng.uniform(*P["amp"])
        lam = rng.uniform(*P["lam"])
        ph = rng.uniform(0, 2 * np.pi)
        x = x0 + amp * np.sin(2 * np.pi * y / lam + ph) + rng.uniform(-1, 1) * P["drift"] * s
        if P.get("kink"):                                    # irregular tight coils
            x += 0.6 * amp * np.sin(2 * np.pi * y / (lam * 0.47) + 1.7 * ph) + rng.normal(0, 0.35, L).cumsum() * 0.08
        if P.get("arc"):                                     # lashes curl up and out
            x += P["arc"] * s ** 2 * rng.uniform(0.6, 1.0) * (1 if x0 < w / 2 else -1) * 0.25
        if P["clump"]:
            xc = clump_x[np.argmin(np.abs(clump_x - x0))]
            x = x + (xc - x) * P["clump"] * s ** 2
        t0, t1 = P["t"]
        th = (t0 + (t1 - t0) * s ** 1.4)[:, None]
        fade = (1 - sstep(0.72, 1.0, s))[:, None]
        cov = np.clip(th / 2 + 0.5 - np.abs(X - x[:, None]), 0, 1) * fade
        b = rng.beta(2.0, 2.4)
        col = dark + (light - dark) * b
        shade = (0.5 + 0.5 * sstep(0.0, 0.3, s))[:, None, None]        # roots sit in shadow
        tipl = (1.0 + 0.12 * s)[:, None, None]                          # tips catch light
        c = col[None, None, :] * shade * tipl
        Cp[:L] = Cp[:L] * (1 - cov[:, :, None]) + c * cov[:, :, None]
        A[:L] = A[:L] * (1 - cov) + cov
    edge = (sstep(0, 0.06 * w, X) * sstep(w, 0.94 * w, X))
    A *= edge
    rgb = np.where(A[:, :, None] > 1e-4, Cp / np.maximum(A[:, :, None], 1e-4), 0)
    mean = (Cp.reshape(-1, 3).sum(0) / max(A.sum(), 1e-4))
    rgb = np.where(A[:, :, None] > 0.02, rgb, mean[None, None, :])  # no dark fringes in mips
    return rgb, A


def make_atlas(look, out_dir, sid, seed=11):
    """Strand atlas (RGBA PNG) for one species: a column per kind, coloured
    with that species' hair and fur colours.  Roots at the bottom (v = 0)."""
    from PIL import Image
    rng = np.random.default_rng(seed)
    hair = look.get("hair", ((30, 24, 20), (70, 56, 46)))
    fur = look.get("fur", hair)
    cols = {"coily": hair, "wavy": hair, "straight": hair, "brow": hair, "lash": hair,
            "fur": fur, "shaggy": fur, "fuzz": fur}
    W = TILE_W * len(KINDS)
    rgba = np.zeros((TILE_H, W, 4), np.float32)
    for k in KINDS:
        dark, light = (_srgb_to_lin(c) for c in cols[k])
        if k == "lash":
            dark, light = dark * 0.45, light * 0.55          # lashes read darker than scalp hair
        rgb, a = _tile(rng, k, dark, light)
        c0 = COL[k] * TILE_W
        rgba[:, c0:c0 + TILE_W, :3] = _lin_to_srgb(rgb)
        rgba[:, c0:c0 + TILE_W, 3] = a
    img = (np.clip(rgba[::-1], 0, 1) * 255 + 0.5).astype(np.uint8)   # roots at the bottom
    os.makedirs(out_dir, exist_ok=True)
    p = os.path.join(out_dir, f"{sid}_hair.png")
    Image.fromarray(img, "RGBA").quantize(colors=256, method=Image.Quantize.FASTOCTREE,
                                          dither=Image.Dither.NONE).save(p, optimize=True)
    return p


def hair_material(sid, path, look):
    """Alpha-tested (glTF MASK), double-sided hair material."""
    m = bpy.data.materials.new(f"{sid}_hair")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(path)
    tex.image.alpha_mode = "STRAIGHT"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    rnd = nt.nodes.new("ShaderNodeMath")            # Round => glTF alphaMode MASK (cutoff 0.5)
    rnd.operation = "ROUND"
    nt.links.new(tex.outputs["Alpha"], rnd.inputs[0])
    nt.links.new(rnd.outputs[0], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = look.get("hair_rough", 0.88)
    bsdf.inputs["Metallic"].default_value = 0.0
    try:
        bsdf.inputs["Specular IOR Level"].default_value = 0.0
    except KeyError:
        pass
    m.use_backface_culling = False
    try:
        m.surface_render_method = "DITHERED"
    except Exception:
        pass
    return m


# ------------------------------------------------------------------- cards
def _tri_data(body):
    me = body.obj.data
    me.calc_loop_triangles()
    tris = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", tris)
    return tris.reshape(-1, 3)


def _sample(rng, V, tris, dens_v):
    """Random points on the surface with density `dens_v` (per vertex,
    cards per cm^2).  Returns (tri index, barycentrics)."""
    a, b, c = V[tris[:, 0]], V[tris[:, 1]], V[tris[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1) * 1e4         # cm^2
    lam = area * dens_v[tris].mean(1)
    k = rng.poisson(lam)
    ti = np.repeat(np.arange(len(tris)), k)
    r1, r2 = rng.random(len(ti)), rng.random(len(ti))
    sq = np.sqrt(r1)
    bary = np.stack([1 - sq, sq * (1 - r2), sq * r2], axis=1)
    return ti, bary


def _interp(arr, tris, ti, bary):
    return (arr[tris[ti]] * bary[:, :, None]).sum(1) if arr.ndim == 2 else (arr[tris[ti]] * bary).sum(1)


def _unit(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-9)


def _ribbons(rng, root, n, t, spec, card_w, card_l, gravity, u0):
    """Ribbon vertices for many cards at once.
    Returns (verts (N, 2*(S+1), 3), uvs (N, 2*(S+1), 2), faces (N, S, 4) local)."""
    S = spec.get("segments", 3)
    N = len(root)
    s = np.linspace(0, 1, S + 1)
    lift = np.radians(spec.get("lift", 20.0)) * rng.uniform(0.7, 1.3, N) * spec.get("lift_scale", np.ones(N))
    droop = spec.get("droop", 0.2) * rng.uniform(0.6, 1.4, N)
    hug = spec.get("hug", 0.0)
    # gravity never pulls a card into the surface it grows from
    gdotn = (gravity[None, :] * n).sum(1, keepdims=True)
    g_eff = gravity[None, :] - np.minimum(gdotn, 0) * n
    P = np.zeros((N, S + 1, 3))
    P[:, 0] = root - n * spec.get("inset", 0.05) * 0.01
    seg = card_l / S
    dirs = np.zeros((N, S, 3))
    for k in range(S):
        sk = (k + 0.5) / S
        a = lift * (1 - 0.65 * sk)
        d = t * np.cos(a)[:, None] + n * np.sin(a)[:, None] + g_eff * (droop * sk)[:, None] - n * hug * sk
        d = _unit(d)
        dirs[:, k] = d
        P[:, k + 1] = P[:, k] + d * seg[:, None]
    dv = np.concatenate([dirs, dirs[:, -1:]], axis=1)
    side = _unit(np.cross(dv, n[:, None, :]))
    tw = np.radians(spec.get("twist", 20.0)) * rng.uniform(-1, 1, N)
    side = side * np.cos(tw)[:, None, None] + _unit(np.cross(dv, side)) * np.sin(tw)[:, None, None]
    taper = 1.0 - (1.0 - spec.get("taper", 0.8)) * s
    half = (card_w[:, None] * taper[None, :] / 2)[:, :, None]
    L = P - side * half
    R = P + side * half
    verts = np.stack([L, R], axis=2).reshape(N, 2 * (S + 1), 3)
    du = TILE_W / (TILE_W * len(KINDS))
    uv = np.zeros((N, S + 1, 2, 2))
    uv[:, :, 0, 0] = u0[:, None]
    uv[:, :, 1, 0] = u0[:, None] + du
    uv[:, :, :, 1] = s[None, :, None]
    faces = np.array([[2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2] for k in range(S)])
    return verts, uv.reshape(N, 2 * (S + 1), 2), np.broadcast_to(faces, (N, S, 4))


def _dominant_dirs(body, Wr):
    """Fur direction per root from its dominant bone: down the limbs, toward
    the elbow on the forearm, from the shoulders toward the hips on the trunk."""
    s = body.skel
    bones = body.bones
    head = {b: s.head[s.idx[b]] for b in s.names}
    tail = {b: s.tail[s.idx[b]] for b in s.names}
    down_trunk = _unit((head["pelvis"] - head["spine_03"])[None, :])[0]
    out = np.zeros((len(Wr), 3))
    dom = np.argmax(Wr, axis=1)
    for j, b in enumerate(bones):
        sel = dom == j
        if not sel.any() or b not in head:
            continue
        axis = _unit((tail[b] - head[b])[None, :])[0]
        if b.startswith("lowerarm"):
            d = -axis
        elif b.startswith(("upperarm", "thigh", "calf", "foot", "ball", "hand", "thumb", "index",
                           "middle", "ring", "pinky", "clavicle")):
            d = axis
        else:
            d = down_trunk
        out[sel] = d
    return out


def coverage(body, look):
    """Per-vertex coverage (0..1) of scalp hair, beard, brows and fur."""
    from .skin import vertex_regions
    C = body._can(body.Vm)
    X, F, U = C[:, 0], C[:, 1], C[:, 2]
    AX = np.abs(X)
    is_head = U > -17.0
    ears = M.ear_zone(X, F, U)
    reg = vertex_regions(body)
    palm, extrem, ventral = reg[:, 0], reg[:, 1], reg[:, 2]
    scalp = M.scalp(X, F, U, look.get("hairline"), soft=1.6) * is_head * (1 - ears) * look.get("scalp", 0.0)
    lips = g(U, -7.0, 1.0) * sstep(3.8, 2.6, AX) * sstep(-1.0, 1.5, F)          # keep hair off the lips
    beard = M.beard(X, F, U, soft=1.8) * is_head * (1 - ears) * (1 - lips) * look.get("beard", 0.0)
    brows = M.brows(X, F, U) * look.get("brows", 0.0)
    cov = look.get("cover", {})
    face_bare = sstep(-3.2, -0.6, F) * sstep(-10.6, -8.6, U) * sstep(3.9, 2.9, U) * is_head
    eyes = g(AX, 3.0, 1.6) * g(U, 0.0, 1.3) * sstep(-2.0, 0.0, F)
    body_cov = cov.get("body", 0.1) + (cov.get("ventral", cov.get("body", 0.1)) - cov.get("body", 0.1)) * ventral
    body_cov = body_cov * (1 - 0.75 * extrem) + cov.get("hands", 0.0) * extrem
    fur = np.where(is_head, cov.get("head", cov.get("body", 0.1)), body_cov)
    fur = fur * (1 - face_bare * (1 - cov.get("face", 0.0))) * (1 - palm) * (1 - eyes) * (1 - 0.8 * ears)
    return dict(scalp=np.clip(scalp, 0, 1), beard=np.clip(beard, 0, 1), brows=np.clip(brows, 0, 1),
                fur=np.clip(fur, 0, 1), C=C)


def _region_dirs(kind, C, Rh, n_world):
    """Canonical flow for head regions, turned into world space with the
    head's rotation Rh."""
    X, F, U = C[:, 0], C[:, 1], C[:, 2]
    if kind == "scalp":
        crown = np.array([0.0, -11.5, 8.5])
        d = C - crown
        mag = np.linalg.norm(d, axis=1)
        front = sstep(-6.0, 1.0, F)                    # unstyled hair is swept back off the face
        d[:, 1] -= 1.5 * front * mag
        d[:, 0] += 0.7 * np.sign(X) * front * mag
        d[:, 2] -= 0.35 * mag * sstep(4.0, -4.0, U)     # lower down, hair falls
    elif kind == "beard":
        d = np.stack([0.35 * np.sign(X) * sstep(1.0, 4.0, np.abs(X)), 0.35 + 0 * X, -1.0 + 0 * X], axis=1)
    elif kind == "brows":
        sx = np.sign(X)
        med = sstep(3.0, 1.2, np.abs(X))
        d = np.stack([sx * (1 - 0.6 * med), 0.15 + 0 * X, 0.25 + 0.9 * med], axis=1)
    else:
        raise ValueError(kind)
    world = np.stack([d[:, 0], -d[:, 1], d[:, 2]], axis=1) @ Rh.T          # canonical -> Blender
    return world


def grow(body, look, groom, seed=5):
    """All cards for one body.  Returns (verts, faces, uvs, weights, normals,
    roots) as flat arrays (weights per vertex over body.bones)."""
    rng = np.random.default_rng(seed)
    V = body.V
    tris = _tri_data(body)
    Nv = M.vertex_normals(V, tris)
    cov = coverage(body, look)
    C = cov["C"]
    Rh = body.head_rot
    gravity = np.array([0.0, 0.0, -1.0])
    out_v, out_f, out_uv, out_w, out_n, out_root, out_reg = [], [], [], [], [], [], []
    base = 0
    for region in ("fur", "scalp", "beard", "brows"):
        spec = groom.get(region)
        if not spec:
            continue
        dens = cov[region] ** spec.get("gamma", 1.0) * spec["density"]
        dens[cov[region] < spec.get("min_cover", 0.08)] = 0
        if region == "fur" and spec.get("skip_head", False):
            dens[C[:, 2] > -17.0] = 0
        if region == "fur":                            # fingers and toes stay bare
            digits = [j for j, b in enumerate(body.bones)
                      if b.startswith(("thumb", "index", "middle", "ring", "pinky", "ball"))]
            dens *= np.clip(1 - 1.5 * body.W[:, digits].sum(1), 0, 1)
        if region == "fur":
            dens *= (1 - np.clip(cov["scalp"] + cov["beard"] + cov["brows"], 0, 1)) if groom.get("scalp") else 1
        ti, bary = _sample(rng, V, tris, dens)
        if not len(ti):
            continue
        root = _interp(V, tris, ti, bary)
        n = _unit(_interp(Nv, tris, ti, bary))
        Wr = _interp(body.W, tris, ti, bary)
        Cr = _interp(C, tris, ti, bary)
        if region == "fur":
            d = _dominant_dirs(body, Wr)
            head_sel = Cr[:, 2] > -17.0
            if head_sel.any():
                d[head_sel] = _region_dirs("scalp", Cr[head_sel], Rh, None)
        else:
            d = _region_dirs(region, Cr, Rh, None)
        jit = rng.normal(0, spec.get("jitter", 0.25), (len(d), 3))
        t = d + jit * np.linalg.norm(d, axis=1, keepdims=True)
        t = t - (t * n).sum(1, keepdims=True) * n
        t = _unit(t)
        N = len(ti)
        card_l = spec["length"] * 0.01 * rng.uniform(0.75, 1.25, N)        # absolute: hair length does not
        card_w = spec["width"] * 0.01 * rng.uniform(0.8, 1.2, N)           # scale with body size
        if spec.get("length_by_cover"):
            card_l *= 0.45 + 0.55 * _interp(cov[region], tris, ti, bary)
        if region == "fur":
            on_head = Cr[:, 2] > -17.0
            # head fur is short at the face and lies flat (no spikes, nothing over the eyes)
            card_l = np.where(on_head, card_l * (0.3 + 0.7 * sstep(-1.0, -7.0, Cr[:, 1])), card_l)
            spec = dict(spec, lift=spec.get("lift", 20.0))
        kinds = spec["tile"] if isinstance(spec["tile"], (list, tuple)) else [spec["tile"]]
        pick = rng.integers(0, len(kinds), N)
        u0 = np.array([COL[kinds[i]] for i in pick], float) / len(KINDS)
        if region == "fur":
            spec = dict(spec, lift_scale=np.where(Cr[:, 2] > -17.0, 0.45, 1.0))
        verts, uv, faces = _ribbons(rng, root, n, t, spec, card_w, card_l, gravity, u0)
        nv = verts.shape[1]
        # shading normals: mostly the surface normal, a little of the card's own
        cn = _unit(np.cross(verts[:, 1] - verts[:, 0], verts[:, 2] - verts[:, 0]))
        cn = np.where(((cn * n).sum(1) < 0)[:, None], -cn, cn)
        sn = _unit(n * spec.get("normal_bend", 0.8) + cn * (1 - spec.get("normal_bend", 0.8)))
        out_v.append(verts.reshape(-1, 3))
        out_uv.append(uv.reshape(-1, 2))
        out_f.append((faces + (base + np.arange(N) * nv)[:, None, None]).reshape(-1, 4))
        out_w.append(np.repeat(Wr, nv, axis=0))
        out_n.append(np.repeat(sn, nv, axis=0))
        out_root.append(np.repeat(np.stack([ti, *bary.T], 1), nv, axis=0))
        out_reg.append(np.full(N * nv, region in ("beard", "brows")))
        base += N * nv
    if not out_v:
        return None
    return dict(V=np.concatenate(out_v), F=np.concatenate(out_f), UV=np.concatenate(out_uv),
                W=np.concatenate(out_w), N=np.concatenate(out_n), root=np.concatenate(out_root), tris=tris,
                facial=np.concatenate(out_reg))


# ---------------------------------------------------------------- eyelashes
def _similarity(A, B):
    """Least-squares similarity (s, R, t) with s R A + t ~ B (Umeyama)."""
    ma, mb = A.mean(0), B.mean(0)
    A0, B0 = A - ma, B - mb
    U, S, Vt = np.linalg.svd(B0.T @ A0 / len(A))
    D = np.eye(3)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0:
        D[2, 2] = -1
    R = U @ D @ Vt
    s = np.trace(np.diag(S) @ D) / ((A0 ** 2).sum() / len(A))
    return s, R, mb - s * R @ ma


def head_transform(body):
    """Similarity taking sculpted (pre-proportion) head positions to the
    final ones: the head is rigid through reshaping and stance."""
    names = [k for k in body.lm_s]
    A = np.array([body.lm_s[k] for k in names] + [body.eyes_s[0], body.eyes_s[1]])
    B = np.array([body.point("lm_" + k) for k in names] + [body.point("eyeL"), body.point("eyeR")])
    return _similarity(A, B)


def lashes(body, look, spec, extra_targets=None):
    """Eyelash cards from the base-mesh eyelash helpers.  Returns dict like
    grow() (weights all on the head bone) or None."""
    d = body.data
    field = HeadField(**body.spec.get("head", {}))
    s, R, tvec = head_transform(body)
    hi = body.bones.index("head")
    out_v, out_f, out_uv, out_n, out_idx = [], [], [], [], []
    base = 0
    eye_c = {"l": body.eyes0[0], "r": body.eyes0[1]}
    for side in ("l", "r"):
        for row in (1, 2):
            gname = f"helper-{side}-eyelashes-{row}"
            if gname not in d.groups:
                continue
            idx = d.groups[gname]
            sel = set(idx.tolist())
            faces = [f for f in d.faces if all(v in sel for v in f)]
            remap = {v: i for i, v in enumerate(idx.tolist())}
            P0 = body.V0[idx]
            Cc = body._can(P0)
            Ps = body._uncan(Cc + field.displacement(Cc))
            # u along the lid, v from the lid margin outward
            dist = np.linalg.norm(P0 - eye_c[side], axis=1)
            v = (dist - dist.min()) / max(np.ptp(dist), 1e-9)
            xr = P0[:, 0]
            u = (xr - xr.min()) / max(np.ptp(xr), 1e-9)
            # lengthen / shorten from the margin outward
            ls = spec.get("length_scale", 1.0)
            root_pt = Ps[np.argsort(dist)[: max(3, len(dist) // 3)]].mean(0)
            Ps = root_pt + (Ps - root_pt) * ls
            Pf = (s * (R @ Ps.T)).T + tvec
            du = TILE_W / (TILE_W * len(KINDS))
            u0 = COL["lash"] / len(KINDS)
            uv = np.stack([u0 + du * (0.06 + 0.88 * u), v], axis=1)
            out_v.append(Pf)
            out_uv.append(uv)
            ff = [[remap[x] + base for x in f] for f in faces]
            ff = [f + [f[-1]] * (4 - len(f)) if len(f) < 4 else f for f in ff]
            out_f.append(np.array(ff))
            nrm = _unit(Pf - ((s * (R @ eye_c[side])) + tvec))
            out_n.append(nrm)
            out_idx.append(np.asarray(idx))
            base += len(idx)
    if not out_v:
        return None
    Vv = np.concatenate(out_v)
    W = np.zeros((len(Vv), len(body.bones)))
    W[:, hi] = 1.0
    return dict(V=Vv, F=np.concatenate(out_f), UV=np.concatenate(out_uv), W=W,
                N=np.concatenate(out_n), root=None, idx=np.concatenate(out_idx))


# ------------------------------------------------------------- to Blender
def make_object(body, parts, mat, name="hair"):
    """One mesh object from grow()/lashes() results, with UVs, custom
    normals and skin weights."""
    parts = [p for p in parts if p is not None]
    if not parts:
        return None
    Vv = np.concatenate([p["V"] for p in parts])
    UV = np.concatenate([p["UV"] for p in parts])
    W = np.concatenate([p["W"] for p in parts])
    Nn = np.concatenate([p["N"] for p in parts])
    faces, base = [], 0
    for p in parts:
        faces.append(p["F"] + base)
        base += len(p["V"])
    F = np.concatenate(faces)
    mesh = bpy.data.meshes.new(name)
    tri_or_quad = [[int(a) for a in (f if f[3] != f[2] else f[:3])] for f in F]
    mesh.from_pydata([tuple(v) for v in Vv], [], tri_or_quad)
    mesh.update()
    lay = mesh.uv_layers.new(name="UVMap")
    li = np.empty(len(mesh.loops), dtype=np.int64)
    mesh.loops.foreach_get("vertex_index", li)
    lay.data.foreach_set("uv", UV[li].astype(np.float32).reshape(-1))
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.normals_split_custom_set_from_vertices([tuple(x) for x in Nn])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    order = np.argsort(-W, axis=1)
    keep = np.zeros_like(W, dtype=bool)
    np.put_along_axis(keep, order[:, :4], True, axis=1)
    W = np.where(keep, W, 0)
    W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
    for j, b in enumerate(body.bones):
        nz = np.nonzero(W[:, j] > 1e-4)[0]
        if not len(nz):
            continue
        vg = obj.vertex_groups.new(name=b)
        for i in nz:
            vg.add([int(i)], float(W[i, j]), "REPLACE")
    obj.data.materials.append(mat)
    return obj
