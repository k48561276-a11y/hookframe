"""Voice cleanup, loudness, and music ducking."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from hookframe.ffmpeg_util import find_ffmpeg, run

VOICE_CHAIN = (
    "highpass=f=80,acompressor=threshold=-18dB:ratio=3:attack=5:release=60,"
    "loudnorm=I=-16:TP=-1.5:LRA=9"
)


def trim_silence(
    wav: np.ndarray,
    sr: int,
    thresh: float = 0.012,
    pad_pre: float = 0.02,
    pad_post: float = 0.04,
) -> np.ndarray:
    idx = np.where(np.abs(wav) > thresh)[0]
    if len(idx) == 0:
        return wav
    start = max(0, idx[0] - int(sr * pad_pre))
    end = min(len(wav), idx[-1] + int(sr * pad_post))
    return wav[start:end]


def polish_voice(src: Path, dst: Path, tempo: float = 1.0) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    filters = VOICE_CHAIN
    if abs(tempo - 1.0) > 1e-3:
        filters = f"atempo={tempo:.3f}," + filters
    run(
        [
            find_ffmpeg(),
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(src),
            "-af",
            filters,
            "-ar",
            "48000",
            "-ac",
            "1",
            str(dst),
        ]
    )
    return dst


def concat_with_gaps(parts: list[np.ndarray], sr: int, gap_s: float) -> np.ndarray:
    if not parts:
        return np.zeros(0, dtype=np.float32)
    gap = np.zeros(int(sr * gap_s), dtype=np.float32)
    out: list[np.ndarray] = []
    for i, part in enumerate(parts):
        out.append(part.astype(np.float32))
        if i < len(parts) - 1 and gap_s > 0:
            out.append(gap)
    return np.concatenate(out)


def micro_fade(arr: np.ndarray, sr: int, fade_s: float = 0.015) -> np.ndarray:
    n = min(int(sr * fade_s), max(1, len(arr) // 4))
    faded = arr.astype(np.float32).copy()
    faded[:n] *= np.linspace(0, 1, n, dtype=np.float32)
    faded[-n:] *= np.linspace(1, 0, n, dtype=np.float32)
    return faded


def mix_voice_and_music(
    voice_wav: Path,
    music_wav: Path | None,
    dst: Path,
    music_lufs: float = -23.0,
) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if music_wav is None:
        run(
            [
                find_ffmpeg(),
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(voice_wav),
                "-af",
                "aresample=48000,aformat=channel_layouts=stereo",
                "-ar",
                "48000",
                "-ac",
                "2",
                str(dst),
            ]
        )
        return dst

    voice, sr = sf.read(voice_wav, dtype="float32")
    total = len(voice) / float(sr)
    fade_out_start = max(0.1, total - 1.8)
    graph = (
        "[0:a]aresample=48000,aformat=channel_layouts=stereo,asplit=2[vsc][vmix];"
        f"[1:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{total:.3f},"
        f"loudnorm=I={music_lufs}:TP=-2:LRA=8,afade=t=in:d=0.9,"
        f"afade=t=out:st={fade_out_start:.3f}:d=1.8[m];"
        "[m][vsc]sidechaincompress=threshold=0.03:ratio=2.6:attack=25:release=450[mduck];"
        "[vmix][mduck]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.90[out]"
    )
    run(
        [
            find_ffmpeg(),
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(voice_wav),
            "-i",
            str(music_wav),
            "-filter_complex",
            graph,
            "-map",
            "[out]",
            "-ar",
            "48000",
            str(dst),
        ]
    )
    return dst
