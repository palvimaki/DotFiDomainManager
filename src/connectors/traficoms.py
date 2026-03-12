"""
Traficom .fi domain registrar connector — EPP over mTLS.

Protocol: EPP (RFC 5730–5734) + Traficom extensions
Transport: TCP/TLS (mTLS) to epp.domain.fi:700
Auth: client X.509 certificate + EPP login/password

Quick reference:
  epp.domain.fi:700      — production EPP (mTLS + EPP login)
  das.domain.fi:715      — UDP DAS (fast availability, ~5min stale)

EPP framing (RFC 5734): 4-byte big-endian total frame length (includes the 4 bytes)
followed by UTF-8 XML body.

Session limits:
  max 30 commands/minute, 45h max session, 30min idle timeout, 4 concurrent sessions max.

PREREQUISITES (before this module works):
  1. Become a Traficom accredited registrar (contract with Traficom)
  2. Generate a client TLS certificate (RSA-2048 or better)
  3. Upload cert to Traficom portal, whitelist your server IP
  4. Set TRAFICOM_CERT_PATH + TRAFICOM_KEY_PATH in environment

Drop list: there is NO publicly downloadable .fi drop list file.
  Domains in pending-delete state show "Vapautuu rekisteröitäväksi" in WHOIS.
  An external dropcatch provider handles the time-critical catching.
  This connector provides the foundation for monitoring and registration.
"""
import logging
import os
import socket
import ssl
import struct
import textwrap
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Generator, Optional
from xml.etree import ElementTree as ET

from src.app.settings import settings

logger = logging.getLogger(__name__)

# ── Constants ──────────────────────────────────────────────────────────────────

EPP_HOST        = os.getenv("TRAFICOM_EPP_HOST", "epp.domain.fi")
EPP_PORT        = int(os.getenv("TRAFICOM_EPP_PORT", "700"))
EPP_TIMEOUT     = 30  # seconds

NS = {
    "epp":        "urn:ietf:params:xml:ns:epp-1.0",
    "domain":     "urn:ietf:params:xml:ns:domain-1.0",
    "contact":    "urn:ietf:params:xml:ns:contact-1.0",
    "host":       "urn:ietf:params:xml:ns:host-1.0",
    "domain_ext": "urn:ietf:params:xml:ns:domain-ext-1.0",
}

# Traficom registrar EPP login services
EPP_LOGIN_SVCS = textwrap.dedent("""\
    <svcs>
      <objURI>urn:ietf:params:xml:ns:domain-1.0</objURI>
      <objURI>urn:ietf:params:xml:ns:host-1.0</objURI>
      <objURI>urn:ietf:params:xml:ns:contact-1.0</objURI>
      <svcExtension>
        <extURI>urn:ietf:params:xml:ns:secDNS-1.1</extURI>
        <extURI>urn:ietf:params:xml:ns:domain-ext-1.0</extURI>
      </svcExtension>
    </svcs>""")


class TraficomError(Exception):
    pass


class EPPError(TraficomError):
    def __init__(self, code: str, msg: str):
        self.code = code
        self.msg  = msg
        super().__init__(f"EPP {code}: {msg}")


@dataclass
class RegisterResult:
    domain:   str
    handle:   str
    success:  bool
    message:  str = ""
    cr_date:  Optional[str] = None
    ex_date:  Optional[str] = None


@dataclass
class DomainInfo:
    domain:        str
    status:        str
    registrar:     str
    nameservers:   list[str] = field(default_factory=list)
    registered_at: Optional[str] = None
    expires_at:    Optional[str] = None
    auto_renew:    bool = False


# ── EPP framing ───────────────────────────────────────────────────────────────

def _pack(xml: str) -> bytes:
    body = xml.encode("utf-8")
    length = len(body) + 4
    return struct.pack(">I", length) + body


def _read_frame(sock: ssl.SSLSocket) -> str:
    header = _recvall(sock, 4)
    length = struct.unpack(">I", header)[0]
    body   = _recvall(sock, length - 4)
    return body.decode("utf-8")


