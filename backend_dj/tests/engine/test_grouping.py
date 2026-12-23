"""Answer grouping: Ukrainian cases, determinism, edge cases.

Similarity = max(ratio, token_set_ratio, ratio of stems) on normalized text.
The third measure was added after measuring that the spec example "Франко"/"Франка"
scored 83.3 < 85. Remaining limits are documented in "known limits".
"""

import itertools
import random

import pytest

from games.engine.grouping import AnswerInput, group_answers, similarity, stem_word
from games.engine.normalize import normalize_answer


def inputs(*texts: str) -> list[AnswerInput]:
    """Team ids 1, 2, 3... in the given order."""
    return [
        AnswerInput(team_id=i, raw_text=text, normalized_text=normalize_answer(text))
        for i, text in enumerate(texts, start=1)
    ]


def shape(groups) -> list[list[str]]:
    """Groups as lists of variant texts, for readable assertions."""
    return [[v.text for v in g.variants] for g in groups]


def group(texts, threshold=85, correct=("Іван Франко",)):
    return group_answers(inputs(*texts), threshold=threshold, correct_forms=list(correct))


# ---------- the spec example ----------


def test_spec_example_initials_join_the_surname_group() -> None:
    answers = ["Франко"] * 7 + ["І. Франко"] * 2

    groups = group(answers)

    assert len(groups) == 1
    (only,) = groups
    assert [(v.text, v.count) for v in only.variants] == [("Франко", 7), ("І. Франко", 2)]
    assert only.representative == "Франко"
    assert only.likely_correct is True


# ---------- Ukrainian cases ----------


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Шевченко", "Шевченка"),  # genitive, long word
        ("Шевченко", "Шевченку"),  # dative
        ("Сковорода", "Сковороди"),
        ("Франко", "Франкові"),
        ("Нептун", "Нептуна"),
    ],
)
def test_declension_of_longer_words_groups_at_default_threshold(a: str, b: str) -> None:
    assert shape(group([a, a, b])) == [[a, b]]


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Франко", "І. Франко"),
        ("Франко", "Іван Франко"),
        ("Франко", "Франко Іван Якович"),
        ("Леся Українка", "Українка"),
    ],
)
def test_initials_and_extra_words_group_via_token_set(a: str, b: str) -> None:
    assert len(group([a, b])) == 1


@pytest.mark.parametrize("spelling", ["м'ята", "м’ята", "мʼята", "м`ята", "мята", "М'ЯТА!"])
def test_apostrophe_variants_are_one_exact_bucket(spelling: str) -> None:
    (only,) = group(["м'ята", spelling], correct=("м'ята",))

    # Same normalized text: one variant, not two similar ones.
    assert len(only.variants) == 1
    assert only.likely_correct is True


def test_latin_lookalikes_land_in_the_cyrillic_bucket() -> None:
    (only,) = group(["Франко", "Фрaнкo", "ФРAНКO"])  # 2nd and 3rd contain Latin a/o

    assert len(only.variants) == 1
    assert only.variants[0].count == 3
    assert only.variants[0].text == "Франко"  # ties broken by who answered first


def test_unrelated_answers_stay_apart() -> None:
    groups = group(["Франко", "Шевченко", "Котляревський", "Київ", "1991"])

    assert len(groups) == 5


def test_likely_correct_uses_accepted_variants_too() -> None:
    groups = group(["Kyiv", "Львів"], correct=("Київ", "Kyiv"))

    by_text = {g.representative: g.likely_correct for g in groups}
    assert by_text == {"Kyiv": True, "Львів": False}


# ---------- case endings (third measure: ratio of stems) ----------


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Франко", "Франка"),  # the spec example: 83.3 without stems
        ("Дніпро", "Дніпра"),
        ("Котляревський", "Котляревського"),
        ("Сковорода", "Сковороди"),
        ("Леся Українка", "Лесі Українки"),
        ("Гетьман", "Гетьмана"),
    ],
)
def test_case_endings_group_at_default_threshold(a: str, b: str) -> None:
    assert len(group([a, b])) == 1


def test_spec_example_in_full() -> None:
    # «Франко» ×7, «І. Франко» ×2, «Франка» ×1 -> one group, three spellings.
    (only,) = group(["Франко"] * 7 + ["І. Франко"] * 2 + ["Франка"])

    assert [(v.text, v.count) for v in only.variants] == [
        ("Франко", 7),
        ("І. Франко", 2),
        ("Франка", 1),
    ]


@pytest.mark.parametrize(
    ("word", "stem"),
    [
        ("франка", "франк"),
        ("франкові", "франк"),
        ("котляревського", "котляревськ"),
        ("рим", "рим"),  # shorter than 5 letters: untouched
        ("київ", "київ"),
        ("ого", "ого"),
        ("1991", "1991"),
    ],
)
def test_stem_word(word: str, stem: str) -> None:
    assert stem_word(word) == stem


@pytest.mark.parametrize(
    ("a", "b"),
    [("франко", "франція"), ("україна", "угорщина"), ("павло", "петро"), ("сатурн", "юпітер")],
)
def test_stems_do_not_merge_different_words(a: str, b: str) -> None:
    assert similarity(a, b) < 85


# ---------- known limits (documented, the host decides) ----------


def test_known_limit_short_word_with_changed_stem_vowel() -> None:
    # "Київ" -> "Києва": the stem itself changes (і -> є) and the word is short.
    assert similarity("київ", "києва") == pytest.approx(75.0)
    assert len(group(["Київ", "Києва"])) == 2


