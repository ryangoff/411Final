from __future__ import annotations

import unicodedata

CONFUSABLES = {
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C",
    "Т": "T", "Х": "X", "У": "Y", "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y",
    "х": "x", "і": "i", "ј": "j", "ѕ": "s", "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H",
    "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N", "Ο": "O", "Ρ": "P", "Τ": "T", "Υ": "Y", "Χ": "X",
    "ο": "o", "ν": "v",
}
LATIN_TO_CONFUSABLE = {}
for _k, _v in CONFUSABLES.items():
    LATIN_TO_CONFUSABLE.setdefault(_v, _k)

ZERO_WIDTH = "​"


def collate(v):
    if isinstance(v, str):
        return v.rstrip(" ").casefold()
    return v


def skeleton(v):
    if not isinstance(v, str):
        return v
    s = unicodedata.normalize("NFKC", v)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Cf")
    s = "".join(CONFUSABLES.get(ch, ch) for ch in s)
    s = " ".join(s.split())
    return s.casefold()


def suspicious(v) -> bool:
    if not isinstance(v, str):
        return False
    if any(unicodedata.category(ch) == "Cf" for ch in v):
        return True
    has_conf = any(ch in CONFUSABLES for ch in v)
    if has_conf and all(ord(ch) < 128 or ch in CONFUSABLES for ch in v):
        return True
    return v != v.strip() or "  " in v


def disguise(v: str, rng, style: str = "auto") -> str:
    letters = [i for i, ch in enumerate(v) if ch in LATIN_TO_CONFUSABLE]
    if style == "auto":
        style = "homoglyph" if letters else "zw"
    if style == "homoglyph" and letters:
        i = rng.choice(letters)
        return v[:i] + LATIN_TO_CONFUSABLE[v[i]] + v[i + 1:]
    i = rng.randint(1, max(1, len(v) - 1))
    return v[:i] + ZERO_WIDTH + v[i:]
