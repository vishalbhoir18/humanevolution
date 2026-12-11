# Cinematic intro

A 60-second, documentary-style intro for the site. It has no narration: pictures, title cards, music and sound design tell the story. It is made in two versions: 16:9 for YouTube and the website, and 9:16 for Reels, Shorts and Status.

Everything is generated from the scripts in this folder: the Blender scenes, the title cards, the music, and the edit. Nothing here depends on stock footage or stock music.

## The film

| Time | Shot | What you see | Sound |
| --- | --- | --- | --- |
| 0–8 s | `strata` | Camera cranes down a layered rock cliff in dust. Card: *25 MILLION YEARS AGO* | Low drone, wind, slow heartbeat |
| 8–16 s | `forest` | Miocene forest; *Dryopithecus* walks along a branch. Card: *It began in the trees.* | Birds, insects, a minor-key pad and pulse |
| 16–23 s | `savanna` | Telephoto sunrise; an *Australopithecus* silhouette walks on two legs. Card: *Then, they stood up.* | Footsteps enter, the pad rises |
| 23–27 s | `prints` | Raking light over the Laetoli footprint trails in volcanic ash. Card: *LAETOLI, TANZANIA · 3.66 MILLION YEARS AGO* | A single impact, then a held note |
| 27–36 s | `fire` | Night hearth; *Homo erectus* by the fire, then a close-up of a hand axe racking focus to the face. Card: *Fire. Tools. The whole world.* | Fire crackle (pre-lapped across the cut), stone knapping, drums |
| 36–42 s | `portraits` | Four rapid portraits with name and date tags: *habilis*, *erectus*, Neanderthal, *sapiens* | Whooshes and percussive hits on each cut |
| 42–47 s | `lineup` | All seven figures; glowing branches draw a family tree between them. Card: *Not a ladder. A family tree.* | Riser and ostinato |
| 47–47.5 s | — | Black | Half a second of silence |
| 47.5–49.5 s | `face` | A *Homo sapiens* face lit up out of darkness | A breath |
| 49.5–53 s | `title` | *ORIGIN & EVOLUTION OF MAN* in extruded type, light sweeping across | Low brass hit (a "braam") |
| 53–60 s | `endcard` | Website, QR code, author and handle over soft bokeh | Major-key resolve, piano motif, fade out |

The 16:9 version is framed at 2.39:1 (cinema widescreen) with a letterbox, which opens out to full frame for the end card. All cut points, card text and sound cues are in [`timeline.py`](timeline.py), so retiming the film means editing one file.

## What you need

- **Blender 5.x.** The scripts were written and tested with Blender 5.3. Blender 4.x will not work because the compositor and sequencer Python APIs changed in 5.0.
- **ffmpeg** on your PATH (optional): adds the final film grain and contrast curve. Without it you still get a clean video.
- **Python 3 with `pillow`, `numpy`, `scipy` and `segno`** (optional): only needed to change the cards, the QR code or the music. The generated cards and the score (`sound/score.flac`) are already committed.

## Making the final video

Run these from the repository root. A GPU is used automatically when Blender can find one (NVIDIA OptiX/CUDA, AMD HIP, Apple Metal or Intel oneAPI).

1. Time one frame first, so you know how long the full render will take:

   ```bash
   blender -b -P film/build.py -- --shot fire --fmt wide --quality final --still 120
   ```

   The time printed for that frame, multiplied by 1,536 frames per format, is roughly the full render time. The fire shot (with volumetric flames) is one of the slower shots.