def test_known_limit_short_similar_words_can_merge() -> None:
    # One extra letter in a 3-4 letter word passes the threshold.
    assert similarity("рим", "крим") >= 85
    assert len(group(["Рим", "Крим"])) == 1


def test_known_limit_token_set_merges_a_bare_first_name() -> None:
    # "Іван" is a subset of "Іван Франко" -> token_set_ratio = 100.
    # The host sees both spellings inside the group and can judge them separately.
    (only,) = group(["Іван Франко", "Іван Франко", "Іван"])

    assert [v.text for v in only.variants] == ["Іван Франко", "Іван"]


# ---------- hard rules: numbers and negation (audit A-04) ----------


@pytest.mark.parametrize(
    ("a", "b"),
    [("100", "1000"), ("1991", "1990"), ("12", "21"), ("2", "22"), ("1991", "1991 1992")],
)
def test_different_numbers_never_merge(a: str, b: str) -> None:
    assert similarity(normalize_answer(a), normalize_answer(b)) == 0.0


def test_number_question_groups_only_equal_numbers() -> None:
    groups = group(["100", "100", "1000", "100 метрів"], correct=("100",))

    assert shape(groups) == [["100", "100 метрів"], ["1000"]]
    assert [g.likely_correct for g in groups] == [True, False]


def test_same_number_with_a_unit_still_merges() -> None:
    assert similarity("1991", "1991 рік") == 100.0


@pytest.mark.parametrize("negated", ["не Франко", "точно не Франко", "ні, Франко", "not Franko"])
def test_negated_answer_never_joins_the_plain_one(negated: str) -> None:
    plain = "Franko" if negated.startswith("not") else "Франко"
    assert similarity(normalize_answer(plain), normalize_answer(negated)) == 0.0


def test_negated_answer_is_not_likely_correct() -> None:
    groups = group(["Франко", "Франко", "не Франко"], correct=("Франко",))

    assert shape(groups) == [["Франко"], ["не Франко"]]
    assert [g.likely_correct for g in groups] == [True, False]


def test_two_negated_spellings_still_merge() -> None:
    assert similarity("не франко", "не франка") >= 85


def test_words_that_only_contain_ne_are_not_negations() -> None:
    # "небо", "нева": "не" is part of the word, not a separate word.
    assert similarity("небо", "небо") == 100.0
    assert len(group(["Нева", "Нева"], correct=("Нева",))) == 1


# ---------- edge cases ----------


def test_empty_answers_are_never_merged() -> None:
    groups = group(["???", "!!!", "Франко"])

    empty = [g for g in groups if g.variants[0].normalized == ""]
    assert len(empty) == 1  # "???" and "!!!" are the same (empty) bucket...
    assert empty[0].team_ids == (1, 2)
    assert empty[0].likely_correct is False  # ...and never matched to anything
    assert len(groups) == 2


def test_no_answers_no_groups() -> None:
    assert group([]) == ()


def test_very_long_answers() -> None:
    long_a = "Це дуже довга відповідь про історію Галичини " * 4  # ~180 chars
    long_b = long_a.replace("Галичини", "Галичина")

    groups = group([long_a[:200], long_b[:200], "Франко"])

    assert len(groups) == 2
    assert len(groups[0].team_ids) == 2


def test_threshold_100_groups_only_identical_text_or_identical_stems() -> None:
    assert len(group(["Шевченко", "шевченко!"], threshold=100)) == 1  # same normalized text
    assert len(group(["Шевченко", "Шевченка"], threshold=100)) == 1  # same stem
    assert len(group(["Шевченко", "Шевчинко"], threshold=100)) == 2  # a real typo


# ---------- guarantees ----------


def test_every_team_is_in_exactly_one_group() -> None:
    texts = ["Франко", "І. Франко", "Шевченко", "Шевченка", "???", "Київ", "Франко", "Леся"]

    groups = group(texts)

    all_ids = [tid for g in groups for tid in g.team_ids]
    assert sorted(all_ids) == list(range(1, len(texts) + 1))


def test_groups_are_sorted_by_size_and_numbered() -> None:
    groups = group(["Київ", "Франко", "Франко", "Франко", "Шевченко", "Шевченко"])

    assert [len(g.team_ids) for g in groups] == [3, 2, 1]
    assert [g.id for g in groups] == ["g1", "g2", "g3"]


def test_result_does_not_depend_on_answer_order() -> None:
    texts = ["Франко", "І. Франко", "Франко", "Шевченко", "Шевченка", "Київ", "???"]
    expected = shape(group(texts))

    for permutation in itertools.islice(itertools.permutations(texts), 200):
        assert shape(group(list(permutation))) == expected


def test_result_is_stable_on_random_shuffles() -> None:
    rng = random.Random(42)  # seeded: the test is repeatable
    texts = ["Франко"] * 5 + ["І. Франко"] * 2 + ["Франка", "Шевченко", "Київ"] * 2
    expected = shape(group(texts))

    for _ in range(50):
        shuffled = texts[:]
        rng.shuffle(shuffled)
        assert shape(group(shuffled)) == expected


@pytest.mark.parametrize(
    ("a", "b"),
    [("франко", "франка"), ("і франко", "франко"), ("", "франко"), ("київ", "київ")],
)
def test_similarity_is_symmetric(a: str, b: str) -> None:
    assert similarity(a, b) == similarity(b, a)


def test_similarity_of_empty_is_zero() -> None:
    assert similarity("", "") == 0
    assert similarity("", "франко") == 0
