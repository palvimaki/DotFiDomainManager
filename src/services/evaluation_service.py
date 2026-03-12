"""
Evaluation service — orchestrates deterministic + optional LLM scoring.
Writes results to domain_scores table.
"""
from __future__ import annotations
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.app.db import get_session
from src.app.events import emit
from src.app.models import Domain, DomainScore
from src.app.settings import settings
from src.eval.deterministic import evaluate, evaluate_batch
from src.eval.feature_extract import extract

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def score_domain(domain_name: str, run_llm: bool = False) -> DomainScore:
    """
    Evaluate a single domain and upsert DomainScore.
    Returns the DomainScore row.
    """
    sld = domain_name.removesuffix(".fi")
    features = extract(sld)
    result   = evaluate(sld, features)

    llm_score = None
    llm_notes = None
    if run_llm and settings.anthropic_api_key:
        from src.eval.llm_ranker import rank_batch
        ranks = rank_batch([sld])
        if ranks:
            llm_score = ranks[0].llm_score
            llm_notes = ranks[0].notes

    with get_session() as session:
        domain = session.scalar(select(Domain).where(Domain.name == domain_name))
        if not domain:
            from src.services.domain_service import get_or_create
            domain, _ = get_or_create(session, domain_name)

        existing = session.scalar(
            select(DomainScore).where(DomainScore.domain_id == domain.id)
        )
        if existing:
            score = existing
        else:
            score = DomainScore(domain_id=domain.id)
            session.add(score)

        score.pattern_class   = result.pattern_class
        score.length          = result.length
        score.score_pattern   = result.score_pattern
        score.score_length    = result.score_length
        score.score_dict      = result.score_dict
        score.score_cpc       = result.score_cpc
        score.score_pronounce = result.score_pronounce
        score.score_catch     = result.score_catch
        score.score_keep      = result.score_keep
        score.score_llm       = llm_score
        score.llm_notes       = llm_notes
        score.scored_at       = _now()

        # Auto-flag super-premium by pattern
        if result.auto_super and not domain.super_premium:
            domain.super_premium = True

        emit(session, "domain_scored",
             domain_name=domain_name,
             domain_id=domain.id,
             payload={
                 "catch": result.score_catch,
                 "keep":  result.score_keep,
                 "class": result.pattern_class,
                 "llm":   llm_score,
             })

    return score


def score_batch(slds: list[str], top_n_llm: int | None = None) -> list[DomainScore]:
    """
    Score a batch of SLDs.  Optionally run LLM on top_n_llm by catch score.
    Returns list of DomainScore objects.
    """
    results = evaluate_batch(slds, sort_by="catch")

    # Determine which get LLM treatment
    llm_set: set[str] = set()
    if top_n_llm and settings.anthropic_api_key:
        llm_top = results[:top_n_llm]
        llm_slds = [r.sld for r in llm_top]
        from src.eval.llm_ranker import rank_batch
        llm_ranks = rank_batch(llm_slds)
        llm_map = {r.sld: r for r in llm_ranks}
        llm_set = set(llm_slds)
    else:
        llm_map = {}

    scores = []
    for r in results:
        sld     = r.sld
        domain  = sld + ".fi"
        llm_r   = llm_map.get(sld)

        with get_session() as session:
            from src.services.domain_service import get_or_create
            d, _ = get_or_create(session, domain)

            existing = session.scalar(
                select(DomainScore).where(DomainScore.domain_id == d.id)
            )
            score = existing or DomainScore(domain_id=d.id)
            if not existing:
                session.add(score)

            score.pattern_class   = r.pattern_class
            score.length          = r.length
            score.score_pattern   = r.score_pattern
            score.score_length    = r.score_length
            score.score_dict      = r.score_dict
            score.score_cpc       = r.score_cpc
            score.score_pronounce = r.score_pronounce
            score.score_catch     = r.score_catch
            score.score_keep      = r.score_keep
            score.score_llm       = llm_r.llm_score if llm_r else None
            score.llm_notes       = llm_r.notes     if llm_r else None
            score.scored_at       = _now()

            if r.auto_super and not d.super_premium:
                d.super_premium = True

            scores.append(score)

    return scores
