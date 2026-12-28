import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from PIL import Image

from hookframe.assemble import assemble
from hookframe.captions import load_words
from hookframe.ffmpeg_util import probe
from hookframe.music import generate_bed

ROOT = Path(__file__).resolve().parents[1]


def test_load_words_slices_and_rebases(tmp_path):
    path = tmp_path / "words.json"
    path.write_text(
        json.dumps(
            [
                {"word": "skip", "start": 0.1, "end": 0.3},
                {"word": "keep", "start": 1.2, "end": 1.5},
                {"word": "cut", "start": 1.8, "end": 2.4},
            ]
        ),
        encoding="utf-8",
    )
    words = load_words(path, 1.0, 1.0)
    assert [w["word"] for w in words] == ["keep", "cut"]
    assert words[0]["start"] == pytest.approx(0.2)
    assert words[1]["end"] == pytest.approx(1.0)


def test_music_requires_acestep_root(tmp_path, monkeypatch):
    monkeypatch.delenv("HOOKFRAME_ACESTEP_ROOT", raising=False)
    with pytest.raises(FileNotFoundError):
        generate_bed(tmp_path / "bed.wav", duration=5, caption="calm")


def test_sample_recipe_files_exist():
    recipe_path = ROOT / "examples" / "mike-brand-deal-rate" / "reel.yaml"
    recipe = yaml.safe_load(recipe_path.read_text(encoding="utf-8"))
    for segment in recipe["segments"]:
        for key in ("video", "audio", "words"):
            assert (recipe_path.parent / segment[key]).exists()


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")
def test_assemble_renders_each_segment_type(tmp_path):
    clip = tmp_path / "clip.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc=size=180x320:rate=10:duration=1",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
            "-shortest", "-pix_fmt", "yuv420p", str(clip),
        ],
        check=True,
    )
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(clip), str(tmp_path / "voice.wav")], check=True)
    Image.new("RGB", (180, 400), (30, 60, 90)).save(tmp_path / "ui.png")
    (tmp_path / "words.json").write_text(json.dumps([{"word": "Hi", "start": 0.1, "end": 0.5}]), encoding="utf-8")
    recipe = {
        "output": "out/reel.mp4",
        "width": 180,
        "height": 320,
        "fps": 10,
        "segments": [
            {"type": "aroll", "video": "clip.mp4", "words": "words.json", "push_in": 0.05},
            {"type": "broll", "video": "clip.mp4", "audio": "voice.wav", "words": "words.json"},
            {"type": "screens", "images": ["ui.png"], "audio": "voice.wav", "words": "words.json"},
        ],
    }
    path = tmp_path / "reel.yaml"
    path.write_text(yaml.safe_dump(recipe), encoding="utf-8")

    info = probe(assemble(path))
    kinds = {stream["codec_type"] for stream in info["streams"]}
    assert kinds == {"video", "audio"}
    assert float(info["format"]["duration"]) == pytest.approx(3.0, abs=0.3)
