"""Groups similar answers so the host can judge many teams with one click.

Algorithm:
1. Answers with the same normalized text form one "bucket" (exact match).
2. Buckets are sorted by size (largest first), then alphabetically: the result
   does not depend on the order in which answers arrived.
3. Greedy clustering: each bucket joins the most similar existing group, if its
   similarity to that group's representative (first bucket) reaches the threshold;
   otherwise it starts a new group.
4. A group is "likely correct" if any of its spellings is similar enough to the
   correct answer or an accepted variant. The host still decides.
"""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from rapidfuzz import fuzz

from games.engine.normalize import normalize_answer
from games.engine.state import AnswerGroup, GroupVariant


@dataclass(frozen=True)
class AnswerInput:
    team_id: int
    raw_text: str
    normalized_text: str


# Common Ukrainian case endings, longest first so "ого" wins over "о".
CASE_ENDINGS = sorted(
    ["ого", "ому", "ові", "еві", "ами", "ями", "ою", "ею", "ах", "ях", "ам", "ям", "ом", "ем",
     "а", "я", "о", "е", "у", "ю", "і", "ї", "и", "ь", "й"],
    key=len,
    reverse=True,
)  # fmt: skip
MIN_WORD_TO_STEM = 5  # shorter words are left alone: "рим" must not become "р"
MIN_STEM_LENGTH = 3


def stem_word(word: str) -> str:
    """Cuts one typical case ending: "франка" -> "франк", "котляревського" -> "котляревськ".

    Not real linguistics: just enough so that one changed ending in a short word
    does not cost ~17 points of similarity.
    """
    if len(word) < MIN_WORD_TO_STEM:
        return word
    for ending in CASE_ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= MIN_STEM_LENGTH:
            return word[: -len(ending)]
    return word


def stem_text(text: str) -> str:
    return " ".join(stem_word(word) for word in text.split())


NUMBER = re.compile(r"\d+")
# Words that flip the meaning: "не франко" must never join "франко" (audit A-04).
NEGATIONS = frozenset({"не", "ні", "ніколи", "not", "no", "never"})


def _numbers(text: str) -> list[str]:
    return NUMBER.findall(text)


def _negated(text: str) -> bool:
    return any(word in NEGATIONS for word in text.split())


def similarity(a: str, b: str) -> float:
    """0..100. Both strings must already be normalized.

    ratio catches small spelling changes ("шевченко" / "шевченка");
    token_set_ratio ignores extra words ("і франко" / "франко");
    ratio of stems ignores case endings ("франко" / "франка", "київ" is too short).

    Two hard rules come first, because fuzzy scores get them wrong (audit A-04):
    - numbers must be equal: "100" and "1000" score 85.7, but are different answers;
    - a negation on one side only means a different answer: "не франко" / "франко"
      score 100 with token_set_ratio.
    """
    if not a or not b:
        return 0.0
    if _numbers(a) != _numbers(b) or _negated(a) != _negated(b):
        return 0.0
    return max(
        fuzz.ratio(a, b),
        fuzz.token_set_ratio(a, b),
        fuzz.ratio(stem_text(a), stem_text(b)),
    )


def _display_text(answers: Sequence[AnswerInput]) -> str:
    """The most common way teams typed this answer; ties go to the earliest."""
    cleaned = [" ".join(a.raw_text.split()) for a in answers]
    counts = Counter(cleaned)
    return max(cleaned, key=lambda text: (counts[text], -cleaned.index(text)))


def _buckets(answers: Sequence[AnswerInput]) -> list[tuple[str, list[AnswerInput]]]:
    by_text: dict[str, list[AnswerInput]] = {}
    for answer in answers:
        by_text.setdefault(answer.normalized_text, []).append(answer)
    return sorted(by_text.items(), key=lambda item: (-len(item[1]), item[0]))


def _cluster(buckets: list[tuple[str, list[AnswerInput]]], threshold: int):
    clusters: list[list[tuple[str, list[AnswerInput]]]] = []
    for normalized, answers in buckets:
        best_cluster = None
        best_score = -1.0
        # Empty answers (only punctuation, e.g. "???") are never merged with anything.
        if normalized:
            for cluster in clusters:
                representative = cluster[0][0]
                score = similarity(normalized, representative)
                if score >= threshold and score > best_score:
                    best_cluster, best_score = cluster, score
        if best_cluster is None:
            clusters.append([(normalized, answers)])
        else:
            best_cluster.append((normalized, answers))
    return clusters


def group_answers(
    answers: Sequence[AnswerInput],
    threshold: int,
    correct_forms: Sequence[str],
) -> tuple[AnswerGroup, ...]:
    correct_normalized = [n for n in (normalize_answer(f) for f in correct_forms) if n]

    groups: list[AnswerGroup] = []
    for cluster in _cluster(_buckets(answers), threshold):
        variants = tuple(
            GroupVariant(
                text=_display_text(bucket_answers),
                normalized=normalized,
                team_ids=tuple(a.team_id for a in bucket_answers),
            )
            for normalized, bucket_answers in cluster
        )
        match_score = max(
            (similarity(v.normalized, c) for v in variants for c in correct_normalized),
            default=0.0,
        )
        groups.append(
            AnswerGroup(
                id="",  # assigned below, after sorting
                variants=variants,
                match_score=round(match_score, 1),
                likely_correct=match_score >= threshold,
            )
        )

    groups.sort(key=lambda g: (-len(g.team_ids), g.variants[0].normalized))
    return tuple(
        AnswerGroup(
            id=f"g{number}",
            variants=g.variants,
            match_score=g.match_score,
            likely_correct=g.likely_correct,
        )
        for number, g in enumerate(groups, start=1)
    )
