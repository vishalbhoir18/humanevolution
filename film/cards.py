"""Title cards, name tags, letterbox and end-card layers as transparent PNGs,
drawn with the site's typefaces (Fraunces, IBM Plex Mono).  The edit lays
them over the picture and fades them in and out.

    python film/cards.py            # writes film/cards/wide/*.png and film/cards/tall/*.png
"""
import json
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import timeline

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "assets", "fonts")
CFG = timeline.CONFIG
PAL = CFG["palette"]
SIZES = {"wide": (1920, 1080), "tall": (1080, 1920)}
LETTERBOX = 2.39


def rgb(h, a=255):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (a,)


def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def tracked_width(f, text, track):
    return sum(f.getlength(c) for c in text) + track * (len(text) - 1)


def draw_tracked(d, xy, text, f, fill, track=0.0, anchor="l"):
    """Text with letter-spacing `track` (px).  anchor l / m / r on x."""
    x, y = xy
    w = tracked_width(f, text, track)
    if anchor == "m":
        x -= w / 2
    elif anchor == "r":
        x -= w
    for c in text:
        d.text((x, y), c, font=f, fill=fill, anchor="ls")
        x += f.getlength(c) + track
    return w


def wrap_phrases(f, text, track, maxw, sep):
    """Break at phrase boundaries first ("Fire. Tools." / "The whole world."),
    falling back to word wrapping only for a phrase too long for one line."""
    if tracked_width(f, text, track) <= maxw:
        return [text]
    if sep == ". ":
        parts = [p + "." for p in text.rstrip(".").split(". ")]
        joiner = " "
    else:
        parts, joiner = text.split(sep), ""
    lines, cur = [], ""
    for p in parts:
        t = (cur + (sep if joiner == "" else joiner) + p) if cur else p
        if tracked_width(f, t, track) <= maxw:
            cur = t
            continue
        if cur:
            lines.append(cur)
        if tracked_width(f, p, track) <= maxw:
            cur = p
        else:
            *head, cur = wrap(f, p, track, maxw)
            lines += head
    lines.append(cur)
    return lines