2. Render every shot in both formats:

   ```bash
   blender -b -P film/build.py -- --shot all --fmt both --quality final
   ```

   This is resumable: finished frames are skipped, so you can stop it and run the same command again later. If the PC restarts or Blender crashes part-way, see [If the render is interrupted](#if-the-render-is-interrupted).

3. Cut each version:

   ```bash
   blender -b -P film/edit.py -- --fmt wide --quality final
   ```

   ```bash
   blender -b -P film/edit.py -- --fmt tall --quality final
   ```

The videos are written to `film/out/`. Use the `_graded.mp4` files: they have the film grain. Each edit is also saved as `film/blend/edit_<fmt>_final.blend`, which you can open in Blender's Video Editing workspace to trim or rearrange by hand.

### If the render is interrupted

Check what is finished and what is left:

```bash
blender -b -P film/status.py
```

It lists every shot in both formats with its finished frames, the frames still to render, any frame file that was cut off part-way through saving, and an estimate of the time left. Then run the render command from step 2 again. It skips finished frames, re-renders missing or cut-off ones, and carries on from there. The edit step refuses to cut a version while any of its frames are missing or incomplete, so a gap can't slip into the finished video.

Overnight renders are most often stopped by automatic restarts for system updates or by sleep settings. On Windows, pause updates (Settings → Windows Update) and set sleep to "Never" (Settings → System → Power) while it renders.

For a quick low-resolution check of the whole film (about 2 hours per format on a 4-core CPU, much less on a GPU), use `--quality preview` in steps 2 and 3. To look at one moment of one shot, use `--still <frame>`; the image goes to `film/stills/`. `--save-blend` saves a shot's scene to `film/blend/` so you can open and adjust it in Blender.

## Changing the end card

The website, QR code, author name and social handles are in [`config.json`](config.json):

- `website` / `website_display`: the link, and how it is written on screen.
- `qr_image`: the QR code image, relative to this folder. To make a new one for another link:

  ```bash
  python -c "import segno; segno.make('https://your.link/', error='q').save('film/assets/qr_website.png', scale=24, border=2, dark='#1b1510', light='#ece3d0')"
  ```

  Keep the dark-on-light colours and the quiet border, so phone cameras can read it from the video.
- `author`, `handles`: one line each; add more handles to the list if you want them.

Then redraw the cards and re-run the edit (no re-render needed):

```bash
python film/cards.py
```

```bash
blender -b -P film/edit.py -- --fmt wide --quality final
```

Check the QR code by pointing a phone at the finished video on a screen before you publish it.

## Changing the music

[`sound/score.py`](sound/score.py) synthesises the score and effects to the cue sheet in `timeline.py`. Running `python film/sound/score.py` writes `sound/score.wav`, which the edit uses in place of the committed `score.flac`, plus separate stems in `sound/stems/` (ambience, music, effects, hits) for mixing elsewhere. To use your own music instead, put a 60-second track at `film/sound/score.wav` and re-run the edit.

## Files

| Path | Purpose |
| --- | --- |
| `timeline.py` | Shot times, transitions, card text, sound cues |
| `config.json` | Title, end-card text, website, QR code, handles, palette |
| `build.py` | Builds each shot's Blender scene and renders it |
| `shots/*.py` | One script per shot: set, lights, camera, characters |
| `lib.py` | Shared Blender helpers: materials, terrain, cameras, character import, compositor |
| `cards.py` | Draws the title cards, name tags, end-card layers and letterbox as PNGs |
| `sound/score.py` | Synthesises the music and sound design |
| `edit.py` | Cuts the film in Blender's Video Sequence Editor and exports it |
| `assets/` | Fonts (Fraunces and IBM Plex Mono, SIL Open Font License) and the QR code |

The characters are the site's own reconstructions from `models/*.glb` and their walk and idle animations, so the film and the 3D viewer show the same figures.

## Scientific notes

The film is a dramatisation; these are the points where it simplifies:

- **"25 million years ago"** marks the origin of the apes (hominoids), the start of the story the site tells. *Dryopithecus* itself lived about 12.5–11 million years ago.
- **Laetoli** footprints: two trails (G1, and G2 with a third individual stepping in its prints) in volcanic ash dated to 3.66 million years ago, usually attributed to *Australopithecus afarensis*. The prints in the film are modelled from their published outline and spacing, not scanned.
- **Fire with *Homo erectus*:** the earliest widely accepted evidence of fire use is about one million years old (Wonderwerk Cave, South Africa); habitual fire use is later. Acheulean hand axes like the one in the close-up appear from about 1.76 million years ago.
- **Name-tag dates** give the approximate first appearance of each group: *H. habilis* 2.4 Ma, *H. erectus* about 2 Ma, the Neanderthal lineage by 430 ka (Sima de los Huesos), *H. sapiens* by 300 ka (Jebel Irhoud).
- **The line-up is not a sequence.** The branches drawn between the figures show that some were cousins rather than ancestors. The card says so: *Not a ladder. A family tree.*

Skin, hair and faces are interpretations, as they are on the site. Sources are in the site's reference list.
