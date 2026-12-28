# Contributing to Hookframe

## Report a bug

Open an issue with your operating system, Python version, the output of `hookframe doctor`, and the command or recipe that failed. Leave out private footage and voice recordings.

## Share a recipe

Add a folder under `examples/` with a `reel.yaml` and media you have the right to share. Keep the media small.

## Set up for development

```bash
git clone https://github.com/piyush-use-professional/hookframe.git
cd hookframe
python -m pip install -e ".[dev]"
python -m pytest
```

ffmpeg must be on your PATH.

## Pull requests

Keep each pull request to one change, add a test when behavior changes, and update the README or `docs/pipeline.md` if a command or recipe field changes.
