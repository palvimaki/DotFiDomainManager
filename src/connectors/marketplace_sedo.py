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
from typing import Optional
from xml.etree import ElementTree as ET

import httpx

from src.app.settings import settings
from src.connectors.marketplace_base import (
    Listing, MarketplaceBase, MarketplaceError, register_marketplace,
)

logger = logging.getLogger(__name__)

SEDO_ENDPOINT = "https://api.sedo.com/api/v1/"
SEDO_NS       = "urn:SedoInterface"

# Currency codes
EUR = 0
USD = 1
GBP = 2

_CURRENCY_MAP = {0: "EUR", 1: "USD", 2: "GBP"}


class SedoError(MarketplaceError):
    pass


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
    fault = root.find(".//{http://schemas.xmlsoap.org/soap/envelope/}Fault")
    if fault is not None:
        code   = _text(fault, "faultcode")
        string = _text(fault, "faultstring")
        raise SedoError(f"SOAP fault {code}: {string}")
    sedofault = root.find(".//SEDOFAULT")
    if sedofault is not None:
        code   = _text(sedofault, "faultcode")
        string = _text(sedofault, "faultstring")
        raise SedoError(f"Sedo fault {code}: {string}")
    return root


def _text(el: ET.Element, tag: str) -> str:
    child = el.find(tag)
    return child.text or "" if child is not None else ""


def _parse_domain_results(root: ET.Element) -> list[dict]:
    results = []
    for item in root.findall(".//item"):
        results.append({
            "domain":  _text(item, "domainname"),
            "status":  _text(item, "statusvalue") or _text(item, "status"),
            "message": _text(item, "statusmessage") or _text(item, "message"),
        })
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


def _ensure_tld(domain: str) -> str:
    if not domain.endswith(".fi"):
        domain += ".fi"
    return domain


# ── Connector ─────────────────────────────────────────────────────────────────

@register_marketplace
class SedoMarketplace(MarketplaceBase):
    name = "sedo"

    def is_configured(self) -> bool:
        return bool(settings.sedo_partner_id and settings.sedo_sign_key)

    def list_domain(
        self,
        domain: str,
        price: float,
        *,
        min_price: Optional[float] = None,
        fixed_price: bool = False,
        currency: str = "EUR",
    ) -> Listing:
        domain = _ensure_tld(domain)
        p  = price
        mp = min_price or settings.sedo_default_min_price_eur

        body = f"""\
<domainlist SOAP-ENC:arrayType="ns:domainentry[1]" xsi:type="SOAP-ENC:Array">
  {_domain_entry(domain, p, mp, fixed=fixed_price)}
</domainlist>"""

        root    = _post("DomainInsert", body)
        results = _parse_domain_results(root)
        r       = results[0] if results else {"domain": domain, "status": "unknown", "message": ""}

        if r["status"].lower() not in ("ok", "success", "1"):
            raise SedoError(f"DomainInsert failed for {domain}: {r['status']} {r['message']}")

        logger.info("Sedo: listed %s at EUR %.0f (min EUR %.0f)", domain, p, mp)
        return Listing(
            domain=domain, marketplace="sedo", price=p,
            min_price=mp, fixed_price=fixed_price,
            url=f"https://sedo.com/search/details/?domain={domain}",
            raw=r,
        )

    def update_listing(
        self,
        domain: str,
        price: float,
        *,
        min_price: Optional[float] = None,
        fixed_price: bool = False,
    ) -> Listing:
        domain = _ensure_tld(domain)
        mp = min_price or settings.sedo_default_min_price_eur

        body = f"""\
<domainlist SOAP-ENC:arrayType="ns:domainentry[1]" xsi:type="SOAP-ENC:Array">
  {_domain_entry(domain, price, mp, fixed=fixed_price)}
</domainlist>"""

        root    = _post("DomainEdit", body)
        results = _parse_domain_results(root)
        r       = results[0] if results else {"domain": domain, "status": "unknown", "message": ""}

        if r["status"].lower() not in ("ok", "success", "1"):
            raise SedoError(f"DomainEdit failed for {domain}: {r['status']} {r['message']}")

        logger.info("Sedo: updated %s -> EUR %.0f", domain, price)
        return Listing(
            domain=domain, marketplace="sedo", price=price,
            min_price=mp, fixed_price=fixed_price,
            url=f"https://sedo.com/search/details/?domain={domain}",
            raw=r,
        )

    def remove_listing(self, domain: str) -> None:
        domain = _ensure_tld(domain)
        body = f"""\
<domainlist SOAP-ENC:arrayType="xsd:string[1]" xsi:type="SOAP-ENC:Array">
  <item xsi:type="xsd:string">{domain}</item>
</domainlist>"""

        _post("DomainDelete", body)
        logger.info("Sedo: removed %s", domain)

    def get_listing(self, domain: str) -> Optional[Listing]:
        domain = _ensure_tld(domain)
        all_listings = self.get_all_listings()
        for listing in all_listings:
            if listing.domain == domain:
                return listing
        return None

    def get_all_listings(self) -> list[Listing]:
        root    = _post("DomainList", "")
        results = []
        for item in root.findall(".//item"):
            d = _text(item, "domainname")
            if not d:
                continue
            results.append(Listing(
                domain=d,
                marketplace="sedo",
                price=float(_text(item, "price") or 0),
                min_price=float(_text(item, "minprice") or 0),
                status="active",
                url=f"https://sedo.com/search/details/?domain={d}",
            ))
        logger.info("Sedo: account has %d domains", len(results))
        return results


# ── Legacy convenience functions (backwards compatible) ───────────────────────

def add_domain(domain: str, price: Optional[float] = None,
               min_price: Optional[float] = None, fixed: bool = False,
               language: str = "fi") -> Listing:
    mp = SedoMarketplace()
    p = price or settings.sedo_default_price_eur
    return mp.list_domain(domain, p, min_price=min_price, fixed_price=fixed)


def update_price(domain: str, price: float,
                 min_price: Optional[float] = None, fixed: bool = False) -> Listing:
    return SedoMarketplace().update_listing(domain, price, min_price=min_price, fixed_price=fixed)


def remove_domain(domain: str) -> None:
    SedoMarketplace().remove_listing(domain)


def list_domains() -> list[str]:
    return [l.domain for l in SedoMarketplace().get_all_listings()]
