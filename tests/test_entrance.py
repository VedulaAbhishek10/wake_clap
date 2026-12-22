"""entrance.py: which song plays."""

import datetime as dt
import random

from wake_clap import entrance


def songs(tmp_path, *names):
    for n in names:
        p = tmp_path / n
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
    return [str(tmp_path / n) for n in names]


def at(hour):
    return dt.datetime(2026, 12, 23, hour, 0)


def test_time_slots():
    assert [entrance.time_slot(h) for h in (0, 4, 5, 11, 12, 16, 17, 21, 22, 23)] == [
        "night", "night", "morning", "morning", "afternoon", "afternoon",
        "evening", "evening", "night", "night"]


def test_nothing_configured_means_the_default():
    assert entrance.choose_song(None) is None
    assert entrance.choose_song({}) is None


def test_random_pick_from_songs_and_folders(tmp_path):
    a, b, c = songs(tmp_path, "a.mp3", "dir/b.ogg", "dir/c.flac")
    songs(tmp_path, "dir/notes.txt")
    cfg = {"songs": [a, str(tmp_path / "dir"), str(tmp_path / "missing.mp3")]}
    picked = {entrance.choose_song(cfg, at(9), random.Random(i)) for i in range(40)}
    assert picked == {a, b, c}


def test_time_of_day_wins_then_falls_back(tmp_path):
    a, m, e = songs(tmp_path, "any.mp3", "morning.mp3", "evening.mp3")
    cfg = {"songs": a, "morning": m, "evening": [e]}
    assert entrance.choose_song(cfg, at(8)) == m
    assert entrance.choose_song(cfg, at(19)) == e
    assert entrance.choose_song(cfg, at(14)) == a          # no afternoon: songs
    assert entrance.choose_song({"morning": m}, at(23)) is None


def test_a_new_song_each_time(tmp_path):
    picks = iter(["one.mp3", "two.mp3"])
    e = entrance.Entrance(music=False, greeting=False, chooser=lambda: next(picks))
    e.start()
    assert e.music_file == "two.mp3"           # first pick at creation, then each start
    fixed = entrance.Entrance(music_file="fixed.mp3", music=False, greeting=False,
                              chooser=lambda: "other.mp3")
    fixed.start()
    assert fixed.music_file == "fixed.mp3"      # --music-file wins
