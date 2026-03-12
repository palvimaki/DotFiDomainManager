"""
Helper script: create or verify a Cloudflare zone for a domain and apply DNS template.

Usage:
  python scripts/create_cloudflare_zone.py domain.fi
  python scripts/create_cloudflare_zone.py domain.fi --audit-only
  python scripts/create_cloudflare_zone.py domain.fi --fix

Requires CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID, VPS_ORIGIN_IP in .env.
"""
import argparse
import sys

from dotenv import load_dotenv
load_dotenv()


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage Cloudflare zone for a .fi domain")
    parser.add_argument("domain",        help="Full domain name, e.g. example.fi")
    parser.add_argument("--audit-only",  action="store_true", help="Check records only, no changes")
    parser.add_argument("--fix",         action="store_true", help="Re-apply DNS template if drift found")
    args = parser.parse_args()

    domain = args.domain
    if not domain.endswith(".fi"):
        print(f"Warning: domain does not end in .fi: {domain}")

    from src.connectors.cloudflare import ensure_zone, apply_dns_template, audit_template

    if args.audit_only:
        from src.connectors.cloudflare import get_zone_id
        zone_id = get_zone_id(domain)
        if not zone_id:
            print(f"No CF zone found for {domain}")
            sys.exit(1)
        report = audit_template(zone_id)
        if report["ok"]:
            print(f"✅ {domain} — DNS template OK")
        else:
            print(f"⚠️  {domain} — drift detected:")
            for d in report["drift"]:
                print(f"   {d['type']} {d['name']}: expected={d['expected']} actual={d['actual']}")
        return

    # Ensure zone exists
    result = ensure_zone(domain)
    status = "existed" if result["already_existed"] else "created"
    print(f"Zone {status}: {result['zone_id']}")
    print(f"Nameservers: {', '.join(result['name_servers'])}")

    if not result["already_existed"]:
        print("\n⚠️  Set these nameservers at Traficom for the domain to resolve via Cloudflare.")

    # Audit
    audit = audit_template(result["zone_id"])
    if audit["ok"]:
        print("DNS template: OK")
    else:
        print(f"DNS drift: {audit['drift']}")
        if args.fix:
            apply_dns_template(result["zone_id"])
            print("DNS template applied.")
        else:
            print("Run with --fix to apply the template.")


if __name__ == "__main__":
    main()
