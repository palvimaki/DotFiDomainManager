# DotFiDomainManager — System Architecture

## High-Level Overview

```mermaid
graph TB
    subgraph USER["Operator"]
        TG["Telegram"]
    end

    subgraph EXTERNAL["External Services"]
        TRAFI["Traficom<br/>EPP Registry"]
        CF["Cloudflare<br/>DNS API"]
        ODATA["Traficom OData<br/>Drop Lists"]
        SEDO["Sedo<br/>SOAP API"]
        GD["GoDaddy / Afternic<br/>REST API"]
        DAN["Dan.com<br/>REST API"]
        PRH["PRH / YTJ<br/>Trademark + Company"]
    end

    subgraph CORE["DotFiDomainManager"]
        BOT["Telegram Bot<br/><i>dotfi-bot</i>"]
        API["FastAPI Server<br/><i>dotfi-api</i>"]
        WORKER["Task Worker<br/><i>dotfi-worker</i>"]
        DB[("PostgreSQL")]
        LANDER["Lander Engine<br/>Host-header routing"]
        EVAL["Domain Scorer<br/>Pattern · Length · Dict · CPC"]
    end

    subgraph CATCH["Catch Provider<br/><i>pluggable</i>"]
        SCRIPTS["scripts/register.sh<br/>scripts/catch.sh"]
        PROVIDER["Your EPP / API<br/>dropcatch binary"]
    end

    subgraph VISITORS["Public Web"]
        BROWSER["Visitors"]
    end

    TG <-->|commands & notifications| BOT
    BOT <--> DB
    BOT --> CATCH
    BOT -->|/market| SEDO
    BOT -->|/market| GD
    BOT -->|/market| DAN
    BOT -->|/ytj /prh| PRH
    API <--> DB
    API --> CF
    API --> TRAFI
    WORKER <--> DB
    WORKER --> CF
    WORKER --> TRAFI
    LANDER --> DB
    EVAL --> DB
    SCRIPTS --> PROVIDER
    PROVIDER -->|POST /api/caught| API
    ODATA -->|monthly ingest| EVAL
    BROWSER -->|domain.fi| LANDER
    LANDER -->|lead form| API

    style CORE fill:#1a1a2e,color:#fff
    style CATCH fill:#2d3436,color:#fff
    style EXTERNAL fill:#0f3460,color:#fff
    style USER fill:#302b63,color:#fff
    style VISITORS fill:#302b63,color:#fff
```

## Domain Lifecycle

```mermaid
stateDiagram-v2
    [*] --> candidate: OData drop list ingest
    candidate --> queued: /catch command
    candidate --> acquired: /register command
    queued --> acquired: catch success
    queued --> [*]: catch failed
    acquired --> provisioned: CF zone + DNS + nameservers
    provisioned --> lander_ready: landing page generated
    lander_ready --> core: confirmed keeper
    core --> probation: renewal review
    probation --> core: keep
    probation --> prune: /prune
    prune --> [*]: domain dropped
    core --> sold: sale completed
    lander_ready --> sold: sale completed
    sold --> [*]
```

## Post-Acquisition Pipeline

```mermaid
flowchart LR
    A["Domain<br/>Acquired"] --> B["Create<br/>Cloudflare Zone"]
    B --> C["Apply DNS<br/>Template"]
    C --> D["Set Nameservers<br/>via EPP"]
    D --> E["Generate<br/>Landing Page"]
    E --> F["Domain Live<br/>with Contact Form"]
    F --> G["Lead Submitted"]
    G --> H["DB + Email +<br/>Telegram Alert"]

    style A fill:#667eea,color:#fff
    style F fill:#764ba2,color:#fff
    style H fill:#302b63,color:#fff
```

## Marketplace Connector Architecture

```mermaid
classDiagram
    class MarketplaceBase {
        <<abstract>>
        +name: str
        +is_configured() bool
        +list_domain(domain, price) Listing
        +update_listing(domain, price) Listing
        +remove_listing(domain)
        +get_listing(domain) Listing?
        +get_all_listings() list~Listing~
    }

    class SedoMarketplace {
        +name = "sedo"
        SOAP/XML protocol
    }

    class GoDaddyMarketplace {
        +name = "godaddy"
        REST/JSON protocol
        Syndicates to Afternic
    }

    class DanMarketplace {
        +name = "dan"
        REST/JSON protocol
    }

    class YourMarketplace {
        +name = "custom"
        Implement interface
    }

    MarketplaceBase <|-- SedoMarketplace
    MarketplaceBase <|-- GoDaddyMarketplace
    MarketplaceBase <|-- DanMarketplace
    MarketplaceBase <|.. YourMarketplace

    class Listing {
        +domain: str
        +marketplace: str
        +price: float
        +currency: str
        +status: str
        +url: str?
    }

    MarketplaceBase --> Listing: returns
```

