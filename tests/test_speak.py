"""speak.py: turning Claude's markdown into something worth hearing."""

import speak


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
