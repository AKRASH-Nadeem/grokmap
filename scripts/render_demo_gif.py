"""Render docs/demo.gif from scripts/demo_animation.html.

Needs Playwright (with Chromium) and Pillow, which are development tools only:

    pip install playwright pillow && playwright install chromium
    python scripts/render_demo_gif.py
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "scripts" / "demo_animation.html"
OUT = ROOT / "docs" / "demo.gif"
FPS = 12
SIZE = (1200, 675)  # rendered at 1600x900, then scaled down
COLORS = 128


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1600, "height": 900})
        page.goto(PAGE.as_uri())
        page.wait_for_timeout(300)
        end, fades = page.evaluate("[END, [[OUTRO_AT, OUTRO_AT + FADE], [LOOP_AT, END]]]")
        times = [i / FPS for i in range(round(end * FPS))]
        # fades change every pixel, so they get every third frame only: it keeps the file small
        keep = [i for i, t in enumerate(times) if i % 3 == 0 or not any(a <= t < b for a, b in fades)]
        shots = {}
        for i in keep:
            page.evaluate(f"frame({times[i]})")
            shots[i] = Image.open(io.BytesIO(page.screenshot())).convert("RGB").resize(SIZE, Image.LANCZOS)
        browser.close()

    # one palette for the whole GIF, taken from frames across the story
    picks = [keep[len(keep) * k // 4] for k in range(4)]
    sample = Image.new("RGB", (SIZE[0], SIZE[1] * len(picks)))
    for k, i in enumerate(picks):
        sample.paste(shots[i], (0, SIZE[1] * k))
    palette = sample.quantize(colors=COLORS, method=Image.Quantize.MEDIANCUT)

    frames: list[Image.Image] = []
    durations: list[float] = []
    for n, i in enumerate(keep):
        span = ((keep[n + 1] if n + 1 < len(keep) else len(times)) - i) * 1000 / FPS
        im = shots[i].quantize(palette=palette, dither=Image.Dither.NONE)
        if frames and ImageChops.difference(frames[-1].convert("RGB"), im.convert("RGB")).getbbox() is None:
            durations[-1] += span
        else:
            frames.append(im)
            durations.append(span)
    frames[0].save(
        OUT,
        save_all=True,
        append_images=frames[1:],
        duration=[round(d) for d in durations],
        loop=0,
        optimize=True,
        disposal=1,
    )
    print(f"{OUT.relative_to(ROOT)}: {len(frames)} frames, {sum(durations) / 1000:.1f}s, {OUT.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
