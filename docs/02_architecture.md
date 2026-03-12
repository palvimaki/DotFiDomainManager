# Architecture (high-level)

## Components
- FastAPI app:
  - REST API for services
  - Host-header landers (domain-based rendering)
- Postgres:
  - domains, domain_scores, lander_content, leads, signals, tasks, events, kanban_cards
- Worker:
  - executes queued tasks/jobs; writes events; idempotent actions
- systemd timers:
  - run scheduled jobs (droplist ingest, reconcile, audit, renewals, cert rotation)
- Telegram bot:
  - remote control UI; handlers call services; no business logic
- Connectors:
  - Traficom API (registrar ops)
  - Cloudflare API (zones/DNS)
  - WHOIS/RDAP fallback
  - Email sending
  - Marketplace connectors (optional)

## Key concept: Inventory vs Core
- Inventory = everything owned
- Core500 = intended long-term renew set (keep-by-default)
- Probation = owned but renewal needs review; silence=renew; explicit prune required
- PruneCandidates = suggestions when budget/cap exceeded or low-value holdings

## Lander
- Dynamic rendering using Host header -> domain -> lander_content
- mode + plugins allow future affiliate/rich sites without redesign

## Events
- Append-only audit log is the spine:
  - domain_acquired, zone_created, dns_applied, lander_generated, lead_received, renewal_marked_prune, etc.
- All worker actions:
  - emit started + ok/fail
  - payload_json has enough to debug from phone
