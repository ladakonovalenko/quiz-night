"""Turns a typed answer into a comparable form.

"  І.Франко!! " -> "і франко"
"м’ята", "м'ята", "мʼята", "мята" -> "мята"
"Фрaнкo" (with Latin a/o) -> "франко"
"""

import re
import unicodedata

# Every character people use as an apostrophe. They are removed, not replaced:
# then "мʼята" and the typo "мята" become the same word.
APOSTROPHES = "'’‘ʼʹ`´′"
_REMOVE_APOSTROPHES = str.maketrans("", "", APOSTROPHES)

# Latin letters that look exactly like Cyrillic ones.
_LATIN_TO_CYRILLIC = str.maketrans("aoeicpx", "аоеісрх")
_HAS_CYRILLIC = re.compile(r"[\u0400-\u04FF]")

# Unicode categories we keep: letters (L), digits (N), combining marks (M).
_KEPT_CATEGORIES = ("L", "N", "M")


def _is_kept(char: str) -> bool:
    return unicodedata.category(char).startswith(_KEPT_CATEGORIES)


def _fix_lookalikes(word: str) -> str:
    # Only inside words that already contain Cyrillic: "iPhone" must stay Latin.
    if _HAS_CYRILLIC.search(word):
        return word.translate(_LATIN_TO_CYRILLIC)
    return word


def normalize_answer(text: str) -> str:
    # 1. Apostrophes first: NFKC would turn some of them into "space + accent".
    text = text.translate(_REMOVE_APOSTROPHES)
    # 2. One canonical form of every character (full-width letters, ligatures, й),
    #    then lower case (casefold is a stronger lower(), e.g. for German ß).
    text = unicodedata.normalize("NFKC", text).casefold()
    # 3. Punctuation and symbols become spaces: "І.Франко" -> "і франко".
    text = "".join(char if _is_kept(char) else " " for char in text)
    # 4. Split on any whitespace (this also merges repeated spaces) and fix look-alikes.
    words = [_fix_lookalikes(word) for word in text.split()]
    return " ".join(words)


# ---------- team names ----------

# U+200D ZERO WIDTH JOINER glues emoji into one picture (👨‍👩‍👧): the only invisible
# format character a name may contain.
_ZWJ = "\u200d"

# Cyrillic letters that look like Latin ones once lower-cased (or in upper case: Т, Н, В, М).
# A simplified "confusables skeleton" (Unicode UTS #39): both spellings map to one key.
_CYRILLIC_TO_LATIN = str.maketrans("аоеісрхукмтнвѕј", "aoeicpxykmthbsj")


def hidden_characters(text: str) -> list[str]:
    """Invisible format characters (Unicode category Cf) other than the emoji joiner:
    zero-width spaces, and controls like U+202E that turn the text around on screen."""
    return [ch for ch in text if unicodedata.category(ch) == "Cf" and ch != _ZWJ]


def has_visible_character(text: str) -> bool:
    # Letters, digits, punctuation and symbols (emoji are symbols) are visible;
    # spaces (Z), marks on their own (M) and format characters (Cf) are not.
    return any(unicodedata.category(ch)[0] in "LNPS" for ch in text)


def team_name_key(name: str) -> str:
    """What two team names are compared by: case, Unicode forms and look-alike letters
    do not matter ("Team" = "Теаm" = "TEAM"), but emoji and punctuation do."""
    text = unicodedata.normalize("NFKC", name).casefold().translate(_CYRILLIC_TO_LATIN)
    return " ".join(text.split())
