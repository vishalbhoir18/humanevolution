"""Facial motion: blinks, brow movement, breathing nostrils and eye glances.

A face that never blinks reads as a mannequin.  The shapes come from the
MakeHuman expression units (CC0), carried through the same subdivision and
head reshaping as the face itself (build.Body), then turned into glTF morph
targets on the body, on the hair cards (brows, lashes and beard move with
the skin they grow from) and on the eyes (small rotations for glances).

Animation: the Idle clip gets a blink, a slight lift and settle of the brows,
nostrils that flare with each breath, and the eyes leading the head's slow
look-around with quick saccade-like jumps.  Walk and Rest hold a neutral face
so a stopped Idle can never leave the eyes shut.
"""
import bpy
import numpy as np

# expression name -> [(MakeHuman expression unit, weight)]
EXPRESSIONS = {
    "blink": [("eye-left-closure", 1.0), ("eye-right-closure", 1.0)],
    "brows_up": [("eyebrows-left-up", 0.6), ("eyebrows-right-up", 0.6),
                 ("eyebrows-left-inner-up", 0.3), ("eyebrows-right-inner-up", 0.3)],
    "brows_down": [("eyebrows-left-down", 0.6), ("eyebrows-right-down", 0.6)],
    "nostrils": [("nose-left-dilatation", 1.0), ("nose-right-dilatation", 1.0)],
}
EYE_LOOKS = {"look_l": (0, 0, 1, 14.0), "look_r": (0, 0, 1, -14.0), "look_u": (1, 0, 0, 9.0), "look_d": (1, 0, 0, -9.0)}


def body_deltas(body):
    """Final-space deltas per body vertex: the head is rigid from the
    sculpt onward, so the shapes only need its rotation and scale."""
    from .hair import head_transform
    s, R, _ = head_transform(body)
    hi, ni = body.bones.index("head"), body.bones.index("neck_01")
    face = np.clip(body.W[:, hi] + 0.5 * body.W[:, ni], 0, 1)[:, None]
    return {k: (s * (d @ R.T)) * face for k, d in body.expr_m.items()}


def helper_deltas(body, idx):
    """Final-space deltas for base-mesh helper vertices (eyelashes)."""
    from .hair import head_transform
    s, R, _ = head_transform(body)
    return {k: s * (D[idx] @ R.T) for k, D in body.expr_full.items()}


def card_deltas(root, tris, dB):
    """Deltas for hair cards: each card follows the skin at its root."""
    ti = root[:, 0].astype(np.int64)
    bary = root[:, 1:4]
    return {k: (d[tris[ti]] * bary[:, :, None]).sum(1) for k, d in dB.items()}


def add_shape_keys(obj, deltas):
    me = obj.data
    n = len(me.vertices)
    base = np.empty(n * 3)
    me.vertices.foreach_get("co", base)
    base = base.reshape(n, 3)
    if me.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    for name, d in deltas.items():
        if d is None:
            continue
        d = np.where((np.linalg.norm(d, axis=1) < 2e-5)[:, None], 0.0, d)   # exact zeros => sparse glTF
        if not np.any(d):
            continue
        kb = obj.shape_key_add(name=name, from_mix=False)
        kb.data.foreach_set("co", (base + d).reshape(-1))
        kb.value = 0.0


def eye_look_deltas(body, eye_obj):
    """Shape keys that turn both eyeballs about their own centres."""
    from .body import rot
    me = eye_obj.data
    n = len(me.vertices)
    V = np.empty(n * 3)
    me.vertices.foreach_get("co", V)
    V = V.reshape(n, 3)
    cl, cr = body.point("eyeL"), body.point("eyeR")
    left = np.linalg.norm(V - cl, axis=1) < np.linalg.norm(V - cr, axis=1)
    C = np.where(left[:, None], cl, cr)
    Rh = body.head_rot
    out = {}
    for name, (ax, ay, az, deg) in EYE_LOOKS.items():
        axis = Rh @ np.array([ax, ay, az], float)
        M = rot(axis, deg)
        out[name] = (V - C) @ M.T + C - V
    return out


