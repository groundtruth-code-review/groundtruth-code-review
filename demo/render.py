"""Render demo/film.html to docs/assets/how-it-works.mp4 and its poster.

    pip install playwright imageio-ffmpeg    # uses your installed Chrome
    python demo/record_run.py && python demo/render.py
    python demo/render.py --stills DIR       # one image per scene, to check layout
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "docs/assets"
FPS, WORKERS = 30, 4


def shoot(folder: str, times: list[tuple[int, float]]) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1.5)
        page.goto((HERE / "film.html").as_uri() + "?t=0")
        page.evaluate("document.fonts.ready")
        for index, t in times:
            page.evaluate("t => seek(t)", t)
            page.screenshot(path=f"{folder}/{index:05d}.jpg", type="jpeg", quality=95)
        browser.close()


def film_info() -> tuple[float, list]:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page()
        errors: list = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto((HERE / "film.html").as_uri() + "?t=0")
        assert not errors, errors
        info = page.evaluate("[DURATION, CAPTIONS]")
        browser.close()
    return info[0], info[1]


def main() -> None:
    duration, captions = film_info()
    if "--stills" in sys.argv:
        ends = [at for at, _ in captions[1:]] + [duration]
        shoot(sys.argv[-1], [(i, end - 0.6) for i, end in enumerate(ends)])
        return
    frames = [(i, i / FPS) for i in range(int(duration * FPS))]
    with tempfile.TemporaryDirectory() as folder:
        with ProcessPoolExecutor(WORKERS) as pool:
            list(pool.map(shoot, [folder] * WORKERS, [frames[i::WORKERS] for i in range(WORKERS)]))
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run(
            [ffmpeg, "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", f"{folder}/%05d.jpg",
             "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-colorspace", "bt709",
             "-c:v", "libx264", "-preset", "slow", "-crf", "22",
             "-movflags", "+faststart", str(ASSETS / "how-it-works.mp4")],
            check=True,
        )
        poster = Path(folder) / f"{3 * FPS:05d}.jpg"
        (ASSETS / "how-it-works.jpg").write_bytes(poster.read_bytes())
    print(f"{duration:.1f}s, {len(frames)} frames")


if __name__ == "__main__":
    main()
