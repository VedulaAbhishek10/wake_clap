"""speak.py: turning Claude's markdown into something worth hearing."""

from wake_clap import speak


def said(md):
    return speak.for_speech(md)


def test_plain_text_unchanged():
    assert said("All tests pass.") == "All tests pass."


def test_line_ends_get_a_pause():
    assert said("Done\nNext step") == "Done. Next step."


def test_headings_bullets_and_numbers():
    md = "## Summary\n- fixed the bug\n- added a test\n1. Red\n2) Blue"
    assert said(md) == "Summary. fixed the bug. added a test. 1: Red. 2: Blue."


def test_code_blocks_are_not_read():
    out = said("Run this:\n```bash\nrm -rf /tmp/x\n```\nThen restart.")
    assert "rm" not in out
    assert "The code is on screen." in out
    assert out.endswith("Then restart.")


def test_unclosed_code_block():
    assert "print" not in said("Here:\n```python\nprint('hi')")


def test_tables_are_mentioned_once():
    out = said("Results:\n| a | b |\n|---|---|\n| 1 | 2 |\nThat's all.")
    assert out.count("table on screen") == 1
    assert "|" not in out


def test_links_images_urls_and_inline_code():
    assert said("See [the docs](https://x.y/z).") == "See the docs."
    assert said("![diagram](a.png)") == "diagram."
    assert said("Go to https://example.com/page now") == "Go to a link now."
    assert said("Call `run()` first.") == "Call run() first."


def test_bold_italic_and_rules():
    assert said("This is **very** _important_\n---\nok") == "This is very important. ok."


def test_paths_read_as_file_names():
    assert said("I changed src/app/main.py today.") == "I changed main.py today."
    assert said("Edit ~/.config/wake-clap/config.toml") == "Edit config.toml."
    assert said("Open /etc/hosts now") == "Open hosts now."
    assert said("Run ./tests/run.sh") == "Run run.sh."


def test_short_slashes_are_not_paths():
    assert said("Use TCP/IP and/or UDP") == "Use TCP/IP and/or UDP."
    assert said("Due 12/22/2026") == "Due 12/22/2026."


def test_link_at_line_end_still_pauses():
    assert said("See [the docs](https://x.y)\nThen go") == "See the docs. Then go."


def test_snake_case_words_survive():
    assert "load_wav" in said("The load_wav function")


def test_quotes():
    assert said("> quoted text") == "quoted text."


def test_empty():
    assert said("") == ""
    assert said("```\ncode only\n```") == "(The code is on screen.)"


def test_long_answers_cut_at_a_sentence(monkeypatch):
    monkeypatch.setattr(speak, "MAX_CHARS", 100)
    out = said("This sentence is about forty characters. " * 10)
    assert out.endswith("characters. The rest is on screen.")
    assert len(out) < 140


def test_long_answer_without_sentences_is_cut_hard(monkeypatch):
    monkeypatch.setattr(speak, "MAX_CHARS", 50)
    out = said("word " * 100)
    assert out.endswith(" The rest is on screen.")
    assert len(out) <= 50 + len(" The rest is on screen.")


# ─── The 🔊 line (voice_hooks.py asks Claude to end with one) ────────────────

def spoken(md):
    return speak.for_speech(speak.spoken_part(md) or md)


def test_only_the_spoken_line_is_read():
    md = ("I changed three files:\n\n- `a.py`\n- `b.py`\n\n```diff\n+x\n```\n\n"
          "🔊 I fixed the crash and all twelve tests pass.")
    assert spoken(md) == "I fixed the crash and all twelve tests pass."


def test_spoken_line_with_formatting():
    assert spoken("Text\n\n> 🔊 **Two options.** One or two?") == "Two options. One or two?"
    assert spoken("**🔊 Summary:** all good") == "Summary: all good."
    assert spoken("🔊: done") == "done."
    assert spoken("🔊\ufe0f done") == "done."


def test_spoken_line_keeps_snake_case():
    assert spoken("🔊 I renamed load_wav.") == "I renamed load_wav."


def test_last_spoken_line_wins_and_takes_its_paragraph():
    md = "🔊 first\n\nmiddle\n\n🔊 Option 1 keeps it,\noption 2 removes it. Which?\n\nPS"
    assert spoken(md) == "Option 1 keeps it, option 2 removes it. Which?"


def test_no_spoken_line_falls_back_to_the_whole_answer():
    assert speak.spoken_part("Just text.") is None
    assert speak.spoken_part("🔊   ") is None
    assert spoken("## Done\nAll good") == "Done. All good."


def test_speaker_emoji_mid_line_is_not_a_marker():
    assert speak.spoken_part("Turn the 🔊 volume up") is None


# ─── Choosing the voice ──────────────────────────────────────────────────────

def test_voice_path():
    assert speak.voice_path("en_US-ryan-high") == \
        speak.os.path.join(speak.VOICES, "en_US-ryan-high.onnx")
    home = speak.os.path.expanduser("~/v/x.onnx")
    assert speak.voice_path("~/v/x.onnx") == speak.os.path.abspath(home)


def test_chosen_voice(monkeypatch, tmp_path):
    cfg = tmp_path / "c.toml"
    monkeypatch.setenv("WAKE_CLAP_CONFIG", str(cfg))
    monkeypatch.delenv("WAKE_CLAP_VOICE", raising=False)
    assert speak.chosen_voice().endswith("en_GB-alan-medium.onnx")      # the default
    cfg.write_text('voice = "en_US-ryan-high"\n')
    assert speak.chosen_voice().endswith("en_US-ryan-high.onnx")
    monkeypatch.setenv("WAKE_CLAP_VOICE", "/opt/v.onnx")
    assert speak.chosen_voice() == speak.os.path.abspath("/opt/v.onnx")