def _recvall(sock: ssl.SSLSocket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise TraficomError("EPP connection closed unexpectedly")
        buf += chunk
    return buf


def _clTRID() -> str:
    return f"DOTFI-{uuid.uuid4().hex[:12].upper()}"


# ── TLS connection ─────────────────────────────────────────────────────────────

def _build_ssl_context() -> ssl.SSLContext:
    cert_path = os.getenv("TRAFICOM_CERT_PATH", "")
    key_path  = os.getenv("TRAFICOM_KEY_PATH",  "")
    if not cert_path or not key_path:
        raise TraficomError(
            "TRAFICOM_CERT_PATH and TRAFICOM_KEY_PATH must be set. "
            "Generate a client cert, upload to Traficom portal, and whitelist your IP."
        )
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_cert_chain(certfile=cert_path, keyfile=key_path)
    ctx.load_default_certs()
    ctx.check_hostname = True
    ctx.verify_mode    = ssl.CERT_REQUIRED
    return ctx


@contextmanager
def _epp_session() -> Generator[ssl.SSLSocket, None, None]:
    """Open mTLS connection, read greeting, login, yield socket, logout."""
    if not settings.traficom_epp_pass:
        raise TraficomError("TRAFICOM_API_TOKEN (EPP password) not set")

    ctx = _build_ssl_context()
    raw = socket.create_connection((EPP_HOST, EPP_PORT), timeout=EPP_TIMEOUT)
    sock = ctx.wrap_socket(raw, server_hostname=EPP_HOST)

    try:
        # Read greeting
        _read_frame(sock)

        # Login
        login_xml = f"""\
<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<epp xmlns="urn:ietf:params:xml:ns:epp-1.0">
  <command>
    <login>
      <clID>{settings.traficom_registrar_handle}</clID>
      <pw>{settings.traficom_epp_pass}</pw>
      <options><version>1.0</version><lang>en</lang></options>
      {EPP_LOGIN_SVCS}
    </login>
    <clTRID>{_clTRID()}</clTRID>
  </command>
</epp>"""
        sock.sendall(_pack(login_xml))
        resp = _parse_response(_read_frame(sock))
        if resp["code"] not in ("1000", "1001"):
            raise EPPError(resp["code"], resp["msg"])

        yield sock

    finally:
        try:
            logout_xml = (
                f'<?xml version="1.0" encoding="UTF-8" standalone="no"?>'
                f'<epp xmlns="urn:ietf:params:xml:ns:epp-1.0"><command>'
                f'<logout/><clTRID>{_clTRID()}</clTRID></command></epp>'
            )
            sock.sendall(_pack(logout_xml))
            _read_frame(sock)
        except Exception:
            pass
        sock.close()


def _send_command(sock: ssl.SSLSocket, xml: str) -> dict:
    sock.sendall(_pack(xml))
    return _parse_response(_read_frame(sock))


def _parse_response(xml_str: str) -> dict:
    root = ET.fromstring(xml_str)
    ns   = "urn:ietf:params:xml:ns:epp-1.0"
    result_el = root.find(f".//{{{ns}}}result")
    code = result_el.get("code", "0") if result_el is not None else "0"
    msg_el = root.find(f".//{{{ns}}}msg") if result_el is not None else None
    msg  = msg_el.text or "" if msg_el is not None else ""
    return {"code": code, "msg": msg, "root": root, "raw": xml_str}


# ── Public API ────────────────────────────────────────────────────────────────

def check_available(domain: str) -> Optional[bool]:
    """
    Check domain availability via EPP check command.
    Returns True=available, False=taken, None=error.
    """
    if not domain.endswith(".fi"):
        domain += ".fi"
    xml = f"""\
<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<epp xmlns="urn:ietf:params:xml:ns:epp-1.0">
  <command>
    <check>
      <domain:check xmlns:domain="urn:ietf:params:xml:ns:domain-1.0">
        <domain:name>{domain}</domain:name>
      </domain:check>
    </check>
    <clTRID>{_clTRID()}</clTRID>
  </command>
</epp>"""
    try:
        with _epp_session() as sock:
            resp = _send_command(sock, xml)
    except TraficomError as exc:
        logger.warning("EPP check failed for %s: %s", domain, exc)
        return None

    root = resp["root"]
    cd = root.find(".//{urn:ietf:params:xml:ns:domain-1.0}cd")
    if cd is not None:
        name_el = cd.find("{urn:ietf:params:xml:ns:domain-1.0}name")
        if name_el is not None:
            return name_el.get("avail") == "1"
    return None


def get_domain_info(domain: str) -> Optional[DomainInfo]:
    if not domain.endswith(".fi"):
        domain += ".fi"
    xml = f"""\
<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<epp xmlns="urn:ietf:params:xml:ns:epp-1.0">
  <command>
    <info>
      <domain:info xmlns:domain="urn:ietf:params:xml:ns:domain-1.0">
        <domain:name hosts="all">{domain}</domain:name>
      </domain:info>
    </info>
    <clTRID>{_clTRID()}</clTRID>
  </command>
</epp>"""
    try:
        with _epp_session() as sock:
            resp = _send_command(sock, xml)
    except TraficomError as exc:
        logger.warning("EPP info failed for %s: %s", domain, exc)
        return None

    if resp["code"] not in ("1000", "1001"):
        return None

    root = resp["root"]
    dn = "urn:ietf:params:xml:ns:domain-1.0"
    ns_list = [el.text for el in root.findall(f".//{{{dn}}}hostObj") if el.text]
    status_els = root.findall(f".//{{{dn}}}status")
    status_s = ", ".join(el.get("s", "") for el in status_els)
    cr_el = root.find(f".//{{{dn}}}crDate")
    ex_el = root.find(f".//{{{dn}}}exDate")
    cl_el = root.find(f".//{{{dn}}}clID")

    return DomainInfo(
        domain=domain,
        status=status_s,
        registrar=cl_el.text if cl_el is not None else "",
        nameservers=ns_list,
        registered_at=cr_el.text if cr_el is not None else None,
        expires_at=ex_el.text if ex_el is not None else None,
    )


def register_domain(domain: str, years: int = 1) -> RegisterResult:
    """
    Register a .fi domain via EPP.
    Uses the registrar's default registrant contact (set TRAFICOM_REGISTRAR_HANDLE).

    Note: A pre-existing registrant contact ID is required. The first time,
    create a contact via create_contact() and store the returned ID.
    Then set TRAFICOM_REGISTRANT_CONTACT_ID in your environment.
    """
    if not domain.endswith(".fi"):
        domain += ".fi"
    sld = domain.removesuffix(".fi")

    registrant_contact = os.getenv("TRAFICOM_REGISTRANT_CONTACT_ID", "")
    if not registrant_contact:
        raise TraficomError(
            "TRAFICOM_REGISTRANT_CONTACT_ID not set. "
            "Create a registrant contact via create_contact() first."
        )

    # Cloudflare nameservers — set CF_NS_1 and CF_NS_2 in .env
    # These are account-specific and assigned when you create your first CF zone.
    cf_ns_1 = os.getenv("CF_NS_1", "")
    cf_ns_2 = os.getenv("CF_NS_2", "")

    auth_pw = f"Dotfi{uuid.uuid4().hex[:8]}!"  # meets complexity requirements

    xml = f"""\
<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<epp xmlns="urn:ietf:params:xml:ns:epp-1.0">
  <command>
    <create>
      <domain:create xmlns:domain="urn:ietf:params:xml:ns:domain-1.0">
        <domain:name>{domain}</domain:name>
        <domain:period unit="y">{years}</domain:period>
        <domain:ns>
          <domain:hostObj>{cf_ns_1}</domain:hostObj>
          <domain:hostObj>{cf_ns_2}</domain:hostObj>
        </domain:ns>
        <domain:registrant>{registrant_contact}</domain:registrant>
        <domain:authInfo>
          <domain:pw>{auth_pw}</domain:pw>
        </domain:authInfo>
      </domain:create>
    </create>
    <clTRID>{_clTRID()}</clTRID>
  </command>
</epp>"""

    try:
        with _epp_session() as sock:
            resp = _send_command(sock, xml)
    except TraficomError as exc:
        return RegisterResult(domain=domain, handle="", success=False, message=str(exc))

    if resp["code"] == "1000":
        root = resp["root"]
        dn = "urn:ietf:params:xml:ns:domain-1.0"
        cr_el = root.find(f".//{{{dn}}}crDate")
        ex_el = root.find(f".//{{{dn}}}exDate")
        return RegisterResult(
            domain=domain, handle=sld, success=True,
            message="Registered successfully",
            cr_date=cr_el.text if cr_el is not None else None,
            ex_date=ex_el.text if ex_el is not None else None,
        )
    return RegisterResult(domain=domain, handle="", success=False,
                          message=f"EPP {resp['code']}: {resp['msg']}")


def set_nameservers(domain: str, nameservers: list[str]) -> bool:
    """Update nameservers via EPP domain:update."""
    if not domain.endswith(".fi"):
        domain += ".fi"

    info = get_domain_info(domain)
    current_ns = info.nameservers if info else []

    to_add = [ns for ns in nameservers if ns not in current_ns]
    to_rem = [ns for ns in current_ns if ns not in nameservers]

    if not to_add and not to_rem:
        logger.info("NS already correct for %s", domain)
        return True

    add_block = "".join(f"<domain:hostObj>{ns}</domain:hostObj>" for ns in to_add)
    rem_block = "".join(f"<domain:hostObj>{ns}</domain:hostObj>" for ns in to_rem)

    add_section = f"<domain:add><domain:ns>{add_block}</domain:ns></domain:add>" if to_add else ""
    rem_section = f"<domain:rem><domain:ns>{rem_block}</domain:ns></domain:rem>" if to_rem else ""

    xml = f"""\
<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<epp xmlns="urn:ietf:params:xml:ns:epp-1.0">
  <command>
    <update>
      <domain:update xmlns:domain="urn:ietf:params:xml:ns:domain-1.0">
        <domain:name>{domain}</domain:name>
        {add_section}
        {rem_section}
      </domain:update>
    </update>
    <clTRID>{_clTRID()}</clTRID>
  </command>
</epp>"""

    try:
        with _epp_session() as sock:
            resp = _send_command(sock, xml)
        return resp["code"] in ("1000", "1001")
    except TraficomError as exc:
        logger.error("EPP set_nameservers failed for %s: %s", domain, exc)
        return False


@dataclass
class DropRecord:
    """One domain from the Traficom OData drop feed."""
    name:    str            # SLD without .fi
    drop_at: datetime       # exact LastValidityDate (tz-aware)
    state:   str            # "Registered" etc.
    holder:  str            # registrant name
    org_id:  str            # business ID (Finnish: "1234567-8", or foreign)


ODATA_URL  = "https://odata.domain.fi/v4/odata/domains"
ODATA_FIELDS = "Name,State,LastValidityDate,OrganizationId,Holder"
ODATA_PAGE = 100   # API silently caps at 100 per page


def _add_months(dt: datetime, months: int) -> datetime:
    """Add a number of calendar months to a datetime (handles month-end edge cases)."""
    import calendar as _cal
    month = dt.month + months
    year  = dt.year + (month - 1) // 12
    month = ((month - 1) % 12) + 1
    max_day = _cal.monthrange(year, month)[1]
    return dt.replace(year=year, month=month, day=min(dt.day, max_day))


def fetch_odata_drops(window_days: int = 30) -> list[DropRecord]:
    """
    Fetch all .fi domains whose LastValidityDate falls within the next
    *window_days* days using the Traficom OData API.

    The API is public (no auth) and returns all registered domains ordered
    by LastValidityDate.  LastValidityDate is the exact second a domain
    becomes available for re-registration.

    Endpoint: https://odata.domain.fi/v4/odata/domains
    Typical 30-day yield: ~12 000 domains.
    """
    import httpx

    # Anchor to today's UTC midnight so the window is stable regardless of run time.
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    # LastValidityDate = expiry date. Actual drop = expiry + 1 calendar month.
    # fetch_start: exactly 1 month ago → covers domains dropping today onwards.
    # fetch_end:   today + window_days + 2 days, then subtract 1 month → ensures
    #              today's LastValidityDate timestamps (any Finnish-tz hour) are
    #              fully included and we cover the full drop window.
    fetch_start = _add_months(today, -1)
    fetch_end   = _add_months(today + timedelta(days=window_days + 2), -1)

    # OData $filter uses ISO 8601 without tz suffix (API interprets as UTC)
    def _fmt(dt: datetime) -> str:
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    filter_expr = (
        f"LastValidityDate ge {_fmt(fetch_start)} "
        f"and LastValidityDate lt {_fmt(fetch_end)}"
    )

    records: list[DropRecord] = []
    skip = 0

    with httpx.Client(timeout=60) as client:
        while True:
            resp = client.get(
                ODATA_URL,
                params={
                    "$select":  ODATA_FIELDS,
                    "$orderby": "LastValidityDate",
                    "$filter":  filter_expr,
                    "$top":     ODATA_PAGE,
                    "$skip":    skip,
                },
            )
            resp.raise_for_status()
            items = resp.json().get("value", [])
            if not items:
                break

            for item in items:
                raw_dt = item.get("LastValidityDate", "")
                try:
                    drop_at = datetime.fromisoformat(raw_dt)
                except (ValueError, TypeError):
                    continue
                records.append(DropRecord(
                    name    = item["Name"].lower(),
                    drop_at = drop_at,
                    state   = item.get("State") or "",
                    holder  = item.get("Holder") or "",
                    org_id  = item.get("OrganizationId") or "",
                ))

            skip += ODATA_PAGE

    logger.info("fetch_odata_drops: %d records for next %d days", len(records), window_days)
    return records


# ── DAS — fast UDP availability check ────────────────────────────────────────

def das_check(domain: str, timeout: float = 3.0) -> Optional[bool]:
    """
    Fast UDP availability check via DAS (das.domain.fi:715).
    Returns True=available, False=taken (active), None=error/unknown.
    Note: DAS database is ~5 minutes stale. Use EPP check for authoritative result.
    """
    if not domain.endswith(".fi"):
        domain += ".fi"

    request_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<iris1:request xmlns:iris1="urn:ietf:params:xml:ns:iris1">'
        '<iris1:searchSet>'
        f'<iris1:lookupEntity registryType="dchk1" entityClass="domain-name" entityName="{domain}"/>'
        '</iris1:searchSet>'
        '</iris1:request>'
    )
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(timeout)
        sock.sendto(request_xml.encode("utf-8"), ("das.domain.fi", 715))
        data, _ = sock.recvfrom(4096)
        sock.close()
        response = data.decode("utf-8")
        if "<available" in response:
            return True
        if "<active" in response:
            return False
        return None
    except Exception as exc:
        logger.debug("DAS check failed for %s: %s", domain, exc)
        return None