# ---------------------------------------------------------------- animation
def idle_curves(n, look_phase=0.8):
    """Weights per frame for the Idle loop (n frames + the closing frame).
    Matches anim.biped_idle: two breaths and one look-around per loop."""
    t = np.arange(n + 1) / n
    w = {}
    # one blink: ~70 ms closing, a 30 ms hold, ~170 ms opening (at 30 fps)
    blink = np.zeros(n + 1)
    f0 = int(n * 0.57)
    for f, v in ((f0, 0.0), (f0 + 2, 1.0), (f0 + 3, 1.0), (f0 + 8, 0.0)):
        if f <= n:
            blink[f] = v
    keys = sorted({0, n, f0, f0 + 2, f0 + 3, f0 + 8})
    w["blink"] = np.interp(np.arange(n + 1), keys, [blink[k] for k in keys])
    # brows lift slightly as the head turns, then settle
    w["brows_up"] = 0.28 * np.clip(np.sin(2 * np.pi * t + 0.3), 0, None) ** 2
    w["brows_down"] = 0.12 * np.clip(-np.sin(2 * np.pi * t + 1.4), 0, None) ** 3
    # nostrils flare with each in-breath (anim: br = sin(2*pi*2t))
    w["nostrils"] = 0.35 * np.clip(np.sin(2 * np.pi * 2 * t), 0, None)
    # the eyes lead the head (look = sin(2*pi*t + 0.8)) in small jumps
    look = np.sin(2 * np.pi * (t + 0.06) + look_phase)
    steps = np.round(look * 3) / 3
    jumpy = np.convolve(np.r_[steps[:1], steps, steps[-1:]], [0.25, 0.5, 0.25], mode="valid")
    w["look_l"] = np.clip(jumpy, 0, None) * 0.8
    w["look_r"] = np.clip(-jumpy, 0, None) * 0.8
    w["look_u"] = 0.15 * np.clip(np.sin(2 * np.pi * t * 2 + 0.5), 0, None)
    w["look_d"] = 0.25 * np.clip(-np.sin(2 * np.pi * t * 2 + 0.5), 0, None)
    for k in w:                                   # exact loop
        w[k][-1] = w[k][0]
    return w


def neutral_curves(n):
    return {}


def write_shape_action(obj, clip, n, curves):
    """Stash shape-key weights for one clip on an NLA track named `clip`, so
    the glTF exporter merges it into the animation of the same name."""
    key = obj.data.shape_keys
    if key is None:
        return
    names = [kb.name for kb in key.key_blocks[1:]]
    if not names:
        return
    ad = key.animation_data or key.animation_data_create()
    act = bpy.data.actions.new(f"{clip}_{obj.name}_shapes")
    ad.action = act
    slot = None
    try:
        slot = act.slots.new(id_type="KEY", name=key.name)
        layer = act.layers.new("Layer")
        strip = layer.strips.new(type="KEYFRAME")
        fcurves = strip.channelbag(slot, ensure=True).fcurves
        ad.action_slot = slot
    except Exception:
        fcurves = act.fcurves
    frames = np.arange(n + 1, dtype=np.float64)
    for name in names:
        vals = curves.get(name, np.zeros(n + 1))
        fc = fcurves.new(data_path=f'key_blocks["{name}"].value', index=0)
        fc.keyframe_points.add(n + 1)
        co = np.empty((n + 1) * 2)
        co[0::2] = frames
        co[1::2] = vals
        fc.keyframe_points.foreach_set("co", co)
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
        fc.update()
    tr = ad.nla_tracks.new()
    tr.name = clip
    st = tr.strips.new(clip, 0, act)
    try:
        if slot is not None:
            st.action_slot = slot
    except Exception:
        pass
    ad.action = None
