"""Report how far the intro's render has got, and what is left.

    blender -b -P film/status.py                       # Blender's own Python
    python film/status.py                              # or any Python 3
    python film/status.py --quality preview

For each format and shot it counts the finished frames, lists the missing
ones, flags any frame file that is incomplete (for example, cut off by a
restart while it was being saved; build.py re-renders those), and estimates
the time left from how long the finished frames took.

Uses only the standard library, so it runs without Blender too.
"""
import argparse
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import timeline  # noqa: E402

PNG_END = b"\x00\x00\x00\x00IEND\xaeB`\x82"     # every complete PNG ends with this chunk


def is_complete_png(path):
    """True if `path` is a whole PNG file, not one cut off mid-write."""
    try:
        size = os.path.getsize(path)
        if size < 67:
            return False
        with open(path, "rb") as fh:
            head = fh.read(8)
            fh.seek(-12, os.SEEK_END)
            tail = fh.read(12)
        return head == b"\x89PNG\r\n\x1a\n" and tail == PNG_END
    except OSError:
        return False


def shot_length(sid):
    n = timeline.shot_frames(sid)
    return n if sid == timeline.SHOTS[-1][0] else n + timeline.HANDLE


def ranges(nums):
    """[1,2,3,7,9,10] -> '1-3, 7, 9-10'"""
    out, start, prev = [], None, None
    for n in nums:
        if start is None:
            start = prev = n
        elif n == prev + 1:
            prev = n
        else:
            out.append(f"{start}-{prev}" if prev > start else f"{start}")
            start = prev = n
    if start is not None:
        out.append(f"{start}-{prev}" if prev > start else f"{start}")
    return ", ".join(out)


def frame_seconds(done):
    """Typical render time per frame, from the gaps between the save times of
    consecutive frames (gaps over 30 minutes are pauses, not render time)."""
    gaps = []
    for (fa, ta), (fb, tb) in zip(done, done[1:]):
        if fb == fa + 1 and 0 < tb - ta < 1800:
            gaps.append(tb - ta)
    return statistics.median(gaps) if len(gaps) >= 3 else None


def hms(s):
    s = int(round(s))
    return f"{s // 3600}h {s % 3600 // 60:02d}m" if s >= 3600 else f"{s // 60}m {s % 60:02d}s"


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--quality", default="final", choices=["preview", "final"])
    a, _ = p.parse_known_args(argv)      # ignores Blender's own -b -P ... arguments

    shots = [s for s, _, _ in timeline.SHOTS]
    rows, rate, total_left, total_frames, total_done = [], {}, 0, 0, 0
    for fmt in ("wide", "tall"):
        for sid in shots:
            n = shot_length(sid)
            d = os.path.join(HERE, "render", a.quality, fmt, sid)
            done, missing, broken = [], [], []
            for f in range(1, n + 1):
                path = os.path.join(d, f"{sid}_{f:04d}.png")
                if not os.path.exists(path):
                    missing.append(f)
                elif is_complete_png(path):
                    done.append((f, os.path.getmtime(path)))
                else:
                    broken.append(f)
            rate[(fmt, sid)] = frame_seconds(done)
            rows.append((fmt, sid, n, done, missing, broken))
            total_frames += n
            total_done += len(done)

    print(f"\nRender status: film/render/{a.quality}/\n")
    print(f"{'format':6}  {'shot':10} {'done':>9}  {'s/frame':>7}  left to render")
    eta, unknown = 0.0, False
    for fmt, sid, n, done, missing, broken in rows:
        left = sorted(missing + broken)
        r = rate[(fmt, sid)] or rate[("tall" if fmt == "wide" else "wide", sid)]
        if left:
            if r:
                eta += r * len(left)
            else:
                unknown = True
        note = "complete" if not left else ranges(left)
        if broken:
            note += f"   (incomplete files, will be re-rendered: {ranges(broken)})"
        rs = f"{r:7.1f}" if r else "      -"
        print(f"{fmt:6}  {sid:10} {len(done):4}/{n:<4}  {rs}  {note}")
        total_left += len(left)

    print(f"\n{total_done} of {total_frames} frames done, {total_left} left.")
    if total_left == 0:
        print("All frames are rendered. Next, cut each version:")
        print(f"  blender -b -P film/edit.py -- --fmt wide --quality {a.quality}")
        print(f"  blender -b -P film/edit.py -- --fmt tall --quality {a.quality}")
        return
    known = [v for v in rate.values() if v]
    if unknown and known:
        # shots not started yet: assume the median speed of the ones measured
        med = statistics.median(known)
        for fmt, sid, n, done, missing, broken in rows:
            other = "tall" if fmt == "wide" else "wide"
            if (missing or broken) and not rate[(fmt, sid)] and not rate[(other, sid)]:
                eta += med * (len(missing) + len(broken))
        print(f"Estimated time left: about {hms(eta)} (shots not started yet are guessed "
              f"at {med:.0f} s per frame; the fire shot is usually slower).")
    elif known:
        print(f"Estimated time left: about {hms(eta)}.")
    print("To continue, run the same command again; finished frames are skipped:")
    print(f"  blender -b -P film/build.py -- --shot all --fmt both --quality {a.quality}")


if __name__ == "__main__":
    main()
