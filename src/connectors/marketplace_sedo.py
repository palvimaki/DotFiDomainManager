"""
Sedo domain marketplace connector.

Protocol: SOAP 1.1, RPC/ENCODED  (urn:SedoInterface)
Endpoint: https://api.sedo.com/api/v1/

Auth params are passed as function-level parameters in the SOAP body.
Requires Partner ID + Sign Key from Sedo partner programme.
Contact support@sedo.com to apply.

Environment variables (set in .env):
  SEDO_USERNAME
  SEDO_PASSWORD
  SEDO_PARTNER_ID
  SEDO_SIGN_KEY
  SEDO_DEFAULT_PRICE_EUR    (default asking price for new listings, e.g. 490)
  SEDO_DEFAULT_MIN_PRICE_EUR (minimum offer price, e.g. 99)
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional
from xml.etree import ElementTree as ET

import httpx

from src.app.settings import settings

logger = logging.getLogger(__name__)

SEDO_ENDPOINT = "https://api.sedo.com/api/v1/"
SEDO_NS       = "urn:SedoInterface"

# Currency codes
EUR = 0
USD = 1
GBP = 2


class SedoError(Exception):
    pass


@dataclass
class SedoDomainStatus:
    domain:  str
    status:  str   # "ok" or error description
    message: str


# ── SOAP helpers ──────────────────────────────────────────────────────────────

def _auth_params() -> str:
    return (
        f'<username xsi:type="xsd:string">{settings.sedo_username}</username>'
        f'<password xsi:type="xsd:string">{settings.sedo_password}</password>'
        f'<partnerid xsi:type="xsd:string">{settings.sedo_partner_id}</partnerid>'
        f'<signkey xsi:type="xsd:string">{settings.sedo_sign_key}</signkey>'
    )


def _envelope(method: str, body_inner: str) -> str:
    return f"""\
<?xml version="1.0" encoding="UTF-8"?>
<SOAP-ENV:Envelope
  xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/"
  xmlns:SOAP-ENC="http://schemas.xmlsoap.org/soap/encoding/"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xmlns:xsd="http://www.w3.org/2001/XMLSchema"
  xmlns:ns="{SEDO_NS}">
  <SOAP-ENV:Body SOAP-ENV:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">
    <ns:{method}>
      {_auth_params()}
      {body_inner}
    </ns:{method}>
  </SOAP-ENV:Body>
</SOAP-ENV:Envelope>"""


def _post(method: str, body_inner: str) -> ET.Element:
    xml = _envelope(method, body_inner)
    try:
        resp = httpx.post(
            SEDO_ENDPOINT,
            content=xml.encode("utf-8"),
            headers={
                "Content-Type": "text/xml; charset=utf-8",
                "SOAPAction":   f'"{SEDO_NS}#{method}"',
            },
            timeout=30,
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise SedoError(f"HTTP error calling {method}: {exc}") from exc

    root = ET.fromstring(resp.text)
    # Check for SOAP fault
    fault = root.find(".//{http://schemas.xmlsoap.org/soap/envelope/}Fault")
    if fault is not None:
        code   = _text(fault, "faultcode")
        string = _text(fault, "faultstring")
        raise SedoError(f"SOAP fault {code}: {string}")
    # Check for SEDOFAULT
    sedofault = root.find(".//SEDOFAULT")
    if sedofault is not None:
        code   = _text(sedofault, "faultcode")
        string = _text(sedofault, "faultstring")
        raise SedoError(f"Sedo fault {code}: {string}")
    return root


def _text(el: ET.Element, tag: str) -> str:
    child = el.find(tag)
    return child.text or "" if child is not None else ""


def _parse_domain_results(root: ET.Element) -> list[SedoDomainStatus]:
    results = []
    for item in root.findall(".//item"):
        domain  = _text(item, "domainname")
        status  = _text(item, "statusvalue") or _text(item, "status")
        message = _text(item, "statusmessage") or _text(item, "message")
        results.append(SedoDomainStatus(domain=domain, status=status, message=message))
    return results


# ── Domain entry XML ──────────────────────────────────────────────────────────

def _domain_entry(
    domain:     str,
    price:      float,
    min_price:  float,
    currency:   int  = EUR,
    fixed:      bool = False,
    for_sale:   bool = True,
    language:   str  = "fi",
) -> str:
    return f"""\
