"""Optional ACE-Step 1.5 music bed generation."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def generate_bed(
    out_wav: Path,
    duration: float,
    caption: str,
    bpm: int = 106,
    keyscale: str = "D minor",
    seed: int = 4242,
    ace_root: Path | None = None,
) -> Path:
    configured = ace_root or os.environ.get("HOOKFRAME_ACESTEP_ROOT", "")
    root = Path(configured).expanduser()
    if not configured or not root.exists():
        raise FileNotFoundError(
            "ACE-Step root was not found. Set HOOKFRAME_ACESTEP_ROOT to your ACE-Step 1.5 install."
        )
    sys.path.insert(0, str(root))
    from acestep.handler import AceStepHandler
    from acestep.inference import GenerationConfig, GenerationParams, generate_music

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    handler = AceStepHandler()
    status = handler.initialize_service(
        project_root=str(root),
        config_path="acestep-v15-turbo",
        device="cuda",
    )
    if isinstance(status, tuple) and not status[1]:
        raise RuntimeError(status[0])

    params = GenerationParams(
        caption=caption,
        lyrics="[Instrumental]",
        instrumental=True,
        bpm=bpm,
        keyscale=keyscale,
        timesignature="4",
        duration=float(duration),
        thinking=False,
        shift=3.0,
    )
    config = GenerationConfig(batch_size=1, audio_format="wav", seeds=[seed])
    result = generate_music(handler, None, params, config, save_dir=str(out_wav.parent))
    if not result.success:
        raise RuntimeError(result.error or "ACE-Step generation failed")
    Path(result.audios[0]["path"]).replace(out_wav)
    return out_wav
