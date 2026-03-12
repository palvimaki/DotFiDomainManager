"""
Optional LLM ranker — Anthropic Claude.

Cost-controlled: only called on the top tranche (settings.llm_top_n).
Returns brandability + renewal recommendation for each domain.

Disabled if ANTHROPIC_API_KEY is not set.
"""
import json
import logging
from dataclasses import dataclass
from typing import Optional

from src.app.settings import settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a domain name valuation expert specialising in Finnish .fi domains.
You will be given a list of domain SLDs (without .fi). For each one, assess:
1. brandability: how strong is it as a brand name? (0-10)
2. memorability: how easy to remember? (0-10)
3. pronounceability_fi: easy to say in Finnish? (0-10)
4. renewal_recommend: true/false — would you recommend renewing this?
5. notes: one short sentence explaining your top reason.

Respond with a JSON array, one object per domain, in the same order as input.
Only respond with JSON, no other text."""


@dataclass
class LLMRank:
    sld:                    str
    brandability:           float
    memorability:           float
    pronounceability_fi:    float
    renewal_recommend:      bool
    notes:                  str
    llm_score:              float   # composite 0-100


def _composite(r: dict) -> float:
    b = float(r.get("brandability", 5))
    m = float(r.get("memorability", 5))
    p = float(r.get("pronounceability_fi", 5))
    return round(((b + m + p) / 3) * 10, 1)


def rank_batch(slds: list[str]) -> list[LLMRank]:
    """
    Send a batch of SLDs to Claude for LLM ranking.
    Returns list of LLMRank in the same order as input.
    Falls back to neutral scores if API unavailable.
    """
    if not settings.anthropic_api_key:
        logger.info("LLM ranker disabled: ANTHROPIC_API_KEY not set")
        return _neutral_ranks(slds)

    try:
        import anthropic
    except ImportError:
        logger.warning("anthropic package not installed; install with: pip install anthropic")
        return _neutral_ranks(slds)

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    # Batch in chunks of 50 to stay within context
    all_results: list[LLMRank] = []
    chunk_size = 50
    for i in range(0, len(slds), chunk_size):
        chunk = slds[i:i + chunk_size]
        ranks = _rank_chunk(client, chunk)
        all_results.extend(ranks)

    return all_results


def _rank_chunk(client, slds: list[str]) -> list[LLMRank]:
    domain_list = "\n".join(slds)
    try:
        message = client.messages.create(
            model="claude-haiku-4-5-20251001",   # cheapest capable model
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": domain_list}],
        )
        raw = message.content[0].text.strip()
        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1].rsplit("```", 1)[0]
        parsed = json.loads(raw)
    except Exception as exc:
        logger.error("LLM rank_chunk failed: %s", exc)
        return _neutral_ranks(slds)

    results = []
    for sld, r in zip(slds, parsed):
        results.append(LLMRank(
            sld=sld,
            brandability=float(r.get("brandability", 5)),
            memorability=float(r.get("memorability", 5)),
            pronounceability_fi=float(r.get("pronounceability_fi", 5)),
            renewal_recommend=bool(r.get("renewal_recommend", True)),
            notes=str(r.get("notes", "")),
            llm_score=_composite(r),
        ))
    return results


def _neutral_ranks(slds: list[str]) -> list[LLMRank]:
    return [
        LLMRank(
            sld=s, brandability=5, memorability=5, pronounceability_fi=5,
            renewal_recommend=True, notes="LLM not available", llm_score=50.0,
        )
        for s in slds
    ]
