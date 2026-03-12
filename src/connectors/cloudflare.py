"""
Cloudflare connector — zone management and DNS template application.

DNS template (doc 06):
  @    A     <VPS_IP>   proxied=true
  www  CNAME @          proxied=true
"""
import logging
from typing import Optional

import httpx

from src.app.settings import settings

logger = logging.getLogger(__name__)

CF_BASE = "https://api.cloudflare.com/client/v4"

# Cloudflare free-plan nameservers assigned per zone — these are illustrative;
# the actual pair is returned in the zone creation response and must be set
# on the domain at the registrar.
DEFAULT_TTL = 1  # Cloudflare proxied records ignore TTL; 1 = "auto"


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {settings.cloudflare_api_token}",
        "Content-Type": "application/json",
    }


def _raise(resp: httpx.Response, action: str) -> None:
    if not resp.is_success:
        logger.error("CF %s failed %s: %s", action, resp.status_code, resp.text[:300])
        resp.raise_for_status()
    body = resp.json()
    if not body.get("success"):
        errors = body.get("errors", [])
        raise RuntimeError(f"CF {action} errors: {errors}")


# ── Zones ─────────────────────────────────────────────────────────────────────

def get_zone_id(domain: str) -> Optional[str]:
    """Return existing zone ID for domain, or None."""
    with httpx.Client() as client:
        resp = client.get(
            f"{CF_BASE}/zones",
            headers=_headers(),
            params={"name": domain, "account.id": settings.cloudflare_account_id},
        )
    _raise(resp, "zones.get")
    zones = resp.json()["result"]
    return zones[0]["id"] if zones else None


def ensure_zone(domain: str) -> dict:
    """
    Create CF zone for domain if it does not exist.
    Returns dict with: zone_id, name_servers, already_existed.
    """
    existing = get_zone_id(domain)
    if existing:
        logger.info("CF zone already exists for %s: %s", domain, existing)
        # Fetch nameservers for the existing zone
        with httpx.Client() as client:
            resp = client.get(f"{CF_BASE}/zones/{existing}", headers=_headers())
        _raise(resp, "zones.get_single")
        zone = resp.json()["result"]
        return {
            "zone_id": existing,
            "name_servers": zone.get("name_servers", []),
            "already_existed": True,
        }

    with httpx.Client() as client:
        resp = client.post(
            f"{CF_BASE}/zones",
            headers=_headers(),
            json={
                "name": domain,
                "account": {"id": settings.cloudflare_account_id},
                "jump_start": False,
            },
        )
    _raise(resp, "zones.post")
    zone = resp.json()["result"]
    logger.info("CF zone created for %s: %s", domain, zone["id"])
    return {
        "zone_id": zone["id"],
        "name_servers": zone.get("name_servers", []),
        "already_existed": False,
    }


def delete_zone(zone_id: str) -> None:
    with httpx.Client() as client:
        resp = client.delete(f"{CF_BASE}/zones/{zone_id}", headers=_headers())
    _raise(resp, "zones.delete")
    logger.info("CF zone deleted: %s", zone_id)


# ── DNS records ───────────────────────────────────────────────────────────────

def list_dns_records(zone_id: str) -> list[dict]:
    records = []
    page = 1
    with httpx.Client() as client:
        while True:
            resp = client.get(
                f"{CF_BASE}/zones/{zone_id}/dns_records",
                headers=_headers(),
                params={"per_page": 100, "page": page},
            )
            _raise(resp, "dns_records.list")
            body = resp.json()
            records.extend(body["result"])
            info = body["result_info"]
            if info["page"] >= info["total_pages"]:
                break
            page += 1
    return records


def _upsert_record(zone_id: str, desired: dict, existing: list[dict]) -> str:
    """Create or update a DNS record. Returns 'created' | 'updated' | 'ok'."""
    match = next(
        (r for r in existing if r["type"] == desired["type"] and r["name"] == desired["name"]),
        None,
    )
    with httpx.Client() as client:
        if match is None:
            resp = client.post(
                f"{CF_BASE}/zones/{zone_id}/dns_records",
                headers=_headers(),
                json=desired,
            )
            _raise(resp, "dns_records.post")
            return "created"
        # Check if update needed
        if (match.get("content") != desired.get("content")
                or match.get("proxied") != desired.get("proxied")):
            resp = client.put(
                f"{CF_BASE}/zones/{zone_id}/dns_records/{match['id']}",
                headers=_headers(),
                json=desired,
            )
            _raise(resp, "dns_records.put")
            return "updated"
    return "ok"


def apply_dns_template(zone_id: str, vps_ip: Optional[str] = None) -> dict:
    """
    Apply the standard DNS template (idempotent).
    Returns dict of record -> action taken.
    """
    ip = vps_ip or settings.vps_origin_ip
    if not ip:
        raise ValueError("vps_origin_ip not set in settings")

    # Get the zone name for CNAME target
    with httpx.Client() as client:
        resp = client.get(f"{CF_BASE}/zones/{zone_id}", headers=_headers())
    _raise(resp, "zones.get_single")
    zone_name = resp.json()["result"]["name"]

    existing = list_dns_records(zone_id)

    template = [
        {"type": "A",     "name": zone_name, "content": ip,        "proxied": True, "ttl": DEFAULT_TTL},
        {"type": "CNAME", "name": "www",     "content": zone_name, "proxied": True, "ttl": DEFAULT_TTL},
    ]

    results = {}
    for record in template:
        action = _upsert_record(zone_id, record, existing)
        key = f"{record['type']} {record['name']}"
        results[key] = action
        logger.info("CF dns %s %s %s → %s", zone_id, record["type"], record["name"], action)

    return results


# ── Audit / drift detection ───────────────────────────────────────────────────

def audit_template(zone_id: str, vps_ip: Optional[str] = None) -> dict:
    """
    Check whether the zone's DNS records match the template.
    Returns dict: { "ok": bool, "drift": [ {type, name, expected, actual} ] }
    """
    ip = vps_ip or settings.vps_origin_ip
    with httpx.Client() as client:
        resp = client.get(f"{CF_BASE}/zones/{zone_id}", headers=_headers())
    _raise(resp, "zones.get_single")
    zone_name = resp.json()["result"]["name"]

    existing = {(r["type"], r["name"]): r for r in list_dns_records(zone_id)}

    expected = [
        {"type": "A",     "name": zone_name, "content": ip,        "proxied": True},
        {"type": "CNAME", "name": f"www.{zone_name}", "content": zone_name, "proxied": True},
    ]

    drift = []
    for want in expected:
        key = (want["type"], want["name"])
        actual = existing.get(key)
        if actual is None:
            drift.append({"type": want["type"], "name": want["name"],
                          "expected": want["content"], "actual": None})
        elif actual["content"] != want["content"] or actual.get("proxied") != want["proxied"]:
            drift.append({"type": want["type"], "name": want["name"],
                          "expected": want["content"], "actual": actual["content"],
                          "proxied_expected": want["proxied"], "proxied_actual": actual.get("proxied")})

    return {"ok": len(drift) == 0, "drift": drift}
