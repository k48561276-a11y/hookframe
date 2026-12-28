"""Assemble a 9:16 reel from a YAML recipe."""

from __future__ import annotations

import subprocess
from pathlib import Path

import soundfile as sf
import yaml
from PIL import Image

from hookframe.audio import micro_fade, mix_voice_and_music
from hookframe.captions import draw_karaoke_caption, group_phrases, transcribe_words
from hookframe.compositor import decode_video_frames, ease_in_out, ken_burns_frames, zoom_crop
from hookframe.ffmpeg_util import duration_seconds, extract_audio, find_ffmpeg


def load_recipe(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "segments" not in data:
        raise ValueError("Recipe must be a mapping with a segments list.")
    data["_root"] = path.parent
    return data


def _resolve(root: Path, value: str | None) -> Path | None:
    if not value:
        return None
    path = Path(value)
    return path if path.is_absolute() else (root / path)


def _segment_audio(segment: dict, root: Path, work: Path, index: int) -> tuple[Path, float]:
    audio = _resolve(root, segment.get("audio"))
    video = _resolve(root, segment.get("video"))
    start = float(segment.get("start", 0.0))
    if audio is None and video is not None:
        audio = work / f"seg_{index}_src.wav"
        extract_audio(video, audio, sample_rate=48000)
    if audio is None:
        raise ValueError(f"Segment {index} needs audio or a video with sound.")

    if "duration" in segment:
        duration = float(segment["duration"])
    elif "end" in segment:
        duration = float(segment["end"]) - start
    else:
        duration = duration_seconds(audio) - start

    sliced = work / f"seg_{index}.wav"
    from hookframe.ffmpeg_util import run

    run(
        [
            find_ffmpeg(),
            "-y",
            "-loglevel",
            "error",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{duration:.3f}",
            "-i",
            str(audio),
            "-ar",
            "48000",
            "-ac",
            "1",
            str(sliced),
        ]
    )
    return sliced, duration


def _segment_frames(segment: dict, root: Path, duration: float, width: int, height: int, fps: int) -> list[Image.Image]:
    kind = segment.get("type", "aroll")
    start = float(segment.get("start", 0.0))
    if kind == "aroll":
        video = _resolve(root, segment.get("video"))
        if video is None:
            raise ValueError("aroll segments need a video path.")
        frames = decode_video_frames(video, start, duration, width, height, fps)
        push = float(segment.get("push_in", 0.0))
        if push:
            out = []
            for i, frame in enumerate(frames):
                p = 0.0 if len(frames) == 1 else i / (len(frames) - 1)
                out.append(zoom_crop(frame, 1.0 + push * ease_in_out(p), 0.5, 0.42, width, height))
            return out
        return frames
    if kind == "broll":
        video = _resolve(root, segment.get("video"))
        if video is None:
            raise ValueError("broll segments need a video path.")
        return decode_video_frames(video, start, duration, width, height, fps)
    if kind == "screens":
        images = segment.get("images") or []
        if not images:
            raise ValueError("screens segments need an images list.")
        paths = [_resolve(root, item) for item in images]
        slice_dur = duration / len(paths)
        frames: list[Image.Image] = []
        for path in paths:
            frames.extend(ken_burns_frames(path, slice_dur, fps, width, height))
        target = max(1, int(round(duration * fps)))
        if len(frames) < target:
            frames.extend([frames[-1]] * (target - len(frames)))
        return frames[:target]
    raise ValueError(f"Unknown segment type: {kind}")


def assemble(recipe_path: Path, output: Path | None = None) -> Path:
    recipe = load_recipe(recipe_path)
    root: Path = recipe["_root"]
    width = int(recipe.get("width", 1080))
    height = int(recipe.get("height", 1920))
    fps = int(recipe.get("fps", 30))
    captions_on = bool(recipe.get("captions", True))
    out = output or _resolve(root, recipe.get("output", "out/reel.mp4"))
    assert out is not None
    out.parent.mkdir(parents=True, exist_ok=True)
    work = out.parent / "_hookframe_work"
    work.mkdir(parents=True, exist_ok=True)

    frames: list[Image.Image] = []
    voice_parts = []
    words: list[dict] = []
    cursor = 0.0

    for index, segment in enumerate(recipe["segments"]):
        audio_path, duration = _segment_audio(segment, root, work, index)
        frames.extend(_segment_frames(segment, root, duration, width, height, fps))
        wav, sr = sf.read(audio_path, dtype="float32")
        voice_parts.append(micro_fade(wav, sr))
        if captions_on:
            for word in transcribe_words(audio_path):
                words.append(
                    {
                        "word": word["word"],
                        "start": cursor + word["start"],
                        "end": cursor + word["end"],
                    }
                )
        cursor += duration

    import numpy as np

    voice = np.concatenate(voice_parts)
    voice_path = work / "voice.wav"
    sf.write(voice_path, voice, 48000)
    music = _resolve(root, recipe.get("music"))
    master = work / "master.wav"
    mix_voice_and_music(voice_path, music, master)

    phrases = group_phrases(words) if captions_on else []
    total_frames = max(1, int(round(cursor * fps)))
    if len(frames) < total_frames:
        frames.extend([frames[-1]] * (total_frames - len(frames)))

    cmd = [
        find_ffmpeg(),
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-s",
        f"{width}x{height}",
        "-pix_fmt",
        "rgb24",
        "-r",
        str(fps),
        "-i",
        "pipe:0",
        "-i",
        str(master),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "17",
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(fps),
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-shortest",
        "-movflags",
        "+faststart",
        str(out),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    for i in range(total_frames):
        frame = frames[min(i, len(frames) - 1)].copy()
        if captions_on:
            draw_karaoke_caption(frame, phrases, i / fps)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed while writing the reel")
    return out
