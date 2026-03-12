"""
Tests for the Cloudflare DNS template audit and apply logic.

Uses unittest.mock to avoid real HTTP calls.
"""
from unittest.mock import MagicMock, patch
import pytest

# Skip entire module if httpx (required by cloudflare connector) is not installed
httpx = pytest.importorskip("httpx", reason="httpx not installed; run: pip install httpx")


# ── Helpers ────────────────────────────────────────────────────────────────────

def _mock_zone_response(zone_name: str) -> MagicMock:
    """Mock a successful GET /zones/{id} response."""
    resp = MagicMock()
    resp.is_success = True
    resp.json.return_value = {
        "success": True,
        "result": {
            "id": "abc123",
            "name": zone_name,
            "name_servers": ["bob.ns.cloudflare.com", "diana.ns.cloudflare.com"],
        },
    }
    return resp


def _mock_dns_records(records: list[dict]) -> MagicMock:
    """Mock a successful GET /zones/{id}/dns_records response."""
    resp = MagicMock()
    resp.is_success = True
    resp.json.return_value = {
        "success": True,
        "result": records,
        "result_info": {"page": 1, "total_pages": 1},
    }
    return resp


def _mock_zones_list(zone_id: str, zone_name: str) -> MagicMock:
    resp = MagicMock()
    resp.is_success = True
    resp.json.return_value = {
        "success": True,
        "result": [{"id": zone_id, "name": zone_name, "name_servers": ["ns1.cf.com"]}],
    }
    return resp


def _a_record(name: str, content: str, proxied: bool = True) -> dict:
    return {"id": "r1", "type": "A", "name": name, "content": content, "proxied": proxied, "ttl": 1}


def _cname_record(name: str, content: str, proxied: bool = True) -> dict:
    return {"id": "r2", "type": "CNAME", "name": name, "content": content, "proxied": proxied, "ttl": 1}


# ── audit_template: no drift ───────────────────────────────────────────────────