<item xsi:type="ns:domainentry">
  <domainname xsi:type="xsd:string">{domain}</domainname>
  <currency xsi:type="xsd:int">{currency}</currency>
  <price xsi:type="xsd:double">{price:.2f}</price>
  <minprice xsi:type="xsd:double">{min_price:.2f}</minprice>
  <fixedprice xsi:type="xsd:int">{1 if fixed else 0}</fixedprice>
  <forsale xsi:type="xsd:int">{1 if for_sale else 0}</forsale>
  <language xsi:type="xsd:string">{language}</language>
</item>"""


# ── Public API ────────────────────────────────────────────────────────────────

def _check_configured() -> None:
    if not settings.sedo_partner_id or not settings.sedo_sign_key:
        raise SedoError(
            "SEDO_PARTNER_ID and SEDO_SIGN_KEY are not set. "
            "Apply to the Sedo partner programme to get credentials."
        )


def add_domain(
    domain:    str,
    price:     Optional[float] = None,
    min_price: Optional[float] = None,
    fixed:     bool  = False,
    language:  str   = "fi",
) -> SedoDomainStatus:
    """
    List a domain for sale on Sedo. Uses SEDO_DEFAULT_PRICE_EUR if price not given.
    """
    _check_configured()
    if not domain.endswith(".fi"):
        domain += ".fi"
    p   = price     or settings.sedo_default_price_eur
    mp  = min_price or settings.sedo_default_min_price_eur

    body = f"""\
<domainlist SOAP-ENC:arrayType="ns:domainentry[1]" xsi:type="SOAP-ENC:Array">
  {_domain_entry(domain, p, mp, fixed=fixed, language=language)}
</domainlist>"""

    root    = _post("DomainInsert", body)
    results = _parse_domain_results(root)
    result  = results[0] if results else SedoDomainStatus(domain=domain, status="unknown", message="")

    if result.status.lower() not in ("ok", "success", "1"):
        raise SedoError(f"DomainInsert failed for {domain}: {result.status} {result.message}")

    logger.info("Sedo: listed %s at €%.0f (min €%.0f)", domain, p, mp)
    return result


def update_price(
    domain:    str,
    price:     float,
    min_price: Optional[float] = None,
    fixed:     bool = False,
) -> SedoDomainStatus:
    """Update the asking price for an existing Sedo listing."""
    _check_configured()
    if not domain.endswith(".fi"):
        domain += ".fi"
    mp = min_price or settings.sedo_default_min_price_eur

    body = f"""\
<domainlist SOAP-ENC:arrayType="ns:domainentry[1]" xsi:type="SOAP-ENC:Array">
  {_domain_entry(domain, price, mp, fixed=fixed)}
</domainlist>"""

    root    = _post("DomainEdit", body)
    results = _parse_domain_results(root)
    result  = results[0] if results else SedoDomainStatus(domain=domain, status="unknown", message="")

    if result.status.lower() not in ("ok", "success", "1"):
        raise SedoError(f"DomainEdit failed for {domain}: {result.status} {result.message}")

    logger.info("Sedo: updated %s → €%.0f", domain, price)
    return result


def remove_domain(domain: str) -> SedoDomainStatus:
    """Remove a domain from Sedo listing."""
    _check_configured()
    if not domain.endswith(".fi"):
        domain += ".fi"

    body = f"""\
<domainlist SOAP-ENC:arrayType="xsd:string[1]" xsi:type="SOAP-ENC:Array">
  <item xsi:type="xsd:string">{domain}</item>
</domainlist>"""

    root    = _post("DomainDelete", body)
    results = _parse_domain_results(root)
    result  = results[0] if results else SedoDomainStatus(domain=domain, status="unknown", message="")

    logger.info("Sedo: removed %s", domain)
    return result


def list_domains() -> list[str]:
    """Return all domain names currently in the Sedo account."""
    _check_configured()
    root    = _post("DomainList", "")
    domains = [_text(item, "domainname") for item in root.findall(".//item")]
    logger.info("Sedo: account has %d domains", len(domains))
    return [d for d in domains if d]
