"""Chatterbox voice conversion and cloned narration."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from hookframe.audio import concat_with_gaps, polish_voice, trim_silence
from hookframe.ffmpeg_util import extract_audio


def _device() -> str:
    import torch

    return "cuda" if torch.cuda.is_available() else "cpu"


def revoice_clip(clip: Path, voice_ref: Path, out_wav: Path, work_dir: Path) -> Path:
    """Convert a talking-head clip to the target voice while keeping lip-sync timing."""
    import torch
    from chatterbox.vc import ChatterboxVC

    work_dir.mkdir(parents=True, exist_ok=True)
    src_wav = work_dir / "source_audio.wav"
    raw_wav = work_dir / "vc_raw.wav"
    extract_audio(clip, src_wav, sample_rate=24000)

    device = _device()
    model = ChatterboxVC.from_pretrained(device=device)
    wav = model.generate(audio=str(src_wav), target_voice_path=str(voice_ref))
    sf.write(raw_wav, wav.squeeze().cpu().numpy(), model.sr)
    polish_voice(raw_wav, out_wav)
    del model
    if device == "cuda":
        torch.cuda.empty_cache()
    return out_wav


def speak_lines(
    lines: list[str],
    voice_ref: Path,
    out_wav: Path,
    work_dir: Path,
    gap_s: float = 0.08,
    tempo: float = 1.04,
    exaggeration: float = 0.52,
) -> Path:
    """Generate tight body narration in the cloned voice."""
    import torch
    from chatterbox.tts import ChatterboxTTS

    work_dir.mkdir(parents=True, exist_ok=True)
    device = _device()
    model = ChatterboxTTS.from_pretrained(device=device)
    parts: list[np.ndarray] = []
    for index, line in enumerate(lines):
        torch.manual_seed(100 + index)
        wav = model.generate(
            line,
            audio_prompt_path=str(voice_ref),
            exaggeration=exaggeration,
            cfg_weight=0.5,
            temperature=0.72,
        )
        arr = wav.squeeze().cpu().numpy().astype(np.float32)
        parts.append(trim_silence(arr, model.sr))

    raw = work_dir / "body_raw.wav"
    sf.write(raw, concat_with_gaps(parts, model.sr, gap_s), model.sr)
    polish_voice(raw, out_wav, tempo=tempo)
    del model
    if device == "cuda":
        torch.cuda.empty_cache()
    return out_wav
