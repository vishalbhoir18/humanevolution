"""Cut the intro in Blender's Video Sequence Editor and export it.

    blender -b -P film/edit.py -- --fmt wide --quality final
    python film/edit.py --fmt tall                         # bpy module

Lays the rendered shots (film/render/<quality>/<fmt>/<shot>/) on an A/B roll
with the transitions in timeline.py, the title cards and end-card layers
from film/cards/<fmt>/, the 2.39:1 letterbox (16:9 only) and the score.
Writes film/out/intro_<fmt>_<quality>.mp4 and keeps the edit as
film/blend/edit_<fmt>_<quality>.blend so you can open and trim it.
Then adds a light film grain with ffmpeg if it is installed.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bpy  # noqa: E402

import lib  # noqa: E402
import timeline as T  # noqa: E402
from status import is_complete_png, ranges, shot_length  # noqa: E402

FRAME = re.compile(r"^[a-z]+_(\d{4})\.png$")      # strata_0001.png, not *.partial.png

CH_BLACK, CH_A, CH_B, CH_CARD, CH_END, CH_BOX, CH_SOUND = 1, 2, 3, 6, 7, 14, 16


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--fmt", default="wide", choices=["wide", "tall"])
    p.add_argument("--quality", default="preview", choices=["preview", "final"])
    p.add_argument("--no-grain", action="store_true")
    return p.parse_args(argv)


def F(sec):
    """Edit frame (1-based) for a time in seconds."""
    return T.frames(sec) + 1


def fade(strip, keys, prop="blend_alpha"):
    """keys: [(seconds, value), ...] on the strip's opacity (or another prop)."""
    for sec, v in keys:
        setattr(strip, prop, v)
        strip.keyframe_insert(prop, frame=F(sec))
    sc = bpy.context.scene
    for fc in lib.fcurves(sc.animation_data.action):
        if fc.data_path.endswith(prop) and strip.name in fc.data_path:
            for k in fc.keyframe_points:
                k.interpolation = "BEZIER"
                k.handle_left_type = k.handle_right_type = "AUTO_CLAMPED"


def check_frames(render_dir):
    """Stop before cutting if any shot has missing or cut-off frames: one
    missing frame would shift every later frame against the music."""
    problems = []
    for sid, _, _ in T.SHOTS:
        folder = os.path.join(render_dir, sid)
        bad = [f for f in range(1, shot_length(sid) + 1)
               if not is_complete_png(os.path.join(folder, f"{sid}_{f:04d}.png"))]
        if bad:
            problems.append(f"  {sid}: frames {ranges(bad)}")
    if problems:
        sys.exit("edit: these frames are missing or incomplete:\n" + "\n".join(problems)
                 + "\nRender them first (run film/build.py again), or check with film/status.py.")


def image_seq(strips, name, folder, channel, start_sec):
    files = sorted(f for f in os.listdir(folder) if FRAME.match(f)) if os.path.isdir(folder) else []
    if not files:
        return None
    s = strips.new_image(name, os.path.join(folder, files[0]), channel, F(start_sec), fit_method="FIT")
    for f in files[1:]:
        s.elements.append(f)
    return s


def still(strips, name, path, channel, a, b):
    s = strips.new_image(name, path, channel, F(a), fit_method="FIT")
    s.frame_final_end = F(b)
    s.blend_type = "ALPHA_OVER"
    return s