def test_audit_no_drift(monkeypatch):
    """When DNS records match template exactly, audit should return ok=True."""
    import src.connectors.cloudflare as cf

    monkeypatch.setattr(cf.settings, "vps_origin_ip", "1.2.3.4")

    zone_name  = "example.fi"
    records    = [
        _a_record(zone_name, "1.2.3.4", proxied=True),
        _cname_record(f"www.{zone_name}", zone_name, proxied=True),
    ]

    with patch("src.connectors.cloudflare.httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client_cls.return_value.__enter__ = lambda s: mock_client
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        mock_client.get.side_effect = [
            _mock_zone_response(zone_name),       # zones.get_single
            _mock_dns_records(records),            # dns_records.list
        ]

        result = cf.audit_template("abc123")

    assert result["ok"] is True
    assert result["drift"] == []


def test_audit_wrong_ip(monkeypatch):
    """When A record IP differs, audit should report drift."""
    import src.connectors.cloudflare as cf

    monkeypatch.setattr(cf.settings, "vps_origin_ip", "1.2.3.4")

    zone_name = "example.fi"
    records   = [
        _a_record(zone_name, "9.9.9.9", proxied=True),   # wrong IP
        _cname_record(f"www.{zone_name}", zone_name, proxied=True),
    ]

    with patch("src.connectors.cloudflare.httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client_cls.return_value.__enter__ = lambda s: mock_client
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        mock_client.get.side_effect = [
            _mock_zone_response(zone_name),
            _mock_dns_records(records),
        ]

        result = cf.audit_template("abc123")

    assert result["ok"] is False
    assert len(result["drift"]) == 1
    drift = result["drift"][0]
    assert drift["type"] == "A"
    assert drift["expected"] == "1.2.3.4"
    assert drift["actual"] == "9.9.9.9"


def test_audit_missing_cname(monkeypatch):
    """When www CNAME is absent, audit should report drift."""
    import src.connectors.cloudflare as cf

    monkeypatch.setattr(cf.settings, "vps_origin_ip", "1.2.3.4")

    zone_name = "example.fi"
    records   = [
        _a_record(zone_name, "1.2.3.4", proxied=True),
        # no www CNAME
    ]

    with patch("src.connectors.cloudflare.httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client_cls.return_value.__enter__ = lambda s: mock_client
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        mock_client.get.side_effect = [
            _mock_zone_response(zone_name),
            _mock_dns_records(records),
        ]

        result = cf.audit_template("abc123")

    assert result["ok"] is False
    drift_types = {d["type"] for d in result["drift"]}
    assert "CNAME" in drift_types


def test_audit_empty_zone(monkeypatch):
    """Empty zone has both records missing — two drift items."""
    import src.connectors.cloudflare as cf

    monkeypatch.setattr(cf.settings, "vps_origin_ip", "1.2.3.4")

    zone_name = "example.fi"

    with patch("src.connectors.cloudflare.httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client_cls.return_value.__enter__ = lambda s: mock_client
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        mock_client.get.side_effect = [
            _mock_zone_response(zone_name),
            _mock_dns_records([]),     # empty zone
        ]

        result = cf.audit_template("abc123")

    assert result["ok"] is False
    assert len(result["drift"]) == 2


def test_audit_unproxied_a_record(monkeypatch):
    """Proxied=False when template requires proxied=True counts as drift."""
    import src.connectors.cloudflare as cf

    monkeypatch.setattr(cf.settings, "vps_origin_ip", "1.2.3.4")

    zone_name = "example.fi"
    records   = [
        _a_record(zone_name, "1.2.3.4", proxied=False),   # proxied mismatch
        _cname_record(f"www.{zone_name}", zone_name, proxied=True),
    ]

    with patch("src.connectors.cloudflare.httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client_cls.return_value.__enter__ = lambda s: mock_client
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        mock_client.get.side_effect = [
            _mock_zone_response(zone_name),
            _mock_dns_records(records),
        ]

        result = cf.audit_template("abc123")

    assert result["ok"] is False
    assert any(d["type"] == "A" for d in result["drift"])


# ── ensure_zone ────────────────────────────────────────────────────────────────

def test_ensure_zone_creates_new():
    """ensure_zone creates a new zone when none exists."""
    import src.connectors.cloudflare as cf

    zone_name = "newdomain.fi"

    with patch("src.connectors.cloudflare.httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client_cls.return_value.__enter__ = lambda s: mock_client
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        # get_zone_id → GET /zones?name=... → empty
        zones_empty = MagicMock()
        zones_empty.is_success = True
        zones_empty.json.return_value = {"success": True, "result": []}

        # POST /zones → created
        create_resp = MagicMock()
        create_resp.is_success = True
        create_resp.json.return_value = {
            "success": True,
            "result": {
                "id": "newzone123",
                "name": zone_name,
                "name_servers": ["ns1.cf.com", "ns2.cf.com"],
            },
        }

        mock_client.get.return_value  = zones_empty
        mock_client.post.return_value = create_resp

        result = cf.ensure_zone(zone_name)

    assert result["zone_id"] == "newzone123"
    assert result["already_existed"] is False
    assert len(result["name_servers"]) == 2


def test_ensure_zone_already_exists():
    """ensure_zone returns existing zone without creating a new one."""
    import src.connectors.cloudflare as cf

    zone_name = "existing.fi"
    zone_id   = "exist123"

    with patch("src.connectors.cloudflare.httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client_cls.return_value.__enter__ = lambda s: mock_client
        mock_client_cls.return_value.__exit__ = MagicMock(return_value=False)

        # get_zone_id → GET /zones?name=... → found
        zones_found = MagicMock()
        zones_found.is_success = True
        zones_found.json.return_value = {
            "success": True,
            "result": [{"id": zone_id, "name": zone_name}],
        }

        # zones.get_single → GET /zones/{id}
        zone_detail = _mock_zone_response(zone_name)

        mock_client.get.side_effect = [zones_found, zone_detail]

        result = cf.ensure_zone(zone_name)

    assert result["zone_id"] == zone_id
    assert result["already_existed"] is True
    # POST should NOT have been called
    mock_client.post.assert_not_called()
