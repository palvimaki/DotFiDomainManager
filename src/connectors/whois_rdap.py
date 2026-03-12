"""
WHOIS connector for .fi domains.

Primary: whois -h whois.fi  (structured, has holder info, dates, NS)
Fallback: rdap.fi RDAP endpoint
"""
import logging
import re
import subprocess
from typing import Optional

logger = logging.getLogger(__name__)

WHOIS_HOST = "whois.fi"


def _whois_fi(domain: str) -> Optional[str]:
    """Run whois query against whois.fi. Returns raw output or None on failure."""
    try:
        result = subprocess.run(
            ["whois", "-h", WHOIS_HOST, domain],
            capture_output=True, text=True, timeout=15,
        )
        return result.stdout or None
    except Exception as exc:
        logger.warning("whois failed for %s: %s", domain, exc)
        return None


def _field(text: str, key: str) -> str:
    """Extract first matching field value from whois.fi output."""
    m = re.search(rf"^{re.escape(key)}\s*[.:]+\s*(.+)$", text, re.MULTILINE | re.IGNORECASE)
    return m.group(1).strip() if m else ""


def _parse_whois_fi(raw: str) -> dict:
    """Parse whois.fi structured output into a normalised dict."""
    # Availability: whois.fi says "Domain not found" for free domains
    if "domain not found" in raw.lower():
        return {"available": True}

    status_raw = _field(raw, "status")
    available  = status_raw.lower() in ("free", "available", "")

    # Holder block
    holder_name = _field(raw, "name")
    reg_number  = _field(raw, "register number")
    city        = _field(raw, "city")
    country     = _field(raw, "country")

    registrant_parts = [p for p in [holder_name, reg_number, city, country] if p]
    registrant = ", ".join(registrant_parts) if registrant_parts else None

    # Nameservers — all lines starting with "nserver"
    nameservers = re.findall(
        r"^nserver\s*[.:]+\s*(\S+)", raw, re.MULTILINE | re.IGNORECASE
    )

    # Dates: whois.fi uses Finnish date format dd.mm.yyyy hh:mm:ss
    def _date(key: str) -> str:
        v = _field(raw, key)
        if not v:
            return ""
        # Return just the date part (before space)
        return v.split()[0] if v else ""

    return {
        "available":   available,
        "status":      [status_raw] if status_raw else [],
        "registered":  _date("created"),
        "expires":     _date("expires"),
        "drop_date":   _date("available"),
        "registrar":   _field(raw, "registrar"),
        "registrant":  registrant,
        "nameservers": nameservers,
        "source":      "whois.fi",
    }


def _rdap_fallback(domain: str) -> Optional[dict]:
    """RDAP lookup as fallback when whois is unavailable."""
    try:
        import httpx
        url = f"https://rdap.fi/domain/{domain}"
        with httpx.Client(timeout=10) as client:
            resp = client.get(url)
        if resp.status_code == 404:
            return {"available": True}
        resp.raise_for_status()
        data = resp.json()

        statuses   = [s.lower() for s in data.get("status", [])]
        available  = not statuses or all(
            s in ("inactive", "pending delete", "redemption period") for s in statuses
        )
        nameservers = [ns.get("ldhName") for ns in data.get("nameservers", [])]

        registered = expires = registrar = registrant = None
        for event in data.get("events", []):
            action = event.get("eventAction")
            date   = (event.get("eventDate") or "")[:10]
            if action == "registration":
                registered = date
            elif action == "expiration":
                expires = date

        for entity in data.get("entities", []):
            roles = entity.get("roles", [])
            vcard = entity.get("vcardArray", [None, []])[1]
            name  = next((v[3] for v in vcard if v[0] == "fn"), None)
            if "registrar" in roles:
                registrar = name
            if "registrant" in roles:
                registrant = name

        return {
            "available":   available,
            "status":      statuses,
            "registered":  registered,
            "expires":     expires,
            "registrar":   registrar,
            "registrant":  registrant,
            "nameservers": nameservers,
            "source":      "rdap",
        }
    except Exception as exc:
        logger.warning("RDAP fallback failed for %s: %s", domain, exc)
        return None


def check_domain(domain: str) -> dict:
    """
    Full domain info lookup. Returns normalised dict.
    Keys: domain, available, status, nameservers, registered, expires,
          drop_date, registrar, registrant, source
    """
    if not domain.endswith(".fi"):
        domain = domain + ".fi"

    raw = _whois_fi(domain)
    if raw:
        info = _parse_whois_fi(raw)
        info["domain"] = domain
        return info

    # Fallback to RDAP
    info = _rdap_fallback(domain) or {"available": None, "source": "unknown"}
    info["domain"] = domain
    return info
