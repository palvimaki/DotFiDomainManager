# Feature checklist (do not lose these)

## Telegram ops console
- /help (lists commands + syntax + examples)
- Domains: /whois, /register, /catch, /inventory (paginated), /search (paginated), /show, /price, /tag, /super, /prune
- Drops UX: /drops, /tomorrow, /dayafter (top vs all)
- Legal checks: /ytj, /prh
- Leads: /leads, /lead
- Logs & ops: /log, /tail, /status, /cert
- Kanban: /kanban, /card, /doing, /done

## Background automation (systemd timers + workers)
- Droplist ingest + evaluation + Telegram publish
- Post-acquisition reconcile (retry until Cloudflare zone+DNS+lander ok)
- Inventory reconcile vs Traficom
- Cloudflare audit (“template drift” fixer)
- Renewal review + prune suggestions + Telegram triage (silence=renew, explicit prune)
- Cert rotation reminders + Traficom upload workflow

## Lander engine
- Dynamic host-header landers
- sale_basic (default), sale_rich for high-CPC keywords/place names
- Plugin hooks for future: affiliate_ads, local_info, analytics, A/B tests, microsites

## Marketplace connector layer
- Abstract CRUD/status tracking for listings (v1 can be manual/none)
- Implement API connectors later (e.g., Sedo) without changing core

## Append-only event log
- Every action emits events: started/ok/fail with payload JSON
- /log reads events
- Workers are idempotent and safe to rerun
