"""Constant-30fps frame helpers for talking-head and UI B-roll."""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path

from PIL import Image

from hookframe.ffmpeg_util import find_ffmpeg


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2


def decode_video_frames(
    mp4: Path,
    start: float,
    duration: float,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
) -> Iterator[Image.Image]:
    n_frames = max(1, int(round(duration * fps)))
    cmd = [
        find_ffmpeg(),
        "-loglevel",
        "error",
        "-ss",
        f"{start:.3f}",
        "-t",
        f"{duration:.3f}",
        "-i",
        str(mp4),
        "-vf",
        f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},fps={fps},format=rgb24",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "pipe:1",
    ]
    frame_size = width * height * 3
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    assert proc.stdout is not None
    last: Image.Image | None = None
    try:
        for _ in range(n_frames):
            chunk = proc.stdout.read(frame_size)
            if len(chunk) == frame_size:
                last = Image.frombytes("RGB", (width, height), chunk)
            elif last is None:
                raise RuntimeError(f"Could not read video frames from {mp4}")
            yield last
    finally:
        proc.stdout.close()
        proc.kill()
        proc.wait()


def zoom_crop(
    image: Image.Image,
    scale: float,
    cx_frac: float = 0.5,
    cy_frac: float = 0.5,
    width: int = 1080,
    height: int = 1920,
) -> Image.Image:
    if abs(scale - 1.0) < 1e-4:
        return image.copy()
    iw, ih = image.size
    cw, ch = iw / scale, ih / scale
    cx, cy = iw * cx_frac, ih * cy_frac
    x0 = max(0.0, min(iw - cw, cx - cw / 2))
    y0 = max(0.0, min(ih - ch, cy - ch / 2))
    return image.crop((x0, y0, x0 + cw, y0 + ch)).resize((width, height), Image.Resampling.BILINEAR)


def crop_tall_ui(
    ui: Image.Image,
    y_top: float,
    view_h: float,
    zoom: float = 1.0,
    x_center: float = 0.5,
    width: int = 1080,
    height: int = 1920,
) -> Image.Image:
    uw, uh = ui.size
    crop_w = uw / zoom
    crop_h = view_h / zoom
    cx = uw * x_center
    x0 = max(0.0, min(uw - crop_w, cx - crop_w / 2))
    y0 = max(0.0, min(uh - crop_h, y_top))
    return ui.crop((x0, y0, x0 + crop_w, y0 + crop_h)).resize((width, height), Image.Resampling.BILINEAR)


def ken_burns_frames(
    image_path: Path,
    duration: float,
    fps: int = 30,
    width: int = 1080,
    height: int = 1920,
    zoom_from: float = 1.02,
    zoom_to: float = 1.12,
) -> Iterator[Image.Image]:
    ui = Image.open(image_path).convert("RGB")
    n_frames = max(1, int(round(duration * fps)))
    view_h = ui.size[0] * height / width
    max_y = max(0.0, ui.size[1] - view_h)
    for i in range(n_frames):
        p = 0.0 if n_frames == 1 else i / (n_frames - 1)
        eased = ease_in_out(p)
        zoom = zoom_from + (zoom_to - zoom_from) * eased
        y_top = max_y * eased
        yield crop_tall_ui(ui, y_top=y_top, view_h=view_h, zoom=zoom, width=width, height=height)
