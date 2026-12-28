from hookframe.captions import group_phrases
from hookframe.compositor import ease_in_out


def test_group_phrases_keeps_short_chunks():
    words = [
        {"word": "Stop", "start": 0.0, "end": 0.2},
        {"word": "guessing", "start": 0.2, "end": 0.5},
        {"word": "your", "start": 0.5, "end": 0.7},
        {"word": "rate.", "start": 0.7, "end": 1.0},
    ]
    phrases = group_phrases(words)
    assert len(phrases) == 2
    assert [w["word"] for w in phrases[0]["words"]] == ["Stop", "guessing", "your"]
    assert phrases[1]["words"][0]["word"] == "rate."


def test_ease_in_out_endpoints():
    assert ease_in_out(0) == 0
    assert ease_in_out(1) == 1
    assert 0 < ease_in_out(0.5) < 1
