# Telegram commands (dotfi)

Principles
- Single-word commands.
- Explicit syntax, minimal and stable.
- Phone-friendly output.
- `/help` lists categories + one-line syntax + examples.
- Handlers call services; all actions write to events.
- Pagination for potentially large output.

## General
/help
/status

## Domains
/whois <domain.fi>
  If available: show AVAILABLE + quick eval + suggested actions.
  If registered: show WHOIS/RDAP summary (expiry, nameservers, registrar).

/register <domain.fi> [years=1] [mode=basic|rich]
  Register via Traficom API, then run post-acquire pipeline.

/catch <domain.fi> [max=EUR] [note="..."]
  Queue a catch request for the dropcatch provider; record parameters as events/tasks.

/inventory [filter=new|core|probation|prune|super] [page=1] [size=25]
  Paginated list with compact rows + footer "Page X/Y".
  (Row tap /show for full details.)

/search <text> [page=1] [size=10]
  Substring match across key fields (domain, tags, notes, keyword, geo_entity, mode, status).
  Output: compact list + footer; user can /show on items.

/show <domain.fi>
  Full record: class, scores, price, mode, flags, last events.

/price <domain.fi> <EUR>
  Set asking price.

/tag <domain.fi> <tag1,tag2,...>
  Set tags (replace existing).

/super <domain.fi> [on|off]
  Manual super-premium override.

/prune <domain.fi> [on|off]
  Explicit do-not-renew candidate marker (silence=renew).

## Drops
/drops [date=YYYY-MM-DD] [top|all]
/tomorrow [top|all]
/dayafter [top|all]

## Legal
/ytj <query>
/prh <query>

## Leads
/leads [domain.fi] [limit=10]
/lead <id> [status=new|replied|won|lost] [note="..."]

## Logs & Ops
/log <domain.fi> [limit=20]
/tail [api|worker] [n=50]
/cert [status|renew]

## Kanban
/kanban
/card <text...>
/doing <id>
/done <id>

## Canonical /help output
dotfi — commands

GENERAL
/help
/status

DOMAINS
/whois domain.fi
/register domain.fi [years=1] [mode=basic|rich]
/catch domain.fi [max=EUR] [note="..."]
/inventory [filter=...] [page=1] [size=25]
/search text [page=1] [size=10]
/show domain.fi
/price domain.fi EUR
/tag domain.fi tag1,tag2
/super domain.fi [on|off]
/prune domain.fi [on|off]

DROPS
/drops [date=YYYY-MM-DD] [top|all]
/tomorrow [top|all]
/dayafter [top|all]

LEGAL
/ytj query
/prh query

LEADS
/leads [domain.fi] [limit=10]
/lead ID [status=new|replied|won|lost] [note="..."]

LOGS & OPS
/log domain.fi [limit=20]
/tail [api|worker] [n=50]
/cert [status|renew]

KANBAN
/kanban
/card text...
/doing ID
/done ID

Examples:
 /whois kasinot.fi
 /register moi.fi years=1 mode=basic
 /catch lennot.fi max=200 note="category killer"
 /drops date=2026-03-01 top
 /price moi.fi 15000
 /super moi.fi on
 /prune random.fi on
 /log moi.fi
 /card "Fix Cloudflare template drift"
