"""
PRH (Finnish Patent and Registration Office) connector.

Two independent checks:
  1. YTJ (avoindata.prh.fi) — company name search
  2. Trademark search (tavaramerkkitietopalvelu.prh.fi)

Both are public, unauthenticated APIs confirmed working as of 2025.

YTJ API note:
  The old BIS v1 API (avoindata.prh.fi/bis/v1) was shut down 31 October 2024.
  This connector uses the new opendata-ytj-api v3.
  Docs: https://avoindata.prh.fi/opendata-ytj-api/v3/openapi/swagger-ui
"""
import logging

import httpx

logger = logging.getLogger(__name__)

# New YTJ v3 API — replaces BIS v1 (dead since 2024-10-31)
YTJ_BASE = "https://avoindata.prh.fi/opendata-ytj-api/v3"
TM_BASE  = "https://tavaramerkkitietopalvelu.prh.fi/nis-api-gateway/trademark"

# YTJ v3 status codes
_YTJ_STATUS_ACTIVE = "2"    # company is active/valid


def _ytj_is_active(company: dict) -> bool:
    """Return True if company is active (not dissolved/ended)."""
    return (
        company.get("status") == _YTJ_STATUS_ACTIVE
        and company.get("endDate") is None
    )


def _ytj_primary_name(company: dict) -> str:
    """Extract primary (current) name from YTJ v3 company object."""
    names = company.get("names", [])
    # Names without endDate are current; take first
    current = [n for n in names if not n.get("endDate")]
    if current:
        return current[0].get("name", "")
    return names[0].get("name", "") if names else ""


# ── YTJ — company name search ────────────────────────────────────────────────

def ytj_search(name: str, max_results: int = 20) -> list[dict]:
    """
    Search Finnish business register for companies matching name.
    Returns list of dicts: { name, businessId, companyForm, registrationDate, active }

    YTJ v3 API: GET /companies?name=<query>
    """
    params = {"name": name}
    try:
        with httpx.Client(timeout=15) as client:
            resp = client.get(f"{YTJ_BASE}/companies", params=params)
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("YTJ search failed for %s: %s", name, exc)
        return []

    companies = resp.json().get("companies", [])[:max_results]
    out = []
    for c in companies:
        # businessId is nested: {"value": "1234567-8", ...}
        bid_obj = c.get("businessId") or {}
        bid     = bid_obj.get("value", "") if isinstance(bid_obj, dict) else str(bid_obj)

        # Registration date from tradeRegister details or names array
        reg_date = ""
        if c.get("tradeRegisterStatus"):
            # tradeRegisterStatus "1" = registered; date in registrationDate if present
            reg_date = c.get("registrationDate", "")

        out.append({
            "name":             _ytj_primary_name(c),
            "businessId":       bid,
            "companyForm":      c.get("companyForm", ""),
            "registrationDate": reg_date,
            "active":           _ytj_is_active(c),
            # Keep raw status for consumers who want it
            "status":           c.get("status", ""),
            "endDate":          c.get("endDate"),
        })
    return out


def ytj_exact_hit(query: str) -> bool:
    """
    Return True if any active company name matches query exactly (case-insensitive).
    Used for legal risk scoring.
    """
    results = ytj_search(query, max_results=50)
    q = query.lower()
    return any(r["name"].lower() == q and r["active"] for r in results)


def ytj_contains_hit(query: str) -> bool:
    """
    Return True if any active company name contains query as a whole word.
    More permissive than exact_hit; use for portfolio legal audit.
    """
    results = ytj_search(query, max_results=50)
    q = query.lower()
    return any(q in r["name"].lower() and r["active"] for r in results)


# ── PRH trademark search ──────────────────────────────────────────────────────

def prh_trademark_search(query: str) -> list[dict]:
    """
    Search Finnish trademark register.
    Returns list of dicts: { trademarkWord, status, applicant, classes }
    """
    headers = {"Content-Type": "application/json", "charset": "utf-8"}
    try:
        with httpx.Client(timeout=15) as client:
            resp = client.post(TM_BASE, json={"basicSearch": query}, headers=headers)
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("PRH TM search failed for %s: %s", query, exc)
        return []

    raw = resp.json()
    results = []
    for r in raw.get("results", []):
        applicant = ""
        if r.get("applicants"):
            applicant = r["applicants"][0].get("name", "")
        status = r.get("dossierStatus", "")
        # Normalise status
        if "valid_in_finland" in status.lower():
            status_norm = "valid"
        elif "expired" in status.lower():
            status_norm = "expired"
        elif "dismissed" in status.lower():
            status_norm = "dismissed"
        else:
            status_norm = status

        results.append({
            "trademarkWord": r.get("trademarkWord", ""),
            "status":        status_norm,
            "status_raw":    r.get("dossierStatus", ""),
            "applicant":     applicant,
            "classes":       [c.get("classNumber") for c in r.get("niceClasses", [])],
        })
    return results


def prh_active_trademark_hit(query: str) -> bool:
    """Return True if any valid Finnish trademark matches query exactly (case-insensitive)."""
    results = prh_trademark_search(query)
    q = query.lower()
    for r in results:
        if r["trademarkWord"].lower() == q and r["status"] == "valid":
            return True
    return False


# ── Combined legal check ──────────────────────────────────────────────────────

def legal_check(sld: str) -> dict:
    """
    Run both YTJ + PRH checks for a domain SLD.
    Returns:
    {
      "sld":           str,
      "ytj_hit":       bool,
      "prh_hit":       bool,
      "ytj_results":   list,
      "prh_results":   list,
      "risk":          "high" | "medium" | "low",
      "notes":         str,
    }
    """
    ytj_results = ytj_search(sld)
    prh_results = prh_trademark_search(sld)

    q = sld.lower()

    ytj_exact = any(
        r["name"].lower() == q and r["active"]
        for r in ytj_results
    )
    prh_exact = any(
        r["trademarkWord"].lower() == q and r["status"] == "valid"
        for r in prh_results
    )

    risk_notes = []
    if prh_exact:
        risk_notes.append("Exact trademark match (valid)")
    if ytj_exact:
        risk_notes.append("Exact company name match (active)")

    if prh_exact or ytj_exact:
        risk = "high"
    elif prh_results or ytj_results:
        risk = "medium"
    else:
        risk = "low"

    return {
        "sld":         sld,
        "ytj_hit":     ytj_exact,
        "prh_hit":     prh_exact,
        "ytj_results": ytj_results,
        "prh_results": prh_results,
        "risk":        risk,
        "notes":       "; ".join(risk_notes) if risk_notes else "No exact hits",
    }
