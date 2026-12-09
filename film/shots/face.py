"""S8 · Out of the dark.  After a beat of silence, a modern human face is
lit from black; the eyes find the lens.  Hard cut to the title."""
import numpy as np

import lib
from lib import hexcol


def build(shot):
    sc = lib.new_scene(shot, exposure=0.1)
    lib.world_color(sc, hexcol("#000000"), 0.0)
    n = shot.nframes
    root, arm, meshes, acts = lib.character("sapiens", "Idle", yaw=6, nframes=n, offset=30, speed=0.8)
    head = np.array(lib.bone_world(arm, "head", 1))
    eyes = head + np.array([0, -0.06, 0.03])
    key = lib.light("SPOT", "key", tuple(eyes + np.array([0.9, -0.9, 0.55])), 0.0, color=hexcol("#ffd9ae"),
                    target=tuple(eyes), spot_deg=28, blend=0.9, size=0.2)
    lib.key(key.data, "energy", [(1, 0.0), (8, 0.0), (34, 120.0)])
    rim = lib.light("SPOT", "rim", tuple(eyes + np.array([-0.7, 0.8, 0.35])), 0.0, color=hexcol("#a9c4ff"),
                    target=tuple(eyes), spot_deg=24, blend=0.6, size=0.1)
    lib.key(rim.data, "energy", [(1, 0.0), (4, 0.0), (22, 220.0)])
    cam, tg = lib.camera(sc, shot, lens=100, loc=tuple(eyes + np.array([0.08, -1.05, 0.0])),
                         target=tuple(eyes + np.array([0, 0, -0.025])), fstop=2.0, focus=None,
                         tall=dict(zoom=0.85))
    cam.data.dof.focus_object = None
    cam.data.dof.focus_distance = 1.0
    lib.key(cam, "location", [(1, tuple(eyes + np.array([0.08, -1.05, 0.0]))),
                              (n, tuple(eyes + np.array([0.05, -0.82, -0.01])))], interp="LINEAR")
    lib.key(cam.data, "dof.focus_distance", [(1, 1.0), (n, 0.8)], interp="LINEAR")
    lib.compositor(sc, bloom=0.2, vignette=0.55)
    return {}
