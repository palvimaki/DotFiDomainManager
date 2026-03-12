"""
Deterministic domain evaluator.

Produces catch_score (0–100) and keep_score (0–100) from a FeatureSet.
No external API calls.

Score components:
  pattern_score   — value of the pattern class (LL=100, NN=90, etc.)
  length_score    — shorter = higher (max for len ≤ 3)
  dict_score      — Finnish dictionary word bonus
  cpc_score       — keyword commercial value
  pronounce_score — pronounceability bonus

Catch score  = weighted sum used for "should we try to catch this?"
Keep score   = weighted sum used for "should we renew this?"
They weight components slightly differently (catch cares more about
pattern + length; keep cares more about commercial signals).
"""
from __future__ import annotations
from dataclasses import dataclass

from src.eval.feature_extract import FeatureSet, extract


# ── Pattern base scores ───────────────────────────────────────────────────────

PATTERN_SCORE: dict[str, float] = {
    "LL":         100.0,
    "NN":          90.0,
    "LLL":         75.0,
    "NNN":         65.0,
    "LN":          60.0,
    "LLLL":        55.0,
    "fi_word":     50.0,
    "NNNN":        45.0,
    "LLLLL":       35.0,
    "short_alnum": 30.0,
    "alnum":       20.0,
    "word":        25.0,
    "numeric":     15.0,
    "other":        5.0,
}

# ── Super-premium pattern classes ──────────────────────────────────────────────

SUPER_PREMIUM_PATTERNS = frozenset({"LL", "NN", "LLL", "NNN"})


# ── Length bonus (diminishing for longer names) ───────────────────────────────

def _length_score(length: int) -> float:
    """0–100 score, max at length ≤ 3, linearly drops to 10 at length 20."""
    if length <= 3:
        return 100.0
    if length >= 20:
        return 10.0
    return max(10.0, 100.0 - (length - 3) * 5.5)


# ── CPC score (0–100) ─────────────────────────────────────────────────────────

def _cpc_score(searches: int, avg_cpc: float) -> float:
    """
    Combine monthly searches and avg CPC into 0–100 score.
    Saturates at 50k searches / €5 CPC.
    """
    if searches == 0 and avg_cpc == 0:
        return 0.0
    search_score = min(searches / 50_000, 1.0) * 50
    cpc_score    = min(avg_cpc / 5.0,    1.0) * 50
    return search_score + cpc_score


# ── Main evaluation ───────────────────────────────────────────────────────────

@dataclass
class EvalResult:
    sld:            str
    pattern_class:  str
    length:         int
    score_pattern:  float
    score_length:   float
    score_dict:     float
    score_cpc:      float
    score_pronounce: float
    score_catch:    float
    score_keep:     float
    auto_super:     bool       # auto-flagged super-premium by pattern
    notes:          list[str]


def evaluate(sld: str, features: FeatureSet | None = None) -> EvalResult:
    f = features or extract(sld)
    s = f.sld

    score_pattern  = PATTERN_SCORE.get(f.pattern_class, 10.0)
    score_length   = _length_score(f.length)
    score_dict     = 80.0 if f.in_dictionary else (30.0 if f.has_fi_ending else 0.0)
    score_cpc      = _cpc_score(f.cpc_searches, f.cpc_avg_eur)
    score_pronounce = (
        60.0 if f.is_pronounceable and f.all_alpha else
        30.0 if f.is_pronounceable else
        0.0
    )

    # Extra bonus for pronounceable LLL / LLLL
    if f.pattern_class in ("LLL", "LLLL") and f.is_pronounceable:
        score_pattern += 10.0

    # Catch score — pattern + length dominate (we decide quickly from the list)
    score_catch = (
        score_pattern   * 0.40 +
        score_length    * 0.25 +
        score_dict      * 0.15 +
        score_cpc       * 0.10 +
        score_pronounce * 0.10
    )

    # Keep score — commercial signals matter more
    score_keep = (
        score_pattern   * 0.30 +
        score_length    * 0.20 +
        score_dict      * 0.15 +
        score_cpc       * 0.25 +
        score_pronounce * 0.10
    )

    # Cap at 100
    score_catch = min(score_catch, 100.0)
    score_keep  = min(score_keep,  100.0)

    auto_super = f.pattern_class in SUPER_PREMIUM_PATTERNS

    notes: list[str] = []
    if auto_super:
        notes.append(f"auto-super: {f.pattern_class}")
    if f.in_dictionary:
        notes.append("fi-dictionary-word")
    if f.cpc_searches > 5000:
        notes.append(f"cpc-searches:{f.cpc_searches}")
    if score_pattern == 100.0:
        notes.append("LL-premium")

    return EvalResult(
        sld=s,
        pattern_class=f.pattern_class,
        length=f.length,
        score_pattern=round(score_pattern, 1),
        score_length=round(score_length, 1),
        score_dict=round(score_dict, 1),
        score_cpc=round(score_cpc, 1),
        score_pronounce=round(score_pronounce, 1),
        score_catch=round(score_catch, 1),
        score_keep=round(score_keep, 1),
        auto_super=auto_super,
        notes=notes,
    )


def evaluate_batch(slds: list[str], sort_by: str = "catch") -> list[EvalResult]:
    """Evaluate a list of SLDs and return sorted by score_catch or score_keep."""
    results = [evaluate(s) for s in slds]
    key = "score_catch" if sort_by == "catch" else "score_keep"
    return sorted(results, key=lambda r: getattr(r, key), reverse=True)
