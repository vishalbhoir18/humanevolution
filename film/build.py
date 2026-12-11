"""Build and render the shots of the cinematic intro with Blender.

    blender -b -P film/build.py -- --shot all --fmt both --quality final
    python film/build.py --shot fire --fmt wide --still 120      # bpy module

Options
  --shot      shot ids (comma separated) or "all"           (see timeline.py)
  --fmt       wide (16:9), tall (9:16) or both
  --quality   preview (640x360, fast) or final (1920x1080, GPU if present)
  --engine    cycles (default) or eevee
  --frames    a-b    local frame range to render (default: whole shot)
  --step      n      render every n-th frame (quick animatics)
  --still     n      render one local frame into film/stills/ and stop
  --save-blend       also save film/blend/<shot>_<fmt>.blend to open in Blender
  --force            re-render frames that already exist

Frames go to film/render/<quality>/<fmt>/<shot>/<shot>_0001.png ...
"""
import argparse
import importlib
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bpy  # noqa: E402

import lib  # noqa: E402
from status import is_complete_png  # noqa: E402
import timeline  # noqa: E402


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--shot", default="all")
    p.add_argument("--fmt", default="wide", choices=["wide", "tall", "both"])
    p.add_argument("--quality", default="preview", choices=["preview", "final"])
    p.add_argument("--engine", default="cycles", choices=["cycles", "eevee"])
    p.add_argument("--frames", default=None)
    p.add_argument("--step", type=int, default=1)
    p.add_argument("--still", type=int, default=None)
    p.add_argument("--save-blend", action="store_true")
    p.add_argument("--force", action="store_true")
    return p.parse_args(argv)


def shot_length(sid):
    n = timeline.shot_frames(sid)
    return n if sid == timeline.SHOTS[-1][0] else n + timeline.HANDLE


def run(sid, fmt, a):
    nframes = shot_length(sid)
    shot = lib.Shot(sid, fmt, a.quality, a.engine, nframes)
    mod = importlib.import_module("shots." + sid)
    t0 = time.time()
    info = mod.build(shot) or {}
    sc = bpy.context.scene
    update = info.get("update")
    print(f"[{sid}/{fmt}] built in {time.time() - t0:.1f}s, {nframes} frames")
    if a.save_blend:
        d = os.path.join(HERE, "blend")
        os.makedirs(d, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(d, f"{sid}_{fmt}.blend"), copy=True)
    if a.still is not None:
        frames = [a.still]
        outdir = os.path.join(HERE, "stills")
    else:
        f0, f1 = 1, nframes
        if a.frames:
            f0, f1 = (int(x) for x in a.frames.split("-"))
        frames = list(range(f0, f1 + 1, a.step))
        outdir = os.path.join(HERE, "render", a.quality, fmt, sid)
    os.makedirs(outdir, exist_ok=True)
    for leftover in os.listdir(outdir):                 # from a run that was cut off
        if leftover.endswith(".partial.png"):
            os.remove(os.path.join(outdir, leftover))
    for f in frames:
        name = f"{sid}_{fmt}_{f:04d}.png" if a.still is not None else f"{sid}_{f:04d}.png"
        path = os.path.join(outdir, name)
        # skip finished frames, but not a file cut off by a crash or restart
        if a.still is None and not a.force and is_complete_png(path):
            continue
        t1 = time.time()
        sc.frame_set(f)
        if update:
            update(f)
        # save under a temporary name and rename when complete, so an
        # interrupted save never leaves a broken frame under the real name
        tmp = path[:-4] + ".partial.png"
        sc.render.filepath = tmp
        bpy.ops.render.render(write_still=True)
        os.replace(tmp, path)
        print(f"[{sid}/{fmt}] frame {f}/{nframes} {time.time() - t1:.1f}s", flush=True)


def main():
    a = parse()
    ids = [s for s, _, _ in timeline.SHOTS] if a.shot == "all" else a.shot.split(",")
    fmts = ["wide", "tall"] if a.fmt == "both" else [a.fmt]
    for sid in ids:
        for fmt in fmts:
            run(sid, fmt, a)


if __name__ == "__main__":
    main()
