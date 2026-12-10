"""S9 · Title.  "ORIGIN & EVOLUTION OF MAN" in extruded Fraunces, a light
sweeping across the bevels, dust drifting in front.  Lands on the braam."""
import json
import os

import numpy as np

import lib
from lib import hexcol


def build(shot):
    sc = lib.new_scene(shot, exposure=0.0)
    lib.world_color(sc, hexcol("#050403"), 1.0)
    cfg = json.load(open(os.path.join(lib.FILM, "config.json")))
    n = shot.nframes
    line1, line2 = cfg["title_lines"]
    body = (line1.replace(" & ", " &\n") + "\n" + line2) if shot.tall else (line1 + "\n" + line2)
    stone = lib.material("letters", hexcol("#d8cdb8"), rough=0.5, spec=0.35, bump=(30.0, 0.08, 6.0))
    txt = lib.text_obj("title", body, "Fraunces-Black.ttf", size=1.0, extrude=0.09, bevel=0.012,
                       spacing=1.05, line=0.92, mat=stone)
    txt.rotation_euler = (1.5708, 0, 0)            # stand the text up, facing -Y
    txt.location = (0, 0, 0)

    # the sweep: a light just above and in front of the letters, pointing down
    # their faces, travels left to right. It rakes across the bevels and tops
    # instead of reflecting back into the lens (which bloomed into a disc).
    import bpy
    bpy.context.view_layer.update()
    W, H = txt.dimensions.x, txt.dimensions.y
    top = H / 2 + 0.7
    sweep = lib.light("AREA", "sweep", (-W, -0.45, top), 240, color=hexcol("#ffe2b8"), size=0.5)
    sweep.rotation_euler = (0.32, 0, 0)
    sweep.data.spread = 0.9
    sweep.visible_camera = False
    sweep.visible_glossy = False
    lib.key(sweep, "location", [(1, (-W * 0.75, -0.45, top)), (int(n * 0.9), (W * 0.75, -0.45, top))],
            interp="LINEAR")
    lib.light("AREA", "soft", (0, -6, 3), 500, color=hexcol("#c8b89a"), size=8, target=(0, 0, 0))
    lib.light("AREA", "glow", (0, 0.6, 0), 12, color=hexcol("#a8763e"), size=6, rot=(90, 0, 0))

    dust = lib.Motes("dust", 400, lib.material("mote", hexcol("#fff1dc"), rough=0.5,
                                               emit=hexcol("#ffe2b8"), emit_strength=0.8), size=0.008, seed=5)
    r = dust.r
    base = np.stack([-7 + 14 * r[:, 0], -5 + 4.5 * r[:, 1], -3 + 6 * r[:, 2]], 1)

    def update(f):
        t = shot.t(f)
        p = base + np.stack([0.08 * t + 0.05 * np.sin(t + r[:, 3] * 6), np.zeros(len(r)), 0.03 * np.sin(t * 0.7 + r[:, 4] * 6)], 1)
        dust.update(p, 0.5 + r[:, 5])

    sensor = 36.0 if not shot.tall else 36.0 * 9 / 16
    aspect = sc.render.resolution_y / sc.render.resolution_x
    fill = 0.72 if not shot.tall else 0.82
    dist0 = max(W / fill, H / (0.6 / aspect if not shot.tall else 0.55 * aspect)) * 50 / sensor
    dist1 = dist0 * 0.92
    cam, tg = lib.camera(sc, shot, lens=50, loc=(0, -dist0, 0.0), target=(0, 0, -0.05), fstop=5.6,
                         focus=dist0, tall=dict(zoom=1.0))
    lib.key(cam, "location", [(1, (0, -dist0, 0.0)), (n, (0, -dist1, -0.05))], interp="LINEAR")
    lib.key(cam.data, "dof.focus_distance", [(1, dist0), (n, dist1)], interp="LINEAR")
    cam.data.dof.focus_object = None
    lib.compositor(sc, bloom=0.35, threshold=1.0, size=0.65, vignette=0.45)
    return dict(update=update)