def build(fmt, quality):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.name = f"edit_{fmt}"
    sc.render.fps = T.FPS
    w, h = lib.RES[(fmt, quality)]
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.resolution_percentage = 100
    sc.frame_start, sc.frame_end = 1, T.frames(T.DURATION)
    sc.render.use_sequencer = True
    sc.render.use_compositing = False
    sc.display_settings.display_device = "sRGB"
    sc.view_settings.view_transform = "Standard"      # frames are already graded (AgX)
    sc.sequencer_colorspace_settings.name = "sRGB"
    se = sc.sequence_editor_create()
    st = se.strips
    sc.animation_data_create()

    black = st.new_effect("black", "COLOR", CH_BLACK, 1, length=F(T.DURATION))
    black.color = (0, 0, 0)

    render_dir = os.path.join(HERE, "render", quality, fmt)
    check_frames(render_dir)
    shots = T.SHOTS
    placed = []
    for i, (sid, a, b) in enumerate(shots):
        ch = CH_A if i % 2 == 0 else CH_B
        s = image_seq(st, sid, os.path.join(render_dir, sid), ch, a)
        if s is None:
            print(f"edit: no frames for {sid} yet, leaving black")
            placed.append(None)
            continue
        # the outgoing shot runs on under the incoming one for its transition
        end = b
        if i + 1 < len(shots):
            nxt, na, _ = shots[i + 1]
            kind = T.TRANSITIONS.get(nxt)
            if kind and kind[0] == "dissolve":
                end = na + kind[1]
            end = min(end, b + T.HANDLE / T.FPS)
        s.frame_final_end = min(F(end), s.frame_final_start + len(s.elements))
        s.blend_type = "CROSS"
        placed.append(s)

    # transitions
    first = placed[0]
    if first:
        fade(first, [(0.0, 0.0), (1.4, 1.0)])                     # fade up from black
    for i, (sid, a, b) in enumerate(shots):
        s = placed[i]
        if s is None:
            continue
        kind = T.TRANSITIONS.get(sid)
        if kind and kind[0] == "dissolve":
            fade(s, [(a, 0.0), (a + kind[1], 1.0)])
        elif kind and kind[0] == "dip":
            d = kind[1] / 2
            prev = placed[i - 1]
            if prev is not None:
                fade(prev, [(a - d, 1.0), (a, 0.0)])
            fade(s, [(a, 0.0), (a + d, 1.0)])
    end_bg = placed[-1]
    if end_bg is not None:
        end_bg.color_multiply = 0.55                              # keep the text readable

    cards = os.path.join(HERE, "cards", fmt)
    for i, (a, b, text, style) in enumerate(T.CARDS):
        s = still(st, f"card{i:02d}", os.path.join(cards, f"card_{i:02d}.png"), CH_CARD + (i % 2), a, b)
        f_in = 0.15 if style == "tag" else 0.5
        fade(s, [(a, 0.0), (a + f_in, 1.0), (b - f_in, 1.0), (b, 0.0)])
    ta, tb = T.shot("title")
    s = still(st, "subtitle", os.path.join(cards, "subtitle.png"), CH_CARD, ta + 1.1, tb + 0.3)
    fade(s, [(ta + 1.1, 0.0), (ta + 1.8, 1.0), (tb - 0.1, 1.0), (tb + 0.3, 0.0)])

    ea, eb = T.shot("endcard")
    order = [("end_label", 0.5), ("end_heading", 0.8), ("end_features", 1.4), ("end_qr", 1.7), ("end_url", 2.1),
             ("end_author", 2.5)]
    for k, (name, delay) in enumerate(order):
        s = still(st, name, os.path.join(cards, name + ".png"), CH_END + k, ea + delay, eb + 1)
        fade(s, [(ea + delay, 0.0), (ea + delay + 0.7, 1.0)])
        lift = h * 0.02
        s.transform.offset_y = -lift
        s.transform.keyframe_insert("offset_y", frame=F(ea + delay))
        s.transform.offset_y = 0.0
        s.transform.keyframe_insert("offset_y", frame=F(ea + delay + 0.8))

    if fmt == "wide":
        box = still(st, "letterbox", os.path.join(cards, "letterbox.png"), CH_BOX, 0.0, T.DURATION + 1)
        base = box.transform.scale_y                              # set by fit-to-frame
        box.transform.keyframe_insert("scale_y", frame=F(ea))
        box.transform.scale_y = base * 1.45                       # bars slide away for the end card
        box.transform.keyframe_insert("scale_y", frame=F(ea + 0.9))

    score = os.path.join(HERE, "sound", "score.wav")
    if not os.path.exists(score):                      # the committed copy
        score = os.path.join(HERE, "sound", "score.flac")
    if os.path.exists(score):
        st.new_sound("score", score, CH_SOUND, 1)

    out_dir = os.path.join(HERE, "out")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"intro_{fmt}_{quality}.mp4")
    r = sc.render
    if hasattr(r.image_settings, "media_type"):          # Blender 5: choose "video" first
        r.image_settings.media_type = "VIDEO"
    r.image_settings.file_format = "FFMPEG"
    r.ffmpeg.format = "MPEG4"
    r.ffmpeg.codec = "H264"
    r.ffmpeg.constant_rate_factor = "PERC_LOSSLESS" if quality == "final" else "HIGH"
    r.ffmpeg.ffmpeg_preset = "GOOD"
    r.ffmpeg.gopsize = 12
    r.ffmpeg.audio_codec = "AAC"
    r.ffmpeg.audio_bitrate = 256
    r.ffmpeg.audio_mixrate = 48000
    r.ffmpeg.audio_channels = "STEREO"
    r.filepath = path
    bd = os.path.join(HERE, "blend")
    os.makedirs(bd, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(bd, f"edit_{fmt}_{quality}.blend"), copy=True)
    return sc, path


def grain(path):
    """Light, moving film grain plus a gentle S-curve, done by ffmpeg."""
    ff = shutil.which("ffmpeg")
    if not ff:
        print("edit: ffmpeg not found, skipping grain")
        return path
    out = path.replace(".mp4", "_graded.mp4")
    cmd = [ff, "-y", "-loglevel", "error", "-i", path, "-vf",
           "noise=alls=6:allf=t+u,curves=preset=medium_contrast:interp=pchip,format=yuv420p",
           "-c:v", "libx264", "-crf", "16", "-preset", "slow", "-movflags", "+faststart",
           "-c:a", "copy", out]
    subprocess.run(cmd, check=True)
    return out


def main():
    a = parse()
    sc, path = build(a.fmt, a.quality)
    bpy.ops.render.render(animation=True)
    print("edit:", path)
    if not a.no_grain:
        print("edit:", grain(path))


if __name__ == "__main__":
    main()
