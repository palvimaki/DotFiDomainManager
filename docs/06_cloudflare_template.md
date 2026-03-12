# Cloudflare DNS template (v1)

Assumptions:
- Single shared VPS origin hosts all landers.
- Cloudflare proxy ON for web records.
- No per-domain email sending.

Template (minimum):
- @   A      <VPS_IP>    proxied=true
- www CNAME  @           proxied=true

Optional later:
- CAA records
- redirects / page rules / workers routes
- affiliate/microsite-specific records
