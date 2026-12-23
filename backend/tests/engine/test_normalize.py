"""Normalization of answers: Ukrainian specifics."""

import pytest

from games.engine.normalize import (
    has_visible_character,
    hidden_characters,
    normalize_answer,
    team_name_key,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # case, spaces, punctuation
        ("Франко", "франко"),
        ("  ФРАНКО  ", "франко"),
        ("Іван   Франко", "іван франко"),
        ("Іван\tФранко\n", "іван франко"),
        ("Франко!!!", "франко"),
        ("«Франко»", "франко"),
        ("І.Франко", "і франко"),  # a dot between words becomes a space
        ("І. Франко", "і франко"),
        ("Івано-Франківськ", "івано франківськ"),
        ("Франко, Іван Якович.", "франко іван якович"),
        # apostrophes of every kind disappear
        ("м'ята", "мята"),
        ("м’ята", "мята"),
        ("мʼята", "мята"),
        ("м`ята", "мята"),
        ("м‘ята", "мята"),
        ("мята", "мята"),
        ("Об'єднання", "обєднання"),
        # Latin look-alikes inside Cyrillic words
        ("Фрaнкo", "франко"),  # Latin a and o
        ("Iван", "іван"),  # Latin capital I
        ("Kиїв", "kиїв"),  # K is not in the list of look-alikes: left as is
        # words without Cyrillic stay Latin
        ("iPhone", "iphone"),
        ("Coca-Cola", "coca cola"),
        ("Lviv Croissants", "lviv croissants"),
        # digits are kept
        ("1991", "1991"),
        ("1991 рік", "1991 рік"),
        ("20 000", "20 000"),
        # Unicode forms
        ("ＦＲＡＮＫＯ", "franko"),  # full-width letters -> ordinary ones
        ("и\u0306", "й"),  # decomposed й (и + breve) -> one letter
        # empty after cleaning
        ("", ""),
        ("   ", ""),
        ("???", ""),
        ("...!!!", ""),
    ],
)
def test_normalize(raw: str, expected: str) -> None:
    assert normalize_answer(raw) == expected


def test_mixed_script_word_only_converts_listed_lookalikes() -> None:
    # Cyrillic Ф, р, н, к mixed with Latin a and o: a/o become Cyrillic,
    # but letters without a twin in the list (here Latin "h") stay Latin.
    assert normalize_answer("Фрaнкo") == "франко"
    assert normalize_answer("Шeвчeнкo") == "шевченко"
    assert normalize_answer("Чhернігів") == "чhернігів"  # odd, but stable: no guessing


def test_lookalike_and_real_cyrillic_spellings_meet() -> None:
    real = "Франко"
    fake = "Фр\u0061нк\u006f"  # Latin a (U+0061) and o (U+006F)

    assert real != fake
    assert normalize_answer(real) == normalize_answer(fake)


def test_very_long_answer_is_normalized_fully() -> None:
    text = "Слово " * 40  # 240 characters

    result = normalize_answer(text)

    assert result == " ".join(["слово"] * 40)


def test_normalization_is_idempotent() -> None:
    for raw in ["  І.Франко!! ", "м’ята", "Фрaнкo", "iPhone 15 Pro"]:
        once = normalize_answer(raw)
        assert normalize_answer(once) == once


# ---------- team names ----------


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Team", "Теаm"),
        ("Котики", "Kотики"),
        ("СОВИ", "сови"),
        ("ﬁnal", "final"),  # the "fi" ligature
        ("  a  b ", "a b"),
    ],
)
def test_team_name_key_ignores_case_forms_and_look_alikes(a: str, b: str) -> None:
    assert team_name_key(a) == team_name_key(b)


@pytest.mark.parametrize(("a", "b"), [("🐱🐱", "🎉🎉"), ("Котики!", "Котики"), ("Кіт", "Кит")])
def test_team_name_key_keeps_what_you_can_see(a: str, b: str) -> None:
    assert team_name_key(a) != team_name_key(b)


def test_hidden_characters_allow_only_the_emoji_joiner() -> None:
    assert hidden_characters("👨\u200d👩\u200d👧") == []
    assert hidden_characters("a\u200bb\u202ec\u2066") == ["\u200b", "\u202e", "\u2066"]


@pytest.mark.parametrize(
    ("text", "visible"),
    [("🐱", True), ("!", True), ("\u200d", False), ("\u0301", False), ("   ", False)],
)
def test_has_visible_character(text: str, visible: bool) -> None:
    assert has_visible_character(text) is visible
