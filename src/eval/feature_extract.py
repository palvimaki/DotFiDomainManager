"""
Feature extraction for .fi domain names.

Produces a FeatureSet for each SLD.  All logic is deterministic.
No external calls; reads optional data files at import time.
"""
import os
import re
import csv
import logging
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# ── Data files (optional, loaded at import) ───────────────────────────────────
# Place files under data/ at project root.  Missing = feature disabled.

DATA_DIR = Path(__file__).resolve().parents[2] / "data"

@lru_cache(maxsize=1)
def _load_finnish_words() -> frozenset:
    path = DATA_DIR / "finnish_words.txt"
    if not path.exists():
        logger.warning("finnish_words.txt not found; dictionary scoring disabled")
        return frozenset()
    with open(path, encoding="utf-8") as f:
        return frozenset(line.strip().lower() for line in f if line.strip())

@lru_cache(maxsize=1)
def _load_cpc_data() -> dict[str, dict]:
    """
    Load CPC / search volume data.
    CSV format: keyword,monthly_searches,avg_cpc_eur
    Returns dict keyed by keyword (lowercase).
    """
    path = DATA_DIR / "cpc_data.csv"
    if not path.exists():
        logger.info("cpc_data.csv not found; CPC scoring disabled")
        return {}
    out: dict[str, dict] = {}
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            kw = row.get("keyword", "").strip().lower()
            if kw:
                out[kw] = {
                    "monthly_searches": int(row.get("monthly_searches", 0) or 0),
                    "avg_cpc_eur":      float(row.get("avg_cpc_eur", 0) or 0),
                }
    return out


# ── Finnish phonotactics ──────────────────────────────────────────────────────

VOWELS     = set("aeiouäöyåAEIOUÄÖYÅ")
CONSONANTS = set("bcdfghjklmnpqrstvwxzBCDFGHJKLMNPQRSTVWXZ")

FI_COMMON_ENDINGS = (
    "nen", "nen", "la", "lä", "ta", "tä", "sto", "stö",
    "us", "ys", "as", "es", "is", "os",
    "inen", "llinen", "lainen",
    "minen", "ntinen",
)

FI_VOWEL_HARMONY_A = set("aouAOU")
FI_VOWEL_HARMONY_B = set("äöyÄÖY")


def _vowel_ratio(s: str) -> float:
    if not s:
        return 0.0
    return sum(1 for c in s if c in VOWELS) / len(s)


def _has_fi_ending(sld: str) -> bool:
    s = sld.lower()
    return any(s.endswith(e) for e in FI_COMMON_ENDINGS)


def _is_pronounceable_fi(sld: str) -> bool:
    """
    Heuristic Finnish pronounceability:
    - vowel ratio 0.25–0.65
    - no >3 consecutive consonants
    - no >3 consecutive vowels
    - has at least one vowel
    """
    s = sld.lower()
    if not any(c in VOWELS for c in s):
        return False
    vr = _vowel_ratio(s)
    if not (0.20 <= vr <= 0.70):
        return False
    # No triple consonant cluster
    if re.search(r"[bcdfghjklmnpqrstvwxz]{4,}", s):
        return False
    # No quad vowel run
    if re.search(r"[aeiouäöyå]{4,}", s):
        return False
    return True


# ── Pattern classification ────────────────────────────────────────────────────

def classify_pattern(sld: str) -> str:
    """
    Returns the pattern class for a domain SLD.

    Classes (in priority order):
      LL       — exactly 2 letters
      NN       — exactly 2 digits
      LLL      — exactly 3 letters
      NNN      — exactly 3 digits
      LLLL     — exactly 4 letters
      NNNN     — exactly 4 digits
      LN / NL  — 2-char alphanumeric mixed
      LLLL+    — 5+ letters, all alpha (word / brandable zone)
      num_alpha — contains digits, 3–6 chars
      word     — Finnish dictionary word
      other    — everything else
    """
    s = sld.lower()
    n = len(s)
    all_alpha = s.isalpha()
    all_digit = s.isdigit()
    all_alnum = s.isalnum()

    if all_alpha:
        if n == 2:  return "LL"
        if n == 3:  return "LLL"
        if n == 4:  return "LLLL"
        if n == 5:  return "LLLLL"
        return "word"  # will be refined by dict check
    if all_digit:
        if n == 2:  return "NN"
        if n == 3:  return "NNN"
        if n == 4:  return "NNNN"
        return "numeric"
    if all_alnum:
        if n == 2:  return "LN"
        if n <= 4:  return "short_alnum"
        return "alnum"
    # Contains hyphen or other
    return "other"


# ── Main feature extraction ───────────────────────────────────────────────────

@dataclass
class FeatureSet:
    sld:            str
    length:         int
    pattern_class:  str
    all_alpha:      bool
    all_digit:      bool
    all_alnum:      bool
    has_hyphen:     bool
    vowel_ratio:    float
    is_pronounceable: bool
    has_fi_ending:  bool
    in_dictionary:  bool
    cpc_searches:   int       = 0
    cpc_avg_eur:    float     = 0.0
    notes:          list[str] = field(default_factory=list)


def extract(sld: str) -> FeatureSet:
    s = sld.lower().strip()

    fi_words = _load_finnish_words()
    cpc      = _load_cpc_data()

    pattern  = classify_pattern(s)
    in_dict  = s in fi_words
    cpc_row  = cpc.get(s, {})

    # Refine pattern class if it's a Finnish word
    if pattern in ("word", "LLLLL") and in_dict:
        pattern = "fi_word"

    return FeatureSet(
        sld=s,
        length=len(s),
        pattern_class=pattern,
        all_alpha=s.isalpha(),
        all_digit=s.isdigit(),
        all_alnum=s.isalnum(),
        has_hyphen="-" in s,
        vowel_ratio=_vowel_ratio(s),
        is_pronounceable=_is_pronounceable_fi(s),
        has_fi_ending=_has_fi_ending(s),
        in_dictionary=in_dict,
        cpc_searches=cpc_row.get("monthly_searches", 0),
        cpc_avg_eur=cpc_row.get("avg_cpc_eur", 0.0),
    )