def wrap(f, text, track, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if tracked_width(f, t, track) > maxw and cur:
            lines.append(cur)
            cur = w
        else:
            cur = t
    lines.append(cur)
    return lines


def with_shadow(img, radius=10, opacity=150):
    """Soft dark halo behind the text so it reads on any shot."""
    a = img.split()[3]
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sh.putalpha(a.filter(ImageFilter.GaussianBlur(radius)).point(lambda v: min(255, v * opacity // 255)))
    return Image.alpha_composite(sh, img)


def card(fmt, text, style):
    W, H = SIZES[fmt]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    bone = rgb(PAL["bone"])
    patina = rgb(PAL["patina_bright"])
    unit = min(W, H) / 1080
    if style == "serif":
        f = font("Fraunces-Italic.ttf", int(64 * unit if fmt == "wide" else 74 * unit))
        lines = wrap_phrases(f, text, 0, W * (0.8 if fmt == "wide" else 0.84), ". ")
        lh = f.size * 1.18
        y0 = (H * 0.735 if fmt == "wide" else H * 0.70) - lh * (len(lines) - 1)
        for i, ln in enumerate(lines):
            d.text((W / 2, y0 + i * lh), ln, font=f, fill=bone, anchor="ms")
        return with_shadow(img, int(14 * unit), 170)
    if style == "mono":
        f = font("IBMPlexMono-Medium.ttf", int(34 * unit if fmt == "wide" else 36 * unit))
        track = f.size * 0.3
        lines = wrap_phrases(f, text.replace(" · ", "  ·  "), track, W * (0.84 if fmt == "tall" else 0.9), "  ·  ")
        lh = f.size * 1.9
        y0 = H * 0.5 - lh * (len(lines) - 1) / 2 + f.size * 0.35
        rule_y = y0 - f.size * 1.6
        d.line([(W / 2 - 28 * unit, rule_y), (W / 2 + 28 * unit, rule_y)], fill=patina, width=max(2, int(2 * unit)))
        for i, ln in enumerate(lines):
            draw_tracked(d, (W / 2, y0 + i * lh), ln, f, bone, track, anchor="m")
        return with_shadow(img, int(10 * unit), 160)
    if style == "tag":
        f = font("IBMPlexMono-Medium.ttf", int(30 * unit if fmt == "wide" else 32 * unit))
        track = f.size * 0.22
        name, _, when = text.partition(" · ")
        x = W * (0.085 if fmt == "wide" else 0.09)
        y = H * (0.80 if fmt == "wide" else 0.78)
        bar_h = f.size * 2.6
        d.rectangle([x - 18 * unit, y - f.size * 1.05, x - 14 * unit, y - f.size * 1.05 + bar_h], fill=patina)
        draw_tracked(d, (x, y), name, f, bone, track)
        f2 = font("IBMPlexMono-Regular.ttf", int(f.size * 0.82))
        draw_tracked(d, (x, y + f.size * 1.45), when, f2, rgb(PAL["pale"]), f2.size * 0.18)
        return with_shadow(img, int(10 * unit), 170)
    raise ValueError(style)


def letterbox():
    W, H = SIZES["wide"]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bar = round((H - W / LETTERBOX) / 2)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, bar - 1], fill=(0, 0, 0, 255))
    d.rectangle([0, H - bar, W, H], fill=(0, 0, 0, 255))
    return img


def subtitle(fmt):
    W, H = SIZES[fmt]
    unit = min(W, H) / 1080
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = font("IBMPlexMono-Medium.ttf", int(28 * unit if fmt == "wide" else 30 * unit))
    y = H * (0.71 if fmt == "wide" else 0.665)
    draw_tracked(d, (W / 2, y), CFG["subtitle"].replace(" · ", "  ·  "), f, rgb(PAL["pale"]),
                 f.size * 0.34, anchor="m")
    return with_shadow(img, int(8 * unit), 150)


def end_layers(fmt):
    """Separate layers so the edit can bring them in one after another."""
    W, H = SIZES[fmt]
    unit = min(W, H) / 1080
    bone, pale, patina = rgb(PAL["bone"]), rgb(PAL["pale"]), rgb(PAL["patina_bright"])
    layers = {}

    def layer():
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        return im, ImageDraw.Draw(im)

    qr = Image.open(os.path.join(HERE, CFG["qr_image"])).convert("RGBA")
    if fmt == "wide":
        x0, qx, qs = W * 0.1, W * 0.665, int(380 * unit)
        top = H * 0.25
        im, d = layer()
        f = font("IBMPlexMono-Medium.ttf", int(22 * unit))
        draw_tracked(d, (x0, top), "ORIGIN & EVOLUTION OF MAN", f, patina, f.size * 0.3)
        layers["end_label"] = im
        im, d = layer()
        f = font("Fraunces-SemiBold.ttf", int(84 * unit))
        for i, ln in enumerate(CFG["end_heading"]):
            d.text((x0 - 4 * unit, top + 110 * unit + i * f.size * 1.08), ln, font=f, fill=bone, anchor="ls")
        layers["end_heading"] = im
        im, d = layer()
        f = font("IBMPlexMono-Regular.ttf", int(20 * unit))
        draw_tracked(d, (x0, top + 300 * unit), CFG["end_features"], f, pale, f.size * 0.22)
        layers["end_features"] = im
        im, d = layer()
        f = font("IBMPlexMono-Medium.ttf", int(36 * unit))
        w = draw_tracked(d, (x0, top + 420 * unit), CFG["website_display"], f, bone, 1.5 * unit)
        d.line([(x0, top + 438 * unit), (x0 + w, top + 438 * unit)], fill=patina, width=int(3 * unit))
        layers["end_url"] = im
        im, d = layer()
        f = font("Fraunces-Italic.ttf", int(40 * unit))
        d.text((x0, top + 540 * unit), CFG["author"], font=f, fill=bone, anchor="ls")
        f2 = font("IBMPlexMono-Regular.ttf", int(22 * unit))
        for i, hnd in enumerate(CFG["handles"]):
            draw_tracked(d, (x0, top + 585 * unit + i * 34 * unit), hnd, f2, pale, f2.size * 0.12)
        layers["end_author"] = im
        qy = top - 10 * unit
    else:
        cx = W / 2
        qs = int(470 * unit)
        im, d = layer()
        f = font("IBMPlexMono-Medium.ttf", int(26 * unit))
        draw_tracked(d, (cx, H * 0.16), "ORIGIN & EVOLUTION OF MAN", f, patina, f.size * 0.3, anchor="m")
        layers["end_label"] = im
        im, d = layer()
        f = font("Fraunces-SemiBold.ttf", int(92 * unit))
        for i, ln in enumerate(CFG["end_heading"]):
            d.text((cx, H * 0.235 + i * f.size * 1.1), ln, font=f, fill=bone, anchor="ms")
        layers["end_heading"] = im
        im, d = layer()
        f = font("IBMPlexMono-Regular.ttf", int(22 * unit))
        lines = wrap(f, CFG["end_features"], f.size * 0.2, W * 0.84)
        for i, ln in enumerate(lines):
            draw_tracked(d, (cx, H * 0.335 + i * 40 * unit), ln, f, pale, f.size * 0.2, anchor="m")
        layers["end_features"] = im
        qx, qy = cx - qs / 2, H * 0.40
        im, d = layer()
        f = font("IBMPlexMono-Medium.ttf", int(38 * unit))
        y = qy + qs + 190 * unit
        w = draw_tracked(d, (cx, y), CFG["website_display"], f, bone, 1.0 * unit, anchor="m")
        d.line([(cx - w / 2, y + 18 * unit), (cx + w / 2, y + 18 * unit)], fill=patina, width=int(3 * unit))
        layers["end_url"] = im
        im, d = layer()
        f = font("Fraunces-Italic.ttf", int(46 * unit))
        d.text((cx, y + 130 * unit), CFG["author"], font=f, fill=bone, anchor="ms")
        f2 = font("IBMPlexMono-Regular.ttf", int(26 * unit))
        for i, hnd in enumerate(CFG["handles"]):
            draw_tracked(d, (cx, y + 180 * unit + i * 40 * unit), hnd, f2, pale, f2.size * 0.12, anchor="m")
        layers["end_author"] = im
    # QR on a bone card with a caption
    im, d = layer()
    pad = int(22 * unit)
    cap_h = int(52 * unit)
    d.rounded_rectangle([qx - pad, qy - pad, qx + qs + pad, qy + qs + pad + cap_h], radius=int(14 * unit),
                        fill=bone)
    im.paste(qr.resize((qs, qs), Image.NEAREST), (int(qx), int(qy)))
    f = font("IBMPlexMono-Medium.ttf", int(20 * unit))
    draw_tracked(d, (qx + qs / 2, qy + qs + pad + cap_h * 0.55), CFG["qr_caption"], f, rgb(PAL["soil"]),
                 f.size * 0.3, anchor="m")
    layers["end_qr"] = im
    return {k: with_shadow(v, int(12 * unit), 120) for k, v in layers.items()}


def main():
    for fmt in SIZES:
        out = os.path.join(HERE, "cards", fmt)
        os.makedirs(out, exist_ok=True)
        for i, (a, b, text, style) in enumerate(timeline.CARDS):
            card(fmt, text, style).save(os.path.join(out, f"card_{i:02d}.png"))
        subtitle(fmt).save(os.path.join(out, "subtitle.png"))
        for k, im in end_layers(fmt).items():
            im.save(os.path.join(out, k + ".png"))
        if fmt == "wide":
            letterbox().save(os.path.join(out, "letterbox.png"))
        print("cards:", out)


if __name__ == "__main__":
    main()