## Catch Provider Architecture

```mermaid
classDiagram
    class CatchProviderBase {
        <<abstract>>
        +register(domain, account) AcquireResult
        +catch(domain, account) AcquireResult
        +get_drop_time(domain) datetime?
        +set_nameservers(domain, ns1, ns2)
    }

    class ScriptCatchProvider {
        Default provider
        Delegates to shell scripts
    }

    class YourProvider {
        Direct API integration
        EPP library, etc.
    }

    CatchProviderBase <|-- ScriptCatchProvider
    CatchProviderBase <|.. YourProvider

    ScriptCatchProvider --> register_sh: scripts/register.sh
    ScriptCatchProvider --> catch_sh: scripts/catch.sh
```

## Domain Scoring

```mermaid
flowchart TB
    subgraph INPUT["Candidate Domain"]
        DOM["koira.fi"]
    end

    subgraph SCORING["Deterministic Scorer"]
        PAT["Pattern<br/>LL · LLL · word · brandable"]
        LEN["Length<br/>shorter = better"]
        DICT["Dictionary<br/>finnish_words.txt match"]
        CPC["CPC Value<br/>Google Ads keyword data"]
        PRON["Pronounceability<br/>Finnish phonotactics"]
    end

    subgraph OUTPUT["Composite Score"]
        CATCH_S["score_catch: 0-100<br/><i>should we catch it?</i>"]
        KEEP_S["score_keep: 0-100<br/><i>should we keep it?</i>"]
    end

    subgraph OPTIONAL["Optional LLM Ranker"]
        LLM["Claude API<br/>re-rank top N"]
    end

    DOM --> PAT & LEN & DICT & CPC & PRON
    PAT & LEN & DICT & CPC & PRON --> CATCH_S & KEEP_S
    CATCH_S --> LLM
    KEEP_S --> LLM

    style SCORING fill:#1a1a2e,color:#fff
    style OUTPUT fill:#667eea,color:#fff
    style OPTIONAL fill:#764ba2,color:#fff
```

## Telegram Command Flow

```mermaid
flowchart LR
    subgraph MONITOR["Monitor"]
        T1["/today"]
        T2["/drops"]
        T3["/dropweek"]
    end

    subgraph ACQUIRE["Acquire"]
        A1["/catch domain"]
        A2["/register domain"]
        A3["/whois domain"]
    end

    subgraph MANAGE["Manage"]
        M1["/inventory"]
        M2["/show domain"]
        M3["/price domain EUR"]
        M4["/tag domain tags"]
        M5["/super domain"]
        M6["/prune domain"]
    end

    subgraph SELL["Sell"]
        S1["/market list domain price"]
        S2["/market update domain price"]
        S3["/market remove domain"]
        S4["/market show domain"]
        S5["/sedo domain price"]
    end

    subgraph LEGAL["Legal"]
        L1["/prh query"]
        L2["/ytj query"]
    end

    subgraph OPS["Ops"]
        O1["/leads"]
        O2["/kanban"]
        O3["/log"]
        O4["/cert"]
    end

    MONITOR --> ACQUIRE --> MANAGE --> SELL
```

## Systemd Services

```mermaid
flowchart TB
    subgraph ALWAYS["Always Running"]
        API["dotfi-api<br/>FastAPI + Lander"]
        BOT["dotfi-bot<br/>Telegram polling"]
    end

    subgraph TIMERS["Scheduled (systemd timers)"]
        W["dotfi-worker<br/>every 10 min"]
        DL["dotfi-droplist<br/>28th monthly 23:50"]
        CF["dotfi-cfaudit<br/>nightly"]
        RN["dotfi-renewal<br/>weekly"]
        CC["dotfi-certcheck<br/>monthly"]
    end

    DB[("PostgreSQL")]

    API <--> DB
    BOT <--> DB
    W <--> DB
    DL --> DB
    CF --> DB
    RN --> DB
    CC --> DB

    style ALWAYS fill:#0f3460,color:#fff
    style TIMERS fill:#1a1a2e,color:#fff
```
