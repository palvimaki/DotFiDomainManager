# Context recap (dotfiDomainManager)

Goal: A modular, easily modifiable domain-operations system for .fi domains using Traficom APIs.
Dropcatching itself is handled by an external dropcatch provider. This repo covers everything else:

- droplist ingest + evaluation + Telegram publish
- Telegram bot (ops console)
- register available domains
- post-acquisition pipeline (Cloudflare zone + DNS template + lander content)
- dynamic lander engine (host-header routing) with mode+plugins
- inquiries: store in DB + email + Telegram ping
- renewal triage (silence=renew, explicit prune)
- cert rotation workflow reminders and Traficom upload support
- append-only events table for audit/debug
- optional minimal Kanban in Telegram (cards)

Architecture decisions:
- Python + FastAPI + Postgres + Alembic. systemd timers.
- One VPS hosts everything.
- All domains use Cloudflare DNS (nameservers set on acquire); Cloudflare API applies DNS template and lander config.
- Lander: dynamic engine (NOT per-domain deployment), routes by Host header, mode+plugins for future affiliate/rich/microsites.
- Inquiry form sends to single shared email + Telegram ping; stored in DB.
- Telegram bot is a remote control UI; no business logic in handlers; all actions emit events.
