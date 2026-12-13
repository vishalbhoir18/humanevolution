"""S6 · Portrait montage.  Four faces, 1.5 s each, cut on drum hits:
H. habilis, H. erectus, Neanderthal, H. sapiens.  Low-key studio lighting
(warm key, cool rim) against a dark ground, slow push-in on each."""
import math

import numpy as np

import lib
from lib import hexcol
import timeline

ORDER = [m for m, _ in timeline.PORTRAITS]
SPACING = 25.0
EACH = 36                    # frames per portrait (1.5 s)


def build(shot):
    sc = lib.new_scene(shot, exposure=0.2)
    lib.world_color(sc, hexcol("#07080a"), 1.0)
    n = shot.nframes
    back = lib.material("backdrop", hexcol("#2b241d"), rough=1.0)
    for i, mid in enumerate(ORDER):
        x = i * SPACING
        side = -1 if i % 2 else 1
        root, arm, meshes, acts = lib.character(mid, "Idle", loc=(x, 0, 0), yaw=side * 14, nframes=n,
                                                offset=i * 21)
        head = lib.bone_world(arm, "head", 1 + i * EACH)
        face = np.array(head) + np.array([0, -0.04, 0.02])        # ~eye level
        # backdrop with a soft pool of light behind the head
        bd = lib.grid_mesh(f"bd{i}", np.linspace(-3, 3, 2), np.linspace(-2, 3, 2), np.zeros((2, 2)))
        bd.rotation_euler = (math.radians(90), 0, 0)
        bd.location = (x, 2.6, 0)
        lib.assign(bd, back)
        lib.light("SPOT", f"pool{i}", (x - side * 0.4, 0.8, face[2] + 0.6), 60,
                  color=hexcol("#c79a6a"), target=(x, 2.6, face[2] - 0.1), spot_deg=40, blend=1.0)
        # key: warm, high, 50 degrees off-axis on the side the face turns to
        lib.light("SPOT", f"key{i}", (x + side * 1.1, -1.1, face[2] + 0.7), 130,
                  color=hexcol("#ffd2a0"), target=face, spot_deg=30, blend=0.8, size=0.25)
        # rim: cool, behind on the opposite side
        lib.light("SPOT", f"rim{i}", (x - side * 0.7, 0.9, face[2] + 0.3), 260,
                  color=hexcol("#a9c4ff"), target=face, spot_deg=25, blend=0.6, size=0.1)
        # faint fill so shadows keep some detail
        lib.light("AREA", f"fill{i}", (x - side * 1.2, -1.6, face[2]), 3, color=hexcol("#9aa7b5"),
                  size=1.2, target=face)
        f0 = 1 + i * EACH
        f1 = f0 + EACH + (timeline.HANDLE if i == len(ORDER) - 1 else 0)
        dist0, dist1 = 1.25, 1.05
        off = np.array([side * 0.03, 0, -0.035])       # eyes on the upper third, a little off-centre
        cam, tg = lib.camera(sc, shot, f"cam{i}", lens=85,
                             loc=tuple(face + np.array([side * 0.2, -dist0, 0.0])),
                             target=tuple(face + off), fstop=2.0, focus=None,
                             tall=dict(zoom=0.85, shift_y=-0.14))
        cam.data.dof.focus_object = None
        cam.data.dof.focus_distance = dist0
        lib.key(cam, "location", [(f0, tuple(face + np.array([side * 0.2, -dist0, 0.0]))),
                                  (f1, tuple(face + np.array([side * 0.15, -dist1, -0.01])))], interp="LINEAR")
        lib.key(cam.data, "dof.focus_distance", [(f0, dist0), (f1, dist1)], interp="LINEAR")
        lib.handheld(cam, strength=0.0012, scale=25, seed=i + 1)
        m = sc.timeline_markers.new(mid, frame=f0)
        m.camera = cam
        if i == 0:
            sc.camera = cam
    lib.compositor(sc, bloom=0.2, vignette=0.5)
    return {}
