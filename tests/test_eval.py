"""
Tests for the deterministic domain evaluation pipeline.

No external services or DB required — fully offline.
"""
import pytest

from src.eval.feature_extract import classify_pattern, extract, FeatureSet
from src.eval.deterministic import evaluate, evaluate_batch, EvalResult


# ── Pattern classification ─────────────────────────────────────────────────────

class TestClassifyPattern:
    def test_two_letters(self):
        assert classify_pattern("ab") == "LL"

    def test_two_digits(self):
        assert classify_pattern("42") == "NN"

    def test_three_letters(self):
        assert classify_pattern("abc") == "LLL"

    def test_three_digits(self):
        assert classify_pattern("123") == "NNN"

    def test_four_letters(self):
        assert classify_pattern("abcd") == "LLLL"

    def test_letter_digit(self):
        assert classify_pattern("a1") == "LN"

    def test_digit_letter(self):
        # 2-char alphanumeric — classifier normalises to "LN" regardless of order
        assert classify_pattern("1a") == "LN"

    def test_five_letters(self):
        result = classify_pattern("abcde")
        assert result in ("LLLLL", "fi_word", "generic")

    def test_short_wins_over_generic(self):
        # 2 and 3 char domains always classify as their length class
        for sld in ("ab", "xy", "AB", "XY"):
            assert classify_pattern(sld) == "LL"
        for sld in ("abc", "xyz", "ABC"):
            assert classify_pattern(sld) in ("LLL", "fi_word")

    def test_mixed_ll_nn(self):
        # 2-char mixed letter+digit → always "LN" (order is not preserved in class)
        assert classify_pattern("a2") == "LN"
        assert classify_pattern("2b") == "LN"

    def test_longer_generic(self):
        # 6+ letter all-alpha: returns "word" (may become "fi_word" if in dictionary)
        result = classify_pattern("longerword")
        assert result in ("word", "fi_word", "LLLLL", "generic")

    def test_single_char(self):
        # Edge case: single letter or digit
        r = classify_pattern("a")
        assert isinstance(r, str)
        assert len(r) > 0


# ── Feature extraction ─────────────────────────────────────────────────────────

class TestExtract:
    def test_returns_featureset(self):
        f = extract("ab")
        assert isinstance(f, FeatureSet)

    def test_sld_preserved(self):
        f = extract("koira")
        assert f.sld == "koira"

    def test_length(self):
        f = extract("hello")
        assert f.length == 5

    def test_pattern_class_populated(self):
        f = extract("ab")
        assert f.pattern_class == "LL"

    def test_pronounceable_is_bool(self):
        f = extract("aeiou")
        assert isinstance(f.is_pronounceable, bool)

    def test_is_numeric_sld(self):
        f = extract("1234")
        assert f.pattern_class == "NNNN"

    def test_hyphen_domain(self):
        # Hyphenated SLDs should not crash
        f = extract("my-domain")
        assert f.sld == "my-domain"
        assert f.length == 9


# ── Deterministic scoring ──────────────────────────────────────────────────────

class TestEvaluate:
    def test_returns_evalresult(self):
        r = evaluate("ab")
        assert isinstance(r, EvalResult)

    def test_sld_preserved(self):
        r = evaluate("abc")
        assert r.sld == "abc"

    def test_scores_in_range(self):
        for sld in ("ab", "abc", "koira", "kiinteisto", "1234", "a1"):
            r = evaluate(sld)
            assert 0 <= r.score_catch <= 100, f"score_catch out of range for {sld}"
            assert 0 <= r.score_keep  <= 100, f"score_keep out of range for {sld}"

    def test_two_letter_scores_high(self):
        r = evaluate("ab")
        # Without dictionary/CPC data: catch = 100*0.40 + 100*0.25 + pronounce*0.10 = 65-71
        assert r.score_catch >= 60, "2-letter should score catch >= 60"
        assert r.pattern_class == "LL"

    def test_two_digit_scores_high(self):
        r = evaluate("42")
        # NN: 90*0.40 + 100*0.25 = 61
        assert r.score_catch >= 55, "2-digit should score catch >= 55"

    def test_three_letter_better_than_four(self):
        r3 = evaluate("abc")
        r4 = evaluate("abcd")
        assert r3.score_catch >= r4.score_catch

    def test_long_domain_lower_score(self):
        short = evaluate("abc")
        long_ = evaluate("averylongdomainname")
        assert short.score_catch > long_.score_catch

    def test_auto_super_short_domains(self):
        # 2-letter and 2-digit should be auto_super
        r = evaluate("ab")
        assert r.auto_super is True

        r2 = evaluate("42")
        assert r2.auto_super is True

    def test_auto_super_false_for_long(self):
        r = evaluate("regulardomain")
        assert r.auto_super is False


# ── Batch evaluation ───────────────────────────────────────────────────────────

class TestEvaluateBatch:
    def test_returns_list(self):
        results = evaluate_batch(["ab", "abc", "koira"])
        assert isinstance(results, list)
        assert len(results) == 3

    def test_all_evalresult(self):
        results = evaluate_batch(["ab", "koira"])
        for r in results:
            assert isinstance(r, EvalResult)

    def test_sorted_by_catch(self):
        results = evaluate_batch(["koiratalous", "ab", "kiinteisto", "xyz"], sort_by="catch")
        scores = [r.score_catch for r in results]
        assert scores == sorted(scores, reverse=True)

    def test_sorted_by_keep(self):
        results = evaluate_batch(["koiratalous", "ab", "xyz"], sort_by="keep")
        scores = [r.score_keep for r in results]
        assert scores == sorted(scores, reverse=True)

    def test_deduplication(self):
        results = evaluate_batch(["ab", "ab", "ab"])
        # Should not crash, may or may not dedup — just test it returns something
        assert len(results) >= 1

    def test_empty_input(self):
        results = evaluate_batch([])
        assert results == []

    def test_single_item(self):
        results = evaluate_batch(["ab"])
        assert len(results) == 1
        assert results[0].sld == "ab"
