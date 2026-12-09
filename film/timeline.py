"""Shared timing for picture and sound.  Everything is in seconds at 24 fps.

The intro is cut like a trailer, with no narration: picture, title cards and
an original score carry the story.  Change a time here and both the Blender
edit (film/edit.py) and the score (film/sound/score.py) follow.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
FPS = 24
DURATION = 60.0
HANDLE = 12          # extra frames rendered after each shot, for dissolves

with open(os.path.join(HERE, "config.json")) as f:
    CONFIG = json.load(f)

# id, start, end (seconds on the edit timeline)
SHOTS = [
    ("strata",    0.0,  8.0),
    ("forest",    8.0, 16.0),
    ("savanna",  16.0, 23.0),
    ("prints",   23.0, 27.0),
    ("fire",     27.0, 36.0),
    ("portraits", 36.0, 42.0),
    ("lineup",   42.0, 47.0),
    ("face",     47.5, 49.5),     # 47.0-47.5 is black and silent
    ("title",    49.5, 53.0),
    ("endcard",  53.0, 60.0),
]

# montage: four portraits, cut on drum hits
PORTRAITS = [("habilis", 36.0), ("erectus", 37.5), ("neander", 39.0), ("sapiens", 40.5)]

# transitions into a shot: "cut" or ("dissolve", seconds)
TRANSITIONS = {"forest": ("dissolve", 0.5), "fire": ("dip", 0.4), "endcard": ("dissolve", 0.6)}

# title cards: start, end, text, style
#   style "mono"  = small spaced capitals, IBM Plex Mono
#   style "serif" = Fraunces italic, the line the viewer should remember
#   style "tag"   = lower-left name tag in the montage
CARDS = [
    (1.6, 6.2, "25 MILLION YEARS AGO", "mono"),
    (9.4, 14.6, "It began in the trees.", "serif"),
    (17.4, 22.4, "Then, they stood up.", "serif"),
    (23.4, 26.6, "LAETOLI, TANZANIA · 3.66 MILLION YEARS AGO", "mono"),
    (28.6, 34.8, "Fire. Tools. The whole world.", "serif"),
    (36.1, 37.45, "HOMO HABILIS · 2.4 MILLION YEARS AGO", "tag"),
    (37.6, 38.95, "HOMO ERECTUS · 2 MILLION YEARS AGO", "tag"),
    (39.1, 40.45, "NEANDERTHALS · 430,000 YEARS AGO", "tag"),
    (40.6, 41.95, "HOMO SAPIENS · 300,000 YEARS AGO", "tag"),
    (43.0, 46.6, "Not a ladder. A family tree.", "serif"),
]

# sound cues the score is built around (seconds)
CUES = dict(
    heartbeats=[1.0, 1.32, 3.2, 3.52, 47.7, 48.02, 48.9, 49.22],
    whooshes=[7.6, 15.6, 22.8, 26.7, 35.7, 41.7],
    footsteps_start=16.4,          # australopith steps on the savanna
    knaps=[29.0, 30.0, 31.0, 31.5, 32.0, 33.0, 33.5, 34.0],
    montage_hits=[36.0, 37.5, 39.0, 40.5, 42.0],
    riser=(42.0, 47.0),
    silence=(47.0, 47.6),
    braam=49.5,
    resolve=53.0,
)


def frames(seconds):
    return int(round(seconds * FPS))


def shot(sid):
    for s, a, b in SHOTS:
        if s == sid:
            return a, b
    raise KeyError(sid)


def shot_frames(sid):
    a, b = shot(sid)
    return frames(b) - frames(a)
