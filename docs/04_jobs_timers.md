# Jobs & systemd timers

Recommended timers (names match infra/systemd stubs):
- droplist_ingest: daily
- reconcile_acquisitions: frequent (e.g. every 10 minutes) or nightly + manual trigger
- renewal_review: weekly + monthly "next 30 days"
- cloudflare_audit: nightly
- cert_rotation: monthly + "expires soon" reminders

All jobs:
- write events started/ok/fail
- are idempotent
- use DB tasks/events, not /tmp queue files
